"""Storage layer: one interface, two implementations.

* Repository          - the interface (abstract base class) the rest of the app uses
* MemoryRepository    - keeps objects in RAM (used by the unit tests)
* PostgresRepository  - saves to PostgreSQL with psycopg 3

Because the GUI and the service only know the interface, swapping the
storage needs no change anywhere else (polymorphism).
"""
from __future__ import annotations

import copy
from abc import ABC, abstractmethod

from agrilink.errors import RepositoryError
from agrilink.models.base import Entity


class Repository(ABC):
    def __init__(self, entity_cls: type[Entity]):
        self.entity_cls = entity_cls

    # ---- the five CRUD operations every storage must provide ---------------
    @abstractmethod
    def add(self, entity: Entity) -> Entity: ...

    @abstractmethod
    def get(self, entity_id: int) -> Entity | None: ...

    @abstractmethod
    def list_all(self) -> list[Entity]: ...

    @abstractmethod
    def update(self, entity: Entity) -> None: ...

    @abstractmethod
    def delete(self, entity_id: int) -> None: ...

    # ---- optional extras (default behaviour works for any storage) ---------
    def _check_column(self, column: str) -> None:
        if column not in ("id",) + tuple(self.entity_cls.COLUMNS):
            raise RepositoryError(f"Unknown column: {column}")

    def find_by(self, column: str, value) -> list[Entity]:
        """All records whose column equals value."""
        self._check_column(column)
        return [e for e in self.list_all() if getattr(e, column, None) == value]

    # Pictures are stored outside Entity.COLUMNS so lists stay light.
    def set_photo(self, entity_id: int, data: bytes | None) -> None:
        raise RepositoryError("Pictures are not supported for this record type.")

    def get_photo(self, entity_id: int) -> bytes | None:
        return None

    def photos_for(self, ids) -> dict[int, bytes]:
        return {}


class MemoryRepository(Repository):
    """Keeps copies of objects in a dict {id: entity}, like a real database would."""

    def __init__(self, entity_cls):
        super().__init__(entity_cls)
        self._items: dict[int, Entity] = {}
        self._photos: dict[int, bytes] = {}
        self._next_id = 1

    def add(self, entity):
        entity.id = self._next_id
        self._next_id += 1
        self._items[entity.id] = copy.deepcopy(entity)
        return entity

    def get(self, entity_id):
        item = self._items.get(entity_id)
        return copy.deepcopy(item) if item else None

    def list_all(self):
        return [copy.deepcopy(item) for item in self._items.values()]

    def update(self, entity):
        if entity.id not in self._items:
            raise RepositoryError("That record no longer exists.")
        self._items[entity.id] = copy.deepcopy(entity)

    def delete(self, entity_id):
        if self._items.pop(entity_id, None) is None:
            raise RepositoryError("That record no longer exists.")
        self._photos.pop(entity_id, None)

    def set_photo(self, entity_id, data):
        if not self.entity_cls.HAS_PHOTO:
            return super().set_photo(entity_id, data)
        if entity_id not in self._items:
            raise RepositoryError("That record no longer exists.")
        if data:
            self._photos[entity_id] = bytes(data)
        else:
            self._photos.pop(entity_id, None)

    def get_photo(self, entity_id):
        return self._photos.get(entity_id)

    def photos_for(self, ids):
        return {i: self._photos[i] for i in ids if i in self._photos}


