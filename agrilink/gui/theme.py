"""AgriLink look: a fresh emerald-green theme with LIGHT and DARK modes.

* Colours live in two dictionaries (LIGHT, DARK). Change a colour there and the whole app follows.
* ``apply_theme(app, mode)`` switches the whole program; the choice is remembered on this computer.
* The first time, the mode follows the Windows setting (light / dark); after that it is the user's choice.

The colour data and the stylesheet text need no Qt, so they can be unit-tested anywhere.
"""
from __future__ import annotations

from string import Template

LIGHT = {
    "bg": "#F1F7F3", "surface": "#FFFFFF", "input_bg": "#FFFFFF", "border": "#D8E5DC",
    "text": "#10231A", "muted": "#5A6F62",
    "primary": "#15803D", "primary_hover": "#166534", "primary_pressed": "#14532D",
    "primary_soft": "#DFF5E6", "primary_text": "#15803D", "on_primary": "#FFFFFF",
    "danger": "#DC2626", "danger_hover": "#B91C1C", "danger_text": "#B91C1C", "on_danger": "#FFFFFF",
    "alt": "#F6FAF7", "sel_bg": "#D3F2DF", "sel_text": "#0B3D20",
    "head_bg": "#E7F2EA", "head_text": "#1D4430",
    "scroll": "#C3D4C9", "scroll_hover": "#A8BFB0",
    "disabled_bg": "#C9D6CD", "disabled_text": "#7C8F83",
    "header_a": "#065F46", "header_b": "#22A25A", "bar_a": "#15803D", "bar_b": "#4ADE80",
    "shadow": "#1A000000",
}
DARK = {
    "bg": "#0D1411", "surface": "#151F1A", "input_bg": "#1C2922", "border": "#2A3A32",
    "text": "#E8F2EC", "muted": "#9BB3A6",
    "primary": "#34D399", "primary_hover": "#5EE9B5", "primary_pressed": "#2BB985",
    "primary_soft": "#173A2B", "primary_text": "#5EE9B5", "on_primary": "#04251A",
    "danger": "#F87171", "danger_hover": "#FCA5A5", "danger_text": "#FCA5A5", "on_danger": "#2B0A0A",
    "alt": "#18241E", "sel_bg": "#1B4D39", "sel_text": "#E8F2EC",
    "head_bg": "#1B2A23", "head_text": "#BFE3CF",
    "scroll": "#34483D", "scroll_hover": "#486157",
    "disabled_bg": "#26352D", "disabled_text": "#6C8377",
    "header_a": "#064E3B", "header_b": "#0E7A5A", "bar_a": "#10B981", "bar_b": "#6EE7B7",
    "shadow": "#66000000",
}
PALETTES = {"light": LIGHT, "dark": DARK}
DEFAULT_MODE = "light"

_mode = DEFAULT_MODE


def current_mode() -> str:
    return _mode


def colors(mode: str | None = None) -> dict:
    return PALETTES[mode or _mode]


