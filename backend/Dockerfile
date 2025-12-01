FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

EXPOSE 8000
EXPOSE 4433/udp

ENV QUIC_HOST=0.0.0.0
ENV QUIC_PORT=4433

CMD ["/bin/sh", "-c", "python app/certs.py >/dev/null 2>&1 || true; uvicorn app.main:app --host 0.0.0.0 --port 8000"]
