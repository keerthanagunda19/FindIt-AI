# The Lost & Found Detective (FindIt.AI)

An AI-powered Lost & Found platform that autonomously understands item reports, matches lost and found items across **images, descriptions, timestamps, and GPS locations**, verifies true ownership via hidden-detail questions, and coordinates safe recovery handovers.

---

## 1. Architecture Diagram

```mermaid
flowchart LR
    U[Next.js Frontend<br/>React + Tailwind] -->|REST + JWT| API[FastAPI Backend]
    API --> AUTH[JWT Auth & PII Redaction]
    API --> STORE[Image Storage + EXIF Strip + Privacy Blur]
    API --> AGENT[Autonomous Detective Agent]
    AGENT --> TOOLS[Agent Tool Registry]
    TOOLS --> AI[Claude Vision / Local Fallback]
    TOOLS --> EMB[Text 384-d & Image 128-d Embeddings]
    TOOLS --> MATCH[Multi-Modal Matching Engine]
    TOOLS --> VERIFY[Ownership Verification & Fraud Check]
    TOOLS --> NOTIF[In-App / Email / SMS Stub]
    API --> DB[(PostgreSQL + pgvector)]
    AGENT --> DB
```

## 2. Autonomous Agent Workflow

```mermaid
flowchart TD
    A[New Lost or Found Report] --> B[extract_item_attributes<br/>Public JSON + Private hidden_details]
    B --> C[Generate Text & Image Embeddings]
    C --> D[search_candidates<br/>Bi-directional Lost <-> Found]
    D --> E[compute_match_score<br/>Image + Text + Attrs + Time + GPS]
    E -->|Score >= Threshold| F[Create Match & Pre-generate<br/>3-5 Verification Questions]
    E -->|Score < Threshold| G[Log No Match Above Threshold]
    F --> H[send_notification to Owner & Finder]
    F -->|Borderline 55-64| I[escalate_to_human Admin Review]
    H --> J[Claimant Answers Questions]
    J --> K[evaluate_answers + Fraud Detection]
    K -->|Passed| L[Verified -> Anonymized Chat -> Safe Handover -> Closed]
    K -->|Flagged / Max Retries| I
```

Every tool invocation and decision is persisted in `audit_log` with reasoning and confidence.

---

## 3. Quick Start (Docker Compose)

1. Copy environment variables:
   ```bash
   cp .env.example .env
   ```
   *(Optional: set `ANTHROPIC_API_KEY` for Claude Vision extraction & LLM verification; deterministic local fallbacks work out of the box with zero API keys.)*

2. Launch PostgreSQL (`pgvector`), FastAPI backend, and Next.js frontend:
   ```bash
   docker compose up --build
   ```
   - **Frontend**: http://localhost:3000
   - **Backend API & Swagger Docs**: http://localhost:8000/docs

3. Seed 32 realistic lost/found pairs & evaluate Precision@3:
   ```bash
   docker compose exec backend python -m scripts.seed
   ```
   Demo accounts created by the seed script:
   - **Owner**: `alice@campus.edu` / `password123`
   - **Finder**: `bob@campus.edu` / `password123`
   - **Admin**: `admin@findit.ai` / `admin123`

4. Run the end-to-end recovery demo (`lost wallet -> found wallet -> match -> verify -> handover`):
   ```bash
   docker compose exec backend python -m scripts.demo
   ```

5. Run unit tests:
   ```bash
   docker compose exec backend pytest -v
   ```

---

## 4. Environment Variables

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://findit:findit_secret@localhost:5432/findit_db` | Async SQLAlchemy DB URL |
| `JWT_SECRET` | `dev-secret-change-in-production-32chars` | JWT signing secret |
| `ANTHROPIC_API_KEY` | *(empty)* | Optional Claude Vision API key |
| `CLAUDE_MODEL` | `claude-3-5-sonnet-20241022` | Claude model for vision & verification |
| `MATCH_WEIGHT_IMAGE` | `0.25` | Weight for visual embedding similarity |
| `MATCH_WEIGHT_TEXT` | `0.30` | Weight for text embedding similarity |
| `MATCH_WEIGHT_ATTRIBUTE` | `0.20` | Weight for category/brand/color agreement |
| `MATCH_WEIGHT_TIME` | `0.10` | Weight for temporal plausibility |
| `MATCH_WEIGHT_LOCATION` | `0.15` | Weight for Haversine GPS proximity |
| `MATCH_THRESHOLD_SCORE` | `55.0` | Minimum 0–100 score to create a match |
| `RETENTION_DAYS` | `90` | Auto-archive window for old reports |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | Backend URL used by Next.js |

---

## 5. Key API Endpoints

- `POST /auth/register`, `POST /auth/login`, `GET /auth/me`
- `POST /items/lost`, `POST /items/found`, `GET /items`, `GET /items/{id}`, `GET /items/{id}/matches`
- `POST /matches/{id}/verify/start`, `POST /matches/{id}/verify/answer`
- `POST /matches/{id}/handover`, `GET /matches/{id}/handover`, `POST /matches/{id}/complete`
- `GET /notifications`, `POST /notifications/{id}/read`
- `GET /messages/{match_id}`, `POST /messages`
- `GET /admin/analytics`, `GET /admin/matches`, `POST /admin/matches/{id}/override`, `GET /admin/audit-logs`

---

## 6. Security, Privacy & Safety

- **Hidden Details Isolation**: `hidden_details` (serial numbers, IDs, pocket contents, lock-screen wallpapers) are stripped from public `ItemPublic` responses and verification questions.
- **Image Privacy**: EXIF metadata is stripped on upload; IDs/passports and user-flagged uploads have sensitive regions blurred via Pillow before saving.
- **Anonymized Chat**: Emails and phone numbers are automatically redacted (`[EMAIL HIDDEN UNTIL CONSENT]`, `[PHONE HIDDEN UNTIL CONSENT]`) until both parties consent during handover scheduling.
- **Anti-Fraud & Rate Limiting**: Limits verification claims per hour, caps retries (`MAX_VERIFICATION_ATTEMPTS=3`), detects vague answers and multi-claimant disputes, and escalates flagged cases to human staff.
- **Data Retention**: Every item tracks `retention_expires_at` (90 days default) and can be auto-archived via `/admin/archive-expired`.

---

## 7. Matching Evaluation (Precision@3)

Running `python -m scripts.seed` inserts 32 realistic lost/found pairs (phones, wallets, keys, bags, laptops, IDs, electronics, accessories) across 5 campus/transit locations and evaluates **Precision@3** (whether the true matching found item ranks in the top 3 candidates for each lost item) using `compute_match_score`.