_TEMPLATE = Template("""
QWidget { background-color: transparent; color: $text; font-family: "Segoe UI"; font-size: 10.5pt; }
QMainWindow, QDialog { background-color: $bg; }
QLabel, QCheckBox, QRadioButton { background-color: transparent; }
QToolTip { background-color: $input_bg; color: $text; border: 1px solid $border; border-radius: 6px; padding: 6px 8px; }

/* ---------- tabs: underline style ---------- */
QTabWidget::pane { background: transparent; border: none; top: -1px; }
QTabBar { background: transparent; }
QTabBar::tab { background: transparent; color: $muted; padding: 11px 16px; margin: 0px 2px; border: none;
               border-bottom: 3px solid transparent; font-weight: 600; }
QTabBar::tab:hover { color: $text; background-color: $primary_soft; border-top-left-radius: 8px; border-top-right-radius: 8px; }
QTabBar::tab:selected { color: $primary_text; border-bottom: 3px solid $primary; }
QTabBar QToolButton { background-color: $surface; border: 1px solid $border; border-radius: 6px; }

/* ---------- buttons ---------- */
QPushButton { background-color: $primary; color: $on_primary; padding: 9px 18px; border: none;
              border-radius: 9px; font-weight: 600; }
QPushButton:hover { background-color: $primary_hover; }
QPushButton:pressed { background-color: $primary_pressed; }
QPushButton:disabled { background-color: $disabled_bg; color: $disabled_text; }
QPushButton#secondary { background-color: $surface; color: $primary_text; border: 1px solid $border; }
QPushButton#secondary:hover { background-color: $primary_soft; border: 1px solid $primary; }
QPushButton#danger { background-color: $danger; color: $on_danger; }
QPushButton#danger:hover { background-color: $danger_hover; }

/* ---------- inputs ---------- */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit {
    background-color: $input_bg; color: $text; border: 1px solid $border; border-radius: 9px; padding: 7px 10px;
    selection-background-color: $primary; selection-color: $on_primary; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus { border: 1px solid $primary; }
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QDateEdit:disabled {
    background-color: $alt; color: $disabled_text; border: 1px solid $border; }
QComboBox QAbstractItemView { background-color: $input_bg; color: $text; border: 1px solid $border; padding: 4px;
    selection-background-color: $primary_soft; selection-color: $text; outline: none; }
/* the text box inside a drop-down / spin box must not draw a second border */
QComboBox QLineEdit, QSpinBox QLineEdit, QDoubleSpinBox QLineEdit, QDateEdit QLineEdit {
    border: none; background-color: transparent; padding: 0px; }
QCheckBox::indicator { width: 18px; height: 18px; border: 1px solid $border; border-radius: 5px; background: $input_bg; }
QCheckBox::indicator:checked { background: $primary; border: 1px solid $primary; }
QMenu { background-color: $input_bg; color: $text; border: 1px solid $border; padding: 4px; }
QMenu::item { padding: 6px 18px; border-radius: 6px; }
QMenu::item:selected { background-color: $primary_soft; }

/* ---------- tables ---------- */
QTableWidget { background-color: $surface; alternate-background-color: $alt; gridline-color: transparent;
               border: 1px solid $border; border-radius: 12px; selection-background-color: $sel_bg; selection-color: $sel_text; }
QTableWidget::item { padding: 6px 8px; border: none; }
QTableWidget::item:selected { background-color: $sel_bg; color: $sel_text; }
QHeaderView::section { background-color: $head_bg; color: $head_text; padding: 10px 8px; font-weight: 700;
                       border: none; border-bottom: 1px solid $border; }
QTableCornerButton::section { background-color: $head_bg; border: none; }

/* ---------- scroll bars ---------- */
QScrollBar:vertical { background: transparent; width: 12px; margin: 2px; }
QScrollBar::handle:vertical { background: $scroll; border-radius: 4px; min-height: 32px; }
QScrollBar::handle:vertical:hover { background: $scroll_hover; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 2px; }
QScrollBar::handle:horizontal { background: $scroll; border-radius: 4px; min-width: 32px; }
QScrollBar::handle:horizontal:hover { background: $scroll_hover; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0px; height: 0px; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QScrollArea { background: transparent; border: none; }

/* ---------- cards and group boxes ---------- */
QGroupBox { background-color: $surface; border: 1px solid $border; border-radius: 14px;
            margin-top: 18px; padding: 18px 14px 12px 14px; font-weight: 700; color: $primary_text; }
QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top left; left: 14px; padding: 0 8px; color: $primary_text; }
QFrame#card { background-color: $surface; border: 1px solid $border; border-radius: 16px; }
QTextBrowser, QPlainTextEdit { background-color: $surface; color: $text; border: 1px solid $border;
                               border-radius: 12px; padding: 10px; }
QStatusBar { background-color: $surface; color: $muted; border-top: 1px solid $border; }
QStatusBar::item { border: none; }

/* ---------- header (signed-in window) ---------- */
QFrame#header { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 $header_a, stop:1 $header_b); border: none; }
QFrame#header QLabel { background-color: transparent; color: #FFFFFF; }
QFrame#header QLabel#brand { font-size: 16pt; font-weight: 800; }
QFrame#header QPushButton, QFrame#header QPushButton#secondary {
    background-color: rgba(255,255,255,16%); color: #FFFFFF; border: 1px solid rgba(255,255,255,38%); padding: 7px 14px; }
QFrame#header QPushButton:hover, QFrame#header QPushButton#secondary:hover { background-color: rgba(255,255,255,30%); }
QFrame#header QComboBox { background-color: rgba(255,255,255,16%); color: #FFFFFF; border: 1px solid rgba(255,255,255,38%); padding: 6px 10px; }

/* ---------- login window ---------- */
QFrame#loginBanner { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 $header_a, stop:1 $header_b);
                     border: none; border-bottom-left-radius: 26px; border-bottom-right-radius: 26px; }
QFrame#loginBanner QLabel { background-color: transparent; color: #FFFFFF; }
QFrame#loginBanner QPushButton { background-color: rgba(255,255,255,16%); color: #FFFFFF; border: 1px solid rgba(255,255,255,38%); padding: 6px 12px; }
QFrame#loginBanner QPushButton:hover { background-color: rgba(255,255,255,30%); }

/* ---------- text styles ---------- */
QLabel#error { color: $danger_text; background-color: transparent; }
QLabel#muted { color: $muted; }
QLabel#h2 { font-size: 15pt; font-weight: 700; }
QLabel#strong { font-weight: 700; }
QLabel#code { font-family: Consolas, monospace; background-color: $head_bg; color: $head_text; padding: 8px; border-radius: 8px; }
QLabel#cardValue { font-size: 22pt; font-weight: 800; color: $primary_text; background-color: transparent; }
QLabel#cardTitle { color: $muted; background-color: transparent; font-weight: 600; }
QLabel#bigTitle { font-size: 26pt; font-weight: 800; color: $primary_text; background-color: transparent; }
QFrame#loginBanner QLabel#bigTitle { color: #FFFFFF; }
""")