class PostgresRepository(Repository):
    """Generic CRUD for any Entity, driven by its TABLE and COLUMNS.

    Table/column names come from our own class constants and are quoted with
    psycopg.sql.Identifier; every value is a %s parameter, so SQL injection
    is not possible.
    """

    def __init__(self, entity_cls: type[Entity], dsn: str | None = None):
        super().__init__(entity_cls)
        from agrilink.config import database_url
        self.dsn = dsn or database_url()
        if not entity_cls.TABLE or not entity_cls.COLUMNS:
            raise RepositoryError(f"{entity_cls.__name__} has no TABLE/COLUMNS mapping.")

    # ---- helpers --------------------------------------------------------------
    def _run(self, action):
        """Open a connection, run action(conn), commit, and translate database errors."""
        import psycopg
        from agrilink.db import connect, translate_error
        try:
            with connect(self.dsn) as conn:
                return action(conn)
        except RepositoryError:
            raise
        except psycopg.Error as exc:
            raise translate_error(exc) from exc

    def _table(self):
        from psycopg import sql
        return sql.Identifier(self.entity_cls.TABLE)

    def _select_list(self):
        from psycopg import sql
        cols = ("id",) + tuple(self.entity_cls.COLUMNS)      # never SELECT * (it would pull the pictures)
        return sql.SQL(", ").join(map(sql.Identifier, cols))

    def _require_photo(self):
        if not self.entity_cls.HAS_PHOTO:
            raise RepositoryError("Pictures are not supported for this record type.")

    # ---- CRUD -------------------------------------------------------------------
    def add(self, entity):
        from psycopg import sql
        values = entity.to_dict()
        columns = list(values)
        query = sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING id").format(
            self._table(),
            sql.SQL(", ").join(map(sql.Identifier, columns)),
            sql.SQL(", ").join(sql.Placeholder() for _ in columns))
        row = self._run(lambda conn: conn.execute(query, list(values.values())).fetchone())
        entity.id = row["id"]
        return entity

    def get(self, entity_id):
        from psycopg import sql
        query = sql.SQL("SELECT {} FROM {} WHERE id = %s").format(self._select_list(), self._table())
        row = self._run(lambda conn: conn.execute(query, (entity_id,)).fetchone())
        return self.entity_cls.from_dict(row) if row else None

    def list_all(self):
        from psycopg import sql
        query = sql.SQL("SELECT {} FROM {} ORDER BY id").format(self._select_list(), self._table())
        rows = self._run(lambda conn: conn.execute(query).fetchall())
        return [self.entity_cls.from_dict(r) for r in rows]

    def find_by(self, column, value):
        from psycopg import sql
        self._check_column(column)
        query = sql.SQL("SELECT {} FROM {} WHERE {} = %s ORDER BY id").format(
            self._select_list(), self._table(), sql.Identifier(column))
        rows = self._run(lambda conn: conn.execute(query, (value,)).fetchall())
        return [self.entity_cls.from_dict(r) for r in rows]

    def update(self, entity):
        from psycopg import sql
        if entity.id is None:
            raise RepositoryError("Cannot update a record without an ID.")
        values = entity.to_dict()
        assignments = sql.SQL(", ").join(
            sql.SQL("{} = %s").format(sql.Identifier(c)) for c in values)
        query = sql.SQL("UPDATE {} SET {} WHERE id = %s").format(self._table(), assignments)

        def action(conn):
            if conn.execute(query, [*values.values(), entity.id]).rowcount == 0:
                raise RepositoryError("That record no longer exists.")
        self._run(action)

    def delete(self, entity_id):
        from psycopg import sql
        query = sql.SQL("DELETE FROM {} WHERE id = %s").format(self._table())

        def action(conn):
            if conn.execute(query, (entity_id,)).rowcount == 0:
                raise RepositoryError("That record no longer exists.")
        self._run(action)

    # ---- pictures -----------------------------------------------------------------
    def set_photo(self, entity_id, data):
        from psycopg import sql
        self._require_photo()
        query = sql.SQL("UPDATE {} SET photo = %s WHERE id = %s").format(self._table())

        def action(conn):
            if conn.execute(query, (bytes(data) if data else None, entity_id)).rowcount == 0:
                raise RepositoryError("That record no longer exists.")
        self._run(action)

    def get_photo(self, entity_id):
        from psycopg import sql
        self._require_photo()
        query = sql.SQL("SELECT photo FROM {} WHERE id = %s").format(self._table())
        row = self._run(lambda conn: conn.execute(query, (entity_id,)).fetchone())
        return bytes(row["photo"]) if row and row["photo"] is not None else None

    def photos_for(self, ids):
        from psycopg import sql
        self._require_photo()
        ids = list(ids)
        if not ids:
            return {}
        query = sql.SQL("SELECT id, photo FROM {} WHERE id = ANY(%s) AND photo IS NOT NULL").format(self._table())
        rows = self._run(lambda conn: conn.execute(query, (ids,)).fetchall())
        return {r["id"]: bytes(r["photo"]) for r in rows}
