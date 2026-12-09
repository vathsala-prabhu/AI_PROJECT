"""CLI script to initialize or promote an admin account safely."""
import argparse
import os
import sys
from datetime import datetime, timezone
from sqlalchemy import or_, select

from backend.auth.security import hash_password
from backend.auth.validation import validate_registration
from backend.db.audit import log_audit_event
from backend.db.database import SessionLocal
from backend.db.models import User


def upsert_admin_user(username: str, email: str, password: str) -> bool:
    """Create or update an admin user account with hashed password and active status."""
    db = SessionLocal()
    try:
        username, email, password = validate_registration(username, email, password)
        existing = db.scalar(
            select(User).where(
                or_(User.username == username, User.email == email)
            )
        )
        if existing:
            existing.role = "admin"
            existing.account_status = "active"
            existing.password_hash = hash_password(password)
            db.commit()
            db.refresh(existing)
            log_audit_event(
                db,
                action="admin_updated",
                user_id=existing.id,
                username=existing.username,
                metadata={"role": "admin", "email": existing.email, "account_status": "active"},
            )
            print(f"Existing account for '{existing.username}' ({existing.email}) updated to admin role and active status.")
            return True

        admin_user = User(
            username=username,
            email=email,
            password_hash=hash_password(password),
            role="admin",
            account_status="active",
            created_at=datetime.now(timezone.utc),
        )
        db.add(admin_user)
        db.commit()
        db.refresh(admin_user)

        log_audit_event(
            db,
            action="admin_created",
            user_id=admin_user.id,
            username=admin_user.username,
            metadata={"role": "admin", "email": email, "account_status": "active"},
        )
        print(f"Successfully created admin account for '{username}' ({email}).")
        return True
    except Exception as exc:
        db.rollback()
        print(f"Error creating/updating admin: {exc}")
        return False
    finally:
        db.close()


def promote_user_to_admin(username: str) -> bool:
    """Promote an existing registered user to admin role."""
    db = SessionLocal()
    try:
        user = db.scalar(
            select(User).where(
                or_(User.username == username, User.email == username)
            )
        )
        if not user:
            print(f"Error: User '{username}' not found.")
            return False

        user.role = "admin"
        user.account_status = "active"
        db.commit()
        db.refresh(user)

        log_audit_event(
            db,
            action="admin_promoted",
            user_id=user.id,
            username=user.username,
            metadata={"new_role": "admin"},
        )
        print(f"Successfully promoted '{user.username}' to admin role.")
        return True
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser(description="Initialize or promote a MoodMentor admin account.")
    parser.add_argument("--username", default="admin", help="Username of the admin account")
    parser.add_argument("--email", default="admin@gmail.com", help="Email for the admin account")
    parser.add_argument("--password", help="Password for admin account (or set ADMIN_PASSWORD env var)")
    parser.add_argument("--promote", action="store_true", help="Promote existing user to admin")
    parser.add_argument("--create", action="store_true", help="Create or update an admin user")

    args = parser.parse_args()

    password = args.password or os.getenv("ADMIN_PASSWORD")

    if args.promote:
        target = args.username or args.email
        success = promote_user_to_admin(target)
        sys.exit(0 if success else 1)

    if args.create or (args.email and password):
        if not password:
            print("Error: Password is required via --password or ADMIN_PASSWORD env var.")
            sys.exit(1)
        success = upsert_admin_user(args.username, args.email, password)
        sys.exit(0 if success else 1)

    parser.print_help()


if __name__ == "__main__":
    main()
