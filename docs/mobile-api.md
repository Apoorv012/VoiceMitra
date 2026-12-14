# Mobile API

What the Android and iPhone apps call. The full schema is in [`web/openapi.json`](../web/openapi.json); response shapes are defined
in [`backend/views.py`](../backend/views.py).

- **Server:** `https://voicemitra-api.apoorvm.com`. Each app has a server field for pointing it at another one. Over plain
  `http://<pc-ip>:8000` on the same Wi-Fi, only Android debug builds can connect.
- **The apps talk to the API only,** never to the website.
- **Identity:** a device token, which the app gets by logging in or by pairing with a code. Send it as `X-Device-Token` on every
  request, and on the WebSocket handshake.
- **Errors:** **401** without a valid token, **403** for someone else's data. Only login, pairing and `/health` need no token.

## Identity: login

The main way in. Staff set a username and password for each patient and family contact on the website, and patients can change
their own there.

| | |
|---|---|
| `POST /api/auth/login` | Body `{"username", "password", "platform": "android" \| "ios", "push_token": "<FCM token or null>", "name": "Pixel 7"}`. Returns the response below. |
| `DELETE /api/devices/{device_id}` | Log out. 204. |

```json
{"device_id": "...", "device_token": "...", "role": "patient",
 "patient_id": "...", "patient_name": "Sunita Devi",
 "caregiver_id": null, "caregiver_name": null}
```

`role` is `patient` or `caregiver`; a missing `role` (older servers) means `patient`. The username is trimmed and
case-insensitive, the password is taken as typed. Logging in again with the same `push_token` replaces that phone's old record.

| Error | Meaning |
|---|---|
| 401 | Wrong username or password (the same answer for both) |
| 403 `staff_login` | A staff login: staff use the website. Older servers may also send `family_login`; treat it the same way. |
| 429 | Too many wrong passwords. Login is paused for about 10 minutes. |

These are for the website:

| | |
|---|---|
| `PUT /api/patients/{patient_id}/login` | Staff, or the patient. Body `{"username", "password"}`, 204. Username 3-40 characters, password at least 6, otherwise 400. 409 if the username is taken. Phones already signed in stay signed in. |
| `GET /api/patients/{patient_id}/login` | Staff, or the patient. `{"username"}`, or 404 if none is set. The password is never returned. |
| `DELETE /api/patients/{patient_id}/login` | Staff only. 204. Phones already signed in stay signed in. |

## Identity: pairing

The fallback ("Use a code instead"), for patients only.

| | |
|---|---|
| `POST /api/patients/{patient_id}/pairing-code` | Website, the patient's **Me** tab. Returns `{"code": "482913", "expires_at", "expires_in": 600}`. Six digits, single use, valid for 10 minutes. Count down from `expires_in`, not from the clock. Asking again retires the previous code. |
| `POST /api/devices/pair` | Body `{"code", "platform", "push_token", "name"}`. Returns the same response as login. Spaces in the code are fine. 400 for a wrong, used or expired code; 429 after too many wrong codes. |
| `GET /api/devices/{device_id}` | Who this phone belongs to: the same fields as login, without the token. Call it on launch to check the phone is still signed in and which screen to open. |
| `PUT /api/devices/{device_id}` | Body `{"push_token": "..."}`, because FCM changes tokens. 204. |
| `GET /api/patients/{patient_id}/devices` | Website: the patient's own phones, without tokens. |

On the device endpoints, **404** (the device was removed) or **401** (wrong token) means: forget the sign-in and show the login
screen.

## Reading

- `GET /api/app/patients/{patient_id}/home`: today's doses, the next dose, the week, adherence, the last check-in, reminders and the
  caregiver. Show times in the returned `timezone`.
- `GET /api/app/patients/{patient_id}/medicines`: each medicine has a `source`, either `prescribed` (read-only) or `own`. Missing
  means `prescribed`.
- `GET /api/app/patients/{patient_id}/history`

## Own medicines

Patients can add medicines they take on their own. Calls and reminders treat them like any other. Caregiver phones get 403.