def build_stylesheet(mode: str) -> str:
    return _TEMPLATE.substitute(PALETTES[mode])


# ---- the Qt part (imports are inside the functions so the rest of this file works without Qt) ----
def _settings():
    from PyQt6.QtCore import QSettings
    return QSettings("AgriLink", "AgriLinkSierraLeone")


def system_prefers_dark() -> bool:
    try:
        from PyQt6.QtCore import Qt
        from PyQt6.QtGui import QGuiApplication
        return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except Exception:                                   # older Qt: no way to ask, use light
        return False


def saved_mode() -> str | None:
    value = str(_settings().value("theme", ""))
    return value if value in PALETTES else None


def initial_mode() -> str:
    return saved_mode() or ("dark" if system_prefers_dark() else "light")


def make_palette(c: dict):
    """A QPalette so that everything the stylesheet does not cover (calendar, arrows...) matches too."""
    from PyQt6.QtGui import QColor, QPalette
    role, group = QPalette.ColorRole, QPalette.ColorGroup
    p = QPalette()
    for r, key in ((role.Window, "bg"), (role.WindowText, "text"), (role.Base, "input_bg"),
                   (role.AlternateBase, "alt"), (role.Text, "text"), (role.Button, "surface"),
                   (role.ButtonText, "text"), (role.Highlight, "primary"), (role.HighlightedText, "on_primary"),
                   (role.ToolTipBase, "input_bg"), (role.ToolTipText, "text"), (role.PlaceholderText, "muted"),
                   (role.Link, "primary_text")):
        p.setColor(r, QColor(c[key]))
    for r in (role.Text, role.WindowText, role.ButtonText):
        p.setColor(group.Disabled, r, QColor(c["disabled_text"]))
    return p


def apply_theme(app, mode: str | None = None, save: bool = False) -> str:
    """Switch the whole program to 'light' or 'dark' (None = saved choice, else the Windows setting)."""
    global _mode
    _mode = mode if mode in PALETTES else initial_mode()
    app.setStyle("Fusion")                              # draws the same on every computer; follows our palette
    app.setPalette(make_palette(PALETTES[_mode]))
    app.setStyleSheet(build_stylesheet(_mode))
    if save:
        _settings().setValue("theme", _mode)
    for widget in app.allWidgets():                     # repaint hand-drawn widgets (charts, avatars)
        widget.update()
    return _mode
