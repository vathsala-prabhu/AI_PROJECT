"""Emotion-based curated wellness recommendations and database persistence."""
import random
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session

# Emotion-based recommendation dictionary for the 6 core emotions
RECOMMENDATIONS = {
    "sadness": [
        "Listen to your favourite uplifting music.",
        "Write down your thoughts in a journal.",
        "Take a short walk and get some fresh air.",
        "Talk to someone you trust.",
        "Allow yourself time to rest and recharge.",
    ],
    "joy": [
        "Write down three things you are grateful for.",
        "Celebrate your achievements, big or small.",
        "Share your happiness with someone close.",
        "Capture this moment in your journal.",
        "Engage in a creative activity you enjoy.",
    ],
    "anger": [
        "Take a few deep breaths and relax your shoulders.",
        "Step away from the situation for a short pause.",
        "Listen to some calming ambient music.",
        "Write down what is bothering you without judging it.",
        "Channel energy into light physical exercise.",
    ],
    "fear": [
        "Try a short 4-7-8 breathing exercise.",
        "Break your worries into smaller, manageable steps.",
        "Write down your concerns and what is within your control.",
        "Take a moment to ground yourself with 5 things you can see.",
        "Remind yourself that fear is a natural protective reaction.",
    ],
    "love": [
        "Spend quality time with your loved ones.",
        "Express your appreciation or gratitude to someone.",
        "Write a heartfelt gratitude note in your journal.",
        "Connect with someone who brings warmth to your day.",
        "Practice self-compassion and kindness towards yourself.",
    ],
    "surprise": [
        "Take a moment to reflect on what happened.",
        "Write about your unexpected experience in your journal.",
        "Share the exciting or unexpected news with a friend.",
        "Give yourself time to process and adapt to the change.",
        "Explore what new opportunities or perspectives this brings.",
    ],
}

DEFAULT_RECOMMENDATION = "Take a moment for yourself and reflect on how you feel."


def get_recommendations(dominant_emotion, detected_emotions=None, count=3) -> list[str]:
    """
    Returns up to `count` unique recommendations based on dominant
    and secondary detected emotions. Non-clinical, supportive guidance.
    """
    if count <= 0:
        return []

    if not isinstance(dominant_emotion, str):
        return [DEFAULT_RECOMMENDATION]

    dominant_emotion = dominant_emotion.lower().strip()
    if dominant_emotion not in RECOMMENDATIONS:
        return [DEFAULT_RECOMMENDATION]

    dominant_pool = list(RECOMMENDATIONS[dominant_emotion])
    random.shuffle(dominant_pool)

    # Secondary emotions
    secondary_emotions = []
    if detected_emotions and isinstance(detected_emotions, list):
        for emo in detected_emotions:
            if isinstance(emo, str):
                emo_clean = emo.lower().strip()
                if emo_clean in RECOMMENDATIONS and emo_clean != dominant_emotion and emo_clean not in secondary_emotions:
                    secondary_emotions.append(emo_clean)

    results = []

    # If no secondary emotions, take up to count from dominant
    if not secondary_emotions or count == 1:
        return dominant_pool[:count]

    # Prioritize dominant emotion (at least half)
    dominant_share = min(len(dominant_pool), (count + 1) // 2)
    results.extend(dominant_pool[:dominant_share])

    # Fill remaining from secondary emotions
    for sec_emo in secondary_emotions:
        if len(results) >= count:
            break
        for rec in RECOMMENDATIONS[sec_emo]:
            if rec not in results:
                results.append(rec)
                break

    # If still below count, top up from dominant pool
    for rec in dominant_pool:
        if len(results) >= count:
            break
        if rec not in results:
            results.append(rec)

    return results[:count]


def persist_recommendations(
    db: Session,
    user_id: int,
    report_id: int | None,
    recommendations_list: list[str],
    associated_emotion: str,
) -> list[dict]:
    """
    Persist generated recommendations in PostgreSQL associated with user and report.
    Returns list of dicts with id, recommendation_text, and associated_emotion.
    """
    from backend.db.audit import log_audit_event
    from backend.db.models import Recommendation

    persisted = []
    now = datetime.now(timezone.utc)

    for text in recommendations_list:
        rec_row = Recommendation(
            user_id=user_id,
            report_id=report_id,
            recommendation_text=text,
            associated_emotion=associated_emotion or "unclear",
            created_at=now,
        )
        db.add(rec_row)
        persisted.append(rec_row)

    db.commit()

    results = []
    for rec in persisted:
        db.refresh(rec)
        results.append({
            "id": rec.id,
            "recommendation_id": rec.id,
            "text": rec.recommendation_text,
            "associated_emotion": rec.associated_emotion,
            "created_at": rec.created_at.isoformat(),
        })

    # Log audit event
    log_audit_event(
        db,
        action="recommendations_generated",
        user_id=user_id,
        report_id=report_id,
        metadata={
            "count": len(results),
            "associated_emotion": associated_emotion,
            "recommendation_ids": [r["id"] for r in results],
        },
    )

    return results


def get_user_recommendations(
    db: Session,
    user_id: int,
    limit: int = 50,
    offset: int = 0,
    search: str | None = None,
    emotion: str | None = None,
    status: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> list[dict]:
    """Retrieve user's recommendation history with feedback status and optional filters."""
    from backend.db.models import Recommendation, UserFeedback

    stmt = select(Recommendation).where(Recommendation.user_id == user_id)

    if search and search.strip():
        stmt = stmt.where(Recommendation.recommendation_text.ilike(f"%{search.strip()}%"))

    if emotion and emotion.lower() not in ("all", ""):
        stmt = stmt.where(Recommendation.associated_emotion.ilike(emotion.strip()))

    if start_date:
        try:
            stmt = stmt.where(Recommendation.created_at >= datetime.fromisoformat(start_date.replace("Z", "+00:00")))
        except Exception:
            pass

    if end_date:
        try:
            end_dt = datetime.fromisoformat(end_date.replace("Z", "+00:00"))
            if len(end_date) == 10:
                end_dt = end_dt.replace(hour=23, minute=59, second=59, tzinfo=timezone.utc)
            stmt = stmt.where(Recommendation.created_at <= end_dt)
        except Exception:
            pass

    stmt = stmt.order_by(Recommendation.created_at.desc(), Recommendation.id.desc())
    # Apply status filter after feedback lookup if needed, otherwise slice directly
    rows = list(db.scalars(stmt))

    results = []
    for row in rows:
        feedback_row = db.scalar(
            select(UserFeedback).where(
                UserFeedback.user_id == user_id,
                UserFeedback.recommendation_id == row.id,
            )
        )
        fb_status = feedback_row.feedback_status if feedback_row else None
        if status and status.lower() not in ("all", ""):
            norm_status = status.lower().strip()
            if norm_status == "pending" and fb_status is not None:
                continue
            elif norm_status in ("accepted", "rejected") and fb_status != norm_status:
                continue

        results.append({
            "id": row.id,
            "recommendation_id": row.id,
            "report_id": row.report_id,
            "recommendation_text": row.recommendation_text,
            "associated_emotion": row.associated_emotion,
            "feedback_status": fb_status,
            "rejection_reason": feedback_row.rejection_reason if feedback_row else None,
            "rejection_comment": feedback_row.rejection_comment if feedback_row else None,
            "created_at": row.created_at.isoformat(),
        })

    return results[offset : offset + limit]

    return results
