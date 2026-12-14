# Development

## What you need

- Python 3.12, Node 20 or newer, and MongoDB on `localhost:27017`
- A [Sarvam](https://www.sarvam.ai) API key for speech, and for the language model unless you use Gemini
- A free [LiveKit Cloud](https://cloud.livekit.io) project for voice calls

Typed check-ins work without LiveKit.

## Set up

```bash
python -m venv .venv
```

Activate it with `.venv\Scripts\activate` on Windows, or `source .venv/bin/activate` on macOS and Linux. Then:

```bash
pip install -r requirements.txt
npm install
```

`npm install` in the repo root also installs the website's packages. Copy `.env.example` to `.env` and fill in
`SARVAM_API_KEY` and the three `LIVEKIT_*` values. To use Gemini as the language model, set `LLM_PROVIDER=gemini` and
`GEMINI_API_KEY`.

## Try it with sample data

Fill a separate demo database with five fictional patients and two weeks of history. **This wipes the database it points at**, and
it refuses to run on the default one. In PowerShell:

```powershell
$env:MONGODB_DB_NAME = "voicemitra_demo"; python -m backend.seed_demo; Remove-Item Env:MONGODB_DB_NAME
```

On macOS and Linux:

```bash
MONGODB_DB_NAME=voicemitra_demo python -m backend.seed_demo
```

It uses the `MONGODB_URI` in your `.env`, and prints a login for staff, each patient and each family contact, with new
passwords every time. Then start everything on that database and open <http://localhost:3000>:

```bash
npm run demo
```

## Run it

One command starts the API (port 8000) and the website (port 3000) in one terminal. Ctrl+C stops both.

| Command | What it does |
|---|---|
| `npm run dev` | Your own database, with the website built and served |
| `npm run demo` | The same on the demo database |
| `npm run dev:hot`, `npm run demo:hot` | The website with hot reload, for working on the frontend |
| `npm run dev:local` | `npm run dev` without the tunnel (see below) |

The website is rebuilt only when its source has changed; add `-- --rebuild` to force it.

On your own database, make a staff login first. It prints a generated password once:

```bash
python -m backend.create_staff <username>
```

You can also talk to the agent in the terminal, with no audio and no website:

```bash
python -m domains.med_adherence.bot <patient_id>
```

## Test on a real phone

Phone browsers allow the microphone only over HTTPS, so voice calls from a phone need a public HTTPS address. Any tunnel that
sends `/api`, `/ws` and `/health` to port 8000 and everything else to port 3000 will do. If `cloudflared` is installed,
`npm run dev` starts the Cloudflare tunnel named in [`scripts/dev.mjs`](../scripts/dev.mjs); change the name and address there to
your own. The address is public, so stop the tunnel when you're done.

To install the website as an app, use **Me → Install** on Android, or **Share → Add to Home Screen** on iPhone. The native apps are
separate: see [Android](../mobile/android/README.md) and [iPhone](../mobile/ios/README.md).

## Tests

```bash
pytest
```
```bash
cd web && npm run lint && npx tsc --noEmit
```

The backend tests need MongoDB running; they use their own databases. They also run on GitHub for every pull request and every
push to `main`.

## When you change the API

The website's types are generated from the API, so after changing a route or a response:

```bash
python -m backend.dump_openapi
```
```bash
cd web && npm run gen:api
```

The first writes `web/openapi.json`, the second `web/src/lib/api-schema.d.ts`. CI fails if `openapi.json` is out of date.

A new route must declare who may call it ([`backend/access.py`](../backend/access.py)); a test fails if it doesn't.

## Settings

[`.env.example`](../.env.example) explains every setting. The ones that change how the product behaves:

| Setting | Default | What it does |
|---|---|---|
| `LLM_PROVIDER` | `sarvam` | Which language model runs the conversation: `sarvam` or `gemini` |
| `DOSE_RINGING_ENABLED` | off | Calls patients at their dose times. With real patients in the database, this makes real calls. |
| `DOCTOR_FLOW_ENABLED` | off | Brings a doctor into the call instead of alerting the family. Change `web/src/lib/features.ts` with it. |
| `FIREBASE_CREDENTIALS` | unset | Needed to ring Android phones |
| `APP_TIMEZONE` | `Asia/Kolkata` | The time zone for dose times |
| `DEMO_ENABLED` | on | "Try the demo" on the website. `false` refuses new demos. |
| `DEMO_VISITORS_PER_HOUR` | 30 | New demo copies per hour, for everyone together |
| `DEMO_CALL_MINUTES` | 5 | How long one demo voice call may last |
| `DEMO_CALLS_PER_VISITOR`, `DEMO_CALLS_PER_DAY` | 2, 20 | Demo voice calls for one visitor, and for everyone in a day |
| `DEMO_MESSAGES_PER_VISITOR`, `DEMO_MESSAGES_PER_DAY` | 40, 600 | Typed demo messages for one visitor, and for everyone in a day |
