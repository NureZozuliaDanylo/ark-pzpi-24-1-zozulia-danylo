"""Give the administrator role to a registered user (used to appoint the first administrator).

The command needs access to the server, so the role cannot be obtained through the API.

Usage:  python -m scripts.make_admin user@example.com
"""

import argparse
import sys

from app.core.database import SessionLocal
from app.core.errors import AppError
from app.services.users import UserService


def main() -> int:
    parser = argparse.ArgumentParser(description="Give the administrator role to a registered user.")
    parser.add_argument("email", help="email of the registered user")
    email = parser.parse_args().email
    with SessionLocal() as session:
        try:
            user = UserService(session).promote_to_admin(email)
        except AppError as error:
            print(f"Cannot promote {email}: {error.code}", file=sys.stderr)
            return 1
    print(f"{user.email} is an administrator now")
    return 0


if __name__ == "__main__":
    sys.exit(main())
