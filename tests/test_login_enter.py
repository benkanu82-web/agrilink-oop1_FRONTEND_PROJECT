"""Login window behaviour with the real Qt (skipped when PyQt6 is not installed):
one Enter press = one login attempt, and Enter never flips light / dark mode."""
import os
import sys
import unittest

try:
    from PyQt6.QtTest import QTest  # noqa: F401   (fails without PyQt6, and with the fake Qt used elsewhere)
    REAL_QT = True
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
except ImportError:
    REAL_QT = False


@unittest.skipUnless(REAL_QT, "needs PyQt6")
class LoginEnterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def _dialog(self):
        from agrilink.errors import AuthError
        from agrilink.gui.login import LoginDialog

        class FakeAuth:
            calls = 0

            def login(self, username, password):
                FakeAuth.calls += 1
                raise AuthError("Invalid username or password.")

        FakeAuth.calls = 0
        return LoginDialog(FakeAuth()), FakeAuth

    def test_wrong_password_with_enter_is_one_attempt_and_keeps_the_theme(self):
        from PyQt6.QtCore import Qt
        from PyQt6.QtTest import QTest
        from agrilink.gui import theme
        dialog, fake = self._dialog()
        dialog.show()
        before = theme.current_mode()
        dialog.username.setText("mariama")
        dialog.password.setText("wrong-password")
        QTest.keyClick(dialog.password, Qt.Key.Key_Return)
        self.assertEqual(fake.calls, 1)                       # not two
        self.assertEqual(theme.current_mode(), before)        # Enter did not press the theme button
        self.assertIn("Invalid", dialog.error.text())

    def test_empty_fields_do_not_count_as_an_attempt(self):
        from PyQt6.QtCore import Qt
        from PyQt6.QtTest import QTest
        dialog, fake = self._dialog()
        dialog.show()
        QTest.keyClick(dialog.username, Qt.Key.Key_Return)
        self.assertEqual(fake.calls, 0)
        self.assertIn("Type your username", dialog.error.text())


if __name__ == "__main__":
    unittest.main()
