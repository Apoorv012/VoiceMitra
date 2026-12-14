"""The public demo (backend/demo.py): every visitor gets their own made-up patient, with limits, for two hours."""

from __future__ import annotations

import asyncio
import random
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from backend import demo, dose_scheduler, live_calls, push_fcm, sample_data
from backend.db import model_to_doc
from backend.models import CareMode, Patient
from backend.routers import contact
from domains.med_adherence import bot

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    for name in ["DEMO_ENABLED", *demo._DEFAULTS]:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(contact, "_recent", type(contact._recent)())
    monkeypatch.setattr(live_calls, "_voice_calls", {})
    monkeypatch.setattr(live_calls, "_live_calls", {})


@pytest.fixture
async def visitor(client_as, mongo):
    """`await visitor()` -> (a browser that started the demo, who it is)."""
    from backend.main import app
    from tests.conftest import _client

    opened = []

    async def make():
        c = _client(app)
        opened.append(c)
        res = await c.post("/api/auth/demo")
        assert res.status_code == 200, res.text
        return c, res.json()

    yield make
    for c in opened:
        await c.aclose()


async def _real_patient(mongo) -> Patient:
    patient = Patient(name="Real Person", age=70, phone_number="+911")
    await mongo["patients"].insert_one(model_to_doc(patient))
    return patient


# --- the copy ---------------------------------------------------------------------------------

async def test_a_visitor_gets_a_patient_with_history_and_a_dose_due_now(visitor):
    me_client, me = await visitor()
    assert me["role"] == "patient" and me["demo_until"]
    assert (await me_client.get("/api/auth/me")).json() == me
    home = (await me_client.get(f"/api/app/patients/{me['id']}/home")).json()
    assert home["next_dose"]["state"] == "due"
    assert home["adherence"]["taken"] > 3
    history = (await me_client.get(f"/api/app/patients/{me['id']}/history")).json()
    assert len(history["checkins"]) > 7


async def test_starting_again_gives_the_same_copy(visitor, mongo):
    c, me = await visitor()
    assert (await c.post("/api/auth/demo")).json() == me
    assert await mongo["patients"].count_documents({}) == 1


async def test_visitors_cannot_see_each_other_or_staff_screens(visitor, mongo):
    (a, a_me), (_, b_me) = await visitor(), await visitor()
    assert a_me["id"] != b_me["id"]
    real = await _real_patient(mongo)
    b_family = (await mongo["patients"].find_one({"_id": b_me["id"]}))["caregiver_id"]
    for url in [f"/api/app/patients/{b_me['id']}/home", f"/api/app/patients/{b_me['id']}/history",
                f"/api/app/caregivers/{b_family}/home", f"/api/app/patients/{real.id}/home", "/api/patients",
                "/api/contact", "/api/waitlist", "/api/app/operator/roster", "/api/app/people"]:
        assert (await a.get(url)).status_code == 403, url
    assert (await a.post(f"/api/patients/{b_me['id']}/call")).status_code == 403
    assert (await a.post(f"/api/patients/{b_me['id']}/voice-call")).status_code == 403


async def test_switching_between_the_patient_and_the_family(visitor):
    c, me = await visitor()
    family = (await c.post("/api/auth/demo/view", json={"role": "caregiver"})).json()
    assert family["role"] == "caregiver" and family["patient_id"] == me["id"] and family["demo_until"] == me["demo_until"]
    home = await c.get(f"/api/app/caregivers/{family['id']}/home")
    assert home.status_code == 200 and home.json()["alerts"]
    assert (await c.get(f"/api/app/patients/{me['id']}/home")).status_code == 403  # only one view at a time
    assert (await c.post("/api/auth/demo/view", json={"role": "patient"})).json() == me
    assert (await c.post("/api/auth/demo/view", json={"role": "staff"})).status_code == 422


async def test_switching_views_is_only_for_the_demo(client_as, mongo):
    real = await _real_patient(mongo)
    c = await client_as("patient", real.id)
    assert (await c.post("/api/auth/demo/view", json={"role": "caregiver"})).status_code == 403


async def test_someone_signed_in_keeps_their_own_account(client_as, mongo):
    real = await _real_patient(mongo)
    c = await client_as("patient", real.id)
    assert (await c.post("/api/auth/demo")).status_code == 409
    assert (await c.get("/api/auth/me")).json()["id"] == real.id
    assert await mongo["patients"].count_documents({}) == 1


async def test_no_login_and_no_phone_for_a_copy(visitor, client):
    c, me = await visitor()
    login = {"username": "someone", "password": "secret12"}
    for who in (c, client):  # not even by staff
        assert (await who.put(f"/api/patients/{me['id']}/login", json=login)).status_code == 403
        assert (await who.post(f"/api/patients/{me['id']}/pairing-code")).status_code == 403
    family = (await c.post("/api/auth/demo/view", json={"role": "caregiver"})).json()
    assert (await c.put(f"/api/caregivers/{family['id']}/login", json=login)).status_code == 403


