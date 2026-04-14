# Debt Collection AI Agent System

> **Built with:** Antigravity AI Coding Assistant  
> Multi-agent backend using Hermes-style orchestration, ElevenLabs Conversational AI, Airtable, Apify, and OpenRouter LLM.

## 🎯 What It Does

An autonomous debt collection system that:
1. **Fetches debtor records** (name, phone, debt amount, due date, product, company) from Airtable
2. **Decides when to call** using holiday calendars (Apify), timezone awareness, and LLM reasoning
3. **Triggers voice calls** via ElevenLabs Conversational AI (with Telnyx integration ready)
4. **Handles WhatsApp chat** so debtors can discuss their debt on their own terms
5. **Learns and improves** through a closed learning loop that analyses call outcomes
6. **Refuses off-topic queries** — the agent is strictly guardrailed to debt collection only

## 🏗️ Architecture

```
┌──────────────────────────────────────────────────────────┐
│                    Airtable (Debtor DB)                   │
│         Name │ Phone │ DebtAmount │ DueDate │ Status      │
└──────────────────────┬───────────────────────────────────┘
                       │
                       ▼
┌──────────────────────────────────────────────────────────┐
│              Hermes Manager Agent (LLM)                  │
│         Orchestrates all sub-agents per cycle             │
│                                                          │
│  ┌─────────────┐  ┌─────────────┐  ┌──────────────────┐ │
│  │  Scheduler   │  │   Caller    │  │  Learning Agent  │ │
│  │   Agent      │  │   Agent     │  │  (Closed Loop)   │ │
│  │             │  │             │  │                  │ │
│  │ • Apify     │  │ • ElevenLabs│  │ • Analyse calls  │ │
│  │   holidays  │  │   voice bot │  │ • Best hours     │ │
│  │ • Timezone  │  │ • Simulate  │  │ • Persist memory │ │
│  │ • LLM logic │  │   or real   │  │ • Feed back      │ │
│  └─────────────┘  └─────────────┘  └──────────────────┘ │
└──────────────────────────────────────────────────────────┘
                       │
          ┌────────────┴────────────┐
          ▼                         ▼
   Outbound Call              WhatsApp Chat
   (Telnyx/Twilio)        (Meta Cloud API)
```

## 🔑 API Services Used

| Service | Purpose | Free Tier? |
|---------|---------|-----------|
| **OpenRouter** | LLM reasoning (Gemma 3 4B) | ✅ 50 req/day free |
| **Airtable** | Debtor database | ✅ Free tier |
| **ElevenLabs** | Conversational AI voice agent | ✅ Free tier |
| **Apify** | Public holiday calendar scraping | ✅ Free tier |
| **Meta Cloud API** | WhatsApp messaging (optional) | ✅ Free for testing |

## 🚀 Quick Start

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Configure Environment
```bash
cp .env.example .env
# Fill in your API keys (see "Getting API Keys" below)
```

### 3. Set Up Airtable
Create a base with a `Debtors` table with these columns:

| Column | Type |
|--------|------|
| Name | Single line text |
| Phone | Phone number |
| Email | Email |
| Debt Number | Number |
| Currency | Single line text |
| DueDate | Date |
| Product | Single line text |
| Company Name | Single line text |
| TimeZone | Single line text |
| CallStatus | Single line text |
| CallOutcome | Single line text |
| LastCalledAt | Single line text |
| CallAttempts | Number |
| Notes | Long text |
| WhatsAppThreadId | Single line text |

Then seed with demo data:
```bash
python scripts/seed_airtable.py
```

