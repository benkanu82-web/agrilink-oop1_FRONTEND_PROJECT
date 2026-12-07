"""Accounts and login.

Passwords are never stored. We keep a salted PBKDF2-SHA256 hash (200,000
rounds) and compare it in constant time when someone signs in.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time
from dataclasses import dataclass
from datetime import datetime, timezone

from agrilink.errors import AuthError, ValidationError
from agrilink.models import Agent, Buyer, Farmer, User


class PasswordHasher:
    ALGORITHM = "pbkdf2_sha256"
    ITERATIONS = 200_000

    @staticmethod
    def hash(password: str) -> str:
        salt = secrets.token_bytes(16)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PasswordHasher.ITERATIONS)
        return f"{PasswordHasher.ALGORITHM}${PasswordHasher.ITERATIONS}${salt.hex()}${digest.hex()}"

    @staticmethod
    def verify(password: str, stored: str) -> bool:
        try:
            algorithm, rounds, salt_hex, hash_hex = stored.split("$")
            if algorithm != PasswordHasher.ALGORITHM:
                return False
            digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                         bytes.fromhex(salt_hex), int(rounds))
        except (ValueError, TypeError):
            return False
        return hmac.compare_digest(digest.hex(), hash_hex)

    @staticmethod
    def check_policy(password: str) -> None:
        if len(password or "") < 8 or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
            raise ValidationError("Password must be at least 8 characters and contain a letter and a number.")


@dataclass(frozen=True)
class Session:
    """Who is signed in. The GUI uses it to choose the dashboard and limit data."""
    user_id: int
    username: str
    role: str            # agent | farmer | customer
    profile_id: int      # id in agents / farmers / buyers
    display_name: str


class AuthService:
    MAX_ATTEMPTS = 5
    LOCK_SECONDS = 60

    def __init__(self, users, farmers, buyers, agents, clock=time.monotonic):
        self.users, self.farmers, self.buyers, self.agents = users, farmers, buyers, agents
        self._clock = clock
        self._failures: dict[str, list[float]] = {}
        self._dummy_hash = PasswordHasher.hash("not-a-real-password")

    # ---- creating accounts --------------------------------------------------
    def has_users(self) -> bool:
        return bool(self.users.list_all())

    def _check_new_login(self, username: str, password: str) -> str:
        name = User.normalise_username(username)
        PasswordHasher.check_policy(password)
        if self.users.find_by("username", name):
            raise ValidationError("That username is already taken.")
        return name

    def _register(self, repo, profile, role: str, username: str, password: str):
        name = self._check_new_login(username, password)
        repo.add(profile)
        link = {"agent": "agent_id", "farmer": "farmer_id", "customer": "buyer_id"}[role]
        try:
            user = self.users.add(User(name, PasswordHasher.hash(password), role, **{link: profile.id}))
        except Exception:
            repo.delete(profile.id)          # do not leave a profile without a login
            raise
        return profile, user

    def register_farmer(self, name, phone, region, district, language, username, password):
        return self._register(self.farmers, Farmer(name, phone, region, district, language),
                              "farmer", username, password)

    def register_customer(self, name, phone, region, buyer_type, username, password, district=""):
        return self._register(self.buyers, Buyer(name, phone, region, buyer_type, district),
                              "customer", username, password)

    def register_agent(self, name, phone, region, username, password):
        return self._register(self.agents, Agent(name, phone, region), "agent", username, password)

    def create_login(self, role: str, profile_id: int, username: str, password: str) -> User:
        """Give an EXISTING profile a login (used by agents)."""
        repo, link = {"agent": (self.agents, "agent_id"), "farmer": (self.farmers, "farmer_id"),
                      "customer": (self.buyers, "buyer_id")}.get(role, (None, None))
        if repo is None:
            raise ValidationError("Choose a role.")
        if repo.get(profile_id) is None:
            raise ValidationError("Please select the profile this login belongs to.")
        if self.users.find_by(link, profile_id):
            raise ValidationError("That profile already has a login.")
        name = self._check_new_login(username, password)
        return self.users.add(User(name, PasswordHasher.hash(password), role, **{link: profile_id}))

    # ---- signing in ---------------------------------------------------------
    def _locked(self, key: str) -> bool:
        now = self._clock()
        recent = [t for t in self._failures.get(key, []) if now - t < self.LOCK_SECONDS]
        self._failures[key] = recent
        return len(recent) >= self.MAX_ATTEMPTS

    def login(self, username: str, password: str) -> Session:
        key = str(username or "").strip().lower()
        if self._locked(key):
            raise AuthError("Too many failed attempts. Please wait a minute and try again.")
        matches = self.users.find_by("username", key) if key else []
        user = matches[0] if matches else None
        stored = user.password_hash if user else self._dummy_hash     # same work either way
        valid = PasswordHasher.verify(password or "", stored) and user is not None
        if not valid:
            self._failures.setdefault(key, []).append(self._clock())
            raise AuthError("Invalid username or password.")
        if not user.is_active:
            raise AuthError("This account is disabled. Please contact an agent.")
        self._failures.pop(key, None)
        user.last_login = datetime.now(timezone.utc)
        self.users.update(user)
        return Session(user.id, user.username, user.role, user.profile_id, self.profile_name(user))

    def profile_name(self, user: User) -> str:
        repo = {"agent": self.agents, "farmer": self.farmers, "customer": self.buyers}[user.role]
        profile = repo.get(user.profile_id)
        return profile.name if profile else user.username

    # ---- managing accounts --------------------------------------------------
    def change_password(self, user_id: int, old: str, new: str) -> None:
        user = self.users.get(user_id)
        if user is None or not PasswordHasher.verify(old or "", user.password_hash):
            raise AuthError("Current password is incorrect.")
        self.reset_password(user_id, new)

    def reset_password(self, user_id: int, new: str) -> None:
        PasswordHasher.check_policy(new)
        user = self.users.get(user_id)
        if user is None:
            raise ValidationError("Account not found.")
        user.password_hash = PasswordHasher.hash(new)
        self.users.update(user)

    def set_active(self, user_id: int, active: bool) -> None:
        user = self.users.get(user_id)
        if user is None:
            raise ValidationError("Account not found.")
        user.is_active = bool(active)
        self.users.update(user)
