# FacultyConnect email notifications

Email is a transactional notification channel, separate from the AI and WhatsApp.
On final faculty approval (or student acceptance of a faculty-proposed
alternative), the backend queues a confirmation and a reminder separately for
student and faculty. No email is sent when a request is pending, rejected or an
alternative is proposed but not accepted.

## 1. Configure a development sender

Use a dedicated development mailbox, not a personal password. For Gmail, enable
2-Step Verification and, if your account supports it, generate an App Password:
https://myaccount.google.com/apppasswords

Append the following to **backend/.env** (do not put it in the AI .env or commit it):

```dotenv
EMAIL_DELIVERY_MODE=test
EMAIL_SMTP_HOST=smtp.gmail.com
EMAIL_SMTP_PORT=587
EMAIL_SMTP_SECURITY=starttls
EMAIL_SMTP_USERNAME=your_sender@gmail.com
EMAIL_SMTP_PASSWORD=your_16_character_app_password_without_spaces
EMAIL_FROM_ADDRESS=your_sender@gmail.com
EMAIL_FROM_NAME=FacultyConnect
EMAIL_TEST_RECIPIENT=your_verified_test_inbox@gmail.com

# Optional: separate test inboxes (otherwise both use EMAIL_TEST_RECIPIENT).
# EMAIL_TEST_STUDENT=student_test_inbox@gmail.com
# EMAIL_TEST_FACULTY=faculty_test_inbox@gmail.com
```

Use SMTP port 465 and security `ssl` if your provider supports implicit TLS.
For a different provider, use its documented credentials, hostname and TLS
settings. Do not use unencrypted SMTP. The configured From address must be
permitted by your provider. Gmail account restrictions can prevent App Passwords;
use another authorized SMTP provider if necessary.

Modes:
- `disabled` (default): no email jobs are created; no SMTP credentials needed.
- `test`: all role-specific messages go only to the explicitly configured test
  inbox(es), with a [TEST] subject and intended role label. Never use real
  student or faculty data in shared development mode.
- `live`: messages go to the active student/faculty account email addresses;
  reserved placeholder domains are skipped. Only enable after verifying
  account addresses, consent and production privacy/security. Live mode is blocked while the shared development WhatsApp
  impersonation feature is enabled.

Never share the actual SMTP password, even in screenshots or logs.

## 2. Run once, before enabling approvals

Use your existing backend virtual environment (no additional pip dependency).
This schema change is additive and creates only the email outbox table.
Run against the development database you intend to use.

```powershell
cd C:\Users\HP\minor_project\backend
python email_protocol.py
python setup_email.py
```

The first command checks configuration format without contacting SMTP or TiDB.
The second creates the table and therefore connects to your configured DB.

Restart the backend API and WhatsApp worker so they read the email delivery mode.
Keep one independent email worker running in a separate terminal:

```powershell
cd C:\Users\HP\minor_project\backend
python email_worker.py
```

The AI, frontend and ngrok configuration are unchanged. SMTP is independent of
ngrok and Meta, and email does not require WhatsApp to be enabled.

## 3. Verify

1. Submit a new test appointment. No email should arrive yet.
2. Approve from the faculty dashboard or WhatsApp. The worker queues two
   confirmation emails and two reminders. In shared test mode, both confirmations
   arrive in the same test inbox (or optionally two separate inboxes).
3. Check that the subject, appointment reference, participant and India time
   match. Both plain-text and HTML content are included, without personal emails,
   phone numbers, credentials or private appointment topics in the body.
4. For a proposed alternative, no confirmation email is sent until the student
   accepts. Reminders use the accepted slot, not the original.
5. At 10 minutes before the meeting the worker sends both reminder emails and
   the existing WhatsApp worker handles the faculty WhatsApp reminder. If the
   appointment is approved less than ten minutes before its start, the email
   reminder is due immediately.
6. Cancel before the reminder is sent and the job is skipped.

A successful worker log looks like:
`Email notification 1 accepted by SMTP (confirmation)`

SMTP acceptance is not a guarantee of final inbox delivery. The queue is
persistent and uses unique keys, safe retries for temporary refusals, and
an uncertain state for ambiguous sends (to avoid blindly duplicating emails).
Cancelled/changed/started appointments are rechecked at dispatch time. A send
already accepted by SMTP cannot be recalled. Actual arrival can vary with
worker polling, provider delays and downtime. No historical appointments are
automatically backfilled. If the delivery mode is changed, jobs from the
previous mode are skipped rather than redirected to a different audience.

## 4. Offline tests

```powershell
# from the project root
python -m unittest discover -s backend/tests -v
python -m unittest discover -s ai/tests -v
```

SMTP is mocked. The workflow integration tests use isolated in-memory SQLite
with an injected database module; they require SQLAlchemy and never connect to TiDB.

## 5. HTTPS transport (Brevo), if SMTP authentication fails

You can use the same durable queue without SMTP. Create a Brevo account,
register and verify your sender, and generate an API key that permits sending
transactional emails. Follow the provider's sender/domain requirements;
free-mail sender domains cannot be authenticated as your own domain. The
provider may substitute a sending domain or require a domain you control.

In `backend/.env` set:

```dotenv
EMAIL_DELIVERY_MODE=test
EMAIL_TRANSPORT=brevo
EMAIL_BREVO_API_KEY=your_brevo_api_key
EMAIL_FROM_ADDRESS=your_verified_sender_address
EMAIL_FROM_NAME=FacultyConnect
EMAIL_TEST_RECIPIENT=your_test_inbox@gmail.com
```

Existing SMTP variables are ignored in Brevo mode. Default transport remains
`smtp` for existing installations. Brevo sends through its fixed HTTPS API
endpoint using the existing httpx dependency; no additional tables or
dependencies are required. Stop the old worker, pull the update, validate with
`python email_protocol.py`, then restart `python email_worker.py`.
HTTP 201 with a message ID means the provider accepted the message, not that
it has arrived in the inbox. Temporary connection failures and rate limits
are retried; ambiguous HTTP outcomes are not blindly retried.

### Recover previously failed SMTP notifications

While the worker is stopped, optionally inspect specific notification IDs
from its logs. For example:

```powershell
python retry_email.py 1 2
python retry_email.py 1 2 --apply
```

The first command is a dry run; the second requeues only eligible IDs.
This is restricted to definite pre-transmission SMTP failures, same delivery
mode, active recipients, and still-confirmed future appointments. Sent,
uncertain, cancelled, changed or past jobs are never requeued. The script
does not send any email; restart the worker to dispatch eligible jobs.