async def test_staff_screens_leave_copies_out(visitor, client, mongo):
    real = await _real_patient(mongo)
    await visitor()
    assert [p["id"] for p in (await client.get("/api/patients")).json()] == [real.id]
    assert [p["id"] for p in (await client.get("/api/app/operator/roster")).json()["patients"]] == [real.id]
    people = (await client.get("/api/app/people")).json()
    assert [p["id"] for p in people["patients"]] == [real.id] and people["caregivers"] == []


async def test_copies_are_not_called_at_dose_time(visitor, monkeypatch):
    _, me = await visitor()
    monkeypatch.setenv("DOSE_RINGING_ENABLED", "true")
    await dose_scheduler.start()
    await dose_scheduler.arm(me["id"])  # what adding a medicine does
    assert dose_scheduler._timers == {}


async def test_a_copy_never_rings_a_doctor(visitor, monkeypatch):
    _, me = await visitor()
    monkeypatch.setattr(bot, "CARE_MODE", CareMode.doctor)
    monkeypatch.setattr(bot, "get_llm_client_and_model", lambda: (None, "none"))
    session = await bot.create_call_session(me["id"])
    assert session.context.care_mode == CareMode.caregiver


# --- the end ----------------------------------------------------------------------------------

async def _everything(mongo) -> dict[str, int]:
    """Documents per collection, without the counts (which hold only a random id and numbers)."""
    names = [n for n in await mongo.list_collection_names() if n != "demo_usage"]
    return {n: c for n in names if (c := await mongo[n].count_documents({}))}


async def test_leaving_deletes_everything(visitor, mongo):
    c, me = await visitor()
    await c.post("/api/auth/demo/view", json={"role": "caregiver"})
    assert (await c.delete("/api/auth/session")).status_code == 204
    assert await _everything(mongo) == {}
    assert (await c.get("/api/auth/me")).status_code == 401


async def test_only_finished_copies_are_cleaned_up(visitor, mongo):
    real = await _real_patient(mongo)
    (old, old_me), (new, new_me) = await visitor(), await visitor()
    past = (datetime.utcnow() - timedelta(seconds=1)).isoformat()
    await mongo["patients"].update_one({"_id": old_me["id"]}, {"$set": {"demo_until": past}})
    assert await demo.delete_expired() == 1
    assert {d["_id"] async for d in mongo["patients"].find()} == {real.id, new_me["id"]}
    assert await mongo["calls"].count_documents({"patient_id": old_me["id"]}) == 0
    assert (await old.get("/api/auth/me")).status_code == 401
    assert (await new.get("/api/auth/me")).status_code == 200


async def test_a_real_patient_is_never_deleted(mongo):
    real = await _real_patient(mongo)
    await demo.delete_copy(real.id)
    assert await mongo["patients"].count_documents({"_id": real.id}) == 1


async def test_deleting_a_copy_hangs_up_first(visitor, mongo, voice):
    c, me = await visitor()
    assert (await c.post(f"/api/patients/{me['id']}/voice-call")).status_code == 204
    await demo.delete_copy(me["id"])
    assert voice.ended == 1 and live_calls._voice_calls == {}
    assert await mongo["calls"].count_documents({}) == 0


# --- limits -----------------------------------------------------------------------------------

@pytest.fixture
def voice(monkeypatch):
    """Voice calls without LiveKit or the agent: each one lasts until it is ended."""
    seen = SimpleNamespace(started=0, ended=0)

    async def session(patient_id, **kw):
        return SimpleNamespace(call=SimpleNamespace(id=f"call-{seen.started}"),
                               context=SimpleNamespace(on_log_entry=None, escalation=None))

    async def run(session, transport):
        seen.started += 1
        try:
            await asyncio.Event().wait()
        finally:
            seen.ended += 1

    class Transport:
        ended = False

        def __init__(self, *a):
            pass

        async def abort(self):
            pass

    async def no_push(*a, **kw):
        pass

    monkeypatch.setattr(live_calls, "create_call_session", session)
    monkeypatch.setattr(live_calls, "run_voice_call", run)
    monkeypatch.setattr(live_calls, "create_livekit_room",
                        lambda name: SimpleNamespace(name=name, url="wss://lk", bot_token="b", patient_token="p"))
    monkeypatch.setattr(live_calls, "LiveKitTransport", Transport)
    monkeypatch.setattr(push_fcm, "ring", no_push)
    monkeypatch.setattr(push_fcm, "cancel_ring", no_push)
    return seen


async def _call_and_end(c, me):
    res = await c.post(f"/api/patients/{me['id']}/voice-call")
    if res.status_code == 204:
        await asyncio.sleep(0)
        await c.post(f"/api/patients/{me['id']}/call/end")
        for _ in range(100):
            if me["id"] not in live_calls._voice_calls:
                break
            await asyncio.sleep(0.01)
    return res


