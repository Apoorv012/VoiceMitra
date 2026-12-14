"""Entrypoint that assembles an AgentRuntime for a given patient's call.

A typed chat and a voice call (`run_voice_call`, LiveKitTransport) share the same policy, tools,
guardrails and prompts; only the transport differs. Run directly, it is a chat in the terminal:

    python -m domains.med_adherence.bot <patient_id>
"""

from __future__ import annotations

import asyncio
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv

load_dotenv()

from backend import insights
from backend.db import (
    caregivers_col, calls_col, doc_to_model, dose_events_col, model_to_doc, patients_col, prescriptions_col,
)
from backend.models import Call, CallType, Caregiver, CareMode, Dosage, DoseEvent, Patient, Prescription, Reminder
from core.agent.runtime import AgentConfig, run_chat_session
from core.providers.llm import get_llm_client_and_model
from core.transport.base import Transport
from core.transport.chat_transport import ChatTransport
from domains.med_adherence.context import CallContext, DueMedicine
from domains.med_adherence.guardrails import build_guardrails
from domains.med_adherence.policy_states import build_policy
from domains.med_adherence.prompts import build_base_system_prompt
from domains.med_adherence.tools import registry as tool_registry


# The doctor flow (ring the doctor into the call) is off by default: every call alerts the caregiver
# instead. DOCTOR_FLOW_ENABLED=true in .env turns it on for every patient (the web
# app's matching switch is web/src/lib/features.ts).
CARE_MODE = (CareMode.doctor if os.getenv("DOCTOR_FLOW_ENABLED", "").strip().lower() in ("1", "true", "yes")
             else CareMode.caregiver)


class PatientNotReady(Exception):
    """The patient can't be called yet (unknown id, or no prescription/dosage to remind about)."""


@dataclass
class CallSession:
    patient: Patient
    call: Call
    context: CallContext
    config: AgentConfig


async def _load_patient_and_dosages(patient_id: str) -> tuple[Patient, list[Dosage]]:
    patient = doc_to_model(Patient, await patients_col().find_one({"_id": patient_id}))
    if patient is None:
        raise PatientNotReady(f"no patient with id {patient_id}")
    if not patient.prescription_ids:
        raise PatientNotReady(f"patient {patient.name} has no prescriptions")
    dosages = [
        m
        async for doc in prescriptions_col().find({"_id": {"$in": patient.prescription_ids}})
        for m in doc_to_model(Prescription, doc).medicines
    ]
    if not dosages:
        raise PatientNotReady(f"patient {patient.name}'s prescriptions have no medicines")
    return patient, dosages


async def _todays_events(patient_id: str) -> list[DoseEvent]:
    # Stored as ISO strings, so the range is a string comparison (see backend/views.py).
    since = (datetime.utcnow() - timedelta(days=2)).isoformat()
    return [
        doc_to_model(DoseEvent, d)
        async for d in dose_events_col().find({"patient_id": patient_id, "scheduled_at": {"$gte": since}})
    ]


def _to_utc(local: datetime) -> datetime:
    return local.astimezone(timezone.utc).replace(tzinfo=None)


async def _due_slot(
    patient: Patient, dosages: list[Dosage], slot_at: datetime | None, dosage_ids: list[str] | None,
) -> tuple[datetime | None, list[Dosage]]:
    """The slot (naive UTC) and medicines a call is about: given by the caller (a reminder), or the
    one insights.pick_call_slot chooses for right now. (None, []) when nothing is due: the call is then
    a check-in on how the patient is feeling."""
    if dosage_ids:
        chosen = [d for d in dosages if d.id in dosage_ids]
        if not chosen:
            raise PatientNotReady(f"none of the medicines for this reminder are on {patient.name}'s prescriptions")
        return slot_at or datetime.utcnow(), chosen
    picked = insights.pick_call_slot(dosages, await _todays_events(patient.id))
    if picked is None:
        return None, []
    at, chosen = picked
    return _to_utc(at), chosen


