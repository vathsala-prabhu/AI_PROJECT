# MoodMentor Installation Guide (Windows PowerShell)

This guide walks through setting up MoodMentor from scratch in a clean Windows environment using PowerShell.

---

## Prerequisites

- **Python 3.10+** (tested on Python 3.13.0)
- **PostgreSQL 14+** running locally on port `5432` (with a database named `moodmentor`)
- **Git** (if cloning from a repository)

---

## Step 1: Clone or Open the Repository

```powershell
cd C:\
git clone <YOUR_REPOSITORY_URL> MoodMentor
cd C:\MoodMentor
```

---

## Step 2: Create and Activate a Virtual Environment

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
```

---

## Step 3: Install Python Dependencies & NLP Models

```powershell
pip install -r requirements.txt
python -m spacy download en_core_web_sm
python -c "import nltk; nltk.download('vader_lexicon')"
```

---

## Step 4: Configure Environment Variables

Copy `.env.example` to `.env` and fill in your local PostgreSQL password and a strong JWT secret key:

```powershell
Copy-Item .env.example .env
notepad .env
```

Example `.env` contents (never commit `.env` to Git):
```ini
DATABASE_URL=postgresql+psycopg2://postgres:YOUR_POSTGRES_PASSWORD@localhost:5432/moodmentor
SECRET_KEY=generate-a-long-random-hex-secret
MOODMENTOR_API_URL=http://127.0.0.1:8000
MOODMENTOR_EMOTION_ENGINE=auto
MOODMENTOR_EMOTION_THRESHOLD=0.30
```

---

## Step 5: Configure PostgreSQL and Initialize Tables

1. Ensure the `moodmentor` database exists in PostgreSQL:
   ```powershell
   psql -U postgres -c "CREATE DATABASE moodmentor;"
   ```
2. Initialize tables safely (and migrate any missing columns non-destructively):
   ```powershell
   python -m backend.db.init_db
   ```
3. (Optional) Provision the administrator account using environment variables:
   ```powershell
   $env:MOODMENTOR_ADMIN_EMAIL="admin@gmail.com"
   $env:MOODMENTOR_ADMIN_PASSWORD="YOUR_SECURE_ADMIN_PASSWORD"
   python -m backend.auth.init_admin
   ```

---

## Step 6: Configure the Fine-Tuned DistilBERT Emotion Model

Model weights are stored locally (not downloaded automatically by `pip install`). Ensure the fine-tuned model folder exists at:

```text
C:\MoodMentor\backend\models\moodmentor_emotion\
├── config.json
├── model.safetensors
├── tokenizer.json
└── tokenizer_config.json
```

If storing weights in another folder, point MoodMentor to them:
```powershell
$env:MOODMENTOR_MODEL_DIR="D:\path\to\moodmentor_emotion"
```

---

## Step 7: Install the MoodMentor Python Package & CLI

Standard install:
```powershell
pip install .
```
Or editable development install:
```powershell
pip install -e .
```

Verify the CLI works:
```powershell
moodmentor --version
moodmentor analyze --text "I am feeling happy today"
```

---

## Step 8: Run the Application

Open two PowerShell terminals inside `C:\MoodMentor` with the virtual environment activated:

**Terminal 1 — FastAPI Backend:**
```powershell
$env:PYTHONPATH="C:\MoodMentor"
.\venv\Scripts\uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

**Terminal 2 — Streamlit Frontend:**
```powershell
$env:PYTHONPATH="C:\MoodMentor"
.\venv\Scripts\streamlit run frontend/app.py
```

Access the application:
- **Web Dashboard**: `http://localhost:8501`
- **API Swagger Docs**: `http://127.0.0.1:8000/docs`
