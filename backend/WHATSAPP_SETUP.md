# FacultyConnect WhatsApp development integration

This is a development-only WhatsApp recipient override. All **new** appointment
requests created while enabled are routed to your single verified test WhatsApp
number. It simulates faculty permission; **never enable this mode on a real
student/faculty deployment**. Use synthetic accounts and appointment data only.
Production faculty-specific number verification/consent and routing are not
implemented. Email is configured independently; see EMAIL_SETUP.md.

## 1. Backend .env

Use your existing database and AI settings. Add the following to **backend/.env**
(don't commit it). Copy values from Meta's API setup, not from GitHub.

```dotenv
WHATSAPP_APP_ID=
WHATSAPP_APP_SECRET=
WHATSAPP_ACCESS_TOKEN=
WHATSAPP_PHONE_NUMBER_ID=
WHATSAPP_BUSINESS_ACCOUNT_ID=
WHATSAPP_VERIFY_TOKEN=
WHATSAPP_DEVELOPMENT_MODE=true
WHATSAPP_TEST_RECIPIENT=+91XXXXXXXXXX
# Set to the Graph API version shown in your dashboard if different.
WHATSAPP_API_VERSION=v23.0
# Leave these empty initially for test-number testing:
WHATSAPP_REQUEST_TEMPLATE=
WHATSAPP_REMINDER_TEMPLATE=
WHATSAPP_TEMPLATE_LANGUAGE=en_US
```

The App ID is informational; the Business Account ID is used to check webhook
events if supplied. The Phone Number ID is the numeric identifier of the Meta
test number, not your own recipient number. The access token must have messaging
permission for the test sender. Temporary tokens expire; replace securely and
restart the worker. The verification token must match in both Meta and .env.

Before starting the worker, run `python whatsapp_protocol.py` from backend.
It reports missing/invalid variable names without revealing values, contacting
Meta, or connecting to the database.

## 2. Local setup

From project root, stop any old backend/AI processes, pull the changes. In the
existing backend virtual environment run from backend:

```powershell
python -m pip install -r requirements.txt
python setup_whatsapp.py
```

The script is additive: it creates four WhatsApp tables (workflows, contacts,
inbox, outbox) if missing, and does not change existing appointment enums,
slots, or rows. Run it against your development DB, not a production DB.
No existing appointment is automatically notified or backfilled.

Start each process in a separate terminal:

```powershell
# Terminal 1 — backend, from backend/
python -m uvicorn main:app --host 127.0.0.1 --port 8000 --no-access-log
# Terminal 2 — notification worker, from backend/
python whatsapp_worker.py
# Terminal 3 — AI, from ai/
python -m uvicorn api:app --host 127.0.0.1 --port 8001
# Terminal 4 — frontend, from client/
npm run dev
# Terminal 5 — public HTTPS webhook tunnel (ngrok must be installed/authenticated)
ngrok http 8000
```

Keep exactly one worker running. Use HTTPS. Restrict the externally exposed
tunnel to the webhook path if supported by your tunnel configuration; don't
expose the AI service or database. Disable tunnel request inspection/storage
and access logs when possible because verification GETs contain a token in
the query string. Do not publish the tunnel URL or logs with request data.

If your configured AI URL is different, the backend derives the AI extraction
endpoint by replacing its trailing /chat with /appointment-window. Restart the
AI service so the endpoint is available. Direct date/time queries also work
without the model.

## 3. Configure webhook

1. Open https://developers.facebook.com/apps/ and your app's WhatsApp use case.
2. Find Configuration/Webhooks. Set callback to the current ngrok HTTPS URL
   followed by /api/whatsapp/webhook.
3. Enter the exact value of WHATSAPP_VERIFY_TOKEN and click Verify and save.
4. Subscribe to the **messages** field for your test WhatsApp Business Account.
   Ensure the app is subscribed to that WABA if the dashboard requires it.
5. On your verified test recipient's phone, send **requests** to Meta's
   test sender number. You should get a reply from Bodhi. This also opens
   the 24-hour WhatsApp customer-service window and records that window in DB.
6. Create a new appointment as a test student. It should appear on the faculty
   dashboard immediately and the worker should send an interactive WhatsApp
   request. Both dashboards poll every 10 seconds when visible.

When the tunnel URL changes, update the callback in Meta. The worker and the
backend must stay online for inbound decisions and timely reminders.

## 4. Test workflow

- Tap Accept to confirm the original slot; tap Decline to reject it.
- Tap Propose new time. Include the request ID when typing a follow-up (e.g.
  `FC-42 tomorrow after 2 PM`) or use WhatsApp's quoted reply to that specific
  message. Ask for another day/time as needed. Existing available slots only.
- Bodhi offers up to three real alternatives. Tap a slot to explicitly propose
  it. A natural choice such as "Let's go with 3:30 PM" can be quoted back to
  the offered options; the agent asks you to confirm the exact selected slot.
- The student sees "New time proposed" in Meeting Center. Accept confirms
  the explicitly faculty-approved alternative; decline returns the original
  request to pending. Original slot remains held until acceptance/rejection/
  cancellation. Proposed alternatives are not held; availability and overlap
  are rechecked atomically when accepted. If taken, choose another time by
  declining the proposal and requesting new options.
- `requests` lists up to ten newest pending requests for the test number.
  `FC-42 show` gets current details; `FC-42 accept` / `reject` are explicit
  commands. Unscoped "accept" never decides an ambiguous request.
- Confirm an appointment in the future to queue its WhatsApp reminder, due ten
  minutes before the beginning in Asia/Kolkata time. If confirmed less than
  ten minutes before the start, the reminder is due immediately. Reminder is
  skipped if cancelled, completed, changed, or the meeting has already begun.
- Do not test on real personal or university records while using the shared
  recipient override.

## 5. Important WhatsApp template limitation

Meta requires an approved template to initiate messaging outside the 24-hour
customer-service window. With the test number and blank request template,
the worker sends Meta's generic pre-approved **hello_world** template as a
wake-up outside the window. It contains no appointment details or acceptance
authorization. Reply **requests** to receive the details, or message the test
number before creating an appointment to open the window.

For actual automatic detailed requests and reminders when the window is closed,
create/obtain approval for these Utility templates in WhatsApp Manager for your
sender WABA (test assets may restrict custom template creation). Set their exact
names in backend/.env and restart worker. Use positional variables in the order
below and language en_US (or set WHATSAPP_TEMPLATE_LANGUAGE accordingly).

**facultyconnect_request** body example:
```
Hello {{1}}, a student named {{2}} has requested a consultation about {{3}}.
Requested time: {{4}}. Reference: {{5}}.
Please respond using one of the options below.
```
Add these three **quick reply** buttons in order: Accept, Propose new time,
Decline. Configure realistic sample values when submitting for approval.

**facultyconnect_reminder** body example (no buttons):
```
Hello {{1}}, this is a reminder of your upcoming consultation with {{2}}
scheduled for {{3}}. Reference: {{4}}. Please prepare for your meeting.
```

Without an approved reminder template or an open service window, Meta cannot
deliver a detailed reminder; the worker defers and skips it when the meeting
starts. The generic template is never used as a misleading reminder. An approved
request template and reminder template may incur Meta messaging charges.
Email confirmations and reminders are handled separately when enabled; see EMAIL_SETUP.md.

## 6. Reliability and testing

Booking + durable outbound notification are one database transaction.
Verified inbound messages are deduplicated by provider message ID before
processing. Decision and reply queue commit together. Versioned buttons prevent
stale actions; current slot, faculty and student ownership are checked. The
AI extraction endpoint returns only a bounded calendar/time hint, not actions.
No AI tool can create or confirm a meeting. No raw model output is used as a
WhatsApp action. Notification scheduling stores UTC deadlines in DB.

The worker rechecks appointments before sending. Outbox status "sent" means Meta
accepted the API request, not device delivery. HTTP 429 is retried with backoff;
ambiguous network/server failures or interrupted sends are marked uncertain
rather than automatically duplicating messages. A failed/uncertain request
does not roll back the already created appointment; dashboard stays usable and
the faculty can send "requests" to see it. Provider delivery-status callbacks
are not persisted. No hard delivery-time guarantee, especially when the worker,
database, internet, token or approved template is unavailable.

To test locally without Meta or TiDB:
```powershell
# from project root, with respective dependencies installed
python -m unittest discover -s ai/tests -v
python -m unittest discover -s backend/tests -v
node --test client/tests/speechPlayback.test.mjs
```
The workflow integration tests inject an isolated SQLite database and never
import the production database module. They require SQLAlchemy. They cannot
prove TiDB-specific lock behavior; verify concurrency in a separate test DB.

## 7. Conversational WhatsApp experience

Send **requests** to see pending consultations. Tap **View FC-…** to open
a specific request, then **Propose new time**. You can continue normally:

- "I'm busy Tuesday. How about Wednesday afternoon?"
- "Let's go with 3."
- "Yes" (the agent repeats the specific proposal for confirmation).
- Tap **Send proposal** to submit the selected time to the student dashboard.

The student must accept the proposed time before it becomes confirmed.
The original request can be approved only by an explicit faculty decision.
Exact request-ID commands and quoted replies still work.

Conversation context is kept for 30 minutes in existing outbox records, scoped
to the authorized shared development recipient, request, and workflow revision.
A new competing request, stale revision, expired context or generic reply
requires choosing the request again. Inferred text cannot approve, decline or
submit a proposal; use the specific confirmation button. AI only interprets
calendar preferences, and displayed slots come from the database. Replies are
rendered from verified facts, not unrestricted model output.

No schema migration or new environment variables are needed. After pulling the
update, restart the AI API, backend API and WhatsApp worker. Meta's approved
business-initiated templates outside the customer service window are unchanged.
