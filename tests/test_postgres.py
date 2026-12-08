import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from uuid import uuid4

import httpx
import psycopg
import pytest
from psycopg import sql

from app import groups, habits
from app.bale import Bale
from app.db import all_rows, connect, migrate, one
from app.domain import RuleError, Schedule
from app.queue import generate, process_outbox
from app.runtime import ingest, work_update

pytestmark = pytest.mark.integration
NOW = datetime.now(UTC).replace(hour=9, minute=0, second=0, microsecond=0)


@pytest.fixture
def database(monkeypatch):
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is unset")
    schema = "qa_" + uuid4().hex
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        monkeypatch.setenv("DATABASE_URL", url)
        monkeypatch.setenv("PGOPTIONS", "-c search_path=" + schema)
        try:
            with connect() as test:
                migrate(test)
                migrate(test)
                yield test
        finally:
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def person(db, number):
    return one(
        db,
        """INSERT INTO users(bale_user_id,chat_id,name,timezone,consent_at)
        VALUES (%s,%s,%s,'UTC',%s) RETURNING id""",
        number,
        number,
        str(number),
        NOW,
    )["id"]


def configure(db, actor, kind="boolean", group=None):
    return habits.configure(
        db,
        actor,
        {
            "title": "قرآن",
            "description": "",
            "kind": kind,
            "target": Decimal("2") if kind != "boolean" else None,
            "unit": "صفحه" if kind != "boolean" else None,
        },
        Schedule("daily", (), time(9), 120, 3, 30),
        NOW,
        group_id=group,
    )


def test_concurrent_revisions_and_report(database):
    db = database
    user, outsider = person(db, 2**40), person(db, 2**40 + 1)
    habit = configure(db, user, "quantity")
    with db.transaction():
        generate(db, NOW)
    item = one(db, "SELECT id FROM occurrences WHERE habit_id=%s", habit)["id"]

    def record_once(_):
        with connect() as rival, rival.transaction():
            return habits.record(rival, user, item, "completed", Decimal("2"), NOW)

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(record_once, range(2))).count(True) == 1
    with pytest.raises(RuleError), db.transaction():
        habits.record(db, outsider, item, "not_done", None, NOW)
    assert one(db, "SELECT count(*) FROM outbox WHERE status='cancelled'")["count"] == 4
    with db.transaction():
        habits.record(db, user, item, "unanswered", None, NOW, "اصلاح")
    versions = all_rows(db, "SELECT * FROM audit_log WHERE kind='entry' ORDER BY id")
    assert len(versions) == 2 and versions[1]["before_data"]["status"] == "completed"
    assert versions[1]["reason"] == "اصلاح"
    summary, _ = habits.report(db, user, NOW.date(), NOW.date(), NOW)
    assert (summary.due, summary.unanswered, summary.not_done) == (1, 1, 0)


def test_group_consent_expiry_approval_and_permissions(database):
    db = database
    admin, joiner, other = [person(db, number) for number in range(1, 4)]
    with db.transaction():
        group = groups.create(
            db,
            admin,
            "چالش",
            "",
            "challenge",
            NOW.date(),
            (NOW + timedelta(days=2)).date(),
            "۵۰٪",
            NOW,
        )
        code = groups.make_invite(db, admin, group, NOW, days=1, uses=2)
        invitation = groups.lookup_invite(db, code, NOW)["id"]
    with pytest.raises(RuleError):
        groups.lookup_invite(db, code, NOW + timedelta(days=1))
    with pytest.raises(RuleError):
        groups.request(db, joiner, invitation, group, NOW, consent=False)
    with db.transaction():
        request, created = groups.request(db, joiner, invitation, group, NOW, consent=True)
        assert created
        assert groups.request(db, joiner, invitation, group, NOW, consent=True) == (request, False)
    with pytest.raises(RuleError), db.transaction():
        groups.decide(db, other, group, request, True, NOW)
    with db.transaction():
        assert groups.decide(db, admin, group, request, True, NOW) == joiner
        denied, _ = groups.request(db, other, invitation, group, NOW, consent=True)
        assert groups.decide(db, admin, group, denied, False, NOW) == other
        shared = configure(db, admin, group=group)
        generate(db, NOW)
    assert len(groups.members(db, joiner, group)) == 2
    entry = one(db, "SELECT id FROM occurrences WHERE user_id=%s AND habit_id=%s", joiner, shared)
    with pytest.raises(RuleError), db.transaction():
        habits.record(db, admin, entry["id"], "completed", None, NOW)
    assert len(all_rows(db, "SELECT id FROM occurrences WHERE habit_id=%s", shared)) == 2


def test_catchup_outbox_retry_and_timezone(database):
    db = database
    user = person(db, 7)
    configure(db, user)
    with db.transaction():
        generate(db, NOW)
    requests = []

    def send(request):
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(
                429, json={"ok": False, "error_code": 429, "parameters": {"retry_after": 60}}
            )
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 1}})

    bale = Bale("1:test", httpx.MockTransport(send))
    late = NOW + timedelta(minutes=65)
    assert process_outbox(db, bale, lambda: late)
    assert not process_outbox(db, bale, lambda: late + timedelta(seconds=10))
    assert process_outbox(db, bale, lambda: late + timedelta(minutes=1))
    assert len(requests) == 2
    assert not process_outbox(db, bale, lambda: NOW + timedelta(hours=3))
    assert one(db, "SELECT status FROM occurrences")["status"] == "unanswered"
    tomorrow = NOW + timedelta(days=1, hours=-1)
    with db.transaction():
        generate(db, tomorrow)
        habits.set_timezone(db, user, "Asia/Tehran", tomorrow)
    assert (
        one(db, "SELECT zone FROM occurrences WHERE local_day=%s", tomorrow.date())["zone"]
        == "Asia/Tehran"
    )
    bale.close()


def test_duplicate_inbox_and_wizard_restart(database):
    db = database

    def incoming(index, text=None, callback=None):
        user = {"id": 2**40, "is_bot": False, "first_name": "همراه"}
        chat = {"id": user["id"], "type": "private"}
        if callback:
            return {
                "update_id": index,
                "callback_query": {
                    "id": str(index),
                    "from": user,
                    "message": {"chat": chat},
                    "data": callback,
                },
            }
        return {"update_id": index, "message": {"from": user, "chat": chat, "text": text}}

    def drain(connection, count):
        for _ in range(count):
            assert work_update(connection, datetime.now(UTC) + timedelta(seconds=1))

    first = incoming(0, "/start")
    assert ingest(db, [first, first])[0] == 1
    drain(db, 1)
    events = [
        incoming(1, callback="1:accept"),
        incoming(2, callback="1:tehran"),
        incoming(3, callback="1:newh"),
        incoming(4, "مطالعه"),
    ]
    assert ingest(db, list(reversed(events)), 1) == (5, ["3", "2", "1"])
    drain(db, 4)
    with connect() as restarted:
        state = one(restarted, "SELECT * FROM conversations")
        assert state["context"]["answers"]["title"] == "مطالعه"
        ingest(
            restarted,
            [
                incoming(5, "-"),
                incoming(6, callback="1:choice:kind:boolean"),
                incoming(7, callback="1:choice:frequency:daily"),
                incoming(8, "۲۰:۳۰"),
                incoming(9, "-"),
                incoming(10, "-"),
            ],
            5,
        )
        drain(restarted, 6)
        assert one(restarted, "SELECT title FROM habits")["title"] == "مطالعه"
        assert (
            one(restarted, "SELECT count(*) FROM incoming_updates WHERE status='processed'")[
                "count"
            ]
            == 11
        )
