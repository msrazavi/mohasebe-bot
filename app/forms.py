from datetime import date, time, timedelta

from psycopg.types.json import Jsonb

from app import groups, habits
from app.calendar import parse_date
from app.domain import DIGITS, RuleError, Schedule, measurement
from app.queue import generate
from app.text import GROUP_VISIBILITY, KINDS, STALE, command, panel

OPTIONS = {
    "kind": list(KINDS.items()),
    "frequency": [("daily", "روزانه"), ("weekly", "هفتگی"), ("monthly", "ماهانه")],
    "group_kind": [("ongoing", "گروه مستمر"), ("challenge", "چالش")],
}
STEPS = {
    "title": "نام را بنویس؛ نمونه: مطالعهٔ قرآن",
    "description": "توضیح کوتاه یا «-»",
    "kind": "نوع عادت را انتخاب کن.",
    "target": "هدف مثبت؛ نمونه: ۱۰",
    "unit": "واحد؛ نمونه: صفحه یا دقیقه",
    "frequency": "تناوب را انتخاب کن.",
    "days": "روزها با فاصله؛ هفتگی شنبه ۱ تا جمعه ۷، ماهانه روز شمسی ۱ تا ۳۱.",
    "clock": "ساعت محلی؛ نمونه: ۲۰:۳۰",
    "deadline": "مهلت به دقیقه؛ نمونه: ۱۲۰ یا «-» برای بدون مهلت",
    "followups": "تعداد پیگیری ۰ تا ۳؛ «-» برای پیش‌فرض (با مهلت ۳، بدون مهلت ۰)",
    "interval": "فاصلهٔ پیگیری به دقیقه؛ نمونه: ۳۰",
    "group_kind": "نوع گروه را انتخاب کن. " + GROUP_VISIBILITY,
    "starts": "تاریخ شروع شمسی؛ نمونه: ۱۴۰۵/۰۹/۱۷",
    "ends": "تاریخ پایان شمسی؛ نمونه: ۱۴۰۵/۰۹/۳۰",
    "criterion": "معیار موفقیت؛ نمونه: انجام عادت در ۸۰٪ موعدها",
}


def save(db, uid, flow, step, context, now):
    db.execute(
        """INSERT INTO conversations VALUES (%s,%s,%s,%s,%s)
                  ON CONFLICT(user_id) DO UPDATE SET flow=excluded.flow,step=excluded.step,
                  context=excluded.context,expires_at=excluded.expires_at""",
        (uid, flow, step, Jsonb(context), now + timedelta(minutes=30)),
    )


def clear(db, uid):
    db.execute("DELETE FROM conversations WHERE user_id=%s", (uid,))


def fields(flow, answers):
    if flow == "group":
        keys = ["group_kind", "title", "description", "starts", "ends", "criterion"]
        return keys[:3] if answers.get("group_kind") == "ongoing" else keys
    keys = [
        "title",
        "description",
        "kind",
        "target",
        "unit",
        "frequency",
        "days",
        "clock",
        "deadline",
        "followups",
        "interval",
    ]
    if answers.get("kind") == "boolean":
        keys.remove("target")
        keys.remove("unit")
    if answers.get("frequency") == "daily":
        keys.remove("days")
    if answers.get("followups") == 0:
        keys.remove("interval")
    return keys


def prompt(flow, step, context):
    key = fields(flow, context["answers"])[step]
    options = OPTIONS.get(key)
    return panel(
        STEPS[key],
        [[command(label, "choice", key, value) for value, label in options]] if options else None,
    )


def begin(db, uid, flow, now, **info):
    context = {"answers": {}, **info}
    save(db, uid, flow, 0, context, now)
    return prompt(flow, 0, context)


def int_value(raw, low, high):
    if not raw.isascii() or not raw.isdecimal() or len(raw) > 6 or not low <= int(raw) <= high:
        raise RuleError(f"عددی بین {low} و {high} وارد کن.")
    return int(raw)


def validate(key, raw, answers):
    raw = raw.strip()
    normalized = raw.translate(DIGITS)
    if key in OPTIONS:
        if raw not in dict(OPTIONS[key]):
            raise RuleError("یکی از دکمه‌ها را انتخاب کن.")
        return raw
    if key in {"title", "unit", "description", "criterion"}:
        if key == "description" and raw == "-":
            return ""
        limit = {"title": 80, "unit": 24, "description": 240, "criterion": 240}[key]
        if not 1 <= len(raw) <= limit:
            raise RuleError(f"متن باید حداکثر {limit} نویسه و غیرخالی باشد.")
        return raw
    if key == "target":
        target = measurement(raw)
        if target is None or target <= 0:
            raise RuleError("مقدار هدف باید مثبت باشد.")
        return str(target)
    if key == "days":
        maximum = 7 if answers["frequency"] == "weekly" else 31
        parts = normalized.replace("،", " ").replace(",", " ").split()
        if not parts:
            raise RuleError("حداقل یک روز بنویس؛ نمونه: ۱ ۳ ۵")
        return sorted({int_value(part, 1, maximum) for part in parts})
    if key == "clock":
        try:
            return (
                time.fromisoformat(normalized)
                .replace(second=0, microsecond=0, tzinfo=None)
                .isoformat()
            )
        except ValueError:
            raise RuleError("ساعت ۲۴ ساعته بنویس؛ نمونه: ۲۰:۳۰") from None
    if key == "deadline":
        return None if raw == "-" else int_value(normalized, 1, 1440)
    if key == "followups":
        return (3 if answers["deadline"] else 0) if raw == "-" else int_value(normalized, 0, 3)
    if key == "interval":
        return int_value(normalized, 1, 1440)
    if key in {"starts", "ends"}:
        try:
            parsed = parse_date(normalized)
            if key == "ends" and parsed < date.fromisoformat(answers["starts"]):
                raise ValueError
            return parsed.isoformat()
        except ValueError:
            raise RuleError("تاریخ شمسی معتبر بنویس؛ پایان پیش از شروع نباشد.") from None
    raise RuleError(STALE)


def wizard(db, uid, state, raw, now, choice=None):
    flow, step, context = state["flow"], state["step"], state["context"]
    answers = context["answers"]
    key = fields(flow, answers)[step]
    if choice is not None and choice != key:
        raise RuleError(STALE)
    answers[key] = validate(key, raw, answers)
    if step + 1 < len(fields(flow, answers)):
        save(db, uid, flow, step + 1, context, now)
        return prompt(flow, step + 1, context)
    if flow == "group":
        group = groups.create(
            db,
            uid,
            answers["title"],
            answers["description"],
            answers["group_kind"],
            date.fromisoformat(answers["starts"]) if "starts" in answers else None,
            date.fromisoformat(answers["ends"]) if "ends" in answers else None,
            answers.get("criterion"),
            now,
        )
        return begin(db, uid, "habit", now, group_id=group)
    settings = {
        **answers,
        "target": measurement(answers.get("target", "")),
        "unit": answers.get("unit"),
    }
    schedule = Schedule(
        answers["frequency"],
        tuple(answers.get("days", [])),
        time.fromisoformat(answers["clock"]),
        answers["deadline"],
        answers["followups"],
        answers.get("interval", 30),
    )
    habits.configure(
        db, uid, settings, schedule, now, context.get("habit_id"), context.get("group_id")
    )
    generate(db, now, uid if not context.get("group_id") else None)
    clear(db, uid)
    return panel("تنظیمات عادت ذخیره شد. 🌱")
