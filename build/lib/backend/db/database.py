"""Database engine, session helper, and safe schema migrations."""
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from backend.config import DATABASE_URL

if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL is not set. Create a .env file (see .env.example)."
    )


class Base(DeclarativeBase):
    pass


engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def ensure_database_schema() -> None:
    """Create new tables and backfill missing columns and rows safely without data loss."""
    import backend.db.models  # ensure models are registered with Base.metadata
    Base.metadata.create_all(bind=engine)
    inspector = inspect(engine)

    # 1. Backfill users table columns
    if inspector.has_table("users"):
        user_columns = {column["name"] for column in inspector.get_columns("users")}
        with engine.begin() as conn:
            if "role" not in user_columns:
                conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS role VARCHAR(20) DEFAULT 'user'"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_users_role ON users (role)"))
            if "account_status" not in user_columns:
                conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS account_status VARCHAR(20) DEFAULT 'active'"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_users_account_status ON users (account_status)"))
            if "last_login_at" not in user_columns:
                conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS last_login_at TIMESTAMP WITH TIME ZONE"))

    # 2. Backfill analyses table columns
    if inspector.has_table("analyses"):
        analyses_columns = {column["name"] for column in inspector.get_columns("analyses")}
        with engine.begin() as conn:
            if "emotion" not in analyses_columns:
                conn.execute(text("ALTER TABLE analyses ADD COLUMN IF NOT EXISTS emotion VARCHAR(20)"))
            if "predicted_emotions" not in analyses_columns:
                conn.execute(text("ALTER TABLE analyses ADD COLUMN IF NOT EXISTS predicted_emotions TEXT"))
            if "report_data" not in analyses_columns:
                conn.execute(text("ALTER TABLE analyses ADD COLUMN IF NOT EXISTS report_data TEXT"))

    # 3. Backfill journal_entries from existing analyses if journal_entries is currently empty
    if inspector.has_table("journal_entries") and inspector.has_table("analyses"):
        with engine.begin() as conn:
            result = conn.execute(text("SELECT COUNT(*) FROM journal_entries")).scalar()
            analyses_count = conn.execute(text("SELECT COUNT(*) FROM analyses")).scalar()
            if (result == 0 or result is None) and analyses_count > 0:
                conn.execute(text("""
                    INSERT INTO journal_entries (user_id, journal_text, source, report_id, created_at)
                    SELECT user_id, input_text, source, id, created_at
                    FROM analyses
                """))

    # 4. Backfill user_feedback table columns (rejection reason & comment)
    if inspector.has_table("user_feedback"):
        feedback_columns = {column["name"] for column in inspector.get_columns("user_feedback")}
        with engine.begin() as conn:
            if "rejection_reason" not in feedback_columns:
                conn.execute(text("ALTER TABLE user_feedback ADD COLUMN IF NOT EXISTS rejection_reason VARCHAR(100)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_user_feedback_rejection_reason ON user_feedback (rejection_reason)"))
            if "rejection_comment" not in feedback_columns:
                conn.execute(text("ALTER TABLE user_feedback ADD COLUMN IF NOT EXISTS rejection_comment TEXT"))


ensure_database_schema()

# Shows in the backend terminal which database is really being used
print(f"[MoodMentor] Database: {engine.url.render_as_string(hide_password=True)}")


def get_db():
    """FastAPI dependency: one database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
