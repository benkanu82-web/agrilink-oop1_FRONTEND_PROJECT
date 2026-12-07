"""Login account. Each account belongs to exactly one profile:
agent -> agents row, farmer -> farmers row, customer -> buyers row."""
from __future__ import annotations

import re

from agrilink.errors import ValidationError
from agrilink.models.base import Entity


class User(Entity):
    TABLE = "users"
    COLUMNS = ("username", "password_hash", "role", "farmer_id", "buyer_id",
               "agent_id", "is_active", "last_login")
    ROLES = ("agent", "farmer", "customer")
    _USERNAME_RE = re.compile(r"^[a-z0-9_.]{3,30}$")

    def __init__(self, username, password_hash, role, farmer_id=None, buyer_id=None,
                 agent_id=None, is_active=True, last_login=None, id=None):
        super().__init__(id)
        self.username = self.normalise_username(username)
        self.password_hash = self.required_text(password_hash, "Password")
        if role not in self.ROLES:
            raise ValidationError("Role must be agent, farmer or customer.")
        self.role = role
        self.farmer_id, self.buyer_id, self.agent_id = farmer_id, buyer_id, agent_id
        links = {"agent": agent_id, "farmer": farmer_id, "customer": buyer_id}
        if links[role] is None or sum(v is not None for v in links.values()) != 1:
            raise ValidationError("An account must be linked to exactly one profile that matches its role.")
        self.is_active = bool(is_active)
        self.last_login = last_login

    @staticmethod
    def normalise_username(value) -> str:
        name = str(value or "").strip().lower()
        if not User._USERNAME_RE.match(name):
            raise ValidationError("Username must be 3-30 characters: letters, numbers, dot or underscore.")
        return name

    @property
    def profile_id(self) -> int:
        return {"agent": self.agent_id, "farmer": self.farmer_id, "customer": self.buyer_id}[self.role]

    def describe(self) -> str:
        return f"{self.username} ({self.role})"
