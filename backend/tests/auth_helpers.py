"""Shared test authentication helper for legacy Phase A-E API test fixtures."""

from fastapi import Depends, FastAPI
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.auth import get_current_active_user, get_current_user
from app.core.database import get_db
from app.models.user import UserRecord

TEST_ADMIN_ID = "00000000-0000-0000-0000-000000000001"
TEST_ADMIN_EMAIL = "test.admin@nhai.gov.in"


def install_test_admin_auth(app: FastAPI) -> None:
    """Override FastAPI auth dependencies with a persisted active ADMIN user in the test DB."""

    def _override_user(db: Session = Depends(get_db)) -> UserRecord:
        fallback = UserRecord(
            id=TEST_ADMIN_ID,
            email=TEST_ADMIN_EMAIL,
            hashed_password="not-used-in-override",
            full_name="Test Admin",
            role="ADMIN",
            is_active=True,
        )
        try:
            existing = db.get(UserRecord, TEST_ADMIN_ID)
            if existing is not None:
                return existing
            db.add(fallback)
            db.commit()
            db.refresh(fallback)
            return fallback
        except OperationalError:
            db.rollback()
            return fallback

    app.dependency_overrides[get_current_user] = _override_user
    app.dependency_overrides[get_current_active_user] = _override_user
