"""Real-time notifications, authenticated with the same session as the API."""
import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

from ..realtime import lookup_session, manager

router = APIRouter(tags=["realtime"])


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    # A first message keeps bearer tokens out of request URLs and access logs.
    await websocket.accept()
    user_id = None
    try:
        token = await asyncio.wait_for(websocket.receive_text(), timeout=10)
        identity = await run_in_threadpool(lookup_session, token)
        if not identity:
            await websocket.close(code=4401)
            return
        user_id, websocket.state.sid = identity
        websocket.state.token = token
        await manager.connect(user_id, websocket)
        await websocket.send_json({"type": "connected", "user_id": user_id})
        while True:
            try:
                # This channel is receive-only for clients.
                await asyncio.wait_for(websocket.receive_text(), timeout=45)
                await websocket.close(code=1008)
                break
            except asyncio.TimeoutError:
                if not await run_in_threadpool(lookup_session, token):
                    await websocket.close(code=4401)
                    break
    except asyncio.TimeoutError:
        await websocket.close(code=4401)
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        if user_id is not None:
            await manager.disconnect(user_id, websocket)
