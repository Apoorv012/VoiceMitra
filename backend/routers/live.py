"""Real-time side of calls: WebSockets for the patient's chat window and the operator dashboard, plus
the operator's start/end controls. Events come from backend/live_calls.py; nothing here is polled.

Patient socket   /ws/patients/{id}/chat   server -> snapshot | call_started | message | call_ended
                                          client -> {"type": "reply", "text": "..."}
Operator socket  /ws/operator             server -> snapshot | call_started | call_ended
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

from fastapi import APIRouter, Depends, Header, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from backend import demo, escalations
from backend.access import require_patient, ws_require_patient, ws_require_staff
from backend.live_calls import (
    PatientNotReady,
    active_patient_ids,
    end_call,
    get_live_call,
    get_voice_call,
    snapshot_patient,
    start_call,
    start_voice_call,
    subscribe_operator,
    subscribe_patient,
    unsubscribe_operator,
    unsubscribe_patient,
)

router = APIRouter(tags=["live"])

MAX_REPLY_CHARS = 2000


async def serve_socket(
    ws: WebSocket, queue: asyncio.Queue, on_receive: Callable[[dict], Awaitable[None]] | None = None
) -> None:
    """Forward queued events to the socket while reading whatever the client sends, until either
    side goes away."""

    async def pump() -> None:
        while True:
            await ws.send_json(await queue.get())

    async def listen() -> None:
        while True:
            try:
                data = await ws.receive_json()
            except WebSocketDisconnect:
                return
            except ValueError:  # not JSON: ignore rather than drop the connection
                continue
            if on_receive is not None and isinstance(data, dict):
                await on_receive(data)

    tasks = [asyncio.create_task(pump()), asyncio.create_task(listen())]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


@router.websocket("/ws/patients/{patient_id}/chat", dependencies=[Depends(ws_require_patient)])
async def patient_chat(ws: WebSocket, patient_id: str) -> None:
    await ws.accept()
    # Subscribe before taking the snapshot so nothing published in between is missed; the client
    # de-duplicates messages by index.
    queue = subscribe_patient(patient_id)
    try:
        is_demo = await demo.until(patient_id) is not None
        await ws.send_json(snapshot_patient(patient_id))

        async def on_receive(data: dict) -> None:
            text = data.get("text")
            live = get_live_call(patient_id)
            if data.get("type") != "reply" or not isinstance(text, str) or live is None or not live.active:
                return
            text = text.strip()
            if not text:
                return
            text = text[:demo.MAX_REPLY_CHARS if is_demo else MAX_REPLY_CHARS]
            if is_demo:
                try:
                    await demo.take_message(patient_id)
                except demo.LimitReached:
                    live.transport.add_message("system", demo.CHAT_OVER)
                    live.transport.hang_up()
                    return
            if live.escalation_id is not None:
                # The agent's part of the conversation is over: replies go to the doctor once merged
                # (and are dropped while the patient is on hold).
                await escalations.patient_message(live.escalation_id, text)
            else:
                live.transport.push_user_text(text)

        await serve_socket(ws, queue, on_receive)
    finally:
        unsubscribe_patient(patient_id, queue)


@router.websocket("/ws/operator", dependencies=[Depends(ws_require_staff)])
async def operator_events(ws: WebSocket) -> None:
    await ws.accept()
    queue = subscribe_operator()
    try:
        await ws.send_json({"type": "snapshot", "in_call": active_patient_ids()})
        await serve_socket(ws, queue)
    finally:
        unsubscribe_operator(queue)


@router.post("/api/patients/{patient_id}/call", status_code=204, dependencies=[Depends(require_patient)],
             responses={429: {"description": "demo only: no messages left"}})
async def start_patient_call(patient_id: str) -> None:
    try:
        await start_call(patient_id)
    except PatientNotReady as e:
        raise HTTPException(status_code=400, detail=str(e))
    except demo.LimitReached as e:
        raise HTTPException(status_code=429, detail=str(e))


@router.post("/api/patients/{patient_id}/call/end", status_code=204, dependencies=[Depends(require_patient)])
async def end_patient_call(patient_id: str) -> None:
    await end_call(patient_id)


@router.post("/api/patients/{patient_id}/voice-call", status_code=204,
             dependencies=[Depends(require_patient)],
             responses={429: {"description": "demo only: no voice calls left"}})
async def start_patient_voice_call(patient_id: str, x_device_token: str | None = Header(default=None)) -> None:
    """Talk now (web or phone app). A phone sends its `X-Device-Token` so it isn't rung for the call
    it just started itself (docs/mobile-api.md)."""
    from backend.routers.devices import device_for_token

    device = await device_for_token(x_device_token)
    try:
        await start_voice_call(patient_id, skip_device_id=device.id if device is not None else None)
    except PatientNotReady as e:
        raise HTTPException(status_code=400, detail=str(e))
    except demo.LimitReached as e:
        raise HTTPException(status_code=429, detail=str(e))


class VoiceCallJoin(BaseModel):
    call_id: str
    url: str
    token: str


@router.get("/api/patients/{patient_id}/voice-call", response_model=VoiceCallJoin,
            dependencies=[Depends(require_patient)])
async def get_patient_voice_call(patient_id: str) -> VoiceCallJoin:
    """How a phone joins the voice call it was just rung for: LiveKit `url` + `token` (identity
    `patient`). 404 when no voice call is waiting or in progress (it ended, or was never started)."""
    voice = get_voice_call(patient_id)
    if voice is None:
        raise HTTPException(status_code=404, detail="no voice call in progress")
    return VoiceCallJoin(call_id=voice.call_id, url=voice.room_url, token=voice.patient_token)

