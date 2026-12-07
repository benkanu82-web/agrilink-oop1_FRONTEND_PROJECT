"""Small reusable widgets: picture picker, avatar, stat card and bar chart."""
from __future__ import annotations

import os

from PyQt6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QImage, QLinearGradient, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (QApplication, QComboBox, QFileDialog, QFrame, QGraphicsDropShadowEffect,
                             QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout,
                             QWidget)

from agrilink.errors import ValidationError
from agrilink.gui import theme
from agrilink.i18n import tr

MAX_SOURCE_BYTES = 10 * 1024 * 1024      # refuse files bigger than 10 MB
MAX_SIDE = 512                           # pictures are shrunk so the database stays small
PICTURE_FILTER = "Pictures (*.png *.jpg *.jpeg *.bmp *.gif)"
AVATAR_COLOURS = ("#15803D", "#0F766E", "#B45309", "#7C3AED", "#BE123C", "#2563EB")


def prepare_image(path: str) -> bytes:
    """Read a picture file, shrink it to at most 512 px and return JPEG bytes."""
    if os.path.getsize(path) > MAX_SOURCE_BYTES:
        raise ValidationError("That picture is larger than 10 MB. Choose a smaller one.")
    image = QImage(path)
    if image.isNull():
        raise ValidationError("That file is not a picture. Use a JPG, PNG, BMP or GIF file.")
    if max(image.width(), image.height()) > MAX_SIDE:
        image = image.scaled(MAX_SIDE, MAX_SIDE, Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
    flat = QImage(image.size(), QImage.Format.Format_RGB32)     # JPEG has no transparency:
    flat.fill(QColor("white"))                                  # put logos on a white background
    painter = QPainter(flat)
    painter.drawImage(0, 0, image)
    painter.end()
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    flat.save(buffer, "JPG", 88)
    return bytes(buffer.data())


def emoji_icon(symbol: str, size: int = 20):
    """A small icon drawn from an emoji (used on the tabs). Falls back to no icon if drawing fails."""
    from PyQt6.QtGui import QIcon
    scale = 2                                                     # draw at 2x so it stays sharp
    pixmap = QPixmap(size * scale, size * scale)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    painter.setFont(QFont("Segoe UI Emoji", int(size * scale * 0.55)))
    painter.drawText(QRectF(0, 0, size * scale, size * scale), Qt.AlignmentFlag.AlignCenter, symbol)
    painter.end()
    pixmap.setDevicePixelRatio(scale)
    return QIcon(pixmap)


class ThemeToggleButton(QPushButton):
    """Switches the whole program between light and dark mode (remembered for next time)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAutoDefault(False)                    # pressing Enter in a dialog must NOT click this button
        self.setDefault(False)
        self.clicked.connect(lambda _checked=False: self._toggle())
        self._sync()

    def _toggle(self) -> None:
        new = "light" if theme.current_mode() == "dark" else "dark"
        theme.apply_theme(QApplication.instance(), new, save=True)
        self._sync()

    def _sync(self) -> None:
        dark = theme.current_mode() == "dark"
        self.setText(("\u2600  " + tr("Light mode")) if dark else ("\U0001F319  " + tr("Dark mode")))
        self.setToolTip(tr("Switch between light and dark appearance"))


def make_avatar(name: str, size: int) -> QPixmap:
    """A coloured square with the initials, shown when there is no picture yet."""
    pixmap = QPixmap(size, size)
    pixmap.fill(QColor(AVATAR_COLOURS[sum(map(ord, name or "?")) % len(AVATAR_COLOURS)]))
    words = [w for w in (name or "?").split() if w]
    initials = "".join(w[0] for w in words[:2]).upper() or "?"
    painter = QPainter(pixmap)
    painter.setPen(QColor("white"))
    painter.setFont(QFont("Segoe UI", max(8, size // 3), QFont.Weight.Bold))
    painter.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, initials)
    painter.end()
    return pixmap


def pixmap_from_bytes(data: bytes | None, size: int, name: str = "") -> QPixmap:
    """Square picture of the given size; falls back to the initials avatar."""
    if data:
        pixmap = QPixmap()
        if pixmap.loadFromData(data):
            pixmap = pixmap.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                   Qt.TransformationMode.SmoothTransformation)
            return pixmap.copy((pixmap.width() - size) // 2, (pixmap.height() - size) // 2, size, size)
    return make_avatar(name, size)


class PhotoPicker(QWidget):
    """Preview + 'Choose picture' / 'Remove' buttons. Tells the form whether it changed."""
    changed = pyqtSignal()

    def __init__(self, size: int = 140, read_only: bool = False, parent=None):
        super().__init__(parent)
        self._size, self._data, self._dirty, self._name = size, None, False, ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.preview = QLabel()
        self.preview.setFixedSize(size, size)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setAccessibleName("Picture preview")
        layout.addWidget(self.preview, alignment=Qt.AlignmentFlag.AlignHCenter)
        if not read_only:
            self.choose_button = QPushButton("Choose picture...")
            self.choose_button.setToolTip("Pick a JPG or PNG from your computer (max 10 MB)")
            self.choose_button.clicked.connect(self._choose)
            self.remove_button = QPushButton("Remove")
            self.remove_button.setObjectName("secondary")
            self.remove_button.clicked.connect(self._remove)
            layout.addWidget(self.choose_button)
            layout.addWidget(self.remove_button)
        self._show()

    @property
    def dirty(self) -> bool:
        """True when the user picked or removed a picture since the last set_photo()/clear()."""
        return self._dirty

    def data(self) -> bytes | None:
        return self._data

    def set_photo(self, data: bytes | None, name: str = "") -> None:
        self._data, self._name, self._dirty = data, name, False
        self._show()

    def clear(self) -> None:
        self.set_photo(None, "")

    def _show(self) -> None:
        self.preview.setPixmap(pixmap_from_bytes(self._data, self._size, self._name))

    def _choose(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose a picture", "", PICTURE_FILTER)
        if not path:
            return
        try:
            self._data = prepare_image(path)
        except ValidationError as exc:
            QMessageBox.warning(self, "AgriLink", str(exc))
            return
        self._dirty = True
        self._show()
        self.changed.emit()

    def _remove(self) -> None:
        self._data, self._dirty = None, True
        self._show()
        self.changed.emit()


class StatCard(QFrame):
    """A number with a caption, used on the dashboards."""

    def __init__(self, title: str, value: str, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        layout = QVBoxLayout(self)
        self.value_label = QLabel(value)
        self.value_label.setObjectName("cardValue")
        self.title_label = QLabel(title)
        self.title_label.setObjectName("cardTitle")
        layout.addWidget(self.value_label)
        layout.addWidget(self.title_label)
        self.setAccessibleName(f"{title}: {value}")
        shadow = QGraphicsDropShadowEffect(self)                      # soft lift, like a modern dashboard card
        shadow.setBlurRadius(22)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(theme.colors()["shadow"]))
        self.setGraphicsEffect(shadow)


class BarChart(QWidget):
    """Horizontal bar chart drawn with QPainter (no extra libraries)."""
    ROW = 30

    def __init__(self, title: str = "", unit: str = "", parent=None):
        super().__init__(parent)
        self.title, self.unit, self._items = title, unit, []
        self.setMinimumHeight(80)

    def set_data(self, items: dict | list) -> None:
        self._items = list(items.items()) if isinstance(items, dict) else list(items)
        self.setMinimumHeight(50 + self.ROW * max(1, len(self._items)))
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        c = theme.colors()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        painter.setPen(QColor(c["primary_text"]))
        painter.drawText(QPointF(8, 20), self.title)
        painter.setFont(QFont("Segoe UI", 10))
        if not self._items:
            painter.setPen(QColor(c["muted"]))
            painter.drawText(QPointF(8, 50), "No data yet")
            return
        label_w, top = 120, 34
        biggest = max(v for _, v in self._items) or 1
        bar_room = max(40, self.width() - label_w - 110)
        for i, (label, value) in enumerate(self._items):
            y = top + i * self.ROW
            painter.setPen(QColor(c["text"]))
            painter.drawText(QRectF(8, y, label_w - 12, self.ROW - 6),
                             Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, str(label))
            width = max(2.0, bar_room * value / biggest)
            painter.setPen(Qt.PenStyle.NoPen)
            gradient = QLinearGradient(label_w, 0, label_w + width, 0)
            gradient.setColorAt(0, QColor(c["bar_a"]))
            gradient.setColorAt(1, QColor(c["bar_b"]))
            painter.setBrush(QBrush(gradient))
            painter.drawRoundedRect(QRectF(label_w, y + 3, width, self.ROW - 10), 6, 6)
            painter.setPen(QPen(QColor(c["text"])))
            text = f"{value:,.0f}" if float(value).is_integer() or value >= 100 else f"{value:,.2f}"
            painter.drawText(QRectF(label_w + width + 6, y, 100, self.ROW - 6),
                             Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                             f"{text} {self.unit}".strip())



class ChoiceWithOther(QWidget):
    """A drop-down whose last item is "Others - type it in".

    Choosing "Others" shows a text box (and, for crops, a category drop-down) so the
    person can type a crop that is not in the list yet. The screen saves the new crop
    when the form is saved (see CrudTab._resolve_other).
    It copies the small part of the QComboBox interface that CrudTab uses.
    """
    OTHER = "__other__"

    def __init__(self, other_label="Others (type it in)", categories=(), parent=None):
        super().__init__(parent)
        self._other_label = other_label
        self.combo = QComboBox()
        self.typed = QLineEdit()
        self.typed.setPlaceholderText(tr("Type the crop name"))
        self.typed.setAccessibleName(tr("New crop name"))
        self.typed.hide()
        self.category = QComboBox()
        self.category.addItems(list(categories))
        self.category.setToolTip(tr("Category of the new crop"))
        self.category.hide()
        row = QVBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.combo)
        extra = QHBoxLayout()
        extra.addWidget(self.typed, stretch=1)
        if categories:
            extra.addWidget(self.category)
        row.addLayout(extra)
        self.combo.currentIndexChanged.connect(self._toggle)
        self.clear()

    # ---- the part of QComboBox that CrudTab uses ----------------------------
    def clear(self):
        self.combo.blockSignals(True)
        self.combo.clear()
        self.combo.addItem(self._other_label, self.OTHER)
        self.combo.blockSignals(False)
        self._toggle()

    def addItem(self, text, data=None):                       # noqa: N802 (Qt naming)
        self.combo.insertItem(self.combo.count() - 1, text, data)    # always keep "Others" last

    def currentData(self):                                    # noqa: N802
        data = self.combo.currentData()
        return None if data == self.OTHER else data

    def findData(self, value):                                # noqa: N802
        return self.combo.findData(value) if value is not None else -1

    def setCurrentIndex(self, index):                         # noqa: N802
        self.combo.setCurrentIndex(index)
        self._toggle()

    def count(self):
        return self.combo.count() - 1                         # the "Others" row is not a real choice

    # ---- "Others" ---------------------------------------------------------------
    def is_other(self) -> bool:
        return self.combo.currentData() == self.OTHER

    def other_text(self) -> str:
        return " ".join(self.typed.text().split())

    def other_category(self) -> str:
        return self.category.currentText()

    def select(self, value) -> None:
        """Show an existing choice after a new one was saved."""
        self.setCurrentIndex(max(0, self.combo.findData(value)))

    def reset_other(self) -> None:
        self.typed.clear()

    def _toggle(self, *_):
        other = self.is_other()
        self.typed.setVisible(other)
        self.category.setVisible(other and self.category.count() > 0)
        if other and self.isVisible():
            self.typed.setFocus()                              # the cursor appears, ready to type

    def setEnabled(self, enabled):                            # noqa: N802
        super().setEnabled(enabled)
