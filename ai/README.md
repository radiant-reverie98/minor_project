# Bodhi conversation service

The authenticated application backend calls `POST /chat` on this private service.
Ordinary conversations and general academic questions do not retrieve faculty or
return recommendation cards. A faculty recommendation requires both an explicit
student request and semantic intent agreement. University policy questions use
PDF facts; faculty-information questions use allowlisted directory fields.
Appointment requests are resolved against active records in the application
backend and still require student confirmation through the appointment UI.

## Run locally

Keep the existing Python environments and credentials. If dependencies are
missing, install the AI requirements:

```sh
cd ai
python -m pip install -r requirements.txt
python -m uvicorn api:app --host 127.0.0.1 --port 8001
```

The AI service reads `GROQ_API_KEY` and optionally `GROQ_MODEL` from its environment.
The existing FAISS index is loaded lazily. To rebuild it, put the approved source
PDF and faculty JSON files in `ai/rag/knowledge_base` and run
`python rag/ingestion.py` from the AI directory.

Start both the updated backend and AI service together: the chat response now
includes a validated intent. Existing frontend routes and appointment APIs are
unchanged. Old, unclassified recommendation cards are hidden in the UI; stored
conversation history is not deleted.

## Secure deployment

- Bind the AI service to a private interface. For deployment with services on
  different hosts/containers, configure the same strong, random
  `AI_SERVICE_TOKEN` in both `backend/.env` and `ai/.env`, set
  `AI_SERVICE_URL` on the backend, and use TLS/private network access. Never put
  the token in the frontend environment.
- Without a token, the chat endpoint accepts loopback clients only; use the token
  even on loopback when running behind a reverse proxy. Do not expose the AI
  port publicly or rely on CORS for authentication.
- Only index approved student-facing documents. The existing FAISS pickle must
  come from a trusted build; Python pickle deserialization is unsafe for
  untrusted files. Do not commit confidential documents or indexes to a public
  repository.
- Student messages and recent history may be sent to the external LLM provider
  after filtering. Do not enter sensitive data; review provider privacy settings,
  application retention requirements and logs before production deployment.
- Prompt controls, input/output filtering, minimal response schemas and
  deterministic action gates reduce exposure but cannot guarantee that every
  adversarial prompt or sensitive datum will be detected. Evaluate on real
  traffic and review the corpus, access controls and deployment configuration.
  Public source code remains accessible independently of the chatbot.

## Regression tests

From the repository root, in an environment with FastAPI, python-dotenv and
httpx installed:

```sh
python -m unittest discover -s ai/tests -v
```

Tests use mock model/retrieval responses and do not require database or Groq
credentials. Run live smoke tests after deployment with greetings, academic
questions, explicit faculty requests, blocked requests and appointment selection.


## Academic agent update

The supervisor chooses bounded, allowlisted read-only specialist workflows.
The agent can combine faculty search, availability filtering, learning
planning, university retrieval and paper lookup when explicitly requested.
It has no appointment-writing tool: students submit a pending request via
the existing UI, and only the owning faculty account can approve or reject it.

### One-time setup (existing installations)

After pulling the updated code, use your existing backend virtual environment:

```sh
cd backend
python -m pip install -r requirements.txt
python setup_agent.py
```

The explicit setup creates only the new `student_agent_profiles` table if
missing. It does not reseed or change appointments, faculty, or availability.
Ordinary chat still works if the new table is absent; memory and personalized
opportunities remain disabled until setup. Restart the backend and AI services
together, and reload the frontend. Existing Groq and optional AI service token
settings are unchanged. The AI requirements already include pypdf and httpx.

### Feature guide

- **Scheduling:** ask "Find a professor for machine learning available tomorrow
  after 2 PM". Bodhi matches active faculty and checks their real unoccupied slots
  using IST. Today, tomorrow, weekdays, ISO dates, morning/afternoon/evening,
  and simple after/before/between/at times are supported. Exact times and
  matching dates are proposals, not reservations. The existing UI rechecks
  availability before a student submits a pending request.
- **Preferences:** open Academic tools, enable memory, and explicitly save
  interests, goals, projects and learning level. The same student's chats can
  use the preferences; delete them or disable memory at any time. Do not enter
  passwords, contact details or private records.
- **Roadmaps:** ask for a learning plan with milestones, e.g. "Create a 12-week
  roadmap for AI engineering and recommend a mentor who is available tomorrow."
- **Research:** explicitly ask for research papers or a literature review.
  The AI calls Crossref's public bibliographic search with the current search
  prompt only and displays DOI-linked metadata, not full papers or verified
  research findings. Network failure is handled without inventing references.
  Avoid including personal or confidential information in public paper queries.
- **Documents:** attach a PDF, TXT or Markdown file and ask a question. Maximum
  2 MB, PDF maximum 30 pages, up to 16,000 extracted characters. Scanned PDFs
  without text are not supported. Attachment content is temporary, not stored
  as an uploaded file; the question and answer are saved in chat as usual.
  The model provider receives filtered document text and may retain data under
  its own policies. Use only documents you are permitted to share. For public
  deployment, isolate document parsing and apply request size/rate limits.
- **Reminders:** Academic tools shows pending and confirmed appointments in the
  next seven days, refreshed every minute while the chat view is open.
  Students can opt into a university opportunity digest generated when opening
  the assistant. Dates depend on the actual knowledge base; no email, SMS,
  closed-browser push, or guaranteed background delivery is implemented.
- **Voice:** use Mic to dictate a message and Listen to hear a response.
  Dictation never sends a message automatically. Browser support and microphone
  permission vary; the browser may use its own external speech service.
- **Appointment changes:** ask to see your upcoming appointments, or for help
  rescheduling/cancelling. The agent only reads the authenticated student's
  upcoming appointment data and points them to existing manual controls.

This implementation uses a bounded supervisor/specialist workflow with the
existing inference model, not separate autonomous agents or LangGraph runtime.
No extra LLM credentials or background workers are needed.

### Tests

```sh
python -m unittest discover -s ai/tests -v
python -m unittest discover -s backend/tests -v
```

The academic agent tests mock the LLM, retrieval and Crossref, test document
filtering, preferences and scheduling constraints, and verify that restricted
requests do not invoke tools. Live TiDB, Groq, Crossref and browser smoke tests
require the configured application environment.

## Staff and department contact queries

Bodhi identifies direct role requests such as Training and Placement Officer,
Admissions Cell officer and HOD separately from academic recommendations.
It uses explicit name/role information in the approved indexed directory and
placement guide, not similarity or academic rank to guess a role. Names and
office locations are extracted without exposing personal email or phone data.
If no named officer is verified, Bodhi says so. A new office or department
request supersedes the previous conversation topic. No appointment is created.

A verified directory person is passed as structured, public identity metadata
to the authenticated backend. Follow-ups like "book a slot with her" use the
immediately preceding assistant turn, and are resolved against a unique active
faculty account before checking availability. An officer can be listed in the
university directory without having a bookable account; in that case, Bodhi
explains the limitation and gives the listed office if known. It never invents
an account, assigns a different faculty member or submits the appointment.
