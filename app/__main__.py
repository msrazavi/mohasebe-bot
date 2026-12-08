import argparse
import json
import logging
import os
import signal
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread
from urllib.parse import urlsplit

from app.bale import Bale, BaleError
from app.db import all_rows, connect, migrate, one
from app.runtime import background, poll


class Structured(logging.Formatter):
    def format(self, record):
        return json.dumps(
            {
                "time": datetime.now(UTC).isoformat(),
                "severity": record.levelname,
                "event": record.getMessage(),
                **{
                    key: record.__dict__[key]
                    for key in ("job_id", "update_id", "code", "kind")
                    if key in record.__dict__
                },
            }
        )


def snapshot(started_at: datetime | None = None):
    with connect() as db:
        beats = {
            x["name"]: x["updated_at"]
            for x in all_rows(
                db,
                "SELECT name,updated_at FROM cursors WHERE name IN ('bale_offset','work','send','schedule')",
            )
        }
        now = datetime.now(UTC)
        cutoff = max(started_at or now - timedelta(seconds=120), now - timedelta(seconds=120))
        ready = all(
            beats.get(key, datetime.min.replace(tzinfo=UTC)) > cutoff
            for key in ("bale_offset", "work", "send")
        )
        return {
            "ready": ready,
            "heartbeats": beats,
            "last_update": one(db, "SELECT max(processed_at) AS latest FROM incoming_updates")[
                "latest"
            ],
            "updates": all_rows(db, "SELECT status,count(*) FROM incoming_updates GROUP BY status"),
            "jobs": all_rows(db, "SELECT status,count(*) FROM outbox GROUP BY status"),
        }


class Health(BaseHTTPRequestHandler):
    started_at: datetime | None = None

    def log_message(self, *_):
        return

    def do_GET(self):
        if self.path == "/healthz":
            status, data = 200, {"alive": True}
        elif self.path == "/readyz":
            try:
                status = 200 if snapshot(self.started_at)["ready"] else 503
            except Exception:
                status = 503
            data = {"ready": status == 200}
        else:
            status, data = 404, {}
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run(bale):
    if os.getenv("UPDATE_MODE", "polling") != "polling":
        raise ValueError("only UPDATE_MODE=polling is implemented")
    deep_link = os.getenv("BALE_DEEP_LINK_TEMPLATE", "")
    if deep_link:
        uri = urlsplit(deep_link)
        if uri.scheme != "https" or uri.netloc != "ble.ir" or deep_link.count("{code}") != 1:
            raise ValueError("invalid deep link template")
    Health.started_at = datetime.now(UTC)
    health = ThreadingHTTPServer((os.environ.get("HEALTH_HOST", "127.0.0.1"), 8080), Health)
    stop = Event()

    def finish(*_):
        stop.set()

    signal.signal(signal.SIGTERM, finish)
    signal.signal(signal.SIGINT, finish)
    threads = [
        Thread(target=poll, args=(bale, stop), daemon=True),
        Thread(target=background, args=(bale, stop, "work", deep_link), daemon=True),
        Thread(target=background, args=(bale, stop, "send"), daemon=True),
        Thread(target=health.serve_forever, daemon=True),
    ]
    try:
        for thread in threads:
            thread.start()
        while not stop.wait(1):
            if any(not thread.is_alive() for thread in threads):
                raise RuntimeError("runtime thread exited")
    finally:
        stop.set()
        health.shutdown()
        health.server_close()
        for thread in threads[:3]:
            thread.join(timeout=32)


def main():
    handler = logging.StreamHandler()
    handler.setFormatter(Structured())
    logging.basicConfig(level=logging.INFO, handlers=[handler])
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command",
        choices=[
            "run",
            "migrate",
            "status",
            "get-me",
            "webhook-status",
            "delete-webhook",
            "set-commands",
        ],
    )
    args = parser.parse_args()
    try:
        if args.command in {"status", "migrate"}:
            if args.command == "status":
                print(json.dumps(snapshot(), default=str, ensure_ascii=False))
            else:
                with connect() as db:
                    migrate(db, Path(__file__).resolve().parent.parent / "migrations")
            return 0
        bale = Bale(os.getenv("BALE_TOKEN", ""))
        try:
            match args.command:
                case "run":
                    run(bale)
                case "get-me":
                    print(json.dumps({"ok": True, "id": bale.get_me()["id"]}))
                case "webhook-status":
                    print(json.dumps({"active": bale.webhook_active()}))
                case "delete-webhook":
                    bale.delete_webhook()
                case "set-commands":
                    bale.commands()
        finally:
            bale.close()
    except Exception as exc:
        logging.getLogger("mohasebe").error(
            "command_failed",
            extra={
                "kind": type(exc).__name__,
                "code": exc.code if isinstance(exc, BaleError) else 0,
            },
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
