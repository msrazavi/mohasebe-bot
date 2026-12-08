import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from threading import Event

import psycopg
from psycopg.types.json import Jsonb

from app.bale import Bale, BaleError, parse, split_text
from app.conversation import panel, route
from app.db import connect, one
from app.domain import RuleError
from app.queue import enqueue, generate, logger, process_outbox


def utcnow():
    return datetime.now(UTC)


def heartbeat(db, key):
    db.execute(
        """INSERT INTO cursors VALUES (%s,0,now()) ON CONFLICT(name)
                  DO UPDATE SET updated_at=excluded.updated_at""",
        (key,),
    )


def ingest(db, raw, offset=0):
    latest = offset
    callbacks = []
    with db.transaction():
        for row in raw:
            update_id = row.get("update_id") if isinstance(row, dict) else None
            if type(update_id) is not int or not 0 <= update_id < 2**63 - 1:
                logger.warning("invalid_update")
                continue
            latest = max(latest, update_id + 1)
            event = parse(row)
            if event is None:
                continue
            inserted = one(
                db,
                """INSERT INTO incoming_updates(update_id,payload) VALUES (%s,%s)
                           ON CONFLICT DO NOTHING RETURNING update_id""",
                update_id,
                Jsonb(asdict(event)),
            )
            if inserted and event.callback:
                callbacks.append(event.callback)
        db.execute(
            """INSERT INTO cursors VALUES ('bale_offset',%s,now()) ON CONFLICT(name)
                      DO UPDATE SET value=greatest(cursors.value,excluded.value),updated_at=now()""",
            (latest,),
        )
    return latest, callbacks


def poll(bale: Bale, stop: Event):
    attempts = 0
    with ThreadPoolExecutor(max_workers=4) as acks:
        while not stop.is_set():
            try:
                with connect() as db:
                    if not one(db, "SELECT pg_try_advisory_lock(913702) AS held")["held"]:
                        stop.wait(5)
                        continue
                    if bale.webhook_active():
                        logger.error("webhook_active")
                        stop.wait(60)
                        continue
                    bale.get_me()
                    offset = one(db, "SELECT value FROM cursors WHERE name='bale_offset'")
                    position = offset["value"] if offset else 0
                    verified = utcnow()
                    while not stop.is_set():
                        if utcnow() - verified >= timedelta(minutes=5):
                            if bale.webhook_active():
                                raise BaleError(409)
                            verified = utcnow()
                        position, callbacks = ingest(db, bale.updates(position), position)
                        for callback in callbacks:
                            acks.submit(acknowledge, bale, callback)
                        attempts = 0
                        stop.wait(0.5)
            except (BaleError, psycopg.Error) as exc:
                attempts = min(attempts + 1, 8)
                code = exc.code if isinstance(exc, BaleError) else 0
                retry = exc.retry_after if isinstance(exc, BaleError) else 0
                logger.warning("poll_error", extra={"code": code})
                stop.wait(max(retry, 300 if code in {401, 403} else min(120, 2**attempts)))


def acknowledge(bale, callback):
    try:
        bale.ack(callback)
    except BaleError as exc:
        logger.info("ack_error", extra={"code": exc.code})


def work_update(db, now, deep_link="", route_fn=route):
    from app.bale import Event as BaleEvent

    update_id = None
    try:
        with db.transaction():
            item = one(
                db,
                """SELECT * FROM incoming_updates WHERE status='pending'
                         ORDER BY update_id LIMIT 1 FOR UPDATE""",
            )
            if not item or item["available_at"] > now:
                return False
            update_id = item["update_id"]
            event = BaleEvent(**item["payload"])
            sequence = 0

            def notify(chat, body):
                nonlocal sequence
                for part in split_text(body["text"]):
                    enqueue(
                        db,
                        f"u:{update_id}:{sequence}",
                        chat,
                        {**body, "text": part},
                        now,
                        now + timedelta(hours=1),
                    )
                    sequence += 1

            try:
                reply = route_fn(db, event, now, notify, deep_link)
            except RuleError as error:
                reply = panel(str(error))
            notify(event.chat, reply)
            db.execute(
                """UPDATE incoming_updates SET status='processed',processed_at=%s,payload=NULL
                          WHERE update_id=%s""",
                (now, update_id),
            )
        return True
    except Exception as exc:
        if update_id is None:
            raise
        logger.error("update_error", extra={"update_id": update_id, "kind": type(exc).__name__})
        with db.transaction():
            attempts = one(
                db, "SELECT attempts FROM incoming_updates WHERE update_id=%s FOR UPDATE", update_id
            )
            count = attempts["attempts"] + 1
            db.execute(
                """UPDATE incoming_updates SET attempts=%s,available_at=%s,
                         status=CASE WHEN %s THEN 'failed' ELSE 'pending' END,
                         payload=CASE WHEN %s THEN NULL ELSE payload END WHERE update_id=%s""",
                (count, now + timedelta(seconds=2**count), count >= 5, count >= 5, update_id),
            )
        return True


def clean(db, now):
    db.execute("DELETE FROM conversations WHERE expires_at<=%s", (now,))
    db.execute("DELETE FROM rate_limits WHERE since<%s", (now - timedelta(days=1),))


def background(bale, stop, role, deep_link=""):
    locks = {"work": 913703, "send": 913704}
    while not stop.is_set():
        try:
            with connect() as db:
                if not one(db, "SELECT pg_try_advisory_lock(%s) AS held", locks[role])["held"]:
                    stop.wait(5)
                    continue
                next_tick = utcnow()
                while not stop.is_set():
                    now = utcnow()
                    if now >= next_tick:
                        if role == "work":
                            with db.transaction():
                                generate(db, now)
                                clean(db, now)
                        heartbeat(db, role)
                        next_tick = now + timedelta(seconds=30)
                    if role == "work":
                        stop.wait(0 if work_update(db, now, deep_link) else 0.25)
                    else:
                        stop.wait(0.15 if process_outbox(db, bale, utcnow) else 0.5)
        except Exception as exc:
            logging.getLogger("mohasebe").error(
                "background_error", extra={"kind": type(exc).__name__}
            )
            stop.wait(3)
