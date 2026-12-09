"""Provision or reset an administrator from the server console.

Run from the project root: python -m backend.scripts.create_admin --email you@example.com
"""
import argparse
import getpass
import re

from backend.app.core.config import get_settings
from backend.app.services.auth_service import AuthService


def main():
    parser = argparse.ArgumentParser(description="Create an admin account or reset its password. Password input is hidden.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", default="Administrator")
    args = parser.parse_args()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", args.email) or len(args.email) > 200:
        parser.error("Enter a valid admin email.")
    if not 2 <= len(args.name.strip()) <= 120:
        parser.error("Use a name between 2 and 120 characters.")
    password = getpass.getpass("Admin password (12–128 characters): ")
    if password != getpass.getpass("Confirm admin password: "):
        parser.error("Passwords do not match.")
    try:
        AuthService(get_settings()).provision_admin(args.name, args.email, password)
    except ValueError as exc:
        parser.error(str(exc))
    print("Admin account saved. Sign in at /admin. Previous sessions for this account have been invalidated.")


if __name__ == "__main__":
    main()