### 4. Configure ElevenLabs Agent
1. Go to [ElevenLabs](https://elevenlabs.io) → Conversational AI → Create Agent
2. Paste the system prompt from `elevenlabs/agent_system_prompt.txt`
3. Copy the Agent ID into `.env` as `ELEVENLABS_AGENT_ID`

### 5. Run
```bash
# Main orchestration loop (polls Airtable every 5 minutes)
python main.py

# WhatsApp webhook server (separate terminal, optional)
python whatsapp_server.py
```

## 📂 Project Structure

```
debt_collection_agent/
├── main.py                    # Entry point — Hermes manager polling loop
├── whatsapp_server.py         # FastAPI server for WhatsApp webhook
├── agents/
│   ├── manager_agent.py       # Top-level orchestrator (Hermes pattern)
│   ├── scheduler_agent.py     # When to call: holidays + timezone + LLM
│   ├── caller_agent.py        # Triggers ElevenLabs call, logs outcome
│   └── learning_agent.py      # Closed learning loop from call history
├── tools/
│   ├── airtable_tool.py       # Read/write debtor records
│   ├── apify_tool.py          # Fetch public holiday calendars
│   ├── elevenlabs_tool.py     # ElevenLabs Conversational AI integration
│   └── whatsapp_tool.py       # Meta WhatsApp Cloud API
├── models/
│   └── schemas.py             # Pydantic data models (DebtorRecord, etc.)
├── utils/
│   ├── logger.py              # structlog JSON logging
│   └── time_utils.py          # Timezone + call window helpers
├── elevenlabs/
│   └── agent_system_prompt.txt # Voice agent personality & guardrails
├── scripts/
│   ├── seed_airtable.py       # Populate demo debtor data
│   └── test_keys.py           # Diagnostic: verify all API keys
├── logs/
│   ├── agent.log              # Structured JSON execution log
│   ├── call_outcomes.jsonl    # Call records for learning agent
│   └── agent_memory.json      # Hermes persistent learning memory
├── .env.example
├── .gitignore
└── requirements.txt
```

## 🔄 How the Closed Learning Loop Works

```
Call Outcomes (JSONL)
        │
        ▼
Learning Agent analyses:
  • Best hours for successful calls
  • Best days of week
  • Average attempts to success
  • Outcome distribution
        │
        ▼
Persists to agent_memory.json
        │
        ▼
Manager Agent reads memory → adjusts priority & scheduling
```

The Learning Agent runs every 10 polling cycles. It:
1. Reads all call records from `logs/call_outcomes.jsonl`
2. Computes success rates by hour and day
3. Uses the LLM to generate actionable recommendations
4. Saves insights to `logs/agent_memory.json`
5. The Manager Agent picks up these insights on the next cycle

## 📋 Output Example — Successful Run

```json
{"count": 5, "event": "manager_debtors_fetched"}
{"record_id": "recO1Sn...", "name": "Anita Patel", "event": "manager_processing_debtor"}
{"tz": "Asia/Kolkata", "local_time": "18:14", "in_window": true, "event": "call_hours_check"}
{"country": "IN", "year": 2026, "count": 0, "event": "apify_holidays_loaded"}
{"conversation_id": "sim_recO1Sn...", "debtor": "Anita Patel", "event": "elevenlabs_simulated_call"}
{"record_id": "recO1Sn...", "outcome": "voicemail", "event": "caller_outcome_classified"}
{"record_id": "recO1Sn...", "status": "completed", "event": "airtable_update_status"}
{"record_id": "recO1Sn...", "outcome": "voicemail", "event": "manager_call_executed"}

// James Miller deferred — 8:44 AM in New York, outside call window
{"record_id": "rec6pDr...", "reason": "within_hours=False", "event": "manager_call_deferred"}
{"record_id": "rec6pDr...", "status": "scheduled", "event": "airtable_update_status"}

// US holidays loaded from Apify
{"country": "US", "year": 2026, "count": 14, "event": "apify_holidays_loaded"}

{"loop": 0, "calls_made": 4, "event": "manager_cycle_done"}
```

## 🔌 Telnyx Integration (Future)

The system is pre-wired for Telnyx. To enable real phone calls:
1. Connect Telnyx in ElevenLabs dashboard
2. Add the phone number ID to `.env`:
   ```
   ELEVENLABS_PHONE_NUMBER_ID=your_phone_number_id
   ```
3. The code will automatically switch from simulation to real calls

## 🛡️ Error Handling & Resilience

- **Retry decorators** (tenacity) on all API calls — 3 attempts with exponential backoff
- **Rule-based fallbacks** when LLM is unavailable (rate limited)
- **Graceful degradation** — Apify failure doesn't block calls, ElevenLabs failure triggers simulation
- **Structured JSON logging** via structlog for easy debugging and monitoring

## 📎 Submission Info

- **APIFY Token**: Provided in `.env`
- **ElevenLabs Agent Link**: https://elevenlabs.io/app/talk-to?agent_id=agent_1301kp5qxqcafvzvj1jc2pbvfn7h&branch_id=agtbrch_5601kp5qxt70fb28gjgkws377chv
- **Built with**: Antigravity AI Coding Assistant
