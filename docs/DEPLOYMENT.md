# MoodMentor Deployment Guide

This guide covers configuring and deploying MoodMentor in a fresh Windows or Linux server environment.

---

## 1. Required Environment Variables

Create a `.env` file at the project root (based on `.env.example`). Never commit real secrets or credentials to version control.

| Variable | Required | Default | Description |
| :--- | :--- | :--- | :--- |
| `DATABASE_URL` | Yes (Backend) | — | PostgreSQL SQLAlchemy connection URL (`postgresql+psycopg2://user:password@host:5432/moodmentor`). |
| `SECRET_KEY` | Yes (Backend) | — | Cryptographic secret used to sign HS256 JWT tokens. Use at least 32 random bytes. |
| `MOODMENTOR_API_URL` | No | `http://127.0.0.1:8000` | Base URL the Streamlit frontend calls for REST API requests. |
| `MOODMENTOR_EMOTION_ENGINE` | No | `auto` | Set `auto` for DistilBERT inference (falls back to keyword if unavailable) or `keyword` for lightweight mode. |
| `MOODMENTOR_EMOTION_THRESHOLD` | No | `0.30` | Multi-label sigmoid probability threshold (`0.0` to `1.0`). |
| `MOODMENTOR_MODEL_DIR` | No | Auto-detected | Explicit filesystem path to the fine-tuned `moodmentor_emotion` DistilBERT folder. |

---

## 2. Database Setup & Non-Destructive Schema Initialization

1. Create a dedicated PostgreSQL role and database:
   ```sql
   CREATE DATABASE moodmentor;
   ```
2. On first FastAPI startup (or via `python -m backend.db.init_db`), `ensure_database_schema()` creates any missing tables and backfills new columns using idempotent `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` statements without dropping existing rows.
3. Verify schema health with:
   ```powershell
   python -c "from backend.db.database import engine; from sqlalchemy import inspect; print(inspect(engine).get_table_names())"
   ```

---

## 3. Running Production Services

Start FastAPI with Uvicorn workers bound appropriately:
```powershell
uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

Start Streamlit pointed at the FastAPI endpoint:
```powershell
$env:MOODMENTOR_API_URL="http://127.0.0.1:8000"
streamlit run frontend/app.py --server.port 8501 --server.address 0.0.0.0
```

---

## 4. Security Checklist

- Generate a unique `SECRET_KEY` per environment (`python -c "import secrets; print(secrets.token_hex(32))"`).
- Store `.env` outside version control (`.env` is listed in `.gitignore`).
- Provision administrator credentials exclusively via environment variables or interactive prompts (`backend/auth/init_admin.py`).
- Place FastAPI and Streamlit behind a TLS-terminating reverse proxy (e.g., Nginx/IIS/Caddy) in internet-facing deployments.
