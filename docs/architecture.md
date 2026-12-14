# Architecture

How VoiceMitra is put together, and why. To run it, see [development.md](development.md).

## The parts

| Part | Where | What it does |
|---|---|---|
| Agent core | [`core/`](../core) | Runs a conversation: the turn loop, tools, dialogue policy, guardrails, and the voice pipeline. Knows nothing about medicine. |
| Medicine agent | [`domains/med_adherence/`](../domains/med_adherence) | The prompts, dialogue steps, tools, red-flag rules and safety rules for a medicine call. |
| API | [`backend/`](../backend) | FastAPI. JSON and WebSockets only: records, sign-in and access, starting calls, dose timers, alerts, push. |
| Website | [`web/`](../web) | Next.js. The patient app (installable, English and Hindi), the family page and the staff screens. |
| Phone apps | [`mobile/`](../mobile) | Native Android and iPhone apps, so a call rings like a normal phone call. |

The agent code never imports LiveKit, Sarvam or Pipecat. It talks to a small
[`Transport`](../core/transport/base.py) interface that takes and gives text, and the transport turns audio into text
and back. A typed chat, a browser call and a phone-app call therefore run exactly the same agent.

## What happens in a call

```mermaid
sequenceDiagram
  participant S as Dose timer, staff or patient
  participant A as API + agent
  participant P as Patient
  participant F as Family
  S->>A: start a call
  A->>P: ring the phone (Android push or open app)
  P->>A: answer: joins a LiveKit room
  loop each turn
    P->>A: speech → text (Sarvam)
    A->>A: policy step, LLM, tool calls, guardrails
    A->>P: text → speech (Sarvam)
  end
  A->>A: save doses, symptoms and the transcript
  A-->>F: alert, if the patient is unwell or never answered
```

If nobody joins within two minutes, the call ends. At dose time VoiceMitra tries once more after five minutes, then tells
the family contact that the patient couldn't be reached.

## Keeping the agent safe and predictable

The language model writes the sentences, but it doesn't decide the rules.

- **Dialogue policy** ([`policy.py`](../core/agent/policy.py), [`policy_states.py`](../domains/med_adherence/policy_states.py)).
  A call is a small state machine: medicines, then how the patient feels, then goodbye. Each step allows only certain
  tools, so the agent can't skip ahead.
- **Tools with checked arguments** ([`tools.py`](../domains/med_adherence/tools.py)). Anything saved goes through a typed
  tool. Symptoms are stored as fields (what, where, how bad, how long), not as free text.
- **Guardrails** ([`guardrails.py`](../domains/med_adherence/guardrails.py)). They run on every turn, whatever the model
  decides. The agent may not diagnose, change a dose or give medical advice; a reply that tries is blocked and rewritten.
- **Red flags** ([`escalation_rules.py`](../domains/med_adherence/escalation_rules.py)). Phrases such as chest pain or
  breathlessness, in Hindi, Hinglish or English, trigger an urgent alert even if the model would have moved on. The patient then
  hears a fixed line that points them to 112, India's emergency number.

Red flags are found by matching phrases, which is a backstop and not a medical triage system. VoiceMitra is not an
emergency service.

### Who gets called in

| Mode | When the patient is unwell |
|---|---|
| Caregiver (default) | The family contact is alerted at once, and urgently for a red flag. The call then ends. |
| Doctor (`DOCTOR_FLOW_ENABLED=true`) | The patient holds while their doctor is rung and briefed by the agent, then the two talk on the same call and the agent records a summary. |

Doctor mode needs the doctor's screens, which are open only to staff logins.

## Data

MongoDB, with every document defined in [`backend/models.py`](../backend/models.py):

- **People:** `Patient`, `Caregiver`, `Doctor`, and `Login` (one username and password per person).
- **Medicines:** `Prescription` with its `Dosage` entries, and `DoseEvent` (taken, not taken, unsure, and how we know).
- **Calls:** `Call` with its full transcript and tool calls, `DailyLog` for symptoms, `Reminder`, `CaregiverNotification`,
  `Escalation`.
- **Phones:** `Device` and `PairingCode`.
- **From visitors and users:** `ContactMessage` (the contact form and "Send feedback") and access requests. Staff read both under
  Messages.

Two choices worth knowing:

- Our own id is stored as Mongo's `_id`. Write with `db.model_to_doc(...)` and read with `db.doc_to_model(...)`. A route that
  returns one of these models needs `response_model_by_alias=False`.
- A dose nobody asked about counts as "no check-in", never as "missed". [`insights.py`](../backend/insights.py) is the only
  place that decides this.

## Sign-in and access

Nobody signs up by themselves: staff create the logins. The demo below is the one way in without one. Every API route declares who may call it (staff, that patient or that
caregiver) in [`access.py`](../backend/access.py), and a test fails if a route has no rule. Passwords are stored as scrypt
hashes. The website uses a session cookie; the phone apps use a device token ([mobile-api.md](mobile-api.md)).

Push messages carry only ids, so no health information passes through the push service.

## The public demo

"Try the demo" gives each visitor a private copy of a made-up patient and family contact ([`demo.py`](../backend/demo.py)), so
nobody sees what another visitor said. The visitor is signed in as that patient through the normal access rules and can
switch to the family's page and back.

- The copy is deleted after two hours, or at once when the visitor ends the demo.
- It can't have a login or a paired phone, isn't called at dose time, isn't listed for staff, and never rings a doctor.
- Voice calls and typed messages are limited per visitor and per day, and voice calls have a time limit, because each one costs
  money. The limits are [settings](development.md#settings).

## Live updates

Nothing is polled during a call. Pages and apps hold a WebSocket, and the API pushes events as they happen. Live calls and timers
are kept in memory, so **the API runs as one instance**; after a restart, reminders and dose timers are set again from the
database. Running several instances would need that state moved to a shared store.

## Hosting

The website runs on Vercel. The API runs as one container on an ARM server behind Caddy, with MongoDB Atlas as the database.
Audio goes through LiveKit Cloud, not through the server. See [deployment.md](deployment.md).
