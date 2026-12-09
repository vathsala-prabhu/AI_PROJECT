"""Database helpers for saved analyses, journal entries, recommendations, and dashboard analytics."""
from datetime import datetime, timedelta, timezone
import json
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from backend.db.audit import log_audit_event
from backend.db.models import (
    Analysis,
    AuditTrail,
    JournalEntry,
    Recommendation,
    User,
    UserFeedback,
)
from backend.services.recommendation import persist_recommendations


def save_analysis(
    db: Session,
    user_id: int,
    report: dict,
    source: str = "text",
) -> Analysis:
    """Save a single text analysis to the database and link journal entry and recommendations."""

    sentiment = report["sentiment"]
    emotion_obj = report.get("emotion", {})
    emotion = emotion_obj.get("label")
    detected = emotion_obj.get("detected", [])

    # Store safe serialized versions of detected emotions and report
    predicted_emotions_json = json.dumps(detected) if detected else None
    safe_report_data = {
        "summary": report.get("summary"),
        "word_count": report.get("word_count"),
        "char_count": report.get("char_count"),
        "generated_at": report.get("generated_at"),
    }
    report_data_json = json.dumps(safe_report_data)

    row = Analysis(
        user_id=user_id,
        source=source,
        input_text=report["original_text"],
        compound=sentiment["compound"],
        positive=sentiment["positive"],
        negative=sentiment["negative"],
        neutral=sentiment["neutral"],
        label=sentiment["label"],
        emotion=emotion,
        predicted_emotions=predicted_emotions_json,
        report_data=report_data_json,
    )

    db.add(row)
    db.commit()
    db.refresh(row)

    # 1. Create corresponding JournalEntry (Table 2)
    journal_row = JournalEntry(
        user_id=user_id,
        journal_text=report["original_text"],
        source=source,
        report_id=row.id,
        created_at=row.created_at,
    )
    db.add(journal_row)
    db.commit()
    db.refresh(journal_row)

    # 2. Persist recommendations (Table 3) if present in report
    raw_recommendations = report.get("recommendations", [])
    if raw_recommendations and isinstance(raw_recommendations, list):
        persisted_recs = persist_recommendations(
            db=db,
            user_id=user_id,
            report_id=row.id,
            recommendations_list=raw_recommendations,
            associated_emotion=emotion or "general",
        )
        report["persisted_recommendations"] = persisted_recs

    # 3. Log audit trail (Table 4)
    log_audit_event(
        db,
        action="analysis_created",
        user_id=user_id,
        journal_id=journal_row.id,
        report_id=row.id,
        metadata={
            "sentiment_label": sentiment["label"],
            "compound": sentiment["compound"],
            "emotion": emotion,
            "source": source,
            "word_count": report.get("word_count"),
        },
    )

    return row


def save_csv_rows(
    db: Session,
    user_id: int,
    results: list[dict],
) -> int:
    """Save every analyzed CSV row as its own journal entry and analysis."""

    if not results:
        return 0

    analysis_rows = []
    for result in results:
        ar = Analysis(
            user_id=user_id,
            source="csv",
            input_text=result["text"],
            compound=result["compound"],
            positive=result["positive"],
            negative=result["negative"],
            neutral=result["neutral"],
            label=result["label"],
            emotion=result.get("emotion"),
        )
        analysis_rows.append(ar)

    db.add_all(analysis_rows)
    db.commit()

    # Link to journal entries
    journal_rows = []
    for ar in analysis_rows:
        db.refresh(ar)
        journal_rows.append(
            JournalEntry(
                user_id=user_id,
                journal_text=ar.input_text,
                source="csv",
                report_id=ar.id,
                created_at=ar.created_at,
            )
        )
    db.add_all(journal_rows)
    db.commit()

    log_audit_event(
        db,
        action="csv_analyses_created",
        user_id=user_id,
        metadata={"rows_count": len(analysis_rows)},
    )

    return len(analysis_rows)


def _parse_date_bound(date_str: str, end_of_day: bool = False) -> datetime | None:
    """Parse ISO date/datetime strings safely for database filtering."""
    if not date_str:
        return None
    try:
        dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        if end_of_day and len(date_str.strip()) <= 10:
            dt = dt.replace(hour=23, minute=59, second=59, microsecond=999999)
        return dt
    except Exception:
        return None


