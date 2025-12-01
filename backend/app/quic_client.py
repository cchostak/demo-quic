import argparse
import asyncio
import json
import ssl
from pathlib import Path

from aioquic.asyncio.client import connect
from aioquic.quic.configuration import QuicConfiguration


async def chat_once(host: str, port: int, alias: str, to: str, body: str, insecure: bool = True) -> None:
    configuration = QuicConfiguration(
        is_client=True,
        alpn_protocols=["hq-29"],
    )
    if insecure:
        configuration.verify_mode = ssl.CERT_NONE
    else:
        configuration.load_verify_locations("certs/cert.pem")

    async with connect(host, port, configuration=configuration) as protocol:
        reader, writer = await protocol.create_stream()
        payload = json.dumps({"alias": alias, "to": to, "body": body}) + "\n"
        writer.write(payload.encode())
        await writer.drain()

        # listen for any responses for a short period
        try:
            while True:
                line = await asyncio.wait_for(reader.readline(), timeout=2)
                if not line:
                    break
                print(line.decode().strip())
        except asyncio.TimeoutError:
            pass
        writer.close()
        await writer.wait_closed()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Send a single QUIC chat message")
    parser.add_argument("--host", default="127.0.0.1", help="QUIC server host")
    parser.add_argument("--port", type=int, default=4433, help="QUIC server port")
    parser.add_argument("--alias", required=True, help="Your alias")
    parser.add_argument("--to", required=True, help="Recipient alias")
    parser.add_argument("--body", required=True, help="Message body")
    parser.add_argument("--verify", action="store_true", help="Verify certificate instead of skipping")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    asyncio.run(chat_once(args.host, args.port, args.alias, args.to, args.body, insecure=not args.verify))
