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

import psycopg

from app.bale import Bale, BaleError, ConfigError
from app.bale import valid_token as valid_bale_token
from app.db import all_rows, connect, migrate, one
from app.runtime import background, poll

MIGRATIONS = Path(__file__).resolve().parent.parent / "migrations"
DATABASE_HINT = (
    "check DATABASE_URL and APP_DB_PASSWORD in the deploy .env; "
    "an already initialised volume keeps the original password"
)
TOKEN_HINT = "Bale rejected the token; issue a new token in @botfather and update BALE_TOKEN in the deploy .env"


class Structured(logging.Formatter):
    def format(self, record):
        return json.dumps(
            {
                "time": datetime.now(UTC).isoformat(),
                "severity": record.levelname,
                "event": record.getMessage(),
                **{
                    key: record.__dict__[key]
                    for key in ("job_id", "update_id", "code", "kind", "hint")
                    if key in record.__dict__
                },
            }
        )


def preflight():
    raw = os.environ.get("DATABASE_URL", "").strip()
    if not raw:
        raise ConfigError("DATABASE_URL is missing; set it in the deploy .env")
    url = urlsplit(raw)
    if url.scheme not in {"postgres", "postgresql"} or not url.hostname or not url.path.strip("/"):
        raise ConfigError(
            "DATABASE_URL must look like postgresql://mohasebe:PASSWORD@db:5432/mohasebe"
        )
    return url


def migration_state(db):
    applied = {row["version"] for row in all_rows(db, "SELECT version FROM schema_versions")}
    expected = {path.name for path in MIGRATIONS.glob("[0-9]*.sql")}
    return sorted(expected - applied), sorted(applied - expected)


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
        raise ConfigError("only UPDATE_MODE=polling is implemented")
    deep_link = os.getenv("BALE_DEEP_LINK_TEMPLATE", "")
    if deep_link:
        uri = urlsplit(deep_link)
        if uri.scheme != "https" or uri.netloc != "ble.ir" or deep_link.count("{code}") != 1:
            raise ConfigError("invalid deep link template")
    Health.started_at = datetime.now(UTC)
    try:
        with connect() as db:
            one(db, "SELECT 1")
    except Exception:
        logging.getLogger("mohasebe").error("database_check_failed", extra={"hint": DATABASE_HINT})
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


def doctor(bale: Bale) -> int:
    failures = 0

    def report(label, passed, detail=""):
        nonlocal failures
        if not passed:
            failures += 1
        suffix = f" - {detail}" if detail else ""
        print(f"{'OK  ' if passed else 'FAIL'} {label}{suffix}")

    try:
        url = preflight()
    except ConfigError as error:
        report("DATABASE_URL format", False, str(error))
        url = None
    else:
        report(
            "DATABASE_URL format", True, f"{url.hostname}:{url.port or 5432}/{url.path.strip('/')}"
        )
    if url is not None:
        try:
            db = connect()
            one(db, "SELECT 1")
        except Exception as error:
            report("database connection", False, f"{type(error).__name__}; {DATABASE_HINT}")
        else:
            report("database connection", True)
            try:
                pending, unknown = migration_state(db)
            except Exception as error:
                report(
                    "database schema", False, f"{type(error).__name__}; run: python -m app migrate"
                )
            else:
                report(
                    "database schema",
                    not pending and not unknown,
                    f"pending={pending} unknown={unknown}" if pending or unknown else "up to date",
                )
            finally:
                db.close()
    mode = os.getenv("UPDATE_MODE", "polling")
    report("UPDATE_MODE", mode == "polling", f"{mode} (only polling is implemented)")
    if not valid_bale_token(os.getenv("BALE_TOKEN", "")):
        report("BALE_TOKEN format", False, "set the token issued by @botfather in the deploy .env")
        return 1 if failures else 0
    try:
        me = bale.get_me()
        report("Bale token accepted", True, f"bot id {me['id']}")
        active = bale.webhook_active()
        report(
            "webhook disabled for polling",
            not active,
            "a webhook is active; stop the other consumer and run: python -m app delete-webhook",
        )
    except BaleError as error:
        report("Bale token", False, TOKEN_HINT if error.code == 401 else f"BaleError {error.code}")
    print("RESULT:", "ok" if not failures else f"{failures} check(s) failed")
    return 1 if failures else 0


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
            "doctor",
        ],
    )
    args = parser.parse_args()
    try:
        if args.command in {"status", "migrate"}:
            preflight()
            if args.command == "status":
                print(json.dumps(snapshot(), default=str, ensure_ascii=False))
            else:
                with connect() as db:
                    migrate(db, MIGRATIONS)
            return 0
        bale = Bale(os.getenv("BALE_TOKEN", ""))
        try:
            match args.command:
                case "run":
                    preflight()
                    run(bale)
                case "doctor":
                    return doctor(bale)
                case "get-me":
                    me = bale.get_me()
                    print(
                        json.dumps(
                            {"ok": True, "id": me["id"], "username": me.get("username")},
                            ensure_ascii=False,
                        )
                    )
                case "webhook-status":
                    print(json.dumps({"active": bale.webhook_active()}))
                case "delete-webhook":
                    bale.delete_webhook()
                case "set-commands":
                    bale.commands()
        finally:
            bale.close()
    except Exception as exc:
        extra = {
            "kind": type(exc).__name__,
            "code": exc.code if isinstance(exc, BaleError) else 0,
        }
        if isinstance(exc, BaleError) and exc.code == 401:
            extra["hint"] = TOKEN_HINT
        elif isinstance(exc, ConfigError):
            extra["hint"] = str(exc)
        elif isinstance(exc, psycopg.Error):
            extra["hint"] = DATABASE_HINT
        logging.getLogger("mohasebe").error(
            "command_failed",
            extra=extra,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
