# QUIC Messenger Demo

Two-service demo that highlights QUIC as the data plane for a tiny messenger app. The backend is FastAPI with an `aioquic` server running on UDP 4433; the frontend is Next.js + Chakra UI.

## Stack
- FastAPI control plane with in-memory state (aliases, friends, history).
- `aioquic` bidirectional streams for real-time chat messages on UDP 4433 using a self-signed certificate.
- Next.js + Chakra UI single-page chat client (SSE to stay in sync).
- Dockerfiles per service, `docker-compose` to launch the stack, and a Python QUIC CLI to poke the socket directly.

## Run with Docker
```bash
make up              # builds both images and starts them
# frontend: http://localhost:3000
# backend API: http://localhost:8000
# QUIC: udp://localhost:4433 (self-signed cert generated on start)
```

Stop everything:
```bash
make down
```

## Local development
Backend (hot reload):
```bash
python -m venv .venv && . .venv/Scripts/activate   # or source .venv/bin/activate on unix
pip install -r backend/requirements.txt
python backend/app/certs.py                        # generate self-signed certs
cd backend && uvicorn app.main:app --reload --port 8000
```

Frontend:
```bash
cd frontend
npm install
NEXT_PUBLIC_API_BASE=http://localhost:8000 npm run dev
# open http://localhost:3000
```

## QUIC in action
The QUIC server listens on UDP 4433. Use the bundled CLI to send messages over QUIC:
```bash
python backend/app/quic_client.py --alias alice --to bob --body "hi over quic"
```
- The server records the message, pushes it to any QUIC-connected peers for both `alice` and `bob`, and the frontend picks it up via SSE.
- The frontend can also send messages via HTTP `/messages` (transport set to `http`) so you can mix QUIC + HTTP traffic.

## API quick reference
- `POST /alias` `{ "alias": "alice" }`
- `POST /friends` `{ "alias": "alice", "friend": "bob" }`
- `GET /friends/{alias}`
- `POST /messages` `{ "alias": "alice", "to": "bob", "body": "hello" }`
- `GET /messages?alias=alice`
- `GET /stream/{alias}` server-sent events for the inbox
- `GET /online` list aliases with an active SSE or QUIC connection
- `GET /aliases` list all aliases registered during this run

## Notes
- Certificates are self-signed and generated into `backend/app/certs`. QUIC clients default to skipping verification; pass `--verify` to `quic_client.py` if you want to enforce it.
- Everything is in-memory by design for a simple demo; restart clears state. 
