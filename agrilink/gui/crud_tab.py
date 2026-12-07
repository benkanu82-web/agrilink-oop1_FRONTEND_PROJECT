"""Reusable CRUD screen: a form, a picture box, a table and Add / Update / Delete buttons.

Every screen in AgriLink is a subclass of CrudTab that only describes its own
fields. Role dashboards re-use the same screens with small switches:
  * row_filter()   - which rows this user may see
  * fixed_values() - values forced on save (e.g. the farmer's own id)
  * read_only / allow_* / locked_fields - what can be changed
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import date
from typing import Callable

from PyQt6.QtCore import QDate, pyqtSignal
from PyQt6.QtWidgets import (QAbstractItemView, QComboBox, QDateEdit, QDoubleSpinBox, QFileDialog,
                             QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                             QMessageBox, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
                             QVBoxLayout, QWidget)

from agrilink.errors import InsufficientStockError, RepositoryError
from agrilink.gui.widgets import ChoiceWithOther, PhotoPicker
from agrilink.i18n import tr
from agrilink.models import Crop

HANDLED_ERRORS = (ValueError, RepositoryError, InsufficientStockError)


@dataclass
class Field:
    """Describes one input on a form and one column in the table."""
    name: str                                   # attribute name on the entity
    label: str
    kind: str = "text"                          # text | combo | choice | float | int | date
    options: tuple = ()                         # for 'combo'
    choices: Callable[[], list] | None = None   # for 'choice': returns [(label, id), ...]
    maximum: float = 1_000_000_000
    form: bool = True                           # False = show in the table only
    tip: str = ""
    lookup: dict = field(default_factory=dict)
    allow_other: bool = False                   # 'choice' only: add an "Others - type it in" item (crops)


class CrudTab(QWidget):
    title = ""
    entity_cls = None
    photo_caption = "Picture"
    show_photo = False                          # show the picture box (needs entity_cls.HAS_PHOTO)
    read_only = False                           # no add / update / delete, form disabled
    allow_add = True
    allow_update = True
    allow_delete = True
    auto_select_single = False                  # select the row automatically if only one is visible
    locked_fields: frozenset = frozenset()      # form inputs that cannot be edited
    message = pyqtSignal(str)                   # status-bar messages for the main window

    def __init__(self, service, parent=None):
        super().__init__(parent)
        self.service = service
        self.repo = service.repo_for(self.entity_cls)
        self._fields = self.fields()
        self._widgets: dict[str, QWidget] = {}
        self._entities: list = []
        self._selected = None
        self.picker: PhotoPicker | None = None
        self._build_ui()
        self.refresh()

    # ---- to be overridden ---------------------------------------------------
    def fields(self) -> list[Field]:
        raise NotImplementedError

    def extra_buttons(self) -> list[QPushButton]:
        return []

    def row_filter(self, entity) -> bool:
        return True

    def fixed_values(self) -> dict:
        return {}

    def value_of(self, entity, name: str):
        """Value shown in a table column. Override for calculated columns that are not stored."""
        return getattr(entity, name)

    def create_entity(self, values: dict):
        return self.entity_cls.from_dict({**values, **self.fixed_values()})

    # ---- UI construction ----------------------------------------------------
    def _is_locked(self, name: str) -> bool:
        return self.read_only or name in self.locked_fields

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        top = QHBoxLayout()

        box = QGroupBox(f"{tr(self.title)} - {tr('details')}")
        form = QFormLayout(box)
        for f in self._fields:
            if f.form:
                widget = self._make_widget(f)
                widget.setEnabled(not self._is_locked(f.name))
                self._widgets[f.name] = widget
                form.addRow(f"{tr(f.label)}:", widget)      # label is linked to its field (accessibility)
        top.addWidget(box, stretch=1)

        if self.show_photo and self.entity_cls.HAS_PHOTO:
            photo_box = QGroupBox(tr(self.photo_caption))
            photo_layout = QVBoxLayout(photo_box)
            self.picker = PhotoPicker(read_only=self.read_only)
            photo_layout.addWidget(self.picker)
            top.addWidget(photo_box)
        layout.addLayout(top)

        row = QHBoxLayout()
        buttons = []
        if self.allow_add and not self.read_only:
            buttons.append(("Add", self.on_add, "Save the form as a new record"))
        if self.allow_update and not self.read_only:
            buttons.append(("Update", self.on_update, "Save changes to the selected record"))
        if self.allow_delete and not self.read_only:
            buttons.append(("Delete", self.on_delete, "Delete the selected record"))
        if not self.read_only:
            buttons.append(("Clear", self.clear_form, "Empty the form"))
        buttons.append(("Refresh", self.refresh, "Reload the table from the database"))
        buttons.append(("Export CSV", self.export_csv, "Save the table as a spreadsheet file"))
        for text, handler, tip in buttons:
            button = QPushButton(tr(text))
            button.setToolTip(tr(tip))
            button.setAccessibleName(f"{text} {self.title}")
            button.clicked.connect(lambda _checked=False, h=handler: h())     # Qt passes 'checked'; ignore it
            if text in ("Clear", "Refresh", "Export CSV"):
                button.setObjectName("secondary")
            elif text == "Delete":
                button.setObjectName("danger")
            row.addWidget(button)
        for button in self.extra_buttons():
            row.addWidget(button)
        row.addStretch(1)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Search this table..."))
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName(f"Search {self.title}")
        self.search.textChanged.connect(self._apply_filter)
        row.addWidget(self.search)
        layout.addLayout(row)

        self.table = QTableWidget(0, len(self._fields) + 1)
        self.table.setHorizontalHeaderLabels(["ID"] + [tr(f.label) for f in self._fields])
        self.table.setAccessibleName(f"{self.title} table")
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.itemSelectionChanged.connect(self.on_select)
        layout.addWidget(self.table, stretch=1)

    def _make_widget(self, f: Field) -> QWidget:
        if f.kind == "combo":
            widget = QComboBox()
            widget.addItems(list(f.options))
        elif f.kind == "choice":
            widget = (ChoiceWithOther(tr("Others (type it in)"), Crop.CATEGORIES)
                      if f.allow_other else QComboBox())
        elif f.kind == "float":
            widget = QDoubleSpinBox()
            widget.setDecimals(2)
            widget.setRange(0, f.maximum)
        elif f.kind == "int":
            widget = QSpinBox()
            widget.setRange(0, int(f.maximum))
        elif f.kind == "date":
            widget = QDateEdit(QDate.currentDate())
            widget.setCalendarPopup(True)
            widget.setDisplayFormat("yyyy-MM-dd")
        else:
            widget = QLineEdit()
        widget.setToolTip(tr(f.tip or f.label))
        widget.setAccessibleName(tr(f.label))
        return widget

    # ---- reading / writing the form ----------------------------------------
    def read_form(self) -> dict:
        values = {}
        for f in self._fields:
            if not f.form:
                continue
            w = self._widgets[f.name]
            if f.kind == "combo":
                values[f.name] = w.currentText()
            elif f.kind == "choice":
                values[f.name] = w.currentData()
            elif f.kind in ("float", "int"):
                values[f.name] = w.value()
            elif f.kind == "date":
                values[f.name] = w.date().toPyDate()
            else:
                values[f.name] = w.text().strip()
        return values

    def write_form(self, entity) -> None:
        for f in self._fields:
            if not f.form:
                continue
            w, value = self._widgets[f.name], getattr(entity, f.name)
            if f.kind == "combo":
                w.setCurrentText(str(value))
            elif f.kind == "choice":
                w.setCurrentIndex(max(0, w.findData(value)))
            elif f.kind in ("float", "int"):
                w.setValue(value)
            elif f.kind == "date":
                d = value if isinstance(value, date) else date.fromisoformat(str(value))
                w.setDate(QDate(d.year, d.month, d.day))
            else:
                w.setText(str(value))

    def clear_form(self) -> None:
        self.table.clearSelection()
        self._selected = None
        for f in self._fields:
            if not f.form or self._is_locked(f.name):
                continue
            w = self._widgets[f.name]
            if isinstance(w, ChoiceWithOther):
                w.reset_other()
            if f.kind == "text":
                w.clear()
            elif f.kind in ("float", "int"):
                w.setValue(0)
            elif f.kind == "date":
                w.setDate(QDate.currentDate())
            elif w.count():
                w.setCurrentIndex(0)
        if self.picker:
            self.picker.clear()

    # ---- table --------------------------------------------------------------
    def reload_choices(self) -> None:
        for f in self._fields:
            if f.kind == "choice" and f.choices:
                pairs = f.choices()
                f.lookup = {value: label for label, value in pairs}
                if f.form:
                    w = self._widgets[f.name]
                    previous = w.currentData()
                    w.clear()
                    for label, value in pairs:
                        w.addItem(label, value)
                    w.setCurrentIndex(max(0, w.findData(previous)))

    def _display(self, f: Field, value) -> str:
        if f.kind == "choice":
            return str(f.lookup.get(value, value))
        if f.kind == "float":
            return f"{value:,.2f}"
        return "" if value is None else str(value)

    def refresh(self) -> None:
        keep = self._selected.id if self._selected is not None else None
        try:
            self.reload_choices()
            self._entities = [e for e in self.repo.list_all() if self.row_filter(e)]
        except HANDLED_ERRORS as exc:
            self.warn(str(exc))
            return
        self._selected = None
        self.table.blockSignals(True)                 # filling the table is not the user choosing a row
        self.table.clearSelection()
        self.table.setRowCount(len(self._entities))
        for r, entity in enumerate(self._entities):
            cells = [str(entity.id)] + [self._display(f, self.value_of(entity, f.name)) for f in self._fields]
            for c, text in enumerate(cells):
                self.table.setItem(r, c, QTableWidgetItem(text))
        self.table.blockSignals(False)
        self._apply_filter()
        # Keep the row the person had selected (so Update / Delete still work after a refresh).
        if keep is not None:
            self._reselect(keep)
        elif self.auto_select_single and len(self._entities) == 1:
            self.table.selectRow(0)

    def _apply_filter(self) -> None:
        needle = self.search.text().strip().lower()
        for r in range(self.table.rowCount()):
            cells = [self.table.item(r, c) for c in range(self.table.columnCount())]
            hit = not needle or any(i is not None and needle in i.text().lower() for i in cells)
            self.table.setRowHidden(r, not hit)

    def selected_entity(self):
        """The record whose row is highlighted RIGHT NOW. Read straight from the table, so it is
        correct even after a refresh (this was the cause of 'Select a row' with a row selected)."""
        rows = self.table.selectionModel().selectedRows()
        if rows and rows[0].row() < len(self._entities):
            return self._entities[rows[0].row()]
        return None

    def on_select(self) -> None:
        entity = self.selected_entity()
        if entity is None:
            return
        self._selected = entity
        self.write_form(self._selected)
        if self.picker:
            try:
                data = self.repo.get_photo(self._selected.id)
            except HANDLED_ERRORS:
                data = None
            self.picker.set_photo(data, getattr(self._selected, "name", ""))

    def export_csv(self) -> None:
        name = f"{self.title.lower().replace(' ', '_')}.csv"
        path, _ = QFileDialog.getSaveFileName(self, tr("Export CSV"), name, "CSV files (*.csv)")
        if not path:
            return
        headers = [self.table.horizontalHeaderItem(c).text() for c in range(self.table.columnCount())]
        with open(path, "w", newline="", encoding="utf-8-sig") as handle:      # utf-8-sig opens cleanly in Excel
            writer = csv.writer(handle)
            writer.writerow(headers)
            for r in range(self.table.rowCount()):
                if not self.table.isRowHidden(r):
                    writer.writerow([self.table.item(r, c).text() for c in range(self.table.columnCount())])
        self.message.emit(f"{tr(self.title)}: {tr('exported to')} {path}")

    # ---- CRUD handlers (buttons) -------------------------------------------
    def warn(self, text: str) -> None:
        QMessageBox.warning(self, "AgriLink", text)

    def save_new(self, entity):
        return self.repo.add(entity)

    def _save_photo(self, entity) -> None:
        if self.picker and self.picker.dirty:
            self.repo.set_photo(entity.id, self.picker.data())

    def _resolve_other(self, values: dict) -> dict:
        """If "Others" is chosen in a crop drop-down, save the typed crop first and use its id."""
        for f in self._fields:
            w = self._widgets.get(f.name)
            if f.form and isinstance(w, ChoiceWithOther) and w.is_other():
                crop = self.service.get_or_create_crop(w.other_text(), w.other_category())
                values[f.name] = crop.id
                self.reload_choices()                  # the new crop now appears in every drop-down
                w.select(crop.id)
                w.reset_other()
        return values

    def on_add(self) -> None:
        try:
            values = self._resolve_other(self.read_form())
            entity = self.save_new(self.create_entity(values))
            self._save_photo(entity)
        except HANDLED_ERRORS as exc:
            self.warn(str(exc))
            return
        self.refresh()
        self.clear_form()
        self.message.emit(f"{tr(self.title)}: {tr('record added')} (#{entity.id}).")

    def save_changes(self, entity):
        return self.repo.update(entity)

    def on_update(self) -> None:
        current = self.selected_entity() or self._selected
        if current is None:
            self.warn(tr("Click a row in the table first, then press Update."))
            return
        try:
            values = self._resolve_other(self.read_form())
            entity = self.create_entity(values)
            entity.id = current.id
            self.save_changes(entity)
            self._save_photo(entity)
        except HANDLED_ERRORS as exc:
            self.warn(str(exc))
            return
        self._selected = entity
        self.refresh()
        self.message.emit(f"{tr(self.title)}: {tr('record updated')} (#{entity.id}).")

    def _reselect(self, entity_id: int) -> None:
        for r, e in enumerate(self._entities):
            if e.id == entity_id:
                self.table.selectRow(r)
                self.on_select()                       # selectRow stays silent if the row was already selected
                return

    def on_delete(self) -> None:
        current = self.selected_entity() or self._selected
        if current is None:
            self.warn(tr("Click a row in the table first, then press Delete."))
            return
        answer = QMessageBox.question(self, tr("Confirm delete"),
                                      f"{tr('Delete record')} {current.id}? {tr('This cannot be undone.')}",
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.repo.delete(current.id)
        except HANDLED_ERRORS as exc:
            self.warn(str(exc))
            return
        self.refresh()
        self.clear_form()
        self.message.emit(f"{tr(self.title)}: {tr('record deleted')}.")
