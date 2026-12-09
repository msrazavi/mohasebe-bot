# همراه عادت — بازوی بله

ربات فارسی برای ثبت، پیگیری و مرور عادت‌های شخصی و گروهی در پیام‌رسان بله. تاریخ‌ها شمسی هستند، هفته از شنبه شروع می‌شود، ساعت پیش‌فرض تهران است و همهٔ زمان‌ها در دیتابیس به UTC ذخیره می‌شوند. هستهٔ برنامه به بله وابسته نیست؛ ارتباط با بله فقط از طریق Long Polling و API رسمی انجام می‌شود.

> **وضعیت این نسخه:** MVP قابل اجرا با PostgreSQL 17 و Python 3.12. هستهٔ دامنه، مهاجرت‌ها، صف پایدار، تست‌ها، Docker، اسکریپت‌های استقرار و CI آماده‌اند. اتصال واقعی به بله، اجرای GitHub Actions و استقرار روی VPS به token و محیط واقعی نیاز دارد و در [وضعیت پذیرش](docs/ACCEPTANCE_TESTS.md) با `BLOCKED` ثبت شده است.

## قابلیت‌ها

- **ثبت عادت شخصی:** بله/خیر، عددی (مثل تعداد صفحه) و زمان‌محور (مثل دقیقه).
- **تناوب:** روزانه، هفتگی با انتخاب روزهای شنبه تا جمعه، ماهانه با روز شمسی.
- **یادآوری و مهلت:** یادآوری اولیه، مهلت اختیاری تا ۲۴ ساعت و حداکثر سه پیگیری.
- **وضعیت‌های مستقل:** «انجام شد»، «انجام ندادم» و «بی‌پاسخ»؛ پایان مهلت هرگز به معنی «انجام ندادم» نیست.
- **تاریخچه و اصلاح:** هر کاربر فقط سابقهٔ خودش را می‌بیند و اصلاح می‌کند؛ نسخهٔ قبلی در `audit_log` می‌ماند.
- **گزارش:** روزانه، هفتگی (از شنبه) و ماهانه (از اول ماه شمسی) با درصد تکمیل، زنجیرهٔ جاری و بهترین زنجیره.
- **گروه و چالش:** گروه مستمر یا چالش با بازهٔ شمسی و معیار، عادت مشترک، دعوت با کد، درخواست عضویت و تأیید مدیر، خروج/حذف/انتقال مدیریت/بایگانی.
- **شفافیت گروه:** وضعیت، مقدار، زنجیره و تاریخچهٔ اعضای فعال برای یکدیگر دیده می‌شود؛ پنهان‌سازی فردی وجود ندارد.
- **صف پایدار:** پیام‌های ورودی و خروجی در PostgreSQL ذخیره می‌شوند؛ خطای شبکه، ری‌استارت و از دست رفتن اتصال باعث گم شدن کار نمی‌شود.
- **عملیات:** سلامت‌سنجی HTTP، لاگ ساخت‌یافته، بکاپ رمزگذاری‌شده، بازیابی آزمایشی، پیش‌بررسی میزبان و دستور `doctor`.

## معماری در یک نگاه

```text
بله (getUpdates) ──poll──> incoming_updates ──worker──> conversations / habits / groups
                                                              │
                                                              ├──> occurrences / entries / audit_log
                                                              └──> outbox ──sender──> بله (sendMessage)
زمان‌بند (هر ۳۰ ثانیه) ──> occurrences + outbox
```

یک سرویس برنامه (`bot`) و یک سرویس دیتابیس (`db`) وجود دارد. سه حلقهٔ مستقل داخل برنامه اجرا می‌شوند: poller، پردازشگر Update و ارسال‌کننده. هماهنگی با advisory lock و claim اتمیک در PostgreSQL انجام می‌شود؛ Redis یا broker جدا لازم نیست. توضیح کامل در [معماری](docs/ARCHITECTURE.md).

## شروع سریع با Docker

پیش‌نیاز: Docker Engine/Desktop با Compose v2. برای توسعهٔ محلی، فایل `compose.dev.yaml` فقط مرحلهٔ `build` را به Compose اضافه می‌کند.

```sh
cp .env.example .env
chmod 600 .env
# مقادیر نمونه را با دو رمز تصادفی متفاوت و توکن واقعی بله جایگزین کن.
docker compose -f compose.yaml -f compose.dev.yaml build bot
docker compose up -d --wait db
docker compose run --rm bot migrate
docker compose run --rm bot get-me
docker compose up -d --wait bot
```

روی PowerShell:

```powershell
Copy-Item .env.example .env
# دسترسی فایل را در Windows محدود کن (مثلاً با icacls).
docker compose -f compose.yaml -f compose.dev.yaml build bot
docker compose up -d --wait db
docker compose run --rm bot migrate
docker compose run --rm bot get-me
docker compose up -d --wait bot
```