def list_analyses(
    db: Session,
    user_id: int,
    limit: int = 50,
    offset: int = 0,
    search: str | None = None,
    emotion: str | None = None,
    sentiment: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> list[Analysis]:
    """Retrieve saved analyses for a user with optional search, filter, and pagination."""

    stmt = select(Analysis).where(Analysis.user_id == user_id)

    if search and search.strip():
        stmt = stmt.where(Analysis.input_text.ilike(f"%{search.strip()}%"))

    if emotion and emotion.lower() not in ("all", ""):
        stmt = stmt.where(Analysis.emotion.ilike(emotion.strip()))

    if sentiment and sentiment.lower() not in ("all", ""):
        stmt = stmt.where(Analysis.label.ilike(sentiment.strip()))

    start_dt = _parse_date_bound(start_date, end_of_day=False) if start_date else None
    if start_dt:
        stmt = stmt.where(Analysis.created_at >= start_dt)

    end_dt = _parse_date_bound(end_date, end_of_day=True) if end_date else None
    if end_dt:
        stmt = stmt.where(Analysis.created_at <= end_dt)

    stmt = (
        stmt.order_by(
            Analysis.created_at.desc(),
            Analysis.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )

    return list(db.scalars(stmt))


def overview_stats(
    db: Session,
    user_id: int,
    recent: int = 20,
) -> dict:
    """Return totals, sentiment counts, emotion counts and recent scores."""

    total = (
        db.scalar(
            select(func.count(Analysis.id)).where(
                Analysis.user_id == user_id
            )
        )
        or 0
    )

    average = db.scalar(
        select(func.avg(Analysis.compound)).where(
            Analysis.user_id == user_id
        )
    )

    label_rows = db.execute(
        select(
            Analysis.label,
            func.count(Analysis.id),
        )
        .where(Analysis.user_id == user_id)
        .group_by(Analysis.label)
    ).all()

    counts = {
        "Positive": 0,
        "Neutral": 0,
        "Negative": 0,
    }

    for label, count in label_rows:
        counts[label] = count

    emotion_rows = db.execute(
        select(
            Analysis.emotion,
            func.count(Analysis.id),
        )
        .where(
            Analysis.user_id == user_id,
            Analysis.emotion.is_not(None),
        )
        .group_by(Analysis.emotion)
    ).all()

    emotion_counts = {
        emotion: count
        for emotion, count in emotion_rows
    }

    latest = list_analyses(
        db,
        user_id,
        limit=recent,
    )

    latest.reverse()

    return {
        "total": total,
        "average_compound": (
            round(float(average), 4)
            if average is not None
            else None
        ),
        "counts": counts,
        "emotion_counts": emotion_counts,
        "recent": [
            {
                "compound": row.compound,
                "label": row.label,
                "created_at": row.created_at.isoformat(),
            }
            for row in latest
        ],
    }


# ================= USER DASHBOARD QUERIES =================

def get_user_emotion_summary(db: Session, user_id: int) -> dict:
    """Summary of most frequently predicted emotions for user."""
    rows = db.execute(
        select(Analysis.emotion, func.count(Analysis.id))
        .where(Analysis.user_id == user_id, Analysis.emotion.is_not(None))
        .group_by(Analysis.emotion)
        .order_by(desc(func.count(Analysis.id)))
    ).all()

    total_with_emotion = sum(count for _, count in rows)
    top_emotion = rows[0][0] if rows else None
    top_count = rows[0][1] if rows else 0

    return {
        "total_analyzed": total_with_emotion,
        "top_emotion": top_emotion,
        "top_emotion_count": top_count,
        "emotion_frequencies": {emotion: count for emotion, count in rows},
    }


def get_user_emotion_distribution(db: Session, user_id: int) -> dict:
    """Percentage distribution of predicted emotions for user."""
    rows = db.execute(
        select(Analysis.emotion, func.count(Analysis.id))
        .where(Analysis.user_id == user_id, Analysis.emotion.is_not(None))
        .group_by(Analysis.emotion)
    ).all()

    total = sum(count for _, count in rows)
    distribution = {}
    for emotion, count in rows:
        pct = round((count / total) * 100.0, 2) if total > 0 else 0.0
        distribution[emotion] = {
            "count": count,
            "percentage": pct,
        }

    return {
        "total": total,
        "distribution": distribution,
    }


def get_user_emotion_trends(db: Session, user_id: int, timeframe: str = "weekly") -> list[dict]:
    """Emotion variation over time bucketed weekly or monthly."""
    stmt = (
        select(Analysis.created_at, Analysis.emotion, Analysis.compound, Analysis.label)
        .where(Analysis.user_id == user_id, Analysis.emotion.is_not(None))
        .order_by(Analysis.created_at.asc())
    )
    rows = list(db.execute(stmt).all())

    buckets = {}
    for created_at, emotion, compound, label in rows:
        if timeframe == "monthly":
            period_key = created_at.strftime("%Y-%m")
            period_label = created_at.strftime("%b %Y")
        else:  # weekly
            # Start of week (Monday)
            start_of_week = created_at - timedelta(days=created_at.weekday())
            period_key = start_of_week.strftime("%Y-%W")
            period_label = f"Week of {start_of_week.strftime('%b %d')}"

        if period_key not in buckets:
            buckets[period_key] = {
                "period": period_label,
                "period_key": period_key,
                "total_entries": 0,
                "emotions": {},
                "compound_scores": [],
            }

        buckets[period_key]["total_entries"] += 1
        buckets[period_key]["emotions"][emotion] = buckets[period_key]["emotions"].get(emotion, 0) + 1
        buckets[period_key]["compound_scores"].append(compound)

    results = []
    for key in sorted(buckets.keys()):
        b = buckets[key]
        avg_comp = sum(b["compound_scores"]) / len(b["compound_scores"]) if b["compound_scores"] else 0.0
        # Determine dominant emotion in bucket
        dominant = max(b["emotions"], key=b["emotions"].get) if b["emotions"] else "Mixed / unclear"
        results.append({
            "period": b["period"],
            "period_key": b["period_key"],
            "total_entries": b["total_entries"],
            "dominant_emotion": dominant,
            "average_compound": round(avg_comp, 3),
            "emotions": b["emotions"],
        })

    return results


def get_user_journal_history_db(
    db: Session,
    user_id: int,
    limit: int = 50,
    offset: int = 0,
    search: str | None = None,
    emotion: str | None = None,
    sentiment: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> list[dict]:
    """Retrieve journal entries with associated analysis results and optional filters."""
    stmt = (
        select(JournalEntry, Analysis)
        .outerjoin(Analysis, JournalEntry.report_id == Analysis.id)
        .where(JournalEntry.user_id == user_id)
    )

    if search and search.strip():
        stmt = stmt.where(JournalEntry.journal_text.ilike(f"%{search.strip()}%"))

    if emotion and emotion.lower() not in ("all", ""):
        stmt = stmt.where(Analysis.emotion.ilike(emotion.strip()))

    if sentiment and sentiment.lower() not in ("all", ""):
        stmt = stmt.where(Analysis.label.ilike(sentiment.strip()))

    start_dt = _parse_date_bound(start_date, end_of_day=False) if start_date else None
    if start_dt:
        stmt = stmt.where(JournalEntry.created_at >= start_dt)

    end_dt = _parse_date_bound(end_date, end_of_day=True) if end_date else None
    if end_dt:
        stmt = stmt.where(JournalEntry.created_at <= end_dt)

    stmt = (
        stmt.order_by(JournalEntry.created_at.desc(), JournalEntry.id.desc())
        .limit(limit)
        .offset(offset)
    )
    rows = list(db.execute(stmt).all())

    results = []
    for journal, analysis in rows:
        results.append({
            "journal_id": journal.id,
            "id": journal.id,
            "source": journal.source,
            "text": journal.journal_text,
            "report_id": journal.report_id,
            "label": analysis.label if analysis else None,
            "emotion": analysis.emotion if analysis else None,
            "compound": analysis.compound if analysis else None,
            "positive": analysis.positive if analysis else None,
            "negative": analysis.negative if analysis else None,
            "neutral": analysis.neutral if analysis else None,
            "created_at": journal.created_at.isoformat(),
        })

    return results


# ================= ADMIN DASHBOARD QUERIES =================

def get_admin_user_stats(db: Session, active_days: int = 30) -> dict:
    """User statistics: total registered and active within active_days window."""
    total_users = db.scalar(select(func.count(User.id))) or 0

    cutoff = datetime.now(timezone.utc) - timedelta(days=active_days)
    active_users = db.scalar(
        select(func.count(User.id)).where(
            User.account_status == "active",
            (User.last_login_at >= cutoff) | (User.created_at >= cutoff),
        )
    ) or 0

    inactive_users = db.scalar(
        select(func.count(User.id)).where(User.account_status == "inactive")
    ) or 0

    admin_users = db.scalar(
        select(func.count(User.id)).where(User.role == "admin")
    ) or 0

    return {
        "total_registered_users": total_users,
        "active_users": active_users,
        "inactive_users": inactive_users,
        "admin_users": admin_users,
        "activity_window_days": active_days,
    }


def get_admin_analysis_stats(db: Session) -> dict:
    """Analyses and recommendations generated totals and usage."""
    total_analyses = db.scalar(select(func.count(Analysis.id))) or 0
    total_recommendations = db.scalar(select(func.count(Recommendation.id))) or 0
    total_journals = db.scalar(select(func.count(JournalEntry.id))) or 0

    # Recommendation usage: number of distinct analyses that have recommendations
    analyses_with_recs = db.scalar(
        select(func.count(func.distinct(Recommendation.report_id)))
    ) or 0

    usage_rate = round((analyses_with_recs / total_analyses * 100.0), 2) if total_analyses > 0 else 0.0

    return {
        "total_analyses": total_analyses,
        "total_recommendations": total_recommendations,
        "total_journals": total_journals,
        "analyses_with_recommendations": analyses_with_recs,
        "recommendation_usage_rate": usage_rate,
    }


def get_admin_users_list(
    db: Session,
    search: str | None = None,
    status: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[dict]:
    """Retrieve user management table with search, status filter, date filter, and pagination."""
    stmt = select(User)

    if search:
        s = f"%{search.strip()}%"
        stmt = stmt.where(or_(User.username.ilike(s), User.email.ilike(s), User.full_name.ilike(s)))

    if status and status in ("active", "inactive"):
        stmt = stmt.where(User.account_status == status)

    if start_date:
        try:
            s_dt = datetime.fromisoformat(start_date.replace("Z", "+00:00"))
            stmt = stmt.where(User.created_at >= s_dt)
        except Exception:
            pass

    if end_date:
        try:
            e_dt = datetime.fromisoformat(end_date.replace("Z", "+00:00"))
            stmt = stmt.where(User.created_at <= e_dt)
        except Exception:
            pass

    stmt = stmt.order_by(User.id.asc()).limit(limit).offset(offset)
    users = list(db.scalars(stmt))

    return [
        {
            "id": u.id,
            "username": u.username,
            "email": u.email,
            "role": u.role,
            "account_status": u.account_status,
            "created_at": u.created_at.isoformat() if u.created_at else None,
            "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
            "full_name": u.full_name,
        }
        for u in users
    ]


def update_user_status_db(
    db: Session,
    user_id: int,
    account_status: str,
    admin_user: User,
) -> dict:
    """Activate or deactivate a user account."""
    if account_status not in ("active", "inactive"):
        raise ValueError("Status must be 'active' or 'inactive'.")

    user = db.get(User, user_id)
    if not user:
        raise ValueError(f"User with ID {user_id} not found.")

    if user.id == admin_user.id and account_status == "inactive":
        raise ValueError("Administrators cannot deactivate their own account.")

    old_status = user.account_status
    user.account_status = account_status
    db.commit()
    db.refresh(user)

    log_audit_event(
        db,
        action="user_status_updated",
        user_id=admin_user.id,
        username=admin_user.username,
        metadata={
            "target_user_id": user_id,
            "target_username": user.username,
            "old_status": old_status,
            "new_status": account_status,
        },
    )

    return {
        "id": user.id,
        "username": user.username,
        "account_status": user.account_status,
        "message": f"User status updated to {account_status}.",
    }


def get_admin_user_activity(db: Session, user_id: int) -> dict:
    """Retrieve safe activity metrics for a specific user (no private journal content)."""
    user = db.get(User, user_id)
    if not user:
        raise ValueError(f"User {user_id} not found.")

    journals_count = db.scalar(select(func.count(JournalEntry.id)).where(JournalEntry.user_id == user_id)) or 0
    analyses_count = db.scalar(select(func.count(Analysis.id)).where(Analysis.user_id == user_id)) or 0
    recs_count = db.scalar(select(func.count(Recommendation.id)).where(Recommendation.user_id == user_id)) or 0
    fb_accepted = db.scalar(
        select(func.count(UserFeedback.id)).where(
            UserFeedback.user_id == user_id, UserFeedback.feedback_status == "accepted"
        )
    ) or 0
    fb_rejected = db.scalar(
        select(func.count(UserFeedback.id)).where(
            UserFeedback.user_id == user_id, UserFeedback.feedback_status == "rejected"
        )
    ) or 0

    return {
        "user_id": user.id,
        "username": user.username,
        "email": user.email,
        "role": user.role,
        "account_status": user.account_status,
        "created_at": user.created_at.isoformat() if user.created_at else None,
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        "total_journals": journals_count,
        "total_analyses": analyses_count,
        "total_recommendations": recs_count,
        "recommendations_accepted": fb_accepted,
        "recommendations_rejected": fb_rejected,
    }


def get_admin_overview_trends(db: Session) -> dict:
    """Trends for overview dashboard: registration trends, daily/monthly analysis activity."""
    # 1. User registration trends by date (YYYY-MM-DD)
    user_rows = db.execute(
        select(User.created_at).order_by(User.created_at.asc())
    ).scalars().all()

    reg_trends = {}
    cumulative_users = 0
    for dt in user_rows:
        if not dt:
            continue
        day_key = dt.strftime("%Y-%m-%d")
        cumulative_users += 1
        reg_trends[day_key] = cumulative_users

    # 2. Daily & monthly analysis activity
    analyses = db.execute(
        select(Analysis.created_at, Analysis.emotion, Analysis.label).order_by(Analysis.created_at.asc())
    ).all()

    daily_activity = {}
    monthly_activity = {}
    emotion_counts = {
        "Sadness": 0, "Joy": 0, "Love": 0, "Anger": 0, "Fear": 0, "Surprise": 0
    }

    for dt, emo, lbl in analyses:
        if not dt:
            continue
        day_key = dt.strftime("%Y-%m-%d")
        month_key = dt.strftime("%Y-%m")
        daily_activity[day_key] = daily_activity.get(day_key, 0) + 1
        monthly_activity[month_key] = monthly_activity.get(month_key, 0) + 1
        if emo in emotion_counts:
            emotion_counts[emo] += 1

    # 3. Recommendations accepted vs rejected
    accepted = db.scalar(select(func.count(UserFeedback.id)).where(UserFeedback.feedback_status == "accepted")) or 0
    rejected = db.scalar(select(func.count(UserFeedback.id)).where(UserFeedback.feedback_status == "rejected")) or 0

    return {
        "registration_trends": [
            {"date": k, "cumulative_users": v} for k, v in reg_trends.items()
        ],
        "daily_analyses": [
            {"date": k, "count": v} for k, v in sorted(daily_activity.items())
        ],
        "monthly_analyses": [
            {"month": k, "count": v} for k, v in sorted(monthly_activity.items())
        ],
        "emotion_distribution": emotion_counts,
        "feedback_comparison": {
            "accepted": accepted,
            "rejected": rejected,
        },
    }


def get_admin_emotion_analytics(
    db: Session,
    start_date: str | None = None,
    end_date: str | None = None,
    timeframe: str = "weekly",
) -> dict:
    """Comprehensive emotion analytics across analyses records with date range filters."""
    stmt = select(Analysis.created_at, Analysis.emotion, Analysis.compound)
    start_dt = _parse_date_bound(start_date, end_of_day=False) if start_date else None
    end_dt = _parse_date_bound(end_date, end_of_day=True) if end_date else None
    if start_dt:
        stmt = stmt.where(Analysis.created_at >= start_dt)
    if end_dt:
        stmt = stmt.where(Analysis.created_at <= end_dt)

    stmt = stmt.order_by(Analysis.created_at.asc())
    rows = list(db.execute(stmt).all())

    six_emotions = ["Sadness", "Joy", "Love", "Anger", "Fear", "Surprise"]
    emotion_counts = {e: 0 for e in six_emotions}
    other_counts = 0

    buckets = {}
    weekly_buckets = {}
    monthly_buckets = {}

    for dt, emo, compound in rows:
        if emo in emotion_counts:
            emotion_counts[emo] += 1
        elif emo:
            other_counts += 1

        if dt:
            # Weekly key
            start_of_week = dt - timedelta(days=dt.weekday())
            w_key = start_of_week.strftime("%Y-%m-%d")
            w_label = f"Week of {start_of_week.strftime('%b %d')}"
            if w_key not in weekly_buckets:
                weekly_buckets[w_key] = {"period": w_label, "date": w_key, "total": 0, "compound_sum": 0.0, **{e: 0 for e in six_emotions}}
            weekly_buckets[w_key]["total"] += 1
            weekly_buckets[w_key]["compound_sum"] += compound or 0.0
            if emo in weekly_buckets[w_key]:
                weekly_buckets[w_key][emo] += 1

            # Monthly key
            m_key = dt.strftime("%Y-%m")
            m_label = dt.strftime("%b %Y")
            if m_key not in monthly_buckets:
                monthly_buckets[m_key] = {"period": m_label, "month": m_key, "total": 0, "compound_sum": 0.0, **{e: 0 for e in six_emotions}}
            monthly_buckets[m_key]["total"] += 1
            monthly_buckets[m_key]["compound_sum"] += compound or 0.0
            if emo in monthly_buckets[m_key]:
                monthly_buckets[m_key][emo] += 1

    total_detected = sum(emotion_counts.values()) + other_counts
    percentages = {
        e: round((c / total_detected * 100.0), 2) if total_detected > 0 else 0.0
        for e, c in emotion_counts.items()
    }

    top_emotion = max(emotion_counts, key=emotion_counts.get) if total_detected > 0 else "None"
    top_emotion_count = emotion_counts.get(top_emotion, 0)

    # Weekly trends list
    weekly_trends = []
    for k in sorted(weekly_buckets.keys()):
        b = weekly_buckets[k]
        avg_comp = b["compound_sum"] / b["total"] if b["total"] > 0 else 0.0
        b_clean = {k2: v2 for k2, v2 in b.items() if k2 != "compound_sum"}
        b_clean["avg_compound"] = round(avg_comp, 3)
        weekly_trends.append(b_clean)

    # Monthly trends list
    monthly_trends = []
    for k in sorted(monthly_buckets.keys()):
        b = monthly_buckets[k]
        avg_comp = b["compound_sum"] / b["total"] if b["total"] > 0 else 0.0
        b_clean = {k2: v2 for k2, v2 in b.items() if k2 != "compound_sum"}
        b_clean["avg_compound"] = round(avg_comp, 3)
        monthly_trends.append(b_clean)

    return {
        "total_analyzed": total_detected,
        "emotion_distribution": emotion_counts,
        "emotion_percentages": percentages,
        "most_frequent_emotion": top_emotion,
        "most_frequent_count": top_emotion_count,
        "weekly_trends": weekly_trends,
        "monthly_trends": monthly_trends,
        "selected_timeframe": timeframe,
    }


def get_admin_recommendation_analytics(
    db: Session,
    start_date: str | None = None,
    end_date: str | None = None,
    status: str | None = None,
    search: str | None = None,
) -> dict:
    """Detailed analytics on recommendation generation, acceptance, popular activities, and categories."""
    start_dt = _parse_date_bound(start_date, end_of_day=False) if start_date else None
    end_dt = _parse_date_bound(end_date, end_of_day=True) if end_date else None

    rec_stmt = select(Recommendation)
    if start_dt:
        rec_stmt = rec_stmt.where(Recommendation.created_at >= start_dt)
    if end_dt:
        rec_stmt = rec_stmt.where(Recommendation.created_at <= end_dt)
    if search and search.strip():
        rec_stmt = rec_stmt.where(Recommendation.recommendation_text.ilike(f"%{search.strip()}%"))

    filtered_recs = list(db.scalars(rec_stmt))
    rec_ids = [r.id for r in filtered_recs]

    # Feedback responses count (optionally filtered by dates/rec_ids/status)
    fb_stmt = select(UserFeedback)
    if start_dt:
        fb_stmt = fb_stmt.where(UserFeedback.created_at >= start_dt)
    if end_dt:
        fb_stmt = fb_stmt.where(UserFeedback.created_at <= end_dt)
    if search and search.strip():
        fb_stmt = fb_stmt.where(UserFeedback.recommendation_id.in_(rec_ids)) if rec_ids else fb_stmt.where(UserFeedback.id == -1)

    fb_rows = list(db.scalars(fb_stmt))
    accepted = sum(1 for f in fb_rows if f.feedback_status == "accepted")
    rejected = sum(1 for f in fb_rows if f.feedback_status == "rejected")
    if status and status.lower() in ("accepted", "rejected"):
        norm = status.lower()
        accepted = accepted if norm == "accepted" else 0
        rejected = rejected if norm == "rejected" else 0

    total_generated = len(filtered_recs)
    total_feedback = accepted + rejected
    acceptance_rate = round((accepted / total_feedback * 100.0), 2) if total_feedback > 0 else 0.0
    rejection_rate = round((rejected / total_feedback * 100.0), 2) if total_feedback > 0 else 0.0

    # Top recommended activities
    top_act_map: dict[str, int] = {}
    for r in filtered_recs:
        top_act_map[r.recommendation_text] = top_act_map.get(r.recommendation_text, 0) + 1
    top_activities = [
        {"activity": text, "count": count}
        for text, count in sorted(top_act_map.items(), key=lambda x: x[1], reverse=True)[:10]
    ]

    # Most accepted categories (associated emotion of accepted recommendations)
    cat_stmt = (
        select(Recommendation.associated_emotion, func.count(UserFeedback.id))
        .join(UserFeedback, UserFeedback.recommendation_id == Recommendation.id)
        .where(UserFeedback.feedback_status == "accepted")
    )
    if start_dt:
        cat_stmt = cat_stmt.where(UserFeedback.created_at >= start_dt)
    if end_dt:
        cat_stmt = cat_stmt.where(UserFeedback.created_at <= end_dt)
    if search and search.strip():
        cat_stmt = cat_stmt.where(Recommendation.recommendation_text.ilike(f"%{search.strip()}%"))

    accepted_categories_rows = db.execute(
        cat_stmt.group_by(Recommendation.associated_emotion).order_by(desc(func.count(UserFeedback.id)))
    ).all()
    accepted_categories = [
        {"category": emotion, "accepted_count": count}
        for emotion, count in accepted_categories_rows
    ]

    # Usage trends over time (recommendations generated by date)
    trends_map = {}
    for r in filtered_recs:
        if r.created_at:
            d_key = r.created_at.strftime("%Y-%m-%d")
            trends_map[d_key] = trends_map.get(d_key, 0) + 1

    usage_trends = [{"date": k, "generated": v} for k, v in sorted(trends_map.items())]

    return {
        "total_generated": total_generated,
        "total_feedback": total_feedback,
        "accepted": accepted,
        "rejected": rejected,
        "acceptance_percentage": acceptance_rate,
        "rejection_percentage": rejection_rate,
        "top_activities": top_activities,
        "accepted_categories": accepted_categories,
        "usage_trends": usage_trends,
    }


def get_admin_feedback_analytics(
    db: Session,
    start_date: str | None = None,
    end_date: str | None = None,
    rejection_reason: str | None = None,
) -> dict:
    """Feedback analytics: rejection reasons counts, distributions, trends over time."""
    from backend.services.feedback import REJECTION_REASONS

    fb_stmt = select(UserFeedback)
    start_dt = _parse_date_bound(start_date, end_of_day=False) if start_date else None
    end_dt = _parse_date_bound(end_date, end_of_day=True) if end_date else None
    if start_dt:
        fb_stmt = fb_stmt.where(UserFeedback.created_at >= start_dt)
    if end_dt:
        fb_stmt = fb_stmt.where(UserFeedback.created_at <= end_dt)
    if rejection_reason and rejection_reason not in ("All", ""):
        fb_stmt = fb_stmt.where(UserFeedback.rejection_reason == rejection_reason)

    feedbacks = list(db.scalars(fb_stmt))

    accepted_count = 0
    rejected_count = 0
    reasons_breakdown = {reason: 0 for reason in REJECTION_REASONS}
    other_reasons_count = 0

    daily_feedback = {}

    for fb in feedbacks:
        if fb.feedback_status == "accepted":
            accepted_count += 1
        elif fb.feedback_status == "rejected":
            rejected_count += 1
            r = fb.rejection_reason
            if r in reasons_breakdown:
                reasons_breakdown[r] += 1
            elif r:
                reasons_breakdown["Other"] = reasons_breakdown.get("Other", 0) + 1
            else:
                reasons_breakdown["Other"] = reasons_breakdown.get("Other", 0) + 1

        if fb.created_at:
            d_key = fb.created_at.strftime("%Y-%m-%d")
            if d_key not in daily_feedback:
                daily_feedback[d_key] = {"date": d_key, "accepted": 0, "rejected": 0}
            if fb.feedback_status == "accepted":
                daily_feedback[d_key]["accepted"] += 1
            else:
                daily_feedback[d_key]["rejected"] += 1

    total_fb = accepted_count + rejected_count
    acceptance_rate = round((accepted_count / total_fb * 100.0), 2) if total_fb > 0 else 0.0

    # Calculate reason percentages
    reason_percentages = {
        r: round((c / rejected_count * 100.0), 2) if rejected_count > 0 else 0.0
        for r, c in reasons_breakdown.items()
    }

    most_common_reason = max(reasons_breakdown, key=reasons_breakdown.get) if rejected_count > 0 else "None"

    return {
        "total_feedback": total_fb,
        "accepted": accepted_count,
        "rejected": rejected_count,
        "acceptance_rate": acceptance_rate,
        "rejection_reasons": reasons_breakdown,
        "rejection_percentages": reason_percentages,
        "most_common_rejection_reason": most_common_reason,
        "feedback_trends": [daily_feedback[k] for k in sorted(daily_feedback.keys())],
    }


def get_admin_safety_analytics(
    db: Session,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict:
    """Privacy-conscious safety monitoring analytics. No raw text is ever returned."""
    stmt = select(Analysis.created_at, Analysis.compound, Analysis.emotion)
    if start_date:
        try:
            stmt = stmt.where(Analysis.created_at >= datetime.fromisoformat(start_date.replace("Z", "+00:00")))
        except Exception:
            pass
    if end_date:
        try:
            stmt = stmt.where(Analysis.created_at <= datetime.fromisoformat(end_date.replace("Z", "+00:00")))
        except Exception:
            pass

    analyses = list(db.execute(stmt).all())
    total_analyses = len(analyses)

    high_distress_count = 0
    mild_distress_count = 0
    calm_positive_count = 0

    weekly_alerts = {}

    for dt, compound, emotion in analyses:
        is_alert = False
        # Flag condition: severe negative compound (<= -0.6) or distress emotion with compound < -0.3
        if compound is not None and compound <= -0.6:
            is_alert = True
            high_distress_count += 1
        elif emotion in ("Sadness", "Fear", "Anger") and compound is not None and compound < -0.3:
            mild_distress_count += 1
        elif compound is not None and compound >= 0.05:
            calm_positive_count += 1

        if dt and is_alert:
            start_of_week = dt - timedelta(days=dt.weekday())
            w_key = start_of_week.strftime("%Y-%m-%d")
            w_label = f"Week of {start_of_week.strftime('%b %d')}"
            if w_key not in weekly_alerts:
                weekly_alerts[w_key] = {"date": w_key, "period": w_label, "alert_count": 0}
            weekly_alerts[w_key]["alert_count"] += 1

    alert_percentage = round((high_distress_count / total_analyses * 100.0), 2) if total_analyses > 0 else 0.0

    return {
        "total_analyzed_sessions": total_analyses,
        "safety_alerts_count": high_distress_count,
        "mild_distress_count": mild_distress_count,
        "calm_positive_count": calm_positive_count,
        "alert_percentage": alert_percentage,
        "safety_trends": [weekly_alerts[k] for k in sorted(weekly_alerts.keys())],
        "system_status": "NORMAL" if alert_percentage < 25.0 else "ELEVATED_ATTENTION",
        "disclaimer": "Safety monitoring tracks aggregate statistical emotion patterns. These indicators are supportive heuristics and do not constitute clinical psychological or psychiatric diagnoses.",
    }


def get_admin_audit_logs(
    db: Session,
    search: str | None = None,
    action: str | None = None,
    user_id: int | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict:
    """Retrieve audit trail records with search, filtering, and total count for pagination."""
    stmt = select(AuditTrail)
    count_stmt = select(func.count(AuditTrail.id))

    if search:
        s = f"%{search.strip()}%"
        cond = or_(AuditTrail.username.ilike(s), AuditTrail.action.ilike(s))
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    if action:
        stmt = stmt.where(AuditTrail.action == action)
        count_stmt = count_stmt.where(AuditTrail.action == action)
    if user_id:
        stmt = stmt.where(AuditTrail.user_id == user_id)
        count_stmt = count_stmt.where(AuditTrail.user_id == user_id)

    total = db.scalar(count_stmt) or 0
    stmt = stmt.order_by(AuditTrail.timestamp.desc(), AuditTrail.id.desc()).limit(limit).offset(offset)
    rows = list(db.scalars(stmt))

    results = []
    for row in rows:
        meta = None
        if row.metadata_json:
            try:
                meta = json.loads(row.metadata_json)
            except Exception:
                meta = row.metadata_json

        results.append({
            "audit_id": row.id,
            "id": row.id,
            "user_id": row.user_id,
            "username": row.username,
            "journal_id": row.journal_id,
            "report_id": row.report_id,
            "action": row.action,
            "metadata": meta,
            "timestamp": row.timestamp.isoformat(),
        })

    return results


def get_admin_system_config(db: Session) -> dict:
    """System configuration details, AI model info, and database status."""
    import sys
    from backend.auth.security import ALGORITHM, TOKEN_EXPIRE_MINUTES
    from backend.services.metrics import metrics_collector

    total_users = db.scalar(select(func.count(User.id))) or 0
    total_analyses = db.scalar(select(func.count(Analysis.id))) or 0
    total_recs = db.scalar(select(func.count(Recommendation.id))) or 0
    total_feedback = db.scalar(select(func.count(UserFeedback.id))) or 0
    total_audits = db.scalar(select(func.count(AuditTrail.id))) or 0

    return {
        "platform": {
            "name": "MoodMentor",
            "version": "3.0.0",
            "python_version": sys.version.split()[0],
            "environment": "Production / Verified Local",
            "server_start_time": metrics_collector.start_time,
        },
        "ai_engine": {
            "emotion_model": "Fine-Tuned DistilBERT (multi-label emotion classification)",
            "classes": ["Sadness", "Joy", "Love", "Anger", "Fear", "Surprise"],
            "model_format": "PyTorch safetensors",
            "sentiment_analyzer": "VADER (Valence Aware Dictionary and sEntiment Reasoner)",
            "clinical_diagnosis_active": False,
        },
        "database": {
            "engine": "PostgreSQL (SQLAlchemy ORM)",
            "status": "Connected & Operational",
            "counts": {
                "users": total_users,
                "analyses": total_analyses,
                "recommendations": total_recs,
                "feedback": total_feedback,
                "audit_trails": total_audits,
            },
        },
        "security": {
            "jwt_algorithm": ALGORITHM,
            "token_expiration_minutes": TOKEN_EXPIRE_MINUTES,
            "password_hashing": "bcrypt (salted)",
            "role_based_access": "Enabled (admin / user)",
        },
    }


def get_admin_system_report(db: Session) -> dict:
    """Aggregated platform report."""
    user_stats = get_admin_user_stats(db)
    analysis_stats = get_admin_analysis_stats(db)
    from backend.services.feedback import get_admin_feedback_summary_db
    feedback_stats = get_admin_feedback_summary_db(db)

    # Sentiment distribution across all analyses
    sentiment_rows = db.execute(
        select(Analysis.label, func.count(Analysis.id)).group_by(Analysis.label)
    ).all()
    sentiment_distribution = {label: count for label, count in sentiment_rows}

    # Emotion distribution across all analyses
    emotion_rows = db.execute(
        select(Analysis.emotion, func.count(Analysis.id))
        .where(Analysis.emotion.is_not(None))
        .group_by(Analysis.emotion)
    ).all()
    emotion_distribution = {emotion: count for emotion, count in emotion_rows}

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "users": user_stats,
        "analyses": analysis_stats,
        "feedback": feedback_stats,
        "sentiment_distribution": sentiment_distribution,
        "emotion_distribution": emotion_distribution,
    }
