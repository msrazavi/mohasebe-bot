from app import groups, habits
from app.calendar import format_date, month_start, week_start
from app.db import all_rows, one
from app.domain import RuleError
from app.text import HABIT_STATES, KINDS, STALE, STATUS, command, panel

WINDOWS = [("d", "روزانه"), ("w", "هفتگی"), ("m", "ماهانه")]


def period(day, mode):
    if mode == "d":
        return day
    if mode == "w":
        return week_start(day)
    if mode == "m":
        return month_start(day)
    raise RuleError(STALE)


def scores(summary):
    return (
        f"تکمیل {summary.percent}٪ ({summary.completed} از {summary.due} موعد)؛ "
        f"انجام‌نشده {summary.not_done}، بی‌پاسخ {summary.unanswered}"
    )


def reports(db, uid, day, mode, now, gid=None, final=False):
    start = period(day, mode)
    targets = [{"id": uid, "name": "من"}]
    if gid is not None:
        group = groups.member(db, uid, gid)
        targets = groups.members(db, uid, gid)
        if final:
            if not group["ends"] or day <= group["ends"]:
                raise RuleError("گزارش پایانی پس از پایان چالش در دسترس است.")
            start, day = group["starts"], group["ends"]
    blocks = [f"گزارش {format_date(start)} تا {format_date(day)}"]
    for person in targets:
        summary, per_habit = habits.report(db, person["id"], start, day, now, gid)
        blocks.append(f"{person['name']}: {scores(summary)}")
        blocks.extend(
            f"  {title}: زنجیرهٔ جاری {item.current} / بهترین {item.best}"
            for title, item in per_habit
        )
    if final:
        blocks.append(f"معیار اعلام‌شده: {group['criterion']}")
    return panel("\n".join(blocks))


def today(db, uid, day, now, page):
    entries = all_rows(
        db,
        """SELECT o.*,h.title FROM occurrences o JOIN habits h ON h.id=o.habit_id
         WHERE o.user_id=%s AND o.local_day=%s AND h.status NOT IN ('deleted','archived')
         ORDER BY o.id""",
        uid,
        day,
    )
    complete = sum(row["status"] == "completed" for row in entries)
    ratio = round(100 * complete / len(entries)) if entries else 0
    lines = [f"امروز {format_date(day)} · {complete} از {len(entries)} موعد انجام شده · {ratio}٪"]
    _, summaries = habits.report(db, uid, day, day, now)
    streaks = {item[0]: item[1].current for item in summaries}
    rows = []
    for row in entries[page * 8 : page * 8 + 8]:
        status = (
            "منتظر پاسخ"
            if row["status"] == "unanswered" and row["closes_at"] > now
            else STATUS[row["status"]]
        )
        streak = streaks.get(row["title"])
        suffix = f" · زنجیرهٔ جاری {streak}" if streak is not None else ""
        lines.append(f"• {row['title']}: {status}{suffix}")
        rows.append([command(row["title"], "entry", row["id"])])
    return panel("\n".join(lines), rows + pages(entries, "today", page))


def pages(items, action, page, *prefix):
    row = []
    if page:
        row.append(command("صفحهٔ قبل", action, *prefix, page - 1))
    if len(items) > (page + 1) * 8:
        row.append(command("صفحهٔ بعد", action, *prefix, page + 1))
    return [row] if row else []


def details(db, uid, habit_id):
    row = one(
        db,
        """SELECT h.*,s.* FROM habits h JOIN schedules s ON s.habit_id=h.id
               WHERE h.id=%s AND h.owner_id=%s""",
        habit_id,
        uid,
    )
    if not row:
        raise RuleError(STALE)
    freq = {"weekly": "هفتگی", "monthly": "ماهانه", "daily": "روزانه"}[row["frequency"]]
    days = "، ".join(map(str, row["days"]))
    target = f"\nهدف: {row['target']} {row['unit']}" if row["target"] is not None else ""
    text = (
        f"{row['title']} · {HABIT_STATES[row['status']]}\n{row['description']}\n"
        f"{KINDS[row['kind']]}، {freq} {days}{target}\nیادآوری: {row['reminder_time']:%H:%M} "
        f"· مهلت: {row['deadline_minutes'] or 'بدون مهلت'} · پیگیری: {row['followups']}"
    )
    rows = [[command("تاریخچه", "history", habit_id, 0)]]
    if row["status"] in {"active", "paused"}:
        resume = row["status"] == "paused"
        rows += [
            [
                command("ویرایش", "edit", habit_id),
                command(
                    "ازسرگیری" if resume else "توقف", "resume" if resume else "pause", habit_id
                ),
            ],
            [
                command("بایگانی", "confirmarc", habit_id),
                command("حذف منطقی", "confirmdel", habit_id),
            ],
        ]
    return panel(text, rows)


