"""FastAPI app: exposes the MoodMentor sentiment, emotion, and recommendation pipeline over HTTP."""
import time
from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from backend.auth.dependencies import get_current_user, require_admin
from backend.auth.profile import update_profile
from backend.auth.security import create_access_token
from backend.auth.service import authenticate_user, register_user

from backend.db.crud import (
    get_admin_analysis_stats,
    get_admin_audit_logs,
    get_admin_emotion_analytics,
    get_admin_feedback_analytics,
    get_admin_overview_trends,
    get_admin_recommendation_analytics,
    get_admin_safety_analytics,
    get_admin_system_config,
    get_admin_system_report,
    get_admin_user_activity,
    get_admin_user_stats,
    get_admin_users_list,
    get_user_emotion_distribution,
    get_user_emotion_summary,
    get_user_emotion_trends,
    get_user_journal_history_db,
    list_analyses,
    overview_stats,
    save_analysis,
    save_csv_rows,
    update_user_status_db,
)
from backend.db.database import get_db
from backend.db.models import User

from backend.schemas import (
    AnalyzeRequest,
    FeedbackRequest,
    LoginRequest,
    ProfileUpdate,
    RecommendRequest,
    RegisterRequest,
    UserStatusUpdate,
)

from backend.services.feedback import (
    get_admin_feedback_summary_db,
    get_user_feedback_summary_db,
    save_user_feedback_db,
    submit_feedback,
)
from backend.services.file_parser import (
    ALLOWED_EXTENSIONS,
    MAX_FILE_BYTES,
    decode_bytes,
    get_extension,
    parse_csv,
)
from backend.services.metrics import metrics_collector
from backend.services.recommendation import (
    get_recommendations,
    get_user_recommendations,
)
from backend.services.report import build_csv_report, build_report
from backend.services.validation import ValidationError


app = FastAPI(
    title="MoodMentor API",
    description=(
        "AI-powered sentiment analysis, six-class emotion detection "
        "(DistilBERT + VADER), curated recommendations, role-based access, and dual dashboards."
    ),
    version="0.3.0",
)


@app.middleware("http")
async def performance_middleware(request: Request, call_next):
    """Record request duration and error statistics for real API performance analytics."""
    start_time = time.perf_counter()
    status_code = 500
    endpoint_path = request.url.path
    try:
        response = await call_next(request)
        status_code = response.status_code
        duration_ms = (time.perf_counter() - start_time) * 1000.0
        metrics_collector.record_request(duration_ms, status_code, endpoint=endpoint_path)
        response.headers["X-Response-Time-Ms"] = f"{duration_ms:.2f}"
        return response
    except Exception as exc:
        duration_ms = (time.perf_counter() - start_time) * 1000.0
        metrics_collector.record_request(duration_ms, status_code, endpoint=endpoint_path)
        raise exc


def user_dict(user: User) -> dict:
    """Safe user representation to send to client."""
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "role": user.role,
        "account_status": user.account_status,
        "full_name": user.full_name,
        "bio": user.bio,
        "journaling_goal": user.journaling_goal,
        "journaling_frequency": user.journaling_frequency,
        "preferred_time": user.preferred_time,
        "created_at": user.created_at.isoformat() if user.created_at else None,
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
    }


def add_recommendations(report: dict) -> dict:
    """Add emotion-based recommendations to an analysis report."""
    emotion_data = report.get("emotion", {})
    dominant_emotion = emotion_data.get("label", "Mixed / unclear")
    detected_emotions = emotion_data.get("detected", [dominant_emotion])

    recommendations = get_recommendations(
        dominant_emotion=dominant_emotion,
        detected_emotions=detected_emotions,
        count=3,
    )
    report["recommendations"] = recommendations
    return report


# ---------- Core Endpoints ----------

@app.get("/")
def root():
    return {
        "message": "MoodMentor API is running. See /docs for the API specification."
    }


@app.get("/health")
def health():
    """Simple check that the server is running."""
    return {"status": "ok"}


# ---------- Authentication APIs ----------

@app.post("/register", status_code=201)
def register(
    request: RegisterRequest,
    db: Session = Depends(get_db),
):
    """Create a new user account with role='user'."""
    try:
        user = register_user(
            db,
            request.username,
            request.email,
            request.password,
        )
    except ValidationError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        )

    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "role": user.role,
        "account_status": user.account_status,
    }


@app.post("/login")
def login(
    request: LoginRequest,
    db: Session = Depends(get_db),
):
    """Check credentials, update last_login_at, and return an access token."""
    try:
        user = authenticate_user(
            db,
            request.username,
            request.password,
        )
    except ValidationError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        )

    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid username or password.",
        )

    return {
        "access_token": create_access_token(user.id),
        "token_type": "bearer",
        "user": user_dict(user),
    }


@app.get("/me")
def me(
    current_user: User = Depends(get_current_user),
):
    """Return the logged-in user's account and profile."""
    return user_dict(current_user)


