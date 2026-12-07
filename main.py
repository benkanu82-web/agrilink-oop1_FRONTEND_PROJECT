"""AgriLink Sierra Leone - run with:  python main.py
Add --demo to try the screens without PostgreSQL (data is kept in memory only)."""
import argparse
import sys

from PyQt6.QtCore import QSettings
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox

from agrilink.auth import AuthService
from agrilink.gui.login import FirstRunDialog, LoginDialog
from agrilink.gui.main_window import DashboardWindow
from agrilink.gui.theme import apply_theme
from agrilink.i18n import DEFAULT_LANGUAGE, LANGUAGES, set_language
from agrilink.models import (Agent, Alert, Buyer, Crop, Farmer, Listing, Order, Planting, Review,
                             SmsMessage, User, YieldRecord)
from agrilink.repository import MemoryRepository, PostgresRepository
from agrilink.service import AgriLinkService

ENTITIES = (Farmer, Buyer, Agent, Crop, Listing, YieldRecord, Order, Alert, User, SmsMessage, Planting, Review)


def build_postgres():
    """Create/upgrade the database objects, then connect every repository to PostgreSQL."""
    from agrilink.config import load_config
    from agrilink.db import run_migrations
    from agrilink.order_store import PostgresOrderStore
    dsn = load_config()                       # reads .env (DATABASE_URL)
    run_migrations(dsn)                       # tables, indexes, views, triggers, stored procedures
    repos = {cls: PostgresRepository(cls, dsn) for cls in ENTITIES}
    service = AgriLinkService(repos, PostgresOrderStore(dsn))
    auth = AuthService(repos[User], repos[Farmer], repos[Buyer], repos[Agent])
    return service, auth, "PostgreSQL", True


def build_demo():
    """In-memory stack with sample data and demo logins (nothing is saved)."""
    from agrilink.seed import seed
    repos = {cls: MemoryRepository(cls) for cls in ENTITIES}
    service = AgriLinkService(repos)
    auth = AuthService(repos[User], repos[Farmer], repos[Buyer], repos[Agent])
    seed(service, auth)
    return service, auth, "DEMO - not saved", False


class Controller:
    """Shows the login screen, then the right dashboard; Log out returns to the login."""

    def __init__(self, app, service, auth, mode, has_database):
        self.app, self.service, self.auth = app, service, auth
        self.mode, self.has_database = mode, has_database
        self.window = None

    def start(self) -> bool:
        """Returns False if the user cancelled before signing in (nothing to run)."""
        if not self.auth.has_users():
            if FirstRunDialog(self.auth).exec() != QDialog.DialogCode.Accepted:
                return False
        return self.show_login(first=True)

    def show_login(self, first: bool = False) -> bool:
        dialog = LoginDialog(self.auth)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            if not first:
                self.app.quit()              # cancelled after a log out
            return False
        self.open_dashboard(dialog.session)
        return True

    # ---- interface language (saved per user, English by default) -------------------------
    @staticmethod
    def _settings() -> QSettings:
        return QSettings("AgriLink", "AgriLinkSierraLeone")

    def _saved_language(self, username: str) -> str:
        code = str(self._settings().value(f"language/{username}", DEFAULT_LANGUAGE))
        return code if code in LANGUAGES else DEFAULT_LANGUAGE

    def open_dashboard(self, session) -> None:
        set_language(self._saved_language(session.username))
        self.window = DashboardWindow(self.service, self.auth, session, self.mode, self.has_database)
        self.window.logged_out.connect(self.on_logout)
        self.window.language_changed.connect(self.on_language_changed)
        self.window.show()

    def on_language_changed(self, code: str) -> None:
        """Rebuild the dashboard in the chosen language (same person, same data)."""
        old = self.window
        self._settings().setValue(f"language/{old.session.username}", code)
        set_language(code)
        self.open_dashboard(old.session)
        old.replace_without_quitting()
        old.deleteLater()

    def on_logout(self) -> None:
        from PyQt6.QtCore import QTimer
        self.window.deleteLater()
        set_language(DEFAULT_LANGUAGE)               # the login screen is always in English
        QTimer.singleShot(0, self.show_login)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true", help="use in-memory sample data (no PostgreSQL)")
    args = parser.parse_args()

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)       # the Controller decides when to quit
    app.setFont(QFont("Segoe UI", 11))
    apply_theme(app)
    try:
        service, auth, mode, has_database = build_demo() if args.demo else build_postgres()
    except Exception as exc:                   # missing .env, PostgreSQL stopped, wrong password...
        QMessageBox.critical(None, "AgriLink - cannot start",
                             f"{exc}\n\nCheck that PostgreSQL is running and that .env contains the right "
                             "DATABASE_URL.\n(You can try the screens with:  python main.py --demo)")
        return 1
    controller = Controller(app, service, auth, mode, has_database)
    if not controller.start():
        return 0
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
