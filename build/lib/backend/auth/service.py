"""User registration and login logic with role and audit tracking."""
from datetime import datetime, timezone
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.auth.security import hash_password, verify_password
from backend.auth.validation import validate_registration
from backend.db.audit import log_audit_event
from backend.db.models import User
from backend.services.validation import ValidationError


def register_user(db: Session, username, email, password) -> User:
    """Create a new user with 'user' role and 'active' status."""
    username, email, password = validate_registration(username, email, password)

    if db.scalar(select(User).where(func.lower(User.username) == username.lower())):
        raise ValidationError("That username is already taken.")
    if db.scalar(select(User).where(User.email == email)):
        raise ValidationError("An account with that email already exists.")

    user = User(
        username=username,
        email=email,
        password_hash=hash_password(password),
        role="user",
        account_status="active",
        created_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # Record audit event
    log_audit_event(
        db,
        action="user_registered",
        user_id=user.id,
        username=user.username,
        metadata={"role": user.role, "email": user.email},
    )

    return user


def authenticate_user(db: Session, identifier, password):
    """Return the User if the credentials are valid, otherwise None."""
    if not identifier or not str(identifier).strip() or not password:
        raise ValidationError("Username (or email) and password are required.")

    identifier = str(identifier).strip().lower()
    user = db.scalar(
        select(User).where(
            or_(func.lower(User.username) == identifier, User.email == identifier)
        )
    )
    if user is None or not verify_password(password, user.password_hash):
        return None

    if user.account_status == "inactive":
        raise ValidationError("Your account has been deactivated. Please contact an administrator.")

    # Update last login timestamp
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)

    # Record audit event
    action_name = "admin_logged_in" if user.role == "admin" else "user_logged_in"
    log_audit_event(
        db,
        action=action_name,
        user_id=user.id,
        username=user.username,
        metadata={"role": user.role},
    )

    return user
