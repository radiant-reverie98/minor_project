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
