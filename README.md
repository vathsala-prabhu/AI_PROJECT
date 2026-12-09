# MoodMentor 💙

**AI-Powered Sentiment Analysis, Multi-Label Emotion Detection, Personalized Wellness Recommendations & Dual Dashboards**

MoodMentor is a full-stack Python wellness reflection and emotional intelligence platform combining **VADER** sentiment analysis, a **fine-tuned DistilBERT** multi-label emotion classifier, a curated wellness recommendation engine, **FastAPI** REST services, **PostgreSQL** persistence, an interactive **Streamlit** dual-role UI, and an installable **Python package + CLI**.

> **Non-Clinical Wellness Notice:** MoodMentor is designed strictly for personal reflection, journaling awareness, and non-clinical wellness guidance. It does **not** diagnose, treat, cure, or prevent any medical or mental health condition.

---

## 1. Project Introduction & Problem Statement

Many people struggle to track how daily events affect their emotional well-being over time, while existing mood logs either capture raw numbers without context or rely on paid third-party AI APIs that raise privacy concerns. MoodMentor solves this locally and privately by analyzing personal journal entries with an on-premise NLP/ML pipeline and mapping detected emotional profiles to optional, constructive wellness recommendations.

---

## 2. Project Objectives

1. Perform accurate sentiment polarity scoring (VADER) alongside six-class emotion classification (**Sadness**, **Joy**, **Love**, **Anger**, **Fear**, **Surprise**) using fine-tuned DistilBERT.
2. Provide personalized, deduplicated, non-clinical wellness recommendations with interactive user feedback (acceptance & structured rejection reasons).
3. Maintain persistent user histories, recommendations, feedback, and tamper-evident audit trails in PostgreSQL.
4. Deliver clean role-separated Streamlit dashboards (`PERSONAL SPACE` for regular users; `ADMIN SPACE` for administrators) without exposing private user journal entries to admins.
5. Package core analysis capabilities as an installable Python package (`pip install .`) with a standalone CLI (`moodmentor`).

---

## 3. Key Features

- **Hybrid Local NLP Pipeline**: spaCy preprocessing + VADER negation-aware sentiment + Fine-tuned DistilBERT (`max_length=128`, sigmoid multi-label classification) + keyword baseline fallback.
- **Curated Recommendation Engine**: Maps dominant & secondary detected emotions to up to 3 non-clinical activities without duplicates.
- **Interactive Feedback Loop**:
  - *Accept*: Immediate PostgreSQL persistence + subtle celebratory mascot toast popup.
  - *Reject*: Interactive feedback card capturing reason (*Not relevant*, *Not useful*, *Already tried*, *Difficult to follow*, *Not comfortable*, *Other*) + optional comments.
- **Dual Role-Based Dashboards (Streamlit)**:
  - **Regular User (`PERSONAL SPACE`)**: User Dashboard, Analyze Text (typed, `.txt`, `.csv`), My Journal (search, date/emotion/sentiment filters, pagination, CSV & PDF export), My Profile.
  - **Administrator (`ADMIN SPACE`)**: Overview, User Management, Emotion Analytics, Recommendation Analytics, Feedback Analysis, API Performance, Safety Monitoring, Audit Logs, Reports (CSV/JSON/PDF), Settings.
- **Installable Package & CLI**: Use `moodmentor analyze --text "..."` directly from the terminal.

---

## 4. Technology Stack

| Layer | Technology |
| :--- | :--- |
| **Language** | Python 3.10+ (verified on 3.13.0) |
| **NLP & ML** | Fine-tuned DistilBERT (`transformers`, `torch`), VADER (`nltk`), `spaCy` (`en_core_web_sm`) |
| **Backend API** | FastAPI, Uvicorn, Pydantic v2, Custom Performance Middleware |
| **Database** | PostgreSQL, SQLAlchemy 2.x ORM, `psycopg2-binary` |
| **Security & Auth** | JWT (`PyJWT`, HS256), Salted `bcrypt` password hashing, Role-Based Access Control |
| **Frontend** | Streamlit, Pandas, Vega-Lite charts |
| **Exports & Packaging** | `fpdf2` (PDF generation), CSV exports, `pyproject.toml` (`setuptools`) |
| **Testing** | `pytest`, FastAPI `TestClient` |

---

## 5. System Architecture

```text
Input Text ─▶ Validation & Preprocessing (spaCy) ─▶ VADER Sentiment + DistilBERT (6 Emotions)
                                                               │
                                                               ▼
Streamlit Dual UI ◀── REST API + JWT + RBAC (FastAPI) ◀── Curated Recommendation Engine
       │                                                       │
       ▼                                                       ▼
  PDF / CSV Exports                                    PostgreSQL Database
                                                       (Users, Journals, Reports,
                                                        Recommendations, Feedback, Audit)
```

