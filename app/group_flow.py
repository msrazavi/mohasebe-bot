from app import groups, views
from app.db import all_rows, one
from app.domain import DIGITS, RuleError
from app.forms import begin, clear, int_value, save
from app.text import GROUP_CONSENT, STALE, command, panel


def invite_preview(db, uid, code, now):
    groups.throttle(db, uid, "invite_lookup", now, 8, 15)
    invite = groups.lookup_invite(db, code, now)
    save(db, uid, "consent_group", 0, {"group": invite["group_id"], "invite": invite["id"]}, now)
    return panel(
        f"دعوت به «{invite['title']}»\n{invite['description']}\n{GROUP_CONSENT}",
        [[command("می‌پذیرم؛ درخواست عضویت", "joinyes", invite["id"])]],
    )


def group_flow(db, uid, action, args, number, raw, state, now, notify, deep_link):
    if action == "groups":
        rows = all_rows(
            db,
            """SELECT g.id,g.title FROM groups g JOIN memberships m
          ON m.group_id=g.id WHERE m.user_id=%s AND m.left_at IS NULL ORDER BY g.id""",
            uid,
        )
        page = number() if args else 0
        return panel(
            "گروه‌های من",
            [[command(row["title"], "group", row["id"])] for row in rows[page * 8 : page * 8 + 8]]
            + views.pages(rows, "groups", page)
            + [[command("ساخت گروه", "newg"), command("ورود با کد دعوت", "join")]],
        )
    if action == "group":
        return views.group_view(db, uid, number())
    if action == "roster":
        return views.roster(db, uid, number(), number(1))
    if action == "newg":
        return begin(db, uid, "group", now)
    if action == "shared":
        group = number()
        groups.owner(db, uid, group)
        shared = one(db, "SELECT id FROM habits WHERE group_id=%s", group)
        return begin(
            db, uid, "habit", now, group_id=group, habit_id=shared["id"] if shared else None
        )
    if action == "invitecfg":
        groups.owner(db, uid, number())
        save(db, uid, "invite_make", 0, {"group": number()}, now)
        return panel(
            "اعتبار (روز) و سقف استفاده را با فاصله بنویس؛ نمونه: ۷ ۲۰",
            [[command("لغو دعوت‌های فعلی", "revoke", number())]],
        )
    if action == "revoke":
        groups.revoke(db, uid, number(), now)
        clear(db, uid)
        return panel("دعوت‌های فعلی لغو شدند.")
    if state and state["flow"] == "invite_make" and raw:
        parts = raw.translate(DIGITS).split()
        if len(parts) != 2:
            raise RuleError("دو عدد بنویس؛ نمونه: ۷ ۲۰")
        code = groups.make_invite(
            db,
            uid,
            state["context"]["group"],
            now,
            int_value(parts[0], 1, 30),
            int_value(parts[1], 1, 100),
        )
        clear(db, uid)
        link = f"\nپیوند: {deep_link.replace('{code}', code)}" if deep_link else ""
        return panel(f"کد دعوت:\n{code}{link}\nعضویت پس از تأیید مدیر فعال می‌شود.")
    if action == "join":
        save(db, uid, "invite_enter", 0, {}, now)
        return panel("کد دعوت را وارد کن.")
    if state and state["flow"] == "invite_enter" and raw:
        return invite_preview(db, uid, raw, now)
    if action == "joinyes":
        if not state or state["flow"] != "consent_group" or number() != state["context"]["invite"]:
            raise RuleError(STALE)
        group = state["context"]["group"]
        _, created = groups.request(db, uid, number(), group, now, consent=True)
        if created:
            admin = one(
                db,
                "SELECT u.chat_id FROM groups g JOIN users u ON u.id=g.owner_id WHERE g.id=%s",
                group,
            )
            notify(
                admin["chat_id"],
                panel("درخواست عضویت تازه داری.", [[command("درخواست‌ها", "pending", group, 0)]]),
            )
        clear(db, uid)
        return panel("درخواست برای بررسی مدیر ثبت شد.")
    if action == "pending":
        group, page = number(), number(1)
        groups.owner(db, uid, group)
        pending = all_rows(
            db,
            """SELECT r.id,u.name FROM membership_requests r JOIN users u ON u.id=r.user_id
            WHERE r.group_id=%s AND r.status='pending' ORDER BY r.id LIMIT 9 OFFSET %s""",
            group,
            page * 8,
        )
        rows = [
            [
                command("تأیید " + row["name"], "approve", group, row["id"]),
                command("رد", "reject", group, row["id"]),
            ]
            for row in pending[:8]
        ]
        next_page = []
        if page:
            next_page.append(command("صفحهٔ قبل", "pending", group, page - 1))
        if len(pending) > 8:
            next_page.append(command("صفحهٔ بعد", "pending", group, page + 1))
        return panel(
            "درخواست‌های در انتظار" if pending else "درخواست تازه‌ای نیست.",
            rows + ([next_page] if next_page else []),
        )
    if action in {"approve", "reject"}:
        target = groups.decide(db, uid, number(), number(1), action == "approve", now)
        receiver = one(db, "SELECT chat_id FROM users WHERE id=%s", target)
        notify(
            receiver["chat_id"],
            panel("درخواست عضویت تأیید شد." if action == "approve" else "درخواست عضویت تأیید نشد."),
        )
        return panel("تصمیم ذخیره شد.")
    if action in {"groupconfirm", "groupdo"} and len(args) >= 2:
        group, operation = number(), args[1]
        target = number(2) if len(args) == 3 else None
        if action == "groupconfirm":
            groups.member(db, uid, group)
            return panel("این تغییر گروه را تأیید می‌کنی؟", [[command("تأیید", "groupdo", *args)]])
        groups.management(db, uid, group, operation, now, target)
        return panel("تغییر گروه ثبت شد.")
    return None
