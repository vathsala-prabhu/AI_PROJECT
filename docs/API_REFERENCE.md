# MoodMentor REST API Reference

Base URL (local development): `http://127.0.0.1:8000`  
Interactive Swagger UI: `http://127.0.0.1:8000/docs`

All authenticated routes require an HTTP header:
```http
Authorization: Bearer <access_token>
```

---

## 1. Health & System

### `GET /health`
- **Purpose**: Check backend service availability.
- **Auth Required**: None.
- **Example Response (`200 OK`)**:
  ```json
  { "status": "ok" }
  ```

---

## 2. Authentication & Profile

### `POST /register`
- **Purpose**: Register a new standard user (`role: "user"`, `account_status: "active"`).
- **Auth Required**: None.
- **Request Body**:
  ```json
  {
    "username": "jane_doe",
    "email": "jane@example.com",
    "password": "StrongPassword123!"
  }
  ```
- **Example Response (`201 Created`)**:
  ```json
  {
    "id": 12,
    "username": "jane_doe",
    "email": "jane@example.com",
    "role": "user",
    "account_status": "active"
  }
  ```
- **Errors**: `400 Bad Request` (duplicate username/email, weak password, invalid email).

### `POST /login`
- **Purpose**: Authenticate with username OR email and receive a JWT access token.
- **Auth Required**: None.
- **Request Body**:
  ```json
  {
    "username": "jane_doe",
    "password": "StrongPassword123!"
  }
  ```
- **Example Response (`200 OK`)**:
  ```json
  {
    "access_token": "eyJhbGciOiJIUzI1NiIs...",
    "token_type": "bearer",
    "user": {
      "id": 12,
      "username": "jane_doe",
      "email": "jane@example.com",
      "role": "user",
      "account_status": "active"
    }
  }
  ```
- **Errors**: `401 Unauthorized` (invalid credentials), `400 Bad Request` (empty input or deactivated account).

### `GET /me`
- **Purpose**: Retrieve current authenticated user's profile and metadata.
- **Auth Required**: Bearer Token (`user` or `admin`).
- **Errors**: `401 Unauthorized`, `403 Forbidden` (inactive account).

### `PUT /me/profile` / `PATCH /me/profile`
- **Purpose**: Update optional profile fields (`full_name`, `bio`, `journaling_goal`, `journaling_frequency`, `preferred_time`).
- **Auth Required**: Bearer Token (`user` or `admin`).

---

## 3. Sentiment, Emotion & Recommendation Endpoints

### `POST /analyze`
- **Purpose**: Stateless NLP analysis (preprocessing + VADER + DistilBERT + recommendations).
- **Auth Required**: None.
- **Request Body**:
  ```json
  { "text": "I am feeling happy and grateful today!" }
  ```
- **Example Response (`200 OK`)**:
  ```json
  {
    "original_text": "I am feeling happy and grateful today!",
    "word_count": 7,
    "char_count": 38,
    "sentiment": {
      "compound": 0.784,
      "positive": 0.659,
      "negative": 0.0,
      "neutral": 0.341,
      "label": "Positive"
    },
    "emotion": {
      "engine": "transformer",
      "label": "Joy",
      "detected": ["Joy"],
      "scores": { "Joy": 0.998, "Sadness": 0.002, "Love": 0.01, "Anger": 0.001, "Fear": 0.001, "Surprise": 0.001 }
    },
    "recommendations": [
      "Write down three things you are grateful for.",
      "Celebrate your achievements, big or small.",
      "Share your happiness with someone close."
    ]
  }
  ```
- **Errors**: `400 Bad Request` (empty/whitespace/oversized/non-alphabetic text), `422 Unprocessable Entity` (wrong type).

### `POST /analyze-file`
- **Purpose**: Stateless analysis for uploaded `.txt` or `.csv` files (multipart form-data).
- **Auth Required**: None.

### `POST /my/analyze`
- **Purpose**: Analyze text AND persist Journal Entry, Analysis Report, Recommendations, and Audit Trail in PostgreSQL.
- **Auth Required**: Bearer Token.
- **Example Response (`200 OK`)**: Same as `/analyze` plus `"saved_id"`, `"report_id"`, and `"persisted_recommendations"`.

### `POST /my/analyze-file`
- **Purpose**: Analyze uploaded `.txt` or `.csv` file and persist results under the authenticated user.
- **Auth Required**: Bearer Token.

### `POST /recommend`
- **Purpose**: Generate up to `count` curated wellness recommendations for given emotion(s).
- **Auth Required**: None.
- **Request Body**:
  ```json
  {
    "dominant_emotion": "Sadness",
    "detected_emotions": ["Sadness", "Fear"],
    "count": 3
  }
  ```