async def test_voice_calls_per_visitor_and_per_day(visitor, voice, monkeypatch):
    monkeypatch.setenv("DEMO_CALLS_PER_DAY", "3")
    a, a_me = await visitor()
    b, b_me = await visitor()
    assert (await _call_and_end(a, a_me)).status_code == 204
    assert (await _call_and_end(a, a_me)).status_code == 204
    res = await _call_and_end(a, a_me)
    assert res.status_code == 429 and res.json()["detail"] == "demo_visitor_limit"
    assert (await _call_and_end(b, b_me)).status_code == 204
    res = await _call_and_end(b, b_me)
    assert res.status_code == 429 and res.json()["detail"] == "demo_day_limit"
    # Being refused for the day didn't use up b's own second call.
    monkeypatch.setenv("DEMO_CALLS_PER_DAY", "4")
    assert (await _call_and_end(b, b_me)).status_code == 204


async def test_asking_again_during_a_call_costs_nothing(visitor, voice):
    c, me = await visitor()
    for _ in range(5):
        assert (await c.post(f"/api/patients/{me['id']}/voice-call")).status_code == 204
    await asyncio.sleep(0)
    assert voice.started == 1
    await demo.delete_copy(me["id"])


async def test_a_voice_call_is_cut_off_at_the_time_limit(visitor, voice, monkeypatch):
    monkeypatch.setattr(demo, "call_seconds", lambda: 0.05)
    c, me = await visitor()
    await c.post(f"/api/patients/{me['id']}/voice-call")
    await asyncio.sleep(0.3)
    assert voice.ended == 1 and live_calls._voice_calls == {}


async def test_real_patients_have_no_limits(client, mongo, voice, monkeypatch):
    monkeypatch.setenv("DEMO_CALLS_PER_DAY", "0")
    monkeypatch.setattr(demo, "call_seconds", lambda: 0.01)
    real = await _real_patient(mongo)
    assert (await client.post(f"/api/patients/{real.id}/voice-call")).status_code == 204
    await asyncio.sleep(0.1)
    assert real.id in live_calls._voice_calls and voice.ended == 0
    await live_calls.forget(real.id)


async def test_new_demos_per_hour(visitor, anon_client, monkeypatch):
    monkeypatch.setenv("DEMO_VISITORS_PER_HOUR", "1")
    await visitor()
    res = await anon_client.post("/api/auth/demo")
    assert res.status_code == 429 and res.json()["detail"] == "demo_busy"


async def test_switched_off(anon_client, monkeypatch):
    monkeypatch.setenv("DEMO_ENABLED", "false")
    assert (await anon_client.post("/api/auth/demo")).status_code == 404


async def test_typed_messages_run_out(visitor, monkeypatch):
    monkeypatch.setenv("DEMO_MESSAGES_PER_VISITOR", "2")
    _, me = await visitor()
    await demo.take_message(me["id"])
    await demo.take_message(me["id"])
    with pytest.raises(demo.LimitReached, match="demo_visitor_limit"):
        await demo.take_message(me["id"])


async def test_a_chat_call_counts_its_opening_line(visitor, monkeypatch):
    monkeypatch.setenv("DEMO_MESSAGES_PER_DAY", "0")
    c, me = await visitor()
    res = await c.post(f"/api/patients/{me['id']}/call")
    assert res.status_code == 429 and res.json()["detail"] == "demo_day_limit"


# --- feedback ---------------------------------------------------------------------------------

async def test_feedback_says_who_sent_it(visitor, client, client_as, anon_client, mongo):
    c, _ = await visitor()
    assert (await c.post("/api/feedback", json={"message": " Voice was clear. ", "email": " "})).status_code == 204
    real = await _real_patient(mongo)
    real_client = await client_as("patient", real.id)
    res = await real_client.post("/api/feedback", json={"message": "Too fast", "email": "a@example.com"})
    assert res.status_code == 204
    rows = (await client.get("/api/contact")).json()
    assert [(r["topic"], r["name"], r["sender"], r["email"], r["message"]) for r in rows] == [
        ("feedback", "Real Person", "Patient", "a@example.com", "Too fast"),
        ("feedback", "Demo visitor", "Demo", None, "Voice was clear."),
    ]
    assert (await anon_client.post("/api/feedback", json={"message": "hi"})).status_code == 401


@pytest.mark.parametrize("body", [{"message": "  "}, {"message": "x" * 2001}, {"message": "ok", "email": "nope"}])
async def test_bad_feedback(visitor, body):
    c, _ = await visitor()
    assert (await c.post("/api/feedback", json=body)).status_code == 422


# --- the sample data ----------------------------------------------------------------------------

async def test_every_sample_person_loads_on_every_screen(client, mongo):
    for person in sample_data.PEOPLE:
        patient, caregiver = await sample_data.add_person(person, rng=random.Random(7))
        for view in ("home", "medicines", "history"):
            assert (await client.get(f"/api/app/patients/{patient.id}/{view}")).status_code == 200
        if caregiver:
            assert (await client.get(f"/api/app/caregivers/{caregiver.id}/home")).status_code == 200
    roster = (await client.get("/api/app/operator/roster")).json()["patients"]
    assert len(roster) == len(sample_data.PEOPLE)