def history(db, uid, value, page, gid=None):
    if gid is None:
        details(db, uid, value)
    else:
        groups.member(db, uid, gid)
        groups.member(db, value, gid)
    rows = all_rows(
        db,
        """SELECT o.id,o.user_id,o.status,o.local_day,o.unit,e.value,h.title
        FROM occurrences o JOIN habits h ON h.id=o.habit_id LEFT JOIN entries e ON e.occurrence_id=o.id
        WHERE (%s::bigint IS NULL AND o.user_id=%s AND o.habit_id=%s)
        OR (%s::bigint IS NOT NULL AND h.group_id=%s AND o.user_id=%s)
        ORDER BY o.local_day DESC,o.id DESC LIMIT 9 OFFSET %s""",
        gid,
        uid,
        value,
        gid,
        gid,
        value,
        page * 8,
    )
    descriptions = []
    buttons = []
    for row in rows[:8]:
        actual = "" if row["value"] is None else f" · {row['value']} {row['unit']}"
        label = format_date(row["local_day"])
        descriptions.append(f"{label} | {row['title']}: {STATUS[row['status']]}{actual}")
        if row["user_id"] == uid:
            buttons.append([command(f"اصلاح {label}", "entry", row["id"])])
    action, prefix = ("history", (value,)) if gid is None else ("ghist", (gid, value))
    direction = [
        command(label, action, *prefix, index)
        for index, label in ((page - 1, "صفحهٔ قبل"), (page + 1, "صفحهٔ بعد"))
        if index >= 0 and (index < page or len(rows) > 8)
    ]
    return panel(
        "\n".join(descriptions) or "هنوز سابقه‌ای ثبت نشده.",
        buttons + ([direction] if direction else []),
    )


def group_view(db, uid, gid):
    group = groups.member(db, uid, gid)
    habit = one(db, "SELECT title FROM habits WHERE group_id=%s", gid)
    text = (
        f"{group['title']} · {'بایگانی' if group['archived_at'] else 'فعال'}\n"
        f"{group['description']}\nعادت مشترک: {habit['title'] if habit else 'تعریف نشده'}"
    )
    rows = [
        [command(label, "gr", gid, mode) for mode, label in WINDOWS],
        [command("اعضا و سوابق", "roster", gid, 0)],
    ]
    if group["kind"] == "challenge":
        starts, ends = format_date(group["starts"]), format_date(group["ends"])
        text += f"\nچالش {starts} تا {ends}\nمعیار: {group['criterion']}"
        rows.append([command("گزارش پایان چالش", "final", gid)])
    if group["role"] == "owner" and not group["archived_at"]:
        rows += [
            [command("درخواست‌ها", "pending", gid, 0), command("دعوت", "invitecfg", gid)],
            [
                command("عادت مشترک", "shared", gid),
                command("بایگانی", "groupconfirm", gid, "archive"),
            ],
        ]
    if group["role"] == "member":
        rows.append([command("خروج", "groupconfirm", gid, "leave")])
    return panel(text, rows)


def roster(db, uid, gid, page):
    group = groups.member(db, uid, gid)
    users = groups.members(db, uid, gid)
    rows = []
    for person in users[page * 8 : page * 8 + 8]:
        member_id = person["id"]
        role = "مدیر" if person["role"] == "owner" else "عضو"
        row = [command(f"{person['name']} · {role}", "ghist", gid, member_id, 0)]
        if group["role"] == "owner" and uid != member_id and not group["archived_at"]:
            row += [
                command("حذف", "groupconfirm", gid, "remove", member_id),
                command("انتقال مدیریت", "groupconfirm", gid, "transfer", member_id),
            ]
        rows.append(row)
    return panel(
        "اعضا؛ نام هر عضو، تاریخچهٔ او را باز می‌کند.",
        rows + pages(users, "roster", page, gid) + [[command("بازگشت به گروه", "group", gid)]],
    )
