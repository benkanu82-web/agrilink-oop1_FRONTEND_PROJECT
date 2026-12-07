"""Sign-in, account creation, first-run setup and change-password dialogs."""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QFrame, QHBoxLayout, QLabel,
                             QLineEdit, QMessageBox, QPushButton, QScrollArea, QTabWidget,
                             QVBoxLayout, QWidget)

from agrilink.errors import AuthError, RepositoryError
from agrilink.gui.widgets import PhotoPicker, ThemeToggleButton
from agrilink.models import REGIONS, Buyer, Farmer

LOGIN_ERRORS = (ValueError, RepositoryError)        # ValidationError and AuthError are ValueErrors


def _password_box(placeholder: str = "") -> QLineEdit:
    box = QLineEdit()
    box.setEchoMode(QLineEdit.EchoMode.Password)
    if placeholder:
        box.setPlaceholderText(placeholder)
    return box


class LoginDialog(QDialog):
    """Two tabs: Sign in / Create account (farmers and customers can register themselves)."""

    def __init__(self, auth, parent=None):
        super().__init__(parent)
        self.auth = auth
        self.session = None
        self.setWindowTitle("AgriLink Sierra Leone - Sign in")
        self.setMinimumWidth(500)
        screen = QGuiApplication.primaryScreen()
        room = screen.availableGeometry().height() - 60 if screen else 700
        self.resize(540, max(420, min(720, room)))           # never taller than the screen
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        banner = QFrame()                                   # green banner with the name and the light/dark switch
        banner.setObjectName("loginBanner")
        banner_layout = QVBoxLayout(banner)
        banner_layout.setContentsMargins(20, 12, 20, 22)
        top_row = QHBoxLayout()
        top_row.addStretch(1)
        top_row.addWidget(ThemeToggleButton())
        banner_layout.addLayout(top_row)
        title = QLabel("\U0001F33F  AgriLink")
        title.setObjectName("bigTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle = QLabel("Farmers, customers and agents - one marketplace for Sierra Leone")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setWordWrap(True)
        banner_layout.addWidget(title)
        banner_layout.addWidget(subtitle)
        layout.addWidget(banner)

        content = QVBoxLayout()
        content.setContentsMargins(22, 14, 22, 20)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_sign_in(), "Sign in")
        self.tabs.addTab(self._build_register(), "New here? Create account")
        content.addWidget(self.tabs)
        layout.addLayout(content, stretch=1)

        # Enter is handled by the text boxes themselves. If buttons were also "default" buttons, one Enter
        # press would click a button as well (counting a second wrong password, or flipping light/dark mode).
        for push_button in self.findChildren(QPushButton):
            push_button.setAutoDefault(False)
            push_button.setDefault(False)
        self.reg_confirm.returnPressed.connect(self._register)
        self.username.setFocus()

    # ---- sign in --------------------------------------------------------------
    def _build_sign_in(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)
        self.username = QLineEdit()
        self.username.setAccessibleName("Username")
        self.password = _password_box()
        self.password.setAccessibleName("Password")
        show = QCheckBox("Show password")
        show.toggled.connect(lambda on: self.password.setEchoMode(
            QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password))
        self.error = QLabel("")
        self.error.setObjectName("error")
        self.error.setWordWrap(True)
        button = QPushButton("Sign in")
        button.clicked.connect(self._sign_in)
        self.password.returnPressed.connect(self._sign_in)        # Enter in the password box signs in (once)
        self.username.returnPressed.connect(self.password.setFocus)
        form.addRow("Username:", self.username)
        form.addRow("Password:", self.password)
        form.addRow("", show)
        form.addRow("", self.error)
        form.addRow("", button)
        return page

    def _sign_in(self) -> None:
        if not self.username.text().strip() or not self.password.text():      # nothing typed: no attempt is counted
            self.error.setText("Type your username and your password.")
            (self.password if self.username.text().strip() else self.username).setFocus()
            return
        try:
            self.session = self.auth.login(self.username.text(), self.password.text())
        except LOGIN_ERRORS as exc:
            self.error.setText(str(exc))
            self.password.clear()
            return
        self.accept()

    # ---- create account ---------------------------------------------------------
    def _build_register(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        scroll = QScrollArea()                      # the form can scroll on a small screen ...
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget()
        self.reg_form = form = QFormLayout(inner)
        self.reg_role = QComboBox()
        self.reg_role.addItem("Farmer", "farmer")
        self.reg_role.addItem("Customer (buyer)", "customer")
        self.reg_name = QLineEdit()
        self.reg_phone = QLineEdit()
        self.reg_phone.setPlaceholderText("+232 76 123 456")
        self.reg_region = QComboBox()
        self.reg_region.addItems(REGIONS)
        self.reg_district = QLineEdit()
        self.reg_language = QComboBox()
        self.reg_language.addItems(Farmer.TRIBES)
        self.reg_type = QComboBox()
        self.reg_type.addItems(Buyer.BUYER_TYPES)
        self.reg_user = QLineEdit()
        self.reg_pass = _password_box("8+ characters, a letter and a number")
        self.reg_confirm = _password_box()
        self.reg_photo = PhotoPicker(size=96)
        rows = (("I am a", self.reg_role), ("Full name / business", self.reg_name), ("Phone", self.reg_phone),
                ("Province / area", self.reg_region), ("District", self.reg_district),
                ("Tribe", self.reg_language), ("Customer type", self.reg_type),
                ("Username", self.reg_user), ("Password", self.reg_pass), ("Confirm password", self.reg_confirm),
                ("Picture / logo (optional)", self.reg_photo))
        for label, widget in rows:
            widget.setAccessibleName(label)
            form.addRow(f"{label}:", widget)
        scroll.setWidget(inner)
        outer.addWidget(scroll, stretch=1)

        self.reg_error = QLabel("")                 # ... but the error and the button never scroll away
        self.reg_error.setObjectName("error")
        self.reg_error.setWordWrap(True)
        outer.addWidget(self.reg_error)
        button = QPushButton("Create account")
        button.setToolTip("Create a farmer or customer account (choose which in 'I am a')")
        button.clicked.connect(self._register)
        outer.addWidget(button)
        self.reg_role.currentIndexChanged.connect(self._role_changed)
        self._role_changed()
        return page

    def _role_changed(self) -> None:
        farmer = self.reg_role.currentData() == "farmer"
        for widget, visible in ((self.reg_language, farmer), (self.reg_type, not farmer)):      # district: both
            self.reg_form.setRowVisible(widget, visible)

    def _register(self) -> None:
        if self.reg_pass.text() != self.reg_confirm.text():
            self.reg_error.setText("The two passwords do not match.")
            return
        try:
            if self.reg_role.currentData() == "farmer":
                profile, user = self.auth.register_farmer(
                    self.reg_name.text(), self.reg_phone.text(), self.reg_region.currentText(),
                    self.reg_district.text(), self.reg_language.currentText(),
                    self.reg_user.text(), self.reg_pass.text())
                repo = self.auth.farmers
            else:
                profile, user = self.auth.register_customer(
                    self.reg_name.text(), self.reg_phone.text(), self.reg_region.currentText(),
                    self.reg_type.currentText(), self.reg_user.text(), self.reg_pass.text(),
                    district=self.reg_district.text())
                repo = self.auth.buyers
            if self.reg_photo.data():
                repo.set_photo(profile.id, self.reg_photo.data())
        except LOGIN_ERRORS as exc:
            self.reg_error.setText(str(exc))
            return
        QMessageBox.information(self, "AgriLink", "Your account is ready. Please sign in.")
        self.username.setText(user.username)
        self.reg_error.setText("")
        for box in (self.reg_name, self.reg_phone, self.reg_district, self.reg_user, self.reg_pass, self.reg_confirm):
            box.clear()
        self.reg_photo.clear()
        self.tabs.setCurrentIndex(0)
        self.password.setFocus()


class FirstRunDialog(QDialog):
    """Shown once, when the database has no accounts yet: create the first agent."""

    def __init__(self, auth, parent=None):
        super().__init__(parent)
        self.auth = auth
        self.setWindowTitle("AgriLink - first-time setup")
        self.setMinimumWidth(460)
        layout = QVBoxLayout(self)
        intro = QLabel("<b>Welcome to AgriLink.</b><br>There are no accounts yet. "
                       "Create the first <b>agent</b> (administrator) account. "
                       "Agents can then create logins for farmers and customers.")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        form = QFormLayout()
        self.name, self.phone = QLineEdit(), QLineEdit()
        self.phone.setPlaceholderText("+232 76 123 456")
        self.region = QComboBox()
        self.region.addItems(REGIONS)
        self.user = QLineEdit()
        self.password, self.confirm = _password_box("8+ characters, a letter and a number"), _password_box()
        for label, widget in (("Full name", self.name), ("Phone", self.phone), ("Province / area", self.region),
                              ("Username", self.user), ("Password", self.password), ("Confirm password", self.confirm)):
            widget.setAccessibleName(label)
            form.addRow(f"{label}:", widget)
        layout.addLayout(form)
        self.error = QLabel("")
        self.error.setObjectName("error")
        self.error.setWordWrap(True)
        layout.addWidget(self.error)
        button = QPushButton("Create agent account")
        button.clicked.connect(self._create)
        layout.addWidget(button)

    def _create(self) -> None:
        if self.password.text() != self.confirm.text():
            self.error.setText("The two passwords do not match.")
            return
        try:
            self.auth.register_agent(self.name.text(), self.phone.text(), self.region.currentText(),
                                     self.user.text(), self.password.text())
        except LOGIN_ERRORS as exc:
            self.error.setText(str(exc))
            return
        self.accept()


class ChangePasswordDialog(QDialog):
    def __init__(self, auth, session, parent=None):
        super().__init__(parent)
        self.auth, self.session = auth, session
        self.setWindowTitle("Change password")
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.old, self.new, self.confirm = _password_box(), _password_box("8+ characters, a letter and a number"), _password_box()
        for label, widget in (("Current password", self.old), ("New password", self.new), ("Confirm new password", self.confirm)):
            widget.setAccessibleName(label)
            form.addRow(f"{label}:", widget)
        layout.addLayout(form)
        self.error = QLabel("")
        self.error.setObjectName("error")
        layout.addWidget(self.error)
        row = QHBoxLayout()
        save = QPushButton("Save")
        save.clicked.connect(self._save)
        cancel = QPushButton("Cancel")
        cancel.setObjectName("secondary")
        cancel.clicked.connect(self.reject)
        row.addWidget(save)
        row.addWidget(cancel)
        layout.addLayout(row)

    def _save(self) -> None:
        if self.new.text() != self.confirm.text():
            self.error.setText("The two new passwords do not match.")
            return
        try:
            self.auth.change_password(self.session.user_id, self.old.text(), self.new.text())
        except (AuthError, *LOGIN_ERRORS) as exc:
            self.error.setText(str(exc))
            return
        QMessageBox.information(self, "AgriLink", "Password changed.")
        self.accept()