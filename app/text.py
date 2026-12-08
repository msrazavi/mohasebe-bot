from app.bale import button, message

HOME = "خانه"
BACK = "بازگشت"
CANCEL = "لغو"
NAV = [[button(HOME, "1:home"), button(BACK, "1:back"), button(CANCEL, "1:cancel")]]
PRIVACY = (
    "به همراه عادت خوش آمدی 🌱\n"
    "ثبت‌های شخصی فقط برای خودت در بازو نمایش داده می‌شوند. "
    "شناسهٔ بله، نام، منطقهٔ زمانی و سوابق برای ارائهٔ خدمات نگهداری می‌شوند؛ "
    "اپراتور مجاز به دادهٔ عملیاتی دسترسی دارد. پیام‌ها از بله عبور می‌کنند. "
    "برای پیگیری حریم خصوصی با پشتیبان بازو تماس بگیر."
)
GROUP_CONSENT = (
    "همهٔ اعضای فعال این گروه وضعیت روزانه، مقدار، زنجیره و تاریخچهٔ "
    "یکدیگر را می‌بینند. پنهان‌سازی فردی وجود ندارد. "
    "فقط خودت می‌توانی ثبت خودت را اصلاح کنی. درخواست نیازمند تأیید مدیر است."
)
GROUP_VISIBILITY = "با ساخت گروه، می‌پذیری که سوابق مشترک خودت هم برای اعضا نمایش داده شود."
HELP = (
    "برای ثبت به «امروز من» برو. از تاریخچه می‌توانی سوابق را اصلاح کنی. "
    "بی‌پاسخ به معنی انجام‌نداده نیست. تاریخ‌ها شمسی‌اند و ساعت پیش‌فرض تهران است."
)
STATUS = {"completed": "انجام شده", "not_done": "انجام نشده", "unanswered": "بی‌پاسخ"}
KINDS = {"boolean": "بله/خیر", "quantity": "عددی", "duration": "زمان‌محور"}
HABIT_STATES = {"active": "فعال", "paused": "متوقف", "archived": "بایگانی", "deleted": "حذف منطقی"}
RECORDED = "ثبت شد؛ ممنون که پیگیری کردی 🌱"
STALE = "این دکمه قدیمی یا در دسترس نیست؛ از خانه دوباره وارد شو."


def menu():
    return message(
        "خانه 🏠🌱",
        [
            [button("امروز من", "1:today"), button("عادت‌های من", "1:habits")],
            [button("افزودن عادت", "1:newh"), button("گروه‌های من", "1:groups")],
            [button("گزارش عملکرد", "1:reports"), button("تنظیمات", "1:settings")],
            [button("راهنما", "1:help")],
        ],
    )


def record_choices(item):
    return [
        [button("انجام شد", f"1:done:{item}"), button("انجام ندادم", f"1:no:{item}")],
        [button("بازگردانی به بی‌پاسخ", f"1:reset:{item}")],
    ]


def reminder(title, item):
    return message(
        f"🌱 وقت یادآوری «{title}» است. اگر مایل بودی وضعیت را ثبت کن.",
        record_choices(item)[:1] + NAV,
    )


def panel(text, rows=None):
    return message(text, (rows or []) + NAV)


def command(label, action, *ids):
    return button(label, ":".join(("1", action, *map(str, ids))))
