import hashlib
import re
import secrets
from datetime import timedelta

from app.db import all_rows, one
from app.domain import RuleError
from app.habits import audit, cancel


def member(db, actor, group):
    row = one(
        db,
        """SELECT g.*,m.role FROM groups g JOIN memberships m ON m.group_id=g.id
                     WHERE g.id=%s AND m.user_id=%s AND m.left_at IS NULL""",
        group,
        actor,
    )
    if not row:
        raise RuleError("فقط اعضای فعال به این گروه دسترسی دارند.")
    return row


def owner(db, actor, group):
    lock = one(db, "SELECT owner_id,archived_at FROM groups WHERE id=%s FOR UPDATE", group)
    if not lock or lock["owner_id"] != actor or lock["archived_at"] is not None:
        raise RuleError("این کار فقط برای مدیر گروه فعال مجاز است.")
    return member(db, actor, group)


def create(db, actor, title, description, kind, starts, ends, criterion, now):
    if (
        not 1 <= len(title) <= 80
        or len(description) > 240
        or kind not in {"ongoing", "challenge"}
        or kind == "challenge"
        and (not starts or not ends or ends < starts or not criterion or len(criterion) > 240)
    ):
        raise RuleError("نام، بازه یا معیار گروه معتبر نیست.")
    row = one(
        db,
        """INSERT INTO groups(owner_id,title,description,kind,starts,ends,criterion)
                   VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
        actor,
        title,
        description,
        kind,
        starts,
        ends,
        criterion,
    )
    group = row["id"]
    db.execute("INSERT INTO memberships VALUES (%s,%s,'owner',%s,NULL)", (group, actor, now))
    audit(db, actor, "group_created", group, None, {"kind": kind}, now)
    return group


def make_invite(db, actor, group, now, days=7, uses=20):
    owner(db, actor, group)
    if not 1 <= days <= 30 or not 1 <= uses <= 100:
        raise RuleError("اعتبار ۱ تا ۳۰ روز و سقف استفاده ۱ تا ۱۰۰ است.")
    code = secrets.token_urlsafe(18)
    revoke(db, actor, group, now)
    db.execute(
        """INSERT INTO invitations(group_id,digest,expires_at,max_uses)
                  VALUES (%s,%s,%s,%s)""",
        (group, hashlib.sha256(code.encode()).digest(), now + timedelta(days=days), uses),
    )
    audit(db, actor, "invites_created", group, None, {"days": days, "uses": uses}, now)
    return code


def revoke(db, actor, group, now):
    owner(db, actor, group)
    db.execute(
        "UPDATE invitations SET revoked_at=%s WHERE group_id=%s AND revoked_at IS NULL",
        (now, group),
    )
    audit(db, actor, "invites_revoked", group, None, None, now)


def throttle(db, actor, action, now, limit, minutes):
    row = one(
        db,
        """INSERT INTO rate_limits VALUES (%s,%s,%s,1)
            ON CONFLICT(user_id,action) DO UPDATE SET
            attempts=CASE WHEN rate_limits.since<=%s THEN 1 ELSE rate_limits.attempts+1 END,
            since=CASE WHEN rate_limits.since<=%s THEN excluded.since ELSE rate_limits.since END
            RETURNING attempts""",
        actor,
        action,
        now,
        now - timedelta(minutes=minutes),
        now - timedelta(minutes=minutes),
    )
    if row["attempts"] > limit:
        raise RuleError("تعداد تلاش زیاد است؛ کمی بعد دوباره امتحان کن.")


def lookup_invite(db, code, now):
    if not re.fullmatch(r"[A-Za-z0-9_-]{24}", code):
        raise RuleError("کد دعوت نامعتبر یا منقضی است.")
    row = one(
        db,
        """SELECT i.*,g.title,g.kind,g.description,g.starts,g.ends,g.criterion FROM
                invitations i JOIN groups g ON g.id=i.group_id WHERE i.digest=%s
                AND i.revoked_at IS NULL AND i.expires_at>%s AND i.uses<i.max_uses
                AND g.archived_at IS NULL""",
        hashlib.sha256(code.encode()).digest(),
        now,
    )
    if not row:
        raise RuleError("کد دعوت نامعتبر یا منقضی است.")
    return row


def request(db, actor, invitation_id, group, now, *, consent: bool):
    if not consent:
        raise RuleError("درخواست عضویت به تأیید شفافیت نیاز دارد.")
    group_row = one(db, "SELECT archived_at FROM groups WHERE id=%s FOR UPDATE", group)
    if not group_row or group_row["archived_at"]:
        raise RuleError("گروه دیگر فعال نیست.")
    if one(
        db,
        """SELECT 1 FROM memberships WHERE group_id=%s AND user_id=%s
                  AND left_at IS NULL""",
        group,
        actor,
    ):
        raise RuleError("هم‌اکنون عضو این گروه هستی.")
    pending = one(
        db,
        """SELECT id FROM membership_requests WHERE group_id=%s AND user_id=%s
                         AND status='pending'""",
        group,
        actor,
    )
    if pending:
        return pending["id"], False
    invite = one(
        db,
        """UPDATE invitations SET uses=uses+1 WHERE id=%s AND group_id=%s
                  AND revoked_at IS NULL AND expires_at>%s AND uses<max_uses RETURNING id""",
        invitation_id,
        group,
        now,
    )
    if not invite:
        raise RuleError("دعوت دیگر معتبر نیست.")
    row = one(
        db,
        """INSERT INTO membership_requests(group_id,user_id,invitation_id,consent_at)
                  VALUES (%s,%s,%s,%s) RETURNING id""",
        group,
        actor,
        invite["id"],
        now,
    )
    audit(db, actor, "membership_requested", group, None, {"request": row["id"]}, now)
    return row["id"], True


def decide(db, actor, group, request_id, approve, now):
    owner(db, actor, group)
    status = "approved" if approve else "rejected"
    row = one(
        db,
        """UPDATE membership_requests SET status=%s,decided_at=%s,decided_by=%s
                      WHERE id=%s AND group_id=%s AND status='pending' RETURNING user_id""",
        status,
        now,
        actor,
        request_id,
        group,
    )
    if not row:
        raise RuleError("درخواست قبلاً بررسی شده یا در دسترس نیست.")
    if approve:
        db.execute(
            """INSERT INTO memberships VALUES (%s,%s,'member',%s,NULL)
                      ON CONFLICT(group_id,user_id) DO UPDATE SET
                      role='member',joined_at=excluded.joined_at,left_at=NULL""",
            (group, row["user_id"], now),
        )
    audit(
        db,
        actor,
        "membership_decided",
        group,
        {"status": "pending"},
        {"request": request_id, "status": status, "user": row["user_id"]},
        now,
    )
    return row["user_id"]


def members(db, actor, group):
    member(db, actor, group)
    return all_rows(
        db,
        """SELECT u.id,u.name,m.role,u.chat_id FROM memberships m JOIN users u
       ON u.id=m.user_id WHERE m.group_id=%s AND m.left_at IS NULL ORDER BY m.joined_at,u.id""",
        group,
    )


def management(db, actor, group, action, now, target=None):
    if action != "leave":
        owner(db, actor, group)
    else:
        one(db, "SELECT id FROM groups WHERE id=%s FOR UPDATE", group)
        member(db, actor, group)
    if action in {"leave", "remove", "transfer"}:
        target = actor if action == "leave" else target
        target_row = member(db, target, group)
        if target_row["role"] == "owner":
            raise RuleError("مدیر ابتدا باید مدیریت را به عضو دیگری واگذار کند.")
        if action == "transfer":
            db.execute(
                "UPDATE memberships SET role='member' WHERE group_id=%s AND user_id=%s",
                (group, actor),
            )
            db.execute(
                "UPDATE memberships SET role='owner' WHERE group_id=%s AND user_id=%s",
                (group, target),
            )
            db.execute("UPDATE groups SET owner_id=%s WHERE id=%s", (target, group))
        else:
            db.execute(
                "UPDATE memberships SET left_at=%s WHERE group_id=%s AND user_id=%s",
                (now, group, target),
            )
            cancel(db, now, group_id=group, user_id=target)
    elif action == "archive":
        revoke(db, actor, group, now)
        db.execute("UPDATE groups SET archived_at=%s WHERE id=%s", (now, group))
        cancel(db, now, group_id=group)
    else:
        raise RuleError("عملیات معتبر نیست.")
    audit(db, actor, f"group_{action}", group, None, {"target": target}, now)
