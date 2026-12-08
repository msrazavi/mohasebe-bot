from zoneinfo import ZoneInfo

from app import groups, habits, views
from app.bale import Event, message
from app.calendar import format_date
from app.db import all_rows, one
from app.domain import RuleError, Status, measurement
from app.forms import begin, clear, fields, prompt, save, wizard
from app.group_flow import group_flow, invite_preview
from app.queue import generate
from app.text import (
    HABIT_STATES,
    HELP,
    PRIVACY,
    RECORDED,
    STALE,
    STATUS,
    command,
    menu,
    panel,
    record_choices,
)

TZ = "منطقهٔ زمانی IANA را بنویس؛ نمونه: Asia/Tehran"


def route(db, event: Event, now, notify, deep_link=""):
    user = one(
        db,
        """INSERT INTO users(bale_user_id,chat_id,name,username) VALUES (%s,%s,%s,%s)
         ON CONFLICT(bale_user_id) DO UPDATE SET chat_id=excluded.chat_id,name=excluded.name,
         username=excluded.username RETURNING *""",
        event.user,
        event.chat,
        event.name,
        event.username,
    )
    uid = user["id"]
    state = one(db, "SELECT * FROM conversations WHERE user_id=%s AND expires_at>%s", uid, now)
    raw = (event.text or "").strip()
    start = raw == "/start" or raw.startswith("/start ")
    parts = (event.data or "").split(":")
    action = parts[1] if len(parts) >= 2 and parts[0] == "1" else ""
    args = parts[2:]
    day = now.astimezone(ZoneInfo(user["timezone"])).date()

    def number(pos=0):
        if (
            len(args) <= pos
            or not args[pos].isascii()
            or not args[pos].isdecimal()
            or len(args[pos]) > 18
        ):
            raise RuleError(STALE)
        return int(args[pos])

    if not user["consent_at"]:
        if action == "accept" and state and state["flow"] == "onboard":
            db.execute("UPDATE users SET consent_at=%s WHERE id=%s", (now, uid))
            save(db, uid, "timezone", 0, state["context"], now)
            return panel(TZ, [[command("انتخاب Asia/Tehran", "tehran")]])
        if start or not state:
            context = {}
            if raw.startswith("/start "):
                groups.throttle(db, uid, "invite_lookup", now, 8, 15)
                context["invite_code"] = raw.split(maxsplit=1)[1]
            save(db, uid, "onboard", 0, context, now)
        return message(PRIVACY, [[command("می‌پذیرم و ادامه می‌دهم", "accept")]])
    if start and raw != "/start":
        return invite_preview(db, uid, raw.split(maxsplit=1)[1], now)
    if start or action in {"home", "cancel"} or raw in {"خانه", "لغو"}:
        clear(db, uid)
        return menu()
    if action == "back" or raw == "بازگشت":
        if state and state["flow"] in {"habit", "group"} and state["step"]:
            context = state["context"]
            step = state["step"] - 1
            for field in fields(state["flow"], context["answers"])[step:]:
                context["answers"].pop(field, None)
            save(db, uid, state["flow"], step, context, now)
            return prompt(state["flow"], step, context)
        clear(db, uid)
        return menu()
    if action == "help" or raw == "/help":
        return panel(HELP)
    if action == "settings":
        save(db, uid, "timezone", 0, {}, now)
        return panel(
            f"منطقهٔ زمانی فعلی: {user['timezone']}\n{TZ}",
            [[command("انتخاب Asia/Tehran", "tehran")]],
        )
    if state and state["flow"] == "timezone" and (raw or action == "tehran"):
        habits.set_timezone(db, uid, "Asia/Tehran" if action == "tehran" else raw, now)
        clear(db, uid)
        if state["context"].get("invite_code"):
            return invite_preview(db, uid, state["context"]["invite_code"], now)
        return menu()
    if action in {"today", "gr", "final", "pr"}:
        if action in {"gr", "final"}:
            groups.member(db, uid, number())
        generate(db, now, uid)
    if action == "today":
        return views.today(db, uid, day, now, number() if args else 0)
    if action == "habits":
        items = all_rows(
            db, "SELECT id,title,status FROM habits WHERE owner_id=%s ORDER BY id", uid
        )
        page = number() if args else 0
        return panel(
            "عادت‌های من",
            [
                [command(f"{row['title']} · {HABIT_STATES[row['status']]}", "habit", row["id"])]
                for row in items[page * 8 : page * 8 + 8]
            ]
            + views.pages(items, "habits", page)
            + [[command("افزودن عادت", "newh")]],
        )
    if action == "habit":
        return views.details(db, uid, number())
    if action == "history":
        return views.history(db, uid, number(), number(1))
    if action == "ghist":
        return views.history(db, uid, number(1), number(2), number())
    if action == "newh":
        return begin(db, uid, "habit", now)
    if action == "edit":
        views.details(db, uid, number())
        return begin(db, uid, "habit", now, habit_id=number())
    if action in {"confirmarc", "confirmdel"}:
        views.details(db, uid, number())
        return panel(
            "سوابق باقی می‌مانند و یادآوری‌ها متوقف می‌شوند. تأیید می‌کنی؟",
            [[command("تأیید", "arc" if action == "confirmarc" else "del", number())]],
        )
    if action in {"pause", "resume", "arc", "del"}:
        habits.change_status(
            db,
            uid,
            number(),
            {"pause": "paused", "resume": "active", "arc": "archived", "del": "deleted"}[action],
            now,
        )
        return panel("وضعیت عادت تغییر کرد.")
    if action in {"entry", "done", "no", "reset"}:
        item = habits.occurrence(db, uid, number())
        if action == "entry":
            current = STATUS[item["status"]]
            if item["value"] is not None:
                current += f" · {item['value']} {item['unit']}"
            return panel(
                f"{item['title']} · {format_date(item['local_day'])}\n{current}",
                record_choices(number()),
            )
        if action == "done" and item["kind"] != "boolean":
            save(db, uid, "measure", 0, {"item": number()}, now)
            return panel(
                f"مقدار واقعی ({item['unit']}) را بنویس یا «-» بفرست.",
                [[command("ثبت بدون مقدار", "skipmeasure", number())]],
            )
        outcomes: dict[str, Status] = {"done": "completed", "no": "not_done", "reset": "unanswered"}
        habits.record(
            db,
            uid,
            number(),
            outcomes[action],
            None,
            now,
        )
        clear(db, uid)
        return panel(RECORDED)
    if state and state["flow"] == "measure" and (raw or action == "skipmeasure"):
        item = state["context"]["item"]
        if action == "skipmeasure" and number() != item:
            raise RuleError(STALE)
        habits.record(db, uid, item, "completed", measurement(raw), now)
        clear(db, uid)
        return panel(RECORDED)
    if action == "reports":
        return panel(
            "بازهٔ گزارش فردی", [[command(label, "pr", mode) for mode, label in views.WINDOWS]]
        )
    if action == "pr" and len(args) == 1:
        return views.reports(db, uid, day, args[0], now)
    if action in {"gr", "final"}:
        return views.reports(
            db, uid, day, args[1] if len(args) == 2 else "d", now, number(), action == "final"
        )
    reply = group_flow(db, uid, action, args, number, raw, state, now, notify, deep_link)
    if reply:
        return reply
    if state and state["flow"] in {"habit", "group"}:
        if action == "choice" and len(args) == 2:
            return wizard(db, uid, state, args[1], now, args[0])
        if raw:
            return wizard(db, uid, state, raw, now)
    if event.callback:
        raise RuleError(STALE)
    return menu()
