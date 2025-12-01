import asyncio
import json
import logging
from pathlib import Path
from typing import Optional

from aioquic.asyncio import serve
from aioquic.quic.configuration import QuicConfiguration

from .state import ChatMessage, ChatState

LOG = logging.getLogger("quic")


async def handle_quic_stream(state: ChatState, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    """
    QUIC stream handler: expects JSON-lines payloads.
    The first message must include an "alias" so the stream can be registered.
    """
    alias: Optional[str] = None
    peer = writer.get_extra_info("peername")
    LOG.info("New QUIC stream from %s", peer)
    try:
        while True:
            line = await reader.readline()
            if not line:
                break
            try:
                payload = json.loads(line.decode())
            except Exception as exc:  # noqa: BLE001
                LOG.warning("Invalid JSON from %s: %s", peer, exc)
                continue

            if payload.get("kind") == "ping":
                writer.write(b'{"kind":"pong"}\n')
                await writer.drain()
                continue

            if payload.get("alias"):
                alias = payload["alias"]
                await state.ensure_alias(alias)
                await state.attach_stream(alias, writer)

            if not alias:
                LOG.warning("Stream %s missing alias, ignoring", peer)
                continue

            target = payload.get("to")
            body = payload.get("body")
            if not target or not body:
                continue

            msg = await state.record_message(alias=alias, to=target, body=body, transport="quic")
            await _push_message(state, msg)
    except Exception as exc:  # noqa: BLE001
        LOG.exception("QUIC stream error for %s: %s", peer, exc)
    finally:
        if alias:
            await state.detach_stream(alias, writer)
        try:
            writer.close()
            await writer.wait_closed()
        except Exception:
            pass
        LOG.info("QUIC stream closed for %s", peer)


async def _push_message(state: ChatState, msg: ChatMessage) -> None:
    await state.deliver_to_alias(msg.alias, msg)
    await state.deliver_to_alias(msg.to, msg)


async def start_quic_server(
    state: ChatState,
    host: str = "0.0.0.0",
    port: int = 4433,
    cert_path: Path = Path("certs/cert.pem"),
    key_path: Path = Path("certs/key.pem"),
) -> asyncio.AbstractServer:
    """
    Start the QUIC server; caller should hold on to the returned server.
    """
    configuration = QuicConfiguration(
        is_client=False,
        alpn_protocols=["hq-29"],
        max_datagram_frame_size=65536,
    )
    configuration.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))

    LOG.info("Starting QUIC server on %s:%s", host, port)
    server = await serve(
        host,
        port,
        configuration=configuration,
        stream_handler=lambda r, w: handle_quic_stream(state, r, w),
    )
    return server
