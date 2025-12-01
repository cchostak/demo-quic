import asyncio
import logging
import os
from pathlib import Path
from typing import List, Optional

from fastapi import BackgroundTasks, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from . import schemas
from .certs import ensure_certs
from .quic_server import start_quic_server
from .state import ChatMessage, ChatState

logging.basicConfig(level=logging.INFO)
LOG = logging.getLogger("backend")

app = FastAPI(title="QUIC Messenger Demo", version="0.1.0")
state = ChatState()
quic_server = None

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup_event() -> None:
    """
    Generate certificates (self-signed) and bring up the QUIC server.
    """
    global quic_server
    cert_dir = Path("certs")
    cert_path, key_path = ensure_certs(cert_dir)
    host = os.getenv("QUIC_HOST", "0.0.0.0")
    port = int(os.getenv("QUIC_PORT", "4433"))
    quic_server = await start_quic_server(
        state=state,
        host=host,
        port=port,
        cert_path=cert_path,
        key_path=key_path,
    )
    LOG.info("QUIC server ready on %s:%s", host, port)


@app.on_event("shutdown")
async def shutdown_event() -> None:
    global quic_server
    if quic_server:
        quic_server.close()
        await quic_server.wait_closed()
        LOG.info("QUIC server closed")


@app.post("/alias")
async def register_alias(payload: schemas.AliasPayload) -> dict:
    await state.ensure_alias(payload.alias)
    return {"alias": payload.alias}


@app.post("/friends")
async def add_friend(payload: schemas.FriendPayload) -> dict:
    friends = await state.add_friend(payload.alias, payload.friend)
    return {"alias": payload.alias, "friends": friends}


@app.get("/friends/{alias}")
async def list_friends(alias: str) -> dict:
    return {"alias": alias, "friends": await state.friends_of(alias)}


@app.get("/messages")
async def list_messages(alias: Optional[str] = None) -> List[dict]:
    messages = await state.messages_for(alias)
    return [message_to_dict(m) for m in messages]


@app.post("/messages")
async def send_message(payload: schemas.MessagePayload, background_tasks: BackgroundTasks) -> dict:
    transport = payload.transport or "http"
    msg = await state.record_message(payload.alias, payload.to, payload.body, transport=transport)
    # fan out to any connected QUIC clients in the background
    background_tasks.add_task(state.deliver_to_alias, payload.alias, msg)
    background_tasks.add_task(state.deliver_to_alias, payload.to, msg)
    return message_to_dict(msg)


@app.get("/stream/{alias}")
async def stream_messages(alias: str):
    """
    Server-Sent Events stream of messages relevant to the alias.
    """
    queue = await state.subscribe(alias)

    async def event_generator():
        try:
            while True:
                msg: ChatMessage = await queue.get()
                yield f"data: {msg.as_json()}\n\n"
        except asyncio.CancelledError:  # pragma: no cover - server shutdown
            raise
        finally:
            await state.unsubscribe(alias, queue)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.get("/aliases")
async def list_aliases() -> List[str]:
    return await state.aliases()


@app.get("/online")
async def list_online() -> List[str]:
    return await state.online_aliases()


def message_to_dict(msg: ChatMessage) -> dict:
    return {
        "alias": msg.alias,
        "to": msg.to,
        "body": msg.body,
        "transport": msg.transport,
        "timestamp": msg.timestamp,
    }
