# MoodMentor System Architecture

## 1. End-to-End Application Pipeline

```text
                          +---------------------------+
                          |     User / Admin Browser  |
                          |   (Streamlit Dual UI)     |
                          +-------------+-------------+
                                        | HTTP / REST + JWT
                                        v
+-------------------+     +---------------------------+
| MoodMentor CLI    |     |      FastAPI Backend      |
| (`moodmentor`)    |     |  - Auth (JWT + bcrypt)    |
+---------+---------+     |  - Performance Middleware |
          |               |  - RBAC (`user`/`admin`)  |
          v               +-------------+-------------+
+-----------------------------------------------------+
|           Core MoodMentor Python Package            |
|  1. Input Validation (`validation.py`)              |
|  2. Text Preprocessing (`preprocessing.py`, spaCy)  |
|  3. VADER Sentiment Engine (`sentiment.py`)         |
|  4. DistilBERT Multi-Label Classifier (`emotion_model.py`, 6 emotions)
|     + Keyword Sanity Baseline (`emotion.py`)        |
|  5. Curated Recommendation Engine (`recommendation.py`)
|  6. Report & PDF Builder (`report.py`, `pdf_export.py`)
+-------------------------+---------------------------+
                          | SQLAlchemy ORM
                          v
              +-----------------------+
              |  PostgreSQL Database  |
              |  - users              |
              |  - journal_entries    |
              |  - analyses (reports) |
              |  - recommendations    |
              |  - user_feedback      |
              |  - audit_trails       |
              +-----------------------+
```

---

## 2. Reusable Package & CLI Design

The `moodmentor` Python package (`moodmentor/__init__.py` and `moodmentor/cli.py`) wraps the core NLP, sentiment, emotion, recommendation, and report builders directly without coupling to PostgreSQL or FastAPI:

- **Decoupled Service Layer**: Database persistence functions inside `backend/services/recommendation.py` import SQLAlchemy models lazily so pure inference functions (`analyze_text`, `preprocess`, `analyze_sentiment`, `predict_emotion`, `get_recommendations`, `build_report`) run cleanly even without `.env` or a running database.
- **Model Locator (`get_model_dir`)**: Resolves DistilBERT weights via `MOODMENTOR_MODEL_DIR` first, then falls back cleanly to package-relative or current working directory paths.
- **Standalone CLI**: Invoking `moodmentor analyze --text "..."` executes the identical ML/NLP pipeline used by FastAPI `/analyze` and `/my/analyze`.
- **Independent UI & API**: Streamlit (`frontend/app.py`) remains strictly decoupled from the ML weights and talks exclusively to FastAPI over HTTP (`requests`).
