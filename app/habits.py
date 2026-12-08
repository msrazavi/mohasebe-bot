from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from psycopg.types.json import Jsonb

from app.db import all_rows, one
from app.domain import RuleError, Schedule, Status, summarize


def audit(db, actor, kind, entity, before, after, now, reason=None):
    db.execute(
        """INSERT INTO audit_log(actor_id,kind,entity_id,before_data,after_data,reason,happened_at)
           VALUES (%s,%s,%s,%s,%s,%s,%s)""",
        (actor, kind, entity, Jsonb(before), Jsonb(after), reason, now),
    )


def configure(db, actor, data, schedule: Schedule, now, habit_id=None, group_id=None):
    title, description, kind, target, unit = (
        data[key] for key in ("title", "description", "kind", "target", "unit")
    )
    if (
        not 1 <= len(title) <= 80
        or len(description) > 240
        or kind not in {"boolean", "quantity", "duration"}
        or (kind != "boolean" and (target is None or target <= 0 or not 1 <= len(unit) <= 24))
        or (kind == "boolean" and (target is not None or unit is not None))
    ):
        raise RuleError("عنوان، نوع یا هدف عادت معتبر نیست.")
    if group_id is not None:
        from app.groups import owner

        owner(db, actor, group_id)
    if habit_id is None:
        row = one(
            db,
            """INSERT INTO habits(owner_id,group_id,title,description,kind,target,
                           unit,active_since) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
            actor if group_id is None else None,
            group_id,
            title,
            description,
            kind,
            target,
            unit,
            now,
        )
        habit_id = row["id"]
    else:
        row = one(
            db,
            """UPDATE habits SET title=%s, description=%s, kind=%s,
                         target=%s, unit=%s, active_since=%s
                         WHERE id=%s AND status IN ('active','paused')
                         AND (owner_id=%s OR group_id=%s) RETURNING id""",
            title,
            description,
            kind,
            target,
            unit,
            now,
            habit_id,
            actor,
            group_id,
        )
        if not row:
            raise RuleError("این عادت قابل ویرایش نیست.")
        cancel(db, now, habit_id=habit_id, future_only=True)
    db.execute(
        """INSERT INTO schedules VALUES (%s,%s,%s,%s,%s,%s,%s)
                  ON CONFLICT(habit_id) DO UPDATE SET frequency=excluded.frequency,
                  days=excluded.days,reminder_time=excluded.reminder_time,
                  deadline_minutes=excluded.deadline_minutes,followups=excluded.followups,
                  interval_minutes=excluded.interval_minutes""",
        (
            habit_id,
            schedule.frequency,
            list(schedule.days),
            schedule.clock,
            schedule.deadline_minutes,
            schedule.followups,
            schedule.interval_minutes,
        ),
    )
    return habit_id


def cancel(db, now, *, habit_id=None, user_id=None, group_id=None, future_only=False):
    db.execute(
        """
        UPDATE outbox j SET status='cancelled', body=NULL FROM occurrences o JOIN habits h
          ON h.id=o.habit_id WHERE j.occurrence_id=o.id AND j.status IN ('pending','processing')
          AND (%s::bigint IS NULL OR h.id=%s) AND (%s::bigint IS NULL OR o.user_id=%s)
          AND (%s::bigint IS NULL OR h.group_id=%s) AND (NOT %s OR j.run_at>=%s)
        """,
        (habit_id, habit_id, user_id, user_id, group_id, group_id, future_only, now),
    )


def change_status(db, actor, habit, status, now):
    if status not in {"active", "paused", "archived", "deleted"}:
        raise RuleError("وضعیت معتبر نیست.")
    previous = one(
        db, "SELECT status FROM habits WHERE id=%s AND owner_id=%s FOR UPDATE", habit, actor
    )
    if not previous or previous["status"] in {"archived", "deleted"}:
        raise RuleError("این عادت قابل تغییر نیست.")
    if previous["status"] == status:
        return
    db.execute("UPDATE habits SET status=%s,active_since=%s WHERE id=%s", (status, now, habit))
    if status != "active":
        cancel(db, now, habit_id=habit)
    audit(db, actor, "habit_status", habit, previous, {"status": status}, now)


def occurrence(db, actor, occurrence_id):
    row = one(
        db,
        """SELECT o.*, h.title, h.group_id, e.value FROM occurrences o
                     JOIN habits h ON h.id=o.habit_id
                     LEFT JOIN entries e ON e.occurrence_id=o.id
                     WHERE o.id=%s AND o.user_id=%s""",
        occurrence_id,
        actor,
    )
    if not row:
        raise RuleError("این ثبت در دسترس نیست.")
    return row


def record(
    db,
    actor: int,
    occurrence_id: int,
    status: Status,
    value: Decimal | None,
    now: datetime,
    reason: str | None = None,
):
    if status not in {"completed", "not_done", "unanswered"}:
        raise RuleError("وضعیت معتبر نیست.")
    lock = one(
        db, "SELECT id FROM occurrences WHERE id=%s AND user_id=%s FOR UPDATE", occurrence_id, actor
    )
    if not lock:
        raise RuleError("فقط می‌توانی سابقهٔ خودت را تغییر دهی.")
    row = occurrence(db, actor, occurrence_id)
    if now < row["due_at"] and row["local_day"] != now.astimezone(ZoneInfo(row["zone"])).date():
        raise RuleError("این موعد هنوز نرسیده است.")
    if value is not None and (
        status != "completed"
        or row["kind"] == "boolean"
        or not value.is_finite()
        or not 0 <= value <= 999999999
    ):
        raise RuleError("مقدار با نوع ثبت سازگار نیست.")
    if row["status"] == status and row["value"] == value:
        return False
    db.execute("UPDATE occurrences SET status=%s WHERE id=%s", (status, occurrence_id))
    db.execute(
        """INSERT INTO entries VALUES (%s,%s,%s,%s,%s)
                  ON CONFLICT(occurrence_id) DO UPDATE SET value=excluded.value,
                  unit=excluded.unit, actor_id=excluded.actor_id, updated_at=excluded.updated_at""",
        (occurrence_id, actor, value, row["unit"], now),
    )

    def status_value(raw):
        return None if raw is None else str(raw)

    audit(
        db,
        actor,
        "entry",
        occurrence_id,
        {"status": row["status"], "value": status_value(row["value"]), "unit": row["unit"]},
        {"status": status, "value": status_value(value), "unit": row["unit"]},
        now,
        reason,
    )
    if status != "unanswered":
        db.execute(
            """UPDATE outbox SET status='cancelled',body=NULL WHERE occurrence_id=%s
                      AND status IN ('pending','processing')""",
            (occurrence_id,),
        )
    return True


def schedule_from(row):
    return Schedule(
        row["frequency"],
        tuple(row["days"]),
        row["reminder_time"],
        row["deadline_minutes"],
        row["followups"],
        row["interval_minutes"],
    )


def report(db, member, start: date, end: date, now: datetime, group=None):
    rows = all_rows(
        db,
        """SELECT o.habit_id,o.status,o.closes_at,o.local_day,h.title
                           FROM occurrences o JOIN habits h ON h.id=o.habit_id
                           WHERE o.user_id=%s AND h.group_id IS NOT DISTINCT FROM %s::bigint
                           AND o.local_day<=%s ORDER BY o.local_day,o.id""",
        member,
        group,
        end,
    )
    habits: dict[tuple[int, str], list[tuple[str, bool]]] = {}
    window = []
    for row in rows:
        habits.setdefault((row["habit_id"], row["title"]), []).append(
            (row["status"], row["closes_at"] <= now)
        )
        if row["local_day"] >= start:
            window.append(row["status"])
    return summarize(window, []), [
        (key[1], summarize([], history)) for key, history in habits.items()
    ]


def set_timezone(db, actor, name, now):
    from zoneinfo import ZoneInfoNotFoundError

    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        raise RuleError("منطقهٔ زمانی IANA مانند Asia/Tehran وارد کن.") from None
    previous = one(db, "SELECT timezone FROM users WHERE id=%s FOR UPDATE", actor)
    if previous["timezone"] != name:
        db.execute("UPDATE users SET timezone=%s WHERE id=%s", (name, actor))
        reschedule = all_rows(
            db,
            """SELECT o.id,o.local_day,s.* FROM occurrences o
            JOIN schedules s ON s.habit_id=o.habit_id JOIN habits h ON h.id=o.habit_id
            WHERE o.user_id=%s AND o.due_at>%s AND o.status='unanswered' AND h.status='active'
            AND NOT EXISTS (SELECT 1 FROM outbox j WHERE j.occurrence_id=o.id
            AND j.status<>'pending') FOR UPDATE OF o""",
            actor,
            now,
        )
        for row in reschedule:
            due, deadline = schedule_from(row).timing(row["local_day"], ZoneInfo(name))
            closes = deadline or datetime.combine(
                row["local_day"] + timedelta(days=1), time(), ZoneInfo(name)
            ).astimezone(UTC)
            db.execute(
                """UPDATE occurrences SET due_at=%s, deadline_at=%s, closes_at=%s,
                          zone=%s WHERE id=%s""",
                (due, deadline, closes, name, row["id"]),
            )
            for ordinal, run, expiry in schedule_from(row).reminders(due, deadline):
                db.execute(
                    """UPDATE outbox SET run_at=%s, expires_at=%s
                      WHERE occurrence_id=%s AND dedupe_key=%s AND status='pending'""",
                    (run, expiry, row["id"], f"r:{row['id']}:{ordinal}"),
                )
        audit(db, actor, "timezone", actor, previous, {"timezone": name}, now)