- `POST /api/patients/{patient_id}/own-medicines` → 201. Body:

  ```json
  {"medicine_name": "Vitamin D3", "dosage": "1 tablet", "frequency": "fixed_times",
   "times": ["08:00"], "interval_days": null, "from_date": "2026-11-17", "to_date": null}
  ```

  `frequency` is `fixed_times` (every day), `weekly` (on the weekday of `from_date`) or `every_x_day` (needs `interval_days`, 2-90).
  At least one 24-hour time, name and dose 1-80 characters, `to_date` not before `from_date`; otherwise 422. 409 after 30 own
  medicines.
- `PUT /api/patients/{patient_id}/medicines/{dosage_id}` → 200, same body. 403 for a prescribed one.
- `DELETE /api/patients/{patient_id}/medicines/{dosage_id}` → `{"outcome": "stopped" | "deleted"}`. A running medicine with doses on
  record is stopped and keeps its history; otherwise it is deleted. 403 for a prescribed one.

Fetch the medicines again after any of these.

## Calls

- `POST /api/patients/{patient_id}/voice-call` → 204. Starts a call ("Talk now"). The phone that sends its `X-Device-Token` is not
  rung. The agent waits up to 120 seconds for the patient, then gives up and alerts the family contact.
- `GET /api/patients/{patient_id}/voice-call` → `{"call_id", "url", "token"}` for the call in progress, or 404. Call it when the user
  answers a ring.
- `POST /api/patients/{patient_id}/call/end` → 204. Decline or hang up.

To join, connect the LiveKit SDK to `url` with `token`, publish the microphone and play the remote audio. **Only one device can be in
the call:** the token's identity is `patient`, so a second device with it pushes the first one out.

## Live events

`wss://<host>/ws/patients/{patient_id}/chat`, with the `X-Device-Token` header on the handshake. Without it, or for another patient,
the socket closes with 1008. All message shapes are in [`web/src/lib/events.ts`](../web/src/lib/events.ts). The ones the apps need:

| Message | Meaning |
|---|---|
| `{"type": "snapshot", "voice": {"call_id", "url", "token"}}` | Sent on connect. `voice` is there only if a call is waiting or in progress. |
| `{"type": "voice_call", "call_id", "url", "token"}` | A call has started: **ring**. |
| `{"type": "voice_call_ended"}` | Stop ringing, or leave the room. |
| `{"type": "log_entry", "call_id", "entry": {"type", "channel", "content"}}` | A live transcript line. Showing it is optional. |

The iPhone app rings from `voice_call` while it is open. The Android app also rings from the push below.

## Push

Android only, as FCM **data** messages with high priority: the app draws its own call screen. They carry ids and no health
information.

| Message | Sent to | What the app does |
|---|---|---|
| `{"type": "ring", "call_id", "patient_id"}` | All the patient's phones, except the one that started the call. Expires after 60 seconds. | Rings. On answer, calls `GET .../voice-call`; a 404 means the call is already over. |
| `{"type": "call_ended", "call_id", "patient_id"}` | All the patient's phones | Stops ringing for that call, and otherwise ignores it. |
| `{"type": "alert", "alert_id", "caregiver_id", "patient_id"}` | The family contact's phones. Expires after an hour. | Shows an ordinary notification that opens the caregiver home. |

When FCM reports a token as unregistered, the server clears it. The app sends its current token on launch and whenever FCM issues
a new one. Without `FIREBASE_CREDENTIALS` on the server, no push is sent.

## Caregivers in the apps

A family contact signs in with their own login (`role` `caregiver`) and sees a caregiver home instead of the patient's tabs. It is
read-only: no calls and no ringing. Their token works only on these routes; patient routes answer 403.

- `GET /api/app/caregivers/{caregiver_id}/home`: the patient, whether they are on a call, alerts (newest first), today's medicines, the
  week, the last check-in and how they are doing. 404 means they are no longer this patient's family contact.
- `POST /api/caregivers/{caregiver_id}/alerts/{alert_id}/seen`, or `.../alerts/seen` for all of them → 204.
- `wss://<host>/ws/caregivers/{caregiver_id}`: `snapshot`, `alert`, `alerts_seen`, `call_started` and `call_ended`. Each one means "fetch
  the home again". It closes with 1008 (no access) or 4404 (the caregiver was removed). On either, call `GET /api/devices/{id}`, and
  sign out on 401 or 404. After any other close, reconnect with a growing delay.