بررسی سلامت:

```sh
docker compose ps
docker compose exec -T bot python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8080/readyz').read().decode())"
```

اگر `get-me` خطای ۴۰۱ داد، توکن را در `.env` اصلاح کن. اگر `migrate` خطای رمز داد، `DATABASE_URL` باید عیناً رمز `APP_DB_PASSWORD` را داشته باشد.

## توسعهٔ محلی

```sh
uv sync --locked
uv run --locked ruff format --check app tests
uv run --locked ruff check app tests
uv run --locked mypy app
uv run --locked python -m pytest -m 'not integration'
```

برای تست‌های PostgreSQL یک دیتابیس دورریختنی بالا بیاور:

```sh
docker run -d --name mohasebe-test-db -p 127.0.0.1:55432:5432 \
  -e POSTGRES_PASSWORD=test_only \
  docker-mirror.liara.ir/library/postgres:17-alpine
TEST_DATABASE_URL=postgresql://postgres:test_only@127.0.0.1:55432/postgres \
  uv run --locked python -m pytest
```

هر تست schema موقت می‌سازد و در پایان حذف می‌کند. جزئیات بیشتر در [توسعهٔ محلی](docs/LOCAL_DEVELOPMENT.md).

## فرمان‌های روزمره

روی VPS، مسیر انتشار از طریق symlink `current` مشخص می‌شود:

```sh
ROOT=/opt/raaheroshan/mohasebe-bot
RELEASE=$(readlink -f "$ROOT/current")
mohasebe() { docker compose --project-name mohasebe --env-file "$ROOT/.env" -f "$RELEASE/compose.yaml" "$@"; }

mohasebe ps
mohasebe logs --tail=100 bot
mohasebe exec -T bot python -m app status
mohasebe run --rm --no-deps bot doctor
mohasebe restart bot
```

دستورهای کامل و خطاهای رایج در [فرمان‌های بهره‌برداری](docs/RUNBOOK.md).

## ساختار پروژه

```text
app/
  __main__.py      نقطهٔ ورود CLI: run, migrate, status, doctor, get-me, webhook, set-commands
  bale.py          کلاینت HTTP بله، اعتبارسنجی توکن، parse کردن Update و ساخت دکمه/پیام
  runtime.py       poller، پردازش Update، claim/ارسال صف، heartbeat
  db.py            اتصال psycopg، اجرای migration و helperهای SQL
  domain.py        قوانین خالص: Schedule، measurement، summarize
  calendar.py      تبدیل شمسی/میلادی، شروع هفته و ماه
  conversation.py  روتر اصلی دکمه‌ها و متن‌ها
  forms.py         ویزارد ساخت/ویرایش عادت و گروه
  group_flow.py    جریان دعوت، عضویت، تأیید و مدیریت گروه
  groups.py        منطق گروه، عضویت، دعوت و دسترسی
  habits.py        پیکربندی عادت، ثبت، گزارش، تغییر وضعیت و timezone
  queue.py         ساخت occurrence و outbox، claim و ارسال
  views.py         داشبورد امروز، جزئیات، تاریخچه، گزارش و نمای گروه
  text.py          متن‌های فارسی و دکمه‌های مشترک
migrations/        SQL نسخه‌بندی‌شده
tests/             تست‌های unit و integration
deploy/            اسکریپت‌های preflight، release، backup، rollback و monitoring
docs/              مستندات فارسی
```

## تنظیمات

حداقل متغیرهای لازم:

| متغیر | لازم | توضیح |
| --- | --- | --- |
| `DATABASE_URL` | بله | اتصال برنامه، مثل `postgresql://mohasebe:PASSWORD@db:5432/mohasebe` |
| `BALE_TOKEN` | بله برای کار با بله | توکن صادرشده در `@botfather` |
| `POSTGRES_PASSWORD` | بله برای Compose | رمز کاربر `postgres` |
| `APP_DB_PASSWORD` | بله برای Compose | رمز نقش غیرمدیر `mohasebe`؛ باید با رمز داخل `DATABASE_URL` یکی باشد |
| `UPDATE_MODE` | خیر | فقط `polling` پیاده شده است |
| `BALE_DEEP_LINK_TEMPLATE` | خیر | الگوی HTTPS روی `ble.ir` با یک `{code}` |
| `BOT_IMAGE` | خیر | تگ image؛ در استقرار با SHA تنظیم می‌شود |
| `HEALTH_HOST` | خیر | فقط در اجرای مستقیم `python -m app run`؛ پیش‌فرض `127.0.0.1` |

