"""User feedback persistence, rejection reasons, and statistics in PostgreSQL."""
from datetime import datetime, timezone
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.db.audit import log_audit_event
from backend.db.models import Recommendation, UserFeedback

# In-memory buffer for backward compatibility with older standalone tests
FEEDBACK_DATA = []

VALID_REJECTION_REASONS = [
    "Not relevant to my situation",
    "Not useful",
    "Already tried this",
    "Difficult to follow",
    "Not comfortable with this suggestion",
    "Other",
]
REJECTION_REASONS = VALID_REJECTION_REASONS


def normalize_feedback_status(feedback: str) -> str | None:
    """Normalize feedback string to 'accepted' or 'rejected'."""
    if not isinstance(feedback, str):
        return None
    cleaned = feedback.lower().strip()
    if cleaned in ("accept", "accepted"):
        return "accepted"
    if cleaned in ("reject", "rejected"):
        return "rejected"
    return None


def submit_feedback(emotion, recommendation, feedback, rejection_reason=None):
    """Legacy backward-compatible in-memory feedback submission."""
    norm = normalize_feedback_status(feedback)
    if not norm:
        return {"error": "Feedback must be 'accept' or 'reject'."}

    feedback_entry = {
        "emotion": emotion,
        "recommendation": recommendation,
        "feedback": "accept" if norm == "accepted" else "reject",
        "rejection_reason": rejection_reason,
    }
    FEEDBACK_DATA.append(feedback_entry)
    return {
        "message": "Feedback submitted successfully.",
        "feedback": feedback_entry,
    }


def get_feedback_summary():
    """Legacy backward-compatible in-memory summary."""
    total = len(FEEDBACK_DATA)
    accepted = sum(1 for item in FEEDBACK_DATA if item["feedback"] == "accept")
    rejected = sum(1 for item in FEEDBACK_DATA if item["feedback"] == "reject")
    acceptance_percentage = (accepted / total) * 100 if total > 0 else 0.0

    return {
        "total_feedback": total,
        "accepted": accepted,
        "rejected": rejected,
        "acceptance_percentage": round(acceptance_percentage, 2),
    }


def save_user_feedback_db(
    db: Session,
    user_id: int,
    feedback_status_str: str,
    recommendation_id: int | None = None,
    report_id: int | None = None,
    emotion: str | None = None,
    recommendation_text: str | None = None,
    rejection_reason: str | None = None,
    rejection_comment: str | None = None,
) -> dict:
    """Persist user feedback for a recommendation in PostgreSQL with rejection reasons."""
    normalized_status = normalize_feedback_status(feedback_status_str)
    if not normalized_status:
        return {"error": "Feedback status must be 'accepted' or 'rejected' (or 'accept'/'reject')."}

    # Sanitize rejection reason and comment if status is rejected
    clean_reason = None
    clean_comment = None
    if normalized_status == "rejected":
        if rejection_reason and isinstance(rejection_reason, str):
            clean_reason = rejection_reason.strip()
        if rejection_comment and isinstance(rejection_comment, str):
            clean_comment = rejection_comment.strip()

    # If recommendation_id is not given but recommendation_text is, try finding or creating a recommendation record
    if recommendation_id is None and recommendation_text:
        existing_rec = db.scalar(
            select(Recommendation).where(
                Recommendation.user_id == user_id,
                Recommendation.recommendation_text == recommendation_text,
            )
        )
        if existing_rec:
            recommendation_id = existing_rec.id
        else:
            new_rec = Recommendation(
                user_id=user_id,
                report_id=report_id,
                recommendation_text=recommendation_text,
                associated_emotion=emotion or "general",
                created_at=datetime.now(timezone.utc),
            )
            db.add(new_rec)
            db.commit()
            db.refresh(new_rec)
            recommendation_id = new_rec.id

    # Check if feedback already exists for this user and recommendation
    existing_feedback = None
    if recommendation_id:
        existing_feedback = db.scalar(
            select(UserFeedback).where(
                UserFeedback.user_id == user_id,
                UserFeedback.recommendation_id == recommendation_id,
            )
        )

    if existing_feedback:
        existing_feedback.feedback_status = normalized_status
        existing_feedback.report_id = report_id or existing_feedback.report_id
        existing_feedback.rejection_reason = clean_reason
        existing_feedback.rejection_comment = clean_comment
        db.commit()
        db.refresh(existing_feedback)
        feedback_row = existing_feedback
    else:
        feedback_row = UserFeedback(
            user_id=user_id,
            recommendation_id=recommendation_id,
            report_id=report_id,
            feedback_status=normalized_status,
            rejection_reason=clean_reason,
            rejection_comment=clean_comment,
            created_at=datetime.now(timezone.utc),
        )
        db.add(feedback_row)
        db.commit()
        db.refresh(feedback_row)

    # Log audit event safely (metadata contains status and reason, never leaking private comments)
    log_audit_event(
        db,
        action="feedback_submitted",
        user_id=user_id,
        report_id=report_id,
        metadata={
            "feedback_id": feedback_row.id,
            "recommendation_id": recommendation_id,
            "feedback_status": normalized_status,
            "rejection_reason": clean_reason,
        },
    )

    # Keep legacy in-memory buffer in sync
    submit_feedback(emotion or "", recommendation_text or "", normalized_status, clean_reason)

    return {
        "message": "Feedback submitted successfully.",
        "feedback_id": feedback_row.id,
        "recommendation_id": recommendation_id,
        "report_id": report_id,
        "feedback_status": normalized_status,
        "rejection_reason": clean_reason,
        "rejection_comment": clean_comment,
        "created_at": feedback_row.created_at.isoformat(),
    }