@app.put("/me/profile")
@app.patch("/me/profile")
def edit_profile(
    request: ProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update the logged-in user's profile fields."""
    try:
        user = update_profile(
            db,
            current_user,
            request.model_dump(),
        )
    except ValidationError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        )

    return user_dict(user)


# ---------- Analysis APIs ----------

@app.post("/analyze")
def analyze(request: AnalyzeRequest):
    """Analyze pasted text and return sentiment, emotions and curated recommendations."""
    try:
        report = build_report(request.text)
        return add_recommendations(report)
    except ValidationError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        )


@app.post("/analyze-file")
async def analyze_file(
    file: UploadFile = File(...),
    column: str | None = Form(None),
):
    """Analyze an uploaded .txt or .csv file."""
    extension = get_extension(file.filename)
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file type. Please upload a .txt or .csv file.",
        )

    data = await file.read(MAX_FILE_BYTES + 1)
    try:
        content = decode_bytes(data)
        if extension == ".txt":
            report = build_report(content)
            report = add_recommendations(report)
            return {
                "filename": file.filename,
                "file_type": "txt",
                "report": report,
            }

        rows, column_used = parse_csv(content, column)
        return {
            "filename": file.filename,
            "file_type": "csv",
            **build_csv_report(rows, column_used),
        }
    except ValidationError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        )