For full architectural diagrams and CLI/package integration details, see [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## 6. Project Folder Structure

```text
C:\MoodMentor\
├── pyproject.toml                  # Python package configuration & CLI entry point
├── requirements.txt                # Pip dependencies
├── .env.example                    # Template environment variables
├── README.md                       # Complete project documentation
├── moodmentor\                     # Installable Python package & CLI
│   ├── __init__.py                 # Reusable NLP, recommendation & report API
│   └── cli.py                      # `moodmentor` CLI command handler
├── backend\
│   ├── main.py                     # FastAPI REST endpoints & middleware
│   ├── config.py                   # `.env` settings loader
│   ├── schemas.py                  # Pydantic request/response models
│   ├── auth\                       # JWT, bcrypt, role dependencies & admin provisioner
│   ├── db\                         # SQLAlchemy models, PostgreSQL engine, migrations, CRUD, audit
│   ├── models\moodmentor_emotion\  # Fine-tuned DistilBERT weights (`model.safetensors`)
│   └── services\                   # Preprocessing, VADER, DistilBERT, recommendations, PDF export, metrics
├── frontend\
│   ├── app.py                      # Streamlit dual dashboards (PERSONAL SPACE & ADMIN SPACE)
│   └── styles.py                   # Custom CSS styling & toast mascot UI
├── benchmarks\
│   ├── benchmark_500.py            # Real 500-entry inference benchmark script
│   └── sample_500_entries.csv      # 500-entry test dataset
├── reports\                        # Generated benchmark logs, test reports, PDF/CSV samples
├── docs\                           # Detailed Installation, API Reference, Architecture & Deployment docs
└── tests\                          # Automated unit, integration & E2E test suites
```

---

## 7. Quick Installation & Setup (Windows PowerShell)

For detailed instructions, see [`docs/INSTALLATION.md`](docs/INSTALLATION.md).

```powershell
# 1. Create and activate virtual environment
python -m venv venv
.\venv\Scripts\Activate.ps1

# 2. Install dependencies & NLP assets
pip install -r requirements.txt
python -m spacy download en_core_web_sm
python -c "import nltk; nltk.download('vader_lexicon')"

# 3. Configure environment
Copy-Item .env.example .env
# Edit .env with your PostgreSQL DATABASE_URL and strong SECRET_KEY

# 4. Initialize database tables
python -m backend.db.init_db

# 5. Install MoodMentor Python package & CLI
pip install .
```

### Model Configuration
`pip install .` does not bundle or download large binary weights over PyPI. Ensure the fine-tuned DistilBERT weights exist at `backend/models/moodmentor_emotion/` (`config.json`, `model.safetensors`, `tokenizer.json`, `tokenizer_config.json`), or set:
```powershell
$env:MOODMENTOR_MODEL_DIR="C:\MoodMentor\backend\models\moodmentor_emotion"
```

---

## 8. Running the Application

### Start the FastAPI Backend
```powershell
cd C:\MoodMentor
$env:PYTHONPATH="C:\MoodMentor"
.\venv\Scripts\uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

### Start the Streamlit Frontend
```powershell
cd C:\MoodMentor
$env:PYTHONPATH="C:\MoodMentor"
.\venv\Scripts\streamlit run frontend/app.py
```

Open **`http://localhost:8501`** in your browser and **`http://127.0.0.1:8000/docs`** for Swagger API docs.

---

## 9. CLI Usage Examples

Analyze text directly from PowerShell using the installed `moodmentor` command:

```powershell
moodmentor analyze --text "I am feeling happy today"
```

Additional CLI options:
```powershell
# Output full JSON report
moodmentor analyze --text "Feeling worried about exams" --json

# Analyze a text file
moodmentor analyze --file sample_positive.txt

# Force lightweight keyword engine
moodmentor analyze --text "I am grateful" --engine keyword

# Show CLI version
moodmentor --version
```

---

## 10. Automated Testing & 500-Entry Benchmark

### Run Automated Tests
```powershell
$env:PYTHONPATH="C:\MoodMentor"
.\venv\Scripts\pytest tests/ -v
```
See [`reports/test_report.md`](reports/test_report.md) for the complete test matrix.

### Run the 500-Entry Performance Benchmark
```powershell
$env:PYTHONPATH="C:\MoodMentor"
.\venv\Scripts\python benchmarks/benchmark_500.py
```
Measured target result (`< 120s` for 500 entries):
- **Processing Time**: `22.978 s` (`27.447 s` including cold model load)
- **Throughput**: `21.76 entries/sec` (`45.96 ms/entry` avg, `0` failed entries)

See [`reports/benchmark_report.md`](reports/benchmark_report.md) and [`reports/benchmark_500.log`](reports/benchmark_500.log).

---

## 11. Documentation & Handoff Index

- **Installation Guide**: [`docs/INSTALLATION.md`](docs/INSTALLATION.md)
- **REST API Reference**: [`docs/API_REFERENCE.md`](docs/API_REFERENCE.md)
- **Architecture Documentation**: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
- **Deployment Guide**: [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md)
- **Known Limitations**: [`docs/KNOWN_LIMITATIONS.md`](docs/KNOWN_LIMITATIONS.md)
- **Test Report**: [`reports/test_report.md`](reports/test_report.md)
- **Benchmark Report**: [`reports/benchmark_report.md`](reports/benchmark_report.md)
