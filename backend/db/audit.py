"""Audit trail helper to record application events safely without leaking sensitive journal text."""
from datetime import datetime, timezone
import json
from sqlalchemy.orm import Session

from backend.db.models import AuditTrail


def log_audit_event(
    db: Session,
    action: str,
    user_id: int | None = None,
    username: str | None = None,
    journal_id: int | None = None,
    report_id: int | None = None,
    metadata: dict | None = None,
) -> AuditTrail:
    """Record an action in the audit trail without sensitive text."""
    metadata_json = json.dumps(metadata) if metadata is not None else None
    audit = AuditTrail(
        user_id=user_id,
        username=username,
        journal_id=journal_id,
        report_id=report_id,
        action=action,
        metadata_json=metadata_json,
        timestamp=datetime.now(timezone.utc),
    )
    db.add(audit)
    try:
        db.commit()
        db.refresh(audit)
    except Exception:
        db.rollback()
        raise
    return audit
