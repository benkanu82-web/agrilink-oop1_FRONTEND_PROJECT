"""Give every farmer and customer a login you KNOW, so you can test the whole flow:
sign in as a farmer -> list a crop -> sign in as a customer -> order it -> sign in as the farmer again
and see the order arrive.

    py create_test_logins.py            creates logins ONLY for people who have none yet
    py create_test_logins.py --reset    ALSO sets the password of every existing farmer/customer login
                                        to the test password (agent logins are never touched)

Passwords are stored as salted hashes, so the old ones cannot be read back - that is why a reset is needed.
For testing only: delete these accounts (Agent dashboard -> Accounts) before real use.
"""
import argparse
import re

from agrilink.auth import AuthService
from agrilink.config import load_config
from agrilink.db import run_migrations
from agrilink.models import Agent, Buyer, Farmer, User
from agrilink.repository import PostgresRepository

TEST_PASSWORD = "Test@2026"


def make_username(name: str, taken: set[str], fallback: str) -> str:
    words = re.sub(r"[^a-z0-9 ]", "", name.lower()).split()
    base = ".".join(words[:2]) if words else fallback
    base = (base or fallback)[:26]
    if len(base) < 3:
        base = f"{base}{fallback}"[:26]
    candidate, n = base, 1
    while candidate in taken:
        n += 1
        candidate = f"{base}{n}"
    return candidate


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="also reset existing farmer/customer passwords")
    args = parser.parse_args()

    dsn = load_config()
    run_migrations(dsn)
    repos = {cls: PostgresRepository(cls, dsn) for cls in (Farmer, Buyer, Agent, User)}
    auth = AuthService(repos[User], repos[Farmer], repos[Buyer], repos[Agent])

    users = repos[User].list_all()
    taken = {u.username for u in users}
    rows = []

    for role, repo, link in (("farmer", repos[Farmer], "farmer_id"), ("customer", repos[Buyer], "buyer_id")):
        has_login = {getattr(u, link): u for u in users if u.role == role}
        for person in repo.list_all():
            user = has_login.get(person.id)
            if user is None:
                name = make_username(person.name, taken, f"{role}{person.id}")
                auth.create_login(role, person.id, name, TEST_PASSWORD)
                taken.add(name)
                rows.append((role, person.name, name, TEST_PASSWORD, "created"))
            elif args.reset:
                auth.reset_password(user.id, TEST_PASSWORD)
                auth.set_active(user.id, True)
                rows.append((role, person.name, user.username, TEST_PASSWORD, "password reset"))
            else:
                rows.append((role, person.name, user.username, "(unchanged - run with --reset)", "already had a login"))

    print(f"\n{'Role':<10}{'Name':<28}{'Username':<28}{'Password':<32}Note")
    print("-" * 110)
    for role, name, username, password, note in sorted(rows):
        print(f"{role:<10}{name[:26]:<28}{username:<28}{password:<32}{note}")
    print("\nSign in with these on the AgriLink login screen. Delete them before real use.")


if __name__ == "__main__":
    main()
