"""Safe interactive CLI for provisioning the initial administrator account."""

from __future__ import annotations

import argparse
from getpass import getpass
import os
import sys
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.core.database import engine
from app.core.security import PasswordPolicyError, validate_password_policy
from app.models.user import USER_ROLES
from app.schemas.user import UserCreateRequest, UserRole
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


def create_user_cli(
    *,
    email: str | None = None,
    full_name: str | None = None,
    role: UserRole = "ENGINEER",
    password_env: str | None = None,
) -> int:
    """Create a non-privileged or role-scoped account without embedding secrets in code."""
    if role not in USER_ROLES:
        print(f"Error: unsupported role '{role}'. Allowed: {USER_ROLES}", file=sys.stderr)
        return 2

    inspector = inspect(engine)
    if "users" not in set(inspector.get_table_names()):
        print(
            "Error: 'users' table does not exist. Run 'alembic upgrade head' before creating users.",
            file=sys.stderr,
        )
        return 2

    resolved_email = (email or input("User email: ")).strip()
    resolved_name = (full_name if full_name is not None else input("Full name (optional): ")).strip() or None

    if password_env:
        password = os.environ.get(password_env, "")
        if not password:
            print(f"Error: environment variable '{password_env}' is unset or empty.", file=sys.stderr)
            return 2
    else:
        password = getpass("Password: ")
        confirm = getpass("Confirm password: ")
        if password != confirm:
            print("Error: passwords do not match.", file=sys.stderr)
            return 2

    with Session(engine) as db:
        try:
            validate_password_policy(password)
            created = create_user(
                db,
                UserCreateRequest(
                    email=resolved_email,
                    password=password,
                    full_name=resolved_name,
                    role=role,
                    is_active=True,
                ),
            )
        except (PasswordPolicyError, UserValidationError, UserConflictError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2

    print(f"Created {created.role} account id={created.id} email={created.email}")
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
    user_cmd = subparsers.add_parser(
        "create-user",
        help="Create a scoped user account (e.g., controlled ENGINEER demo account).",
    )
    user_cmd.add_argument("--email", default=None, help="User email address.")
    user_cmd.add_argument("--full-name", default=None, help="Display name.")
    user_cmd.add_argument(
        "--role",
        default="ENGINEER",
        choices=list(USER_ROLES),
        help="Account role (default: ENGINEER).",
    )
    user_cmd.add_argument(
        "--password-env",
        default=None,
        help="Name of environment variable holding the account password (for non-interactive setup).",
    )
    args = parser.parse_args()

    if args.command == "create-admin":
        return create_admin_interactive(allow_additional=args.allow_additional)
    if args.command == "create-user":
        return create_user_cli(
            email=args.email,
            full_name=args.full_name,
            role=args.role,
            password_env=args.password_env,
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
