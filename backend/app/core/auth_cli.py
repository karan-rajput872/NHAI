"""Safe interactive CLI for provisioning the initial administrator account."""

from __future__ import annotations

import argparse
from getpass import getpass
import sys
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.core.database import engine
from app.core.security import PasswordPolicyError, validate_password_policy
from app.schemas.user import UserCreateRequest
from app.services.auth_service import (
    UserConflictError,
    UserValidationError,
    count_admins,
    create_user,
)


def create_admin_interactive(
    *,
    allow_additional: bool = False,
) -> int:
    """Interactively prompt for email and password and create an ADMIN account."""
    inspector = inspect(engine)
    if "users" not in set(inspector.get_table_names()):
        print(
            "Error: 'users' table does not exist. Run 'alembic upgrade head' before creating an admin.",
            file=sys.stderr,
        )
        return 2

    with Session(engine) as db:
        existing_admins = count_admins(db)
        if existing_admins > 0 and not allow_additional:
            print(
                "Refused: an ADMIN account already exists. Pass --allow-additional to create another admin.",
                file=sys.stderr,
            )
            return 2

        email = input("Admin email: ").strip()
        full_name = input("Full name (optional): ").strip() or None
        password = getpass("Admin password: ")
        confirm = getpass("Confirm password: ")

        if password != confirm:
            print("Error: passwords do not match.", file=sys.stderr)
            return 2

        try:
            validate_password_policy(password)
            created = create_user(
                db,
                UserCreateRequest(
                    email=email,
                    password=password,
                    full_name=full_name,
                    role="ADMIN",
                    is_active=True,
                ),
            )
        except (PasswordPolicyError, UserValidationError, UserConflictError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2

    print(f"Created ADMIN account id={created.id} email={created.email}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="DPR Intelligence authentication CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)
    create_cmd = subparsers.add_parser("create-admin", help="Create an administrator account.")
    create_cmd.add_argument(
        "--allow-additional",
        action="store_true",
        help="Allow creating an additional ADMIN account when one already exists.",
    )
    args = parser.parse_args()

    if args.command == "create-admin":
        return create_admin_interactive(allow_additional=args.allow_additional)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