- **Example Response (`200 OK`)**:
  ```json
  {
    "dominant_emotion": "Sadness",
    "recommendations": [
      "Listen to your favourite uplifting music.",
      "Try a short 4-7-8 breathing exercise.",
      "Write down your thoughts in a journal."
    ]
  }
  ```

---

## 4. User History, Feedback & Personal Exports

### `GET /history` & `GET /my/history`
- **Purpose**: Retrieve the authenticated user's saved analysis history (supports search, filtering, and pagination).
- **Auth Required**: Bearer Token.
- **Query Params**: `limit` (1–200), `offset` (>=0), `search`, `emotion`, `sentiment`, `start_date`, `end_date`.

### `GET /my/overview`
- **Purpose**: User's aggregate sentiment breakdown and recent compound scores.
- **Auth Required**: Bearer Token.

### `GET /my/recommendations` & `GET /my/dashboard/recommendations`
- **Purpose**: Retrieve user's saved recommendations with feedback status (`accepted`, `rejected`, or pending).
- **Auth Required**: Bearer Token.
- **Query Params**: `limit`, `offset`, `search`, `emotion`, `status` (`accepted`/`rejected`/`pending`), `start_date`, `end_date`.

### `POST /my/feedback`
- **Purpose**: Persist acceptance or rejection feedback (with rejection reason & optional comment) in PostgreSQL.
- **Auth Required**: Bearer Token.
- **Request Body**:
  ```json
  {
    "feedback": "rejected",
    "recommendation_id": 14,
    "report_id": 5,
    "rejection_reason": "Not relevant to my situation",
    "rejection_comment": "Prefer indoor activities today"
  }
  ```
- **Errors**: `400 Bad Request` (invalid feedback value).

### User Dashboard Analytics & Personal Export Endpoints
- `GET /my/feedback/summary` — Personal accepted/rejected counts and acceptance rate.
- `GET /my/dashboard/emotion-summary` — Dominant emotion frequency stats.
- `GET /my/dashboard/emotion-distribution` — Emotion distribution percentages.
- `GET /my/dashboard/trends?timeframe=weekly|monthly` — Weekly or monthly progression.
- `GET /my/dashboard/journal-history` — Full journal + analysis history (supports `search`, `emotion`, `sentiment`, `start_date`, `end_date`, `limit`, `offset`).
- `GET /my/dashboard/feedback-summary` — Feedback analytics for user dashboard.
- `POST /my/export/report-pdf` — Generate PDF report bytes for an analysis JSON payload.
- `GET /my/export/history-pdf` — Download personal filtered journal & wellness history PDF.
- `GET /my/export/history-csv` — Download personal filtered analysis history CSV.

---

## 5. Administrator Endpoints (`role: "admin"` Required)

All `/admin/*` endpoints strictly require `role == "admin"` and return `403 Forbidden` for regular users or `401 Unauthorized` if unauthenticated. Never return private user journal text or secrets.

- `GET /admin/stats/users?active_days=30` — Registered, active, inactive, and admin counts.
- `GET /admin/stats/analyses` — Total analyses, recommendations, journals, and usage rate.
- `GET /admin/stats/recommendations` — Platform feedback acceptance rate & aggregated rejection reason counts.
- `GET /admin/performance` — Real ASGI instrumentation (total/success/failed requests, avg & P95 ms latency, status codes, per-endpoint breakdown since server start).
- `GET /admin/users` — Paginated user directory with `search`, `status`, `start_date`, `end_date`, `limit`, `offset`.
- `GET /admin/users/{user_id}/activity` — Safe user activity counters (no private text).
- `PATCH /admin/users/{user_id}/status` — Activate/deactivate an account (self-deactivation blocked with `400`).
- `GET /admin/audit-logs` — Immutable audit records (`search`, `action`, `user_id`, `limit`, `offset`).
- `GET /admin/analytics/overview-trends` — Cumulative registrations, daily/monthly analyses, emotion distribution, feedback comparison.
- `GET /admin/analytics/emotions` — Six-emotion breakdown, percentages, weekly/monthly trends (`start_date`, `end_date`, `timeframe`).
- `GET /admin/analytics/recommendations` — Top activities, accepted categories, usage trends (`status`, `search`, `start_date`, `end_date`).
- `GET /admin/analytics/feedback` — Rejection reason counts, percentages, and daily acceptance/rejection trends (`rejection_reason`, `start_date`, `end_date`).
- `GET /admin/analytics/safety` — Privacy-conscious high-distress ratio and weekly trends (`start_date`, `end_date`).
- `GET /admin/system/config` — Platform version, AI engines, PostgreSQL table counts, and security parameters.
- `GET /admin/reports` — Complete aggregated platform snapshot (JSON).
- `GET /admin/export/report-pdf` — Aggregated executive platform summary PDF.
