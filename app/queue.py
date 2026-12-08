import logging
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from psycopg.types.json import Jsonb

from app.bale import Bale, BaleError
from app.db import all_rows, one
from app.habits import schedule_from
from app.text import reminder

logger = logging.getLogger("mohasebe")


def enqueue(db, key, chat, body, run, expires, occurrence=None):
    db.execute(
        """INSERT INTO outbox(occurrence_id,dedupe_key,chat_id,body,run_at,expires_at)
                  VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT(dedupe_key) DO NOTHING""",
        (occurrence, key, chat, Jsonb(body), run, expires),
    )


def generate(db, now: datetime, only_user=None):
    one(db, "SELECT pg_advisory_xact_lock(913701)")
    cursor = one(db, "SELECT updated_at FROM cursors WHERE name='schedule'")
    since = max(cursor["updated_at"], now - timedelta(days=30)) if cursor else now
    rows = all_rows(
        db,
        """
        SELECT h.id AS habit_id,h.title,h.kind,h.unit,s.*,u.id AS user_id,u.chat_id,u.timezone,
          greatest(h.active_since,coalesce(m.joined_at,h.active_since)) AS start_at,g.starts,g.ends
        FROM habits h JOIN schedules s ON s.habit_id=h.id
        LEFT JOIN groups g ON g.id=h.group_id LEFT JOIN memberships m
          ON m.group_id=g.id AND m.left_at IS NULL
        JOIN users u ON u.id=coalesce(h.owner_id,m.user_id)
        WHERE h.status='active' AND g.archived_at IS NULL AND u.consent_at IS NOT NULL
         AND (%s::bigint IS NULL OR u.id=%s)
        """,
        only_user,
        only_user,
    )
    for row in rows:
        zone = ZoneInfo(row["timezone"])
        schedule = schedule_from(row)
        today = now.astimezone(zone).date()
        eligible = row["start_at"].astimezone(zone).date()
        day = max(eligible, since.astimezone(zone).date() - timedelta(days=1))
        day = max(day, row["starts"] or day)
        end = min(today, row["ends"] or today)
        while day <= end:
            if schedule.matches(day):
                due, deadline = schedule.timing(day, zone)
                closes = deadline or datetime.combine(
                    day + timedelta(days=1), time(), zone
                ).astimezone(UTC)
                occ = one(
                    db,
                    """INSERT INTO occurrences(habit_id,user_id,local_day,zone,due_at,
                    deadline_at,closes_at,kind,unit) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT(habit_id,user_id,local_day) DO NOTHING RETURNING id""",
                    row["habit_id"],
                    row["user_id"],
                    day,
                    row["timezone"],
                    due,
                    deadline,
                    closes,
                    row["kind"],
                    row["unit"],
                )
                if occ:
                    for ordinal, run, expiry in schedule.reminders(due, deadline):
                        enqueue(
                            db,
                            f"r:{occ['id']}:{ordinal}",
                            row["chat_id"],
                            reminder(row["title"], occ["id"]),
                            run,
                            expiry,
                            occ["id"],
                        )
            day += timedelta(days=1)
    if only_user is None:
        db.execute(
            """INSERT INTO cursors VALUES ('schedule',0,%s)
                      ON CONFLICT(name) DO UPDATE SET updated_at=excluded.updated_at""",
            (now,),
        )


def claim(db, now):
    db.execute(
        """UPDATE outbox SET status='missed',body=NULL,lease_until=NULL
        WHERE status IN ('pending','processing') AND expires_at<=%s
        AND (lease_until IS NULL OR lease_until<=%s)""",
        (now, now),
    )
    db.execute(
        """UPDATE outbox SET status='failed',body=NULL,lease_until=NULL
        WHERE status='processing' AND attempts>=5 AND lease_until<=%s""",
        (now,),
    )
    return one(
        db,
        """
        WITH next AS (
          SELECT id FROM outbox
          WHERE (status='pending' OR (status='processing' AND lease_until<=%s))
          AND run_at<=%s AND expires_at>%s AND attempts<5
          AND NOT EXISTS (SELECT 1 FROM cursors WHERE name='bale_cooldown' AND updated_at>%s)
          ORDER BY (occurrence_id IS NOT NULL),run_at,id LIMIT 1 FOR UPDATE SKIP LOCKED
        )
        UPDATE outbox SET status='processing', attempts=attempts+1, lease_until=%s
        WHERE id IN (SELECT id FROM next) RETURNING *
        """,
        now,
        now,
        now,
        now,
        now + timedelta(seconds=45),
    )


def process_outbox(db, bale: Bale, clock) -> bool:
    with db.transaction():
        row = claim(db, clock())
    if not row:
        return False
    with db.transaction():
        if row["occurrence_id"]:
            one(db, "SELECT id FROM occurrences WHERE id=%s FOR UPDATE", row["occurrence_id"])
        current = one(
            db,
            """SELECT j.*,o.status AS outcome,h.status AS habit_status,
            g.archived_at,m.left_at FROM outbox j LEFT JOIN occurrences o ON o.id=j.occurrence_id
            LEFT JOIN habits h ON h.id=o.habit_id LEFT JOIN groups g ON g.id=h.group_id
            LEFT JOIN memberships m ON m.group_id=h.group_id AND m.user_id=o.user_id
            WHERE j.id=%s FOR UPDATE OF j""",
            row["id"],
        )
        now = clock()
        if current["status"] != "processing" or current["attempts"] != row["attempts"]:
            return True
        outcome = "sent"
        retry = now
        code = None
        if current["expires_at"] <= now:
            outcome = "missed"
        elif current["outcome"] and (
            current["outcome"] != "unanswered"
            or current["habit_status"] != "active"
            or current["archived_at"]
            or current["left_at"]
        ):
            outcome = "cancelled"
        else:
            try:
                bale.send(current["chat_id"], current["body"])
            except BaleError as error:
                code = error.code
                retry = now + timedelta(seconds=max(error.retry_after, 2 ** row["attempts"]))
                if error.code == 429:
                    db.execute(
                        """INSERT INTO cursors VALUES ('bale_cooldown',0,%s)
                       ON CONFLICT(name) DO UPDATE SET updated_at=greatest(cursors.updated_at,
                       excluded.updated_at)""",
                        (retry,),
                    )
                if error.retryable and row["attempts"] < 5:
                    outcome = "pending" if retry < current["expires_at"] else "missed"
                else:
                    outcome = "failed"
                logger.warning("bale_send", extra={"job_id": row["id"], "code": code})
        db.execute(
            """UPDATE outbox SET status=%s,run_at=CASE WHEN %s='pending' THEN %s ELSE run_at END,
                        lease_until=NULL,body=CASE WHEN %s='pending' THEN body ELSE NULL END,
                        last_error=%s WHERE id=%s""",
            (outcome, outcome, retry, outcome, code, row["id"]),
        )
    return True
