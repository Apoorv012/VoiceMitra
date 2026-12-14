# VoiceMitra

**A voice companion that calls to check medicines were taken, listens to how the patient feels, and tells the family when
something is wrong.** It speaks Hindi, Hinglish and English.

[Website](https://voicemitra.apoorvm.com) · [Run it yourself](docs/development.md) · [Give feedback](https://github.com/Apoorv012/VoiceMitra/issues/new/choose) · [Privacy](https://voicemitra.apoorvm.com/privacy)

![Four phone screens: an incoming VoiceMitra call, the conversation during a call, the patient's medicines for today, and a family member's page with an urgent alert](docs/images/phones.png)

*All people and health details in the screenshots and sample data are made up.*

## What it does

**For patients**
- Rings the phone like a normal call and asks about the medicines that are due, in everyday language.
- Understands "I'll take it later" and calls back at that time.
- Shows today's medicines and past check-ins. Patients can add medicines they take on their own.

**For families**
- Sends an alert when the patient feels unwell or can't be reached, marked urgent for warning signs such as chest pain.
- Shows today's doses and the week at a glance.

**For clinics**
- Shows who needs attention, with doses, symptoms and the transcript of every call.
- Reads a photo of a prescription into a draft for staff to check.
- For hospitals, an on-call doctor can join the same call. Available on request.

![The staff view of one patient: allergies, adherence, the latest symptom score, the family contact, and every dose over two weeks](docs/images/staff.png)

## Try it

- **On the web:** press **Try the demo** on [voicemitra.apoorvm.com](https://voicemitra.apoorvm.com). You get your own made-up patient: talk or
  type to the agent, say your chest hurts, then see what the family sees. No sign-up, and it's deleted after two hours. To use
  VoiceMitra for real people, request access on the site.
- **On your computer:** [run it with sample data](docs/development.md#try-it-with-sample-data): five fictional patients with two weeks
  of history.
- **On a phone:** build the [Android app](mobile/android/README.md), which rings even when locked, or the
  [iPhone app](mobile/ios/README.md), which rings while it is open.

## How it works

```mermaid
flowchart LR
  patient["Patient<br/>phone app or browser"] <-- "live audio" --> room["LiveKit room"]
  room <--> agent
  subgraph api["API server (FastAPI)"]
    agent["Voice agent<br/>policy · tools · guardrails"]
    records["Records, timers, alerts"]
    agent <--> records
  end
  agent <--> ai["Sarvam speech,<br/>Sarvam or Gemini LLM"]
  records <--> db[("MongoDB")]
  records -- "alerts" --> family["Family"]
  records <--> staff["Clinic staff"]
```

The language model writes the sentences, but it doesn't make the rules. Each call follows fixed steps, everything saved goes through
checked tools, and safety rules run on every turn: the agent must not diagnose, change a dose or give medical advice, and a warning
sign it recognises raises an alert whatever the model decides. [More about the architecture](docs/architecture.md).

| | |
|---|---|
| **Agent and API** | Python, FastAPI, Pipecat, MongoDB |
| **Website** | Next.js, React, TypeScript |
| **Phone apps** | Kotlin with Jetpack Compose, SwiftUI |
| **Voice** | Sarvam speech-to-text and text-to-speech, LiveKit |

## Documentation

- [Development](docs/development.md): run it, test it, change it
- [Architecture](docs/architecture.md): how the parts fit, and the safety rules
- [Deployment](docs/deployment.md): host it from scratch
- [Mobile API](docs/mobile-api.md): what the phone apps call

## Feedback

Found a problem, or have an idea? [Open an issue](https://github.com/Apoorv012/VoiceMitra/issues/new/choose), or write to us through the
[website](https://voicemitra.apoorvm.com/#contact), or with **Send feedback** once signed in or in the demo. Please don't include real health information. To report a security problem, see
[SECURITY.md](SECURITY.md).

## Please note

VoiceMitra is not a medical device or an emergency service, and it doesn't replace a doctor. In an emergency in India, call **112**.

## Licence

All rights reserved. You may read the code and run it to evaluate it; any other use needs permission. See [LICENSE](LICENSE).