def get_user_feedback_summary_db(db: Session, user_id: int) -> dict:
    """Calculate feedback stats for a specific user in PostgreSQL."""
    total = db.scalar(
        select(func.count(UserFeedback.id)).where(UserFeedback.user_id == user_id)
    ) or 0

    accepted = db.scalar(
        select(func.count(UserFeedback.id)).where(
            UserFeedback.user_id == user_id,
            UserFeedback.feedback_status == "accepted",
        )
    ) or 0

    rejected = db.scalar(
        select(func.count(UserFeedback.id)).where(
            UserFeedback.user_id == user_id,
            UserFeedback.feedback_status == "rejected",
        )
    ) or 0

    acceptance_percentage = ((accepted / total) * 100.0) if total > 0 else 0.0

    return {
        "total_feedback": total,
        "accepted": accepted,
        "rejected": rejected,
        "acceptance_percentage": round(acceptance_percentage, 2),
    }


def get_admin_feedback_summary_db(db: Session) -> dict:
    """Calculate platform-wide feedback analytics and aggregated rejection reasons for admin dashboard."""
    total_recommendations = db.scalar(select(func.count(Recommendation.id))) or 0
    total_feedback = db.scalar(select(func.count(UserFeedback.id))) or 0

    accepted = db.scalar(
        select(func.count(UserFeedback.id)).where(UserFeedback.feedback_status == "accepted")
    ) or 0

    rejected = db.scalar(
        select(func.count(UserFeedback.id)).where(UserFeedback.feedback_status == "rejected")
    ) or 0

    # Acceptance Rate = (Accepted Recommendations / Total Feedback)
    acceptance_rate = ((accepted / total_feedback) * 100.0) if total_feedback > 0 else 0.0
    overall_acceptance_rate = ((accepted / total_recommendations) * 100.0) if total_recommendations > 0 else 0.0

    # Aggregated rejection reasons and counts (safe aggregated data only, no comments)
    rejection_rows = db.execute(
        select(UserFeedback.rejection_reason, func.count(UserFeedback.id))
        .where(UserFeedback.feedback_status == "rejected")
        .group_by(UserFeedback.rejection_reason)
    ).all()

    rejection_reasons = {
        (reason if reason else "No reason specified"): count
        for reason, count in rejection_rows
    }

    return {
        "total_recommendations": total_recommendations,
        "total_feedback": total_feedback,
        "accepted": accepted,
        "rejected": rejected,
        "acceptance_rate": round(acceptance_rate, 2),
        "overall_acceptance_rate": round(overall_acceptance_rate, 2),
        "rejection_reasons": rejection_reasons,
    }
