# Appointment Scheduling Multi-Agent AI

Multi-agent AI system for scheduling appointments. Two LangGraph agents (Orchestrator + Matching/Scheduling) coordinate via structured message passing, with live inter-agent logs streamed to the UI.

## Stack
- **Backend**: FastAPI + Python 3.11
- **Agents**: LangGraph + Gemini 1.5 Flash
- **Database**: PostgreSQL + SQLAlchemy (async)
- **Frontend**: Gradio
- **Integrations**: Google Calendar API, Gmail API, Slack webhooks

## Project Structure

```
appointment_ai/
├── app/
│   ├── agents/          # LangGraph agents (orchestrator, matching+scheduling)
│   ├── api/             # FastAPI routers (auth, chat, slots, audit)
│   ├── core/            # Config, security, dependencies
│   ├── db/              # Models, session
│   └── services/        # Email, calendar, slack
├── gradio_ui/           # Gradio frontend
├── scripts/             # seed.py and utilities
└── tests/
```

## Setup

### 1. Prerequisites
- Python 3.11+
- PostgreSQL running locally
- Google Cloud project with Calendar API + Gmail API enabled

### 2. Create a virtual environment
```bash
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Configure environment
```bash
cp .env.example .env
# Edit .env with your values:
# - DATABASE_URL (your postgres credentials)
# - GOOGLE_API_KEY (from Google AI Studio for Gemini)
# - GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET (from Google Cloud Console)
# - GMAIL_SENDER_EMAIL
```

### 4. Set up PostgreSQL
```bash
# Create the database
psql -U postgres -c "CREATE DATABASE appointment_ai;"
```

### 5. Seed demo data
```bash
python scripts/seed.py
```
This creates 7 demo users, 3 appointment configurations, and ~200 availability slots.

### 6. Run the backend
```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 7. Test auth flow (no frontend needed yet)
```bash
# Request OTP (check server logs for the code)
curl -X POST http://localhost:8000/auth/request-otp \
  -H "Content-Type: application/json" \
  -d '{"email": "orchestrator@demo.com"}'

# Verify OTP and get token
curl -X POST http://localhost:8000/auth/verify-otp \
  -H "Content-Type: application/json" \
  -d '{"email": "orchestrator@demo.com", "code": "123456"}'
```

API docs: http://localhost:8000/docs

## Google Cloud Setup (Day 1 — do this first)

1. Go to https://console.cloud.google.com
2. Create a new project: "appointment-ai-demo"
3. Enable APIs:
   - Google Calendar API
   - Gmail API
4. Create OAuth 2.0 credentials (type: Web application)
   - Add redirect URI: `http://localhost:8000/auth/google/callback`
5. Download `credentials.json` to project root
6. Add Client ID and Secret to `.env`
7. Set OAuth consent screen to "Testing" mode
8. Add your Gmail as a test user

## Demo Accounts (after seed)
| Email | Role | Notes |
|---|---|---|
| orchestrator@demo.com | Orchestrator | Full system access |
| dr.sharma@hospital.demo | Provider | Orthopedics doctor |
| dr.mehta@hospital.demo | Provider | Cardiology doctor |
| anand@techcorp.demo | Provider | Python/SQL interviewer |
| room.101@techcorp.demo | Provider | Conference room (capacity 6) |
| ravi.patient@demo.com | Seeker | Patient (manual slot selection) |
| meera.candidate@demo.com | Seeker | Candidate (auto-approve ON) |

Login: request OTP → check server console → verify OTP → use JWT token.

## Development Notes
- In `ENVIRONMENT=development`, OTP codes print to the server console instead of sending email.
- Google Calendar integration uses mock slots from the DB until OAuth tokens are configured.
- Inter-agent messages are logged to `audit_log` table and streamed via `/audit/stream` (SSE).