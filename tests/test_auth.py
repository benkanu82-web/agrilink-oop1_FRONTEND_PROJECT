"""Offline tests for accounts and login."""
import unittest

from agrilink.auth import PasswordHasher
from agrilink.errors import AuthError, ValidationError
from tests.helpers import make_stack


class PasswordTests(unittest.TestCase):
    def test_hash_is_salted_and_verifies(self):
        a, b = PasswordHasher.hash("Secret123"), PasswordHasher.hash("Secret123")
        self.assertNotEqual(a, b)                                  # different salt each time
        self.assertNotIn("Secret123", a)
        self.assertTrue(PasswordHasher.verify("Secret123", a))
        self.assertFalse(PasswordHasher.verify("secret123", a))
        self.assertFalse(PasswordHasher.verify("x", "garbage"))

    def test_policy(self):
        for bad in ("short1", "alllettersnodigit", "12345678", ""):
            with self.assertRaises(ValidationError):
                PasswordHasher.check_policy(bad)
        PasswordHasher.check_policy("Goodpass1")


class LoginTests(unittest.TestCase):
    def setUp(self):
        self.s, self.auth = make_stack()

    def test_each_role_signs_in_to_its_own_profile(self):
        agent = self.auth.login("agent", "Agent@2026")
        farmer = self.auth.login("Mariama", "Farmer@2026")         # username is case-insensitive
        customer = self.auth.login("aberdeen", "Buyer@2026")
        self.assertEqual((agent.role, farmer.role, customer.role), ("agent", "farmer", "customer"))
        self.assertEqual(farmer.display_name, "Mariama Kamara")
        self.assertEqual(self.s.farmers.get(farmer.profile_id).name, "Mariama Kamara")
        self.assertEqual(self.s.buyers.get(customer.profile_id).name, "Aberdeen Fresh Foods")

    def test_wrong_password_and_unknown_user_look_the_same(self):
        for user, pw in (("mariama", "wrong"), ("nobody", "Farmer@2026"), ("", "")):
            with self.assertRaises(AuthError) as ctx:
                self.auth.login(user, pw)
            self.assertEqual(str(ctx.exception), "Invalid username or password.")

    def test_lockout_after_five_failures(self):
        for _ in range(5):
            with self.assertRaises(AuthError):
                self.auth.login("mariama", "bad")
        with self.assertRaises(AuthError) as ctx:
            self.auth.login("mariama", "Farmer@2026")               # even the right one is refused
        self.assertIn("Too many", str(ctx.exception))

    def test_lockout_expires(self):
        now = [0.0]
        s, auth = make_stack()
        auth._clock = lambda: now[0]
        for _ in range(5):
            with self.assertRaises(AuthError):
                auth.login("mariama", "bad")
        now[0] = 61
        self.assertEqual(auth.login("mariama", "Farmer@2026").role, "farmer")

    def test_disabled_account(self):
        user = self.s.users.find_by("username", "mariama")[0]
        self.auth.set_active(user.id, False)
        with self.assertRaises(AuthError):
            self.auth.login("mariama", "Farmer@2026")
        self.auth.set_active(user.id, True)
        self.assertEqual(self.auth.login("mariama", "Farmer@2026").role, "farmer")

    def test_self_registration(self):
        farmer, user = self.auth.register_farmer("Isatu Conteh", "078 123 456", "Eastern Province",
                                                 "Kono", "Krio", "isatu", "Isatu2026")
        self.assertEqual(user.role, "farmer")
        self.assertEqual(farmer.phone, "+23278123456")
        self.assertEqual(self.auth.login("isatu", "Isatu2026").profile_id, farmer.id)
        _, cust = self.auth.register_customer("Bo Market Traders", "033 111 222", "Southern Province",
                                              "Trader", "bomarket", "Market2026")
        self.assertEqual(cust.role, "customer")

    def test_duplicate_username_leaves_no_orphan_profile(self):
        before = len(self.s.farmers.list_all())
        with self.assertRaises(ValidationError):
            self.auth.register_farmer("Another", "078 123 456", "Eastern Province", "Kono", "Krio",
                                      "MARIAMA", "Another2026")
        self.assertEqual(len(self.s.farmers.list_all()), before)

    def test_weak_password_and_bad_phone_rejected(self):
        before = len(self.s.farmers.list_all())
        with self.assertRaises(ValidationError):
            self.auth.register_farmer("X Y", "078 123 456", "Eastern Province", "", "Krio", "xyz", "weak")
        with self.assertRaises(ValidationError):
            self.auth.register_farmer("X Y", "not a phone", "Eastern Province", "", "Krio", "xyz", "Strong2026")
        self.assertEqual(len(self.s.farmers.list_all()), before)

    def test_one_login_per_profile_and_password_changes(self):
        with self.assertRaises(ValidationError):
            self.auth.create_login("farmer", 1, "second", "Second2026")     # farmer 1 already has one
        user = self.s.users.find_by("username", "mariama")[0]
        with self.assertRaises(AuthError):
            self.auth.change_password(user.id, "wrong", "NewPass2026")
        self.auth.change_password(user.id, "Farmer@2026", "NewPass2026")
        with self.assertRaises(AuthError):
            self.auth.login("mariama", "Farmer@2026")
        self.assertEqual(self.auth.login("mariama", "NewPass2026").role, "farmer")

    def test_stored_hash_is_not_the_password(self):
        for user in self.s.users.list_all():
            self.assertTrue(user.password_hash.startswith("pbkdf2_sha256$"))
            self.assertNotIn("2026", user.password_hash.split("$")[0])

    def test_first_run_detection(self):
        s, auth = make_stack(with_seed=False)
        self.assertFalse(auth.has_users())
        auth.register_agent("First Agent", "078 000 111", "Western Area", "boss", "Boss12345")
        self.assertTrue(auth.has_users())


if __name__ == "__main__":
    unittest.main()
