# 🎯 AI Job Hunter Agent

**Automated multi-agent system that discovers GenAI/ML engineering jobs daily, scores them against your profile, drafts personalized outreach, and reports to Google Sheets + Telegram.**

Built for **Bhavesh Kanoje** — AI Engineer specializing in GenAI, LLMs, RAG, Computer Vision, and Agentic AI.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        main.py (Orchestrator)                   │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  ┌──────────┐   ┌──────────┐   ┌──────────┐   ┌───────────┐   │
│  │  Agent 1  │──▶│  Agent 2  │──▶│  Agent 3  │──▶│  Agent 4   │  │
│  │  SCOUT    │   │  PARSER   │   │  MATCHER  │   │  ENRICHER  │  │
│  │          │   │          │   │ (Gemini   │   │ (Hunter.io)│  │
│  │ SerpAPI  │   │ Normalize │   │  3 Flash) │   │           │  │
│  │ Greenhouse│   │ Filter   │   │ Score 0-100│   │           │  │
│  │ Lever    │   │ Dedupe   │   │ Top 15    │   └─────┬─────┘  │
│  │ Ashby    │   │          │   │          │         │         │
│  │ RemoteOK │   └──────────┘   └──────────┘         ▼         │
│  └──────────┘                               ┌───────────┐     │
│                                              │  Agent 5   │     │
│                                              │  WRITER    │     │
│                                              │ (Gemini    │     │
│                                              │  3.1 Pro)  │     │
│                                              │           │     │
│                                              │ Cold email │     │
│                                              │ LinkedIn   │     │
│                                              │ Talk points│     │
│                                              └─────┬─────┘     │
│                                                    │           │
│                                              ┌─────▼─────┐     │
│                                              │  Agent 6   │     │
│                                              │  NOTIFIER  │     │
│                                              │           │     │
│                                              │ Sheets +   │     │
│                                              │ Telegram   │     │
│                                              └───────────┘     │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

## Pipeline Flow

| Step | Agent | Purpose | Tech |
|------|-------|---------|------|
| 1 | **Scout** | Discover 50+ raw jobs from 5+ sources | SerpAPI, Greenhouse/Lever/Ashby/RemoteOK APIs |
| 2 | **Parser** | Normalize, deduplicate, apply cheap filters | Pydantic validation |
| 3 | **Matcher** | Score each job 0-100 against profile | Gemini 3 Flash (free tier) |
| 4 | **Enricher** | Find HR/recruiter emails | Hunter.io (optional) |
| 5 | **Writer** | Draft cold emails + LinkedIn messages | Gemini 3.1 Pro (Vertex AI) |
| 6 | **Notifier** | Report to Google Sheets + Telegram | gspread, python-telegram-bot |

## Quick Start

```bash
# 1. Clone and install
cd bhaveshjobagent
pip install -r requirements.txt

# 2. Configure
cp .env.example .env
# Edit .env with your API keys (see SETUP.md for detailed instructions)

# 3. Run
python main.py

# 4. Dry run (no API credits spent)
python test_run.py
```

## Project Structure

```
bhaveshjobagent/
├── main.py                    # Orchestrator — runs all 6 agents
├── test_run.py                # Dry run with mocked LLM responses
├── requirements.txt           # Pinned dependencies
├── .env.example               # Template for API keys
├── README.md                  # This file
├── SETUP.md                   # Step-by-step setup guide
│
├── config/
│   ├── settings.py            # Loads .env, exposes typed settings
│   ├── resume_profile.json    # Full resume for LLM matching
│   └── target_companies.json  # 50 target companies + ATS slugs
│
├── agents/
│   ├── __init__.py
│   ├── scout.py               # Agent 1: Job discovery (async)
│   ├── parser.py              # Agent 2: Normalize + filter
│   ├── matcher.py             # Agent 3: LLM scoring (Gemini Flash)
│   ├── enricher.py            # Agent 4: Email enrichment
│   ├── writer.py              # Agent 5: Cold email drafting (Gemini Pro)
│   └── notifier.py            # Agent 6: Sheets + Telegram reporting
│
├── models/
│   ├── __init__.py
│   └── schemas.py             # Pydantic models for all data
│
├── utils/
│   ├── __init__.py
│   ├── llm.py                 # Gemini API helpers with retry logic
│   └── helpers.py             # Hashing, date utils, etc.
│
├── data/                      # Runtime data (gitignored)
│   ├── backup_*.json
│   └── feedback.json
│
├── logs/                      # Daily logs (gitignored)
│   └── daily_*.log
│
└── scripts/
    └── sync_feedback.py       # Reads Sheet "Status" → feedback.json
```

## Scheduling (Windows)

Use Windows Task Scheduler to run daily at 8:00 AM:

```
Program: python
Arguments: d:\bhaveshjobagent\main.py
Start in: d:\bhaveshjobagent
```

See **SETUP.md** for click-by-click Task Scheduler instructions.

## Learning Loop (v2 Hook)

The system reads `data/feedback.json` at the start of each run. When you mark jobs in Google Sheets as APPLIED/MAYBE/REJECTED, run `scripts/sync_feedback.py` to update the feedback file. The Matcher agent uses this feedback to calibrate future scoring.

## License

Private — built for personal use by Bhavesh Kanoje.