async def create_call_session(
    patient_id: str,
    *,
    slot_at: datetime | None = None,
    dosage_ids: list[str] | None = None,
    on_reminder_created: Callable[[Reminder], None] | None = None,
) -> CallSession:
    """Creates the Call document and assembles everything a session needs, independent of which
    transport will carry it. The call is about one dose slot and every medicine due in it: pass
    `slot_at` (naive UTC) and `dosage_ids` to choose them, or leave them out to use the slot due now."""
    patient, dosages = await _load_patient_and_dosages(patient_id)
    care_mode = CareMode.caregiver if patient.demo_until else CARE_MODE  # the public demo never rings a doctor
    slot_utc, chosen = await _due_slot(patient, dosages, slot_at, dosage_ids)
    due = [DueMedicine(dosage_id=d.id, name=d.medicine_name, dose=d.dosage) for d in chosen]
    caregiver = None
    if patient.caregiver_id:
        caregiver = doc_to_model(Caregiver, await caregivers_col().find_one({"_id": patient.caregiver_id}))
    caregiver_label = f"{caregiver.name} ({caregiver.relation})" if caregiver else None

    next_dose = None
    if not due and (upcoming := insights.next_slot(dosages)) is not None:
        at, meds = upcoming
        day = "today" if at.date() == insights.now_local().date() else "tomorrow"
        next_dose = (f"{day} {at.strftime('%H:%M')}", [f"{d.medicine_name} ({d.dosage})" for d in meds])

    call = Call(
        patient_id=patient.id, type=CallType.medicine_reminder if due else CallType.just_catch_up, slot_at=slot_utc,
        dosage_ids=[m.dosage_id for m in due],
    )
    await calls_col().insert_one(model_to_doc(call))

    context = CallContext(
        patient_id=patient.id,
        call_id=call.id,
        due=due,
        slot_at=slot_utc,
        allergies=patient.allergies,
        care_mode=care_mode,
        on_reminder_created=on_reminder_created,
    )

    llm_client, model = get_llm_client_and_model()
    config = AgentConfig(
        llm_client=llm_client,
        model=model,
        base_system_prompt=build_base_system_prompt(
            patient_name=patient.name,
            due=due,
            slot_local=insights.to_local(slot_utc).strftime("%H:%M") if slot_utc else "",
            allergies=patient.allergies,
            now_local=insights.now_local().strftime("%A %H:%M (UTC%z)"),
            doctor_in_loop=care_mode == CareMode.doctor,
            caregiver=caregiver_label,
            next_dose=next_dose,
        ),
        tool_registry=tool_registry,
        policy=build_policy(care_mode, ask_doses=bool(due)),
        guardrails=build_guardrails(),
    )
    return CallSession(patient=patient, call=call, context=context, config=config)


async def run_call_session(session: CallSession, transport: Transport) -> None:
    """Runs the conversation over `transport`, then flushes the transcript to Mongo -- even if
    the session dies mid-call, so a crashed call still leaves its partial log behind."""
    try:
        await run_chat_session(transport, session.config, session.context)
    finally:
        await calls_col().update_one(
            {"_id": session.call.id},
            {"$set": {"logs": [e.model_dump(mode="json") for e in session.context.log_entries]}},
        )


async def run_voice_call(session: CallSession, transport: Transport) -> None:
    """Runs the session over a voice transport (a WebRTC room with Sarvam STT/TTS). On error or
    cancellation the transport is dropped so the patient isn't left in a dead room -- except after a
    hand-off to a doctor, where the patient stays in the room (the caller takes over the transport)."""
    try:
        await run_call_session(session, transport)
    finally:
        abort = getattr(transport, "abort", None)
        if abort is not None and not session.context.hands_off_transport():
            await asyncio.shield(abort())


async def run_chat_demo(patient_id: str) -> None:
    session = await create_call_session(patient_id)
    await run_call_session(session, ChatTransport(speaker_label=session.patient.name))
    print(f"\n(call id {session.call.id} -- inspect dose_events/daily_logs/calls in Mongo)")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("usage: python -m domains.med_adherence.bot <patient_id>")
    try:
        asyncio.run(run_chat_demo(sys.argv[1]))
    except PatientNotReady as e:
        raise SystemExit(str(e))