@app.post("/my/analyze")
def analyze_and_save(
    request: AnalyzeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Analyze text, persist journal entry, analysis, recommendations, and audit event."""
    try:
        report = build_report(request.text)
        report = add_recommendations(report)
    except ValidationError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        )

    row = save_analysis(
        db,
        current_user.id,
        report,
    )
    report["saved_id"] = row.id
    report["report_id"] = row.id

    return report


@app.post("/my/analyze-file")
async def analyze_file_and_save(
    file: UploadFile = File(...),
    column: str | None = Form(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Analyze an uploaded file and save the result to user history."""
    result = await analyze_file(
        file=file,
        column=column,
    )

    if result["file_type"] == "txt":
        save_analysis(
            db,
            current_user.id,
            result["report"],
            source="txt",
        )
        result["saved_entries"] = 1
    else:
        result["saved_entries"] = save_csv_rows(
            db,
            current_user.id,
            result["results"],
        )

    return result


# ---------- Recommendation APIs ----------

@app.post("/recommend")
def recommend_endpoint(request: RecommendRequest):
    """Generate wellness recommendations based on dominant and detected emotions."""
    recs = get_recommendations(
        dominant_emotion=request.dominant_emotion,
        detected_emotions=request.detected_emotions,
        count=request.count,
    )
    return {
        "dominant_emotion": request.dominant_emotion,
        "recommendations": recs,
    }


@app.get("/my/recommendations")
def my_recommendations(
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve the logged-in user's previously generated recommendations."""
    return get_user_recommendations(db, current_user.id, limit=limit)


# ---------- History APIs ----------

@app.get("/my/history")
@app.get("/history")
def history(
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return the logged-in user's saved analyses, newest first."""
    return [
        {
            "id": row.id,
            "report_id": row.id,
            "source": row.source,
            "text": row.input_text[:200],
            "label": row.label,
            "emotion": row.emotion,
            "compound": row.compound,
            "positive": row.positive,
            "negative": row.negative,
            "neutral": row.neutral,
            "created_at": row.created_at.isoformat(),
        }
        for row in list_analyses(db, current_user.id, limit=limit)
    ]


@app.get("/my/overview")
def overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return high-level dashboard statistics for the logged-in user."""
    return overview_stats(db, current_user.id)


# ---------- Feedback APIs ----------

@app.post("/my/feedback")
def save_feedback(
    request: FeedbackRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Save recommendation feedback ('accepted' or 'rejected') in PostgreSQL."""
    result = save_user_feedback_db(
        db=db,
        user_id=current_user.id,
        feedback_status_str=request.feedback,
        recommendation_id=request.recommendation_id,
        report_id=request.report_id,
        emotion=request.emotion,
        recommendation_text=request.recommendation,
        rejection_reason=request.rejection_reason,
        rejection_comment=request.rejection_comment,
    )

    if "error" in result:
        raise HTTPException(
            status_code=400,
            detail=result["error"],
        )

    return result


@app.get("/my/feedback/summary")
def user_feedback_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return feedback statistics for the authenticated user."""
    return get_user_feedback_summary_db(db, current_user.id)


# ---------- Dedicated User Dashboard APIs ----------

@app.get("/my/dashboard/emotion-summary")
def user_dashboard_emotion_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """User Dashboard Section A: Dominant predicted emotion summary."""
    return get_user_emotion_summary(db, current_user.id)


@app.get("/my/dashboard/emotion-distribution")
def user_dashboard_emotion_distribution(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """User Dashboard Section B: Percentage distribution of predicted emotions."""
    return get_user_emotion_distribution(db, current_user.id)


@app.get("/my/dashboard/trends")
def user_dashboard_trends(
    timeframe: str = Query("weekly", pattern="^(weekly|monthly)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """User Dashboard Section C: Weekly or monthly emotion trends."""
    return get_user_emotion_trends(db, current_user.id, timeframe=timeframe)


@app.get("/my/dashboard/journal-history")
def user_dashboard_journal_history(
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """User Dashboard Section D: Journal entries and analysis results."""
    return get_user_journal_history_db(db, current_user.id, limit=limit)


@app.get("/my/dashboard/recommendations")
def user_dashboard_recommendations(
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """User Dashboard Section E: Recommendation history."""
    return get_user_recommendations(db, current_user.id, limit=limit)


@app.get("/my/dashboard/feedback-summary")
def user_dashboard_feedback(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """User Dashboard Section F: Feedback statistics."""
    return get_user_feedback_summary_db(db, current_user.id)


# ---------- Admin Dashboard APIs (Role Protected) ----------

@app.get("/admin/stats/users")
def admin_user_stats(
    active_days: int = Query(30, ge=1, le=365),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Admin Dashboard Section A: User statistics."""
    return get_admin_user_stats(db, active_days=active_days)


@app.get("/admin/stats/analyses")
def admin_analysis_stats(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Admin Dashboard Section B: Analysis and recommendation statistics."""
    return get_admin_analysis_stats(db)


@app.get("/admin/stats/recommendations")
def admin_recommendation_analytics(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Admin Dashboard Section C: Recommendation analytics (acceptance rate)."""
    return get_admin_feedback_summary_db(db)


@app.get("/admin/performance")
def admin_api_performance(
    admin: User = Depends(require_admin),
):
    """Admin Dashboard Section D: Real instrumented API performance and latency."""
    return metrics_collector.get_summary()


@app.get("/admin/users")
def admin_users_list(
    search: str | None = Query(None),
    status: str | None = Query(None),
    start_date: str | None = Query(None),
    end_date: str | None = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Admin Dashboard: User management list with search, status and date filters."""
    return get_admin_users_list(
        db,
        search=search,
        status=status,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
        offset=offset,
    )


@app.get("/admin/users/{user_id}/activity")
def admin_user_activity(
    user_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Admin Dashboard: Safe summary of a user's activity (counts only, no private text)."""
    try:
        return get_admin_user_activity(db, user_id=user_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.patch("/admin/users/{user_id}/status")
def admin_update_user_status(
    user_id: int,
    request: UserStatusUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Admin Dashboard: Activate or deactivate a user account."""
    try:
        return update_user_status_db(
            db=db,
            user_id=user_id,
            account_status=request.account_status,
            admin_user=admin,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        )


@app.get("/admin/audit-logs")
def admin_audit_logs(
    search: str | None = Query(None),
    action: str | None = Query(None),
    user_id: int | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Admin Dashboard: Audit trails with filtering and search."""
    return get_admin_audit_logs(
        db=db,
        search=search,
        action=action,
        user_id=user_id,
        limit=limit,
        offset=offset,
    )


@app.get("/admin/analytics/overview-trends")
def admin_overview_trends(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Admin Dashboard: Overview charts data (registration trends, activity, emotion distribution)."""
    return get_admin_overview_trends(db)


@app.get("/admin/analytics/emotions")
def admin_emotion_analytics(
    start_date: str | None = Query(None),
    end_date: str | None = Query(None),
    timeframe: str = Query("weekly", pattern="^(weekly|monthly)$"),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Admin Dashboard: Emotion distribution, top emotions, and weekly/monthly trends."""
    return get_admin_emotion_analytics(
        db=db,
        start_date=start_date,
        end_date=end_date,
        timeframe=timeframe,
    )


@app.get("/admin/analytics/recommendations")
def admin_recommendation_analytics_endpoint(
    start_date: str | None = Query(None),
    end_date: str | None = Query(None),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Admin Dashboard: Recommendation generation, acceptance rates, top activities and categories."""
    return get_admin_recommendation_analytics(
        db=db,
        start_date=start_date,
        end_date=end_date,
    )


@app.get("/admin/analytics/feedback")
def admin_feedback_analytics_endpoint(
    start_date: str | None = Query(None),
    end_date: str | None = Query(None),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Admin Dashboard: Aggregated rejection reasons, distributions, and trends."""
    return get_admin_feedback_analytics(
        db=db,
        start_date=start_date,
        end_date=end_date,
    )


@app.get("/admin/analytics/safety")
def admin_safety_analytics_endpoint(
    start_date: str | None = Query(None),
    end_date: str | None = Query(None),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Admin Dashboard: Privacy-conscious safety monitoring (high-distress trends, alerts)."""
    return get_admin_safety_analytics(
        db=db,
        start_date=start_date,
        end_date=end_date,
    )


@app.get("/admin/system/config")
def admin_system_config_endpoint(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Admin Dashboard: System configuration, AI models, database health, security settings."""
    return get_admin_system_config(db)


@app.get("/admin/reports")
def admin_system_reports(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Admin Dashboard: Aggregated system reports."""
    return get_admin_system_report(db)