متغیرهای بکاپ (`BACKUP_DIR`، `BACKUP_AGE_RECIPIENT`، `BACKUP_REMOTE`، `BACKUP_DAILY_KEEP`، `BACKUP_WEEKLY_KEEP`) فقط توسط اسکریپت‌های `deploy/scripts` خوانده می‌شوند. جدول کامل در [تنظیمات محیطی](docs/ENVIRONMENT.md).

## دیتابیس

- مشاهده، دستکاری دستی، ریست و بازیابی: [راهنمای دیتابیس](docs/DATABASE.md)
- اتصال سریع از داخل کانتینر:

```sh
docker compose exec db psql -U postgres -d mohasebe
```

- ریست کامل داده‌ها بدون حذف schema در [راهنمای دیتابیس](docs/DATABASE.md#reset-data) توضیح داده شده است.
- هرگز `schema_versions` را دستی حذف نکن مگر اینکه بدانی migration باید دوباره اجرا شود.

## استقرار

مسیر تولید:

```text
push main → CI → Deploy production روی runner self-hosted داخل VPS →
sync checkout → stage release → build → DB check → backup (اگر داده باشد) →
migrate → doctor → readiness → current
```

راهنماها:

- [استقرار روی VPS](docs/VPS_DEPLOYMENT.md)
- [GitHub Actions و runner](docs/GITHUB_CICD.md)
- [پشتیبان و بازیابی](docs/BACKUP_RESTORE.md)
- [پایش](docs/MONITORING.md)

## مستندات

| سند | موضوع |
| --- | --- |
| [قواعد محصول](docs/PRODUCT_RULES.md) | رفتار دقیق عادت، موعد، یادآوری، وضعیت، زنجیره، گزارش و گروه |
| [معماری](docs/ARCHITECTURE.md) | ماژول‌ها، جریان داده، ERD، قفل‌ها و سلامت |
| [تصمیم‌های معماری](docs/ARCHITECTURE_DECISIONS.md) | چرا این stack و این طراحی انتخاب شد |
| [تنظیمات محیطی](docs/ENVIRONMENT.md) | همهٔ متغیرها، پیش‌فرض‌ها و نکات امنیتی |
| [راهنمای دیتابیس](docs/DATABASE.md) | مشاهده، کوئری، دستکاری، ریست و بازیابی دستی |
| [توسعهٔ محلی](docs/LOCAL_DEVELOPMENT.md) | اجرا، تست و عیب‌یابی روی سیستم خودت |
| [سازگاری بله](docs/BALE_API_COMPATIBILITY.md) | متدها، پارامترها، خطاها و موارد تأییدنشده |
| [دریافت توکن](docs/BALE_TOKEN_SETUP.md) | ساخت بازو، نگهداری و چرخش توکن |
| [استقرار](docs/VPS_DEPLOYMENT.md) | نصب، انتشار، بررسی و بازگشت |
| [CI/CD](docs/GITHUB_CICD.md) | GitHub Actions و runner روی VPS |
| [پشتیبان و بازیابی](docs/BACKUP_RESTORE.md) | رمزگذاری، cron، drill و بازیابی تولید |
| [فرمان‌های بهره‌برداری](docs/RUNBOOK.md) | دستورهای روزمره و خطاهای رایج |
| [پایش](docs/MONITORING.md) | health، وضعیت صف، لاگ و هشدار |
| [امنیت](docs/SECURITY.md) | مدل تهدید، دسترسی‌ها، داده و رازها |
| [وضعیت پذیرش](docs/ACCEPTANCE_TESTS.md) | PASS/FAIL/BLOCKED با شواهد |
| [محدودیت‌ها](docs/KNOWN_LIMITATIONS.md) | چیزهایی که این نسخه انجام نمی‌دهد |
| [طرح اجرا](docs/EXECUTION_PLAN.md) | فازهای انجام‌شده و کارهای باقی‌مانده |

## محدودیت‌های مهم

- فقط Long Polling پیاده شده است؛ webhook فعال باشد، poller عمداً متوقف می‌شود.
- ارسال `sendMessage` در ابهام شبکه ممکن است تکرار شود؛ Bale کلید idempotency مستند نکرده است.
- ساخت عقب‌افتادهٔ موعد حداکثر ۳۰ روز است.
- معیار چالش متن راهنماست و به‌صورت خودکار ارزیابی نمی‌شود.
- حذف خودکار حساب وجود ندارد؛ روند حذف/ناشناس‌سازی در [راهنمای دیتابیس](docs/DATABASE.md#delete-user) آمده است.
- استقرار واقعی، بکاپ بیرونی و هشدار مستقل تا زمان تأمین محیط، `BLOCKED` هستند.

فهرست کامل در [محدودیت‌ها](docs/KNOWN_LIMITATIONS.md).
