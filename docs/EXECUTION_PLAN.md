# طرح اجرا و وضعیت پیشرفت

این سند فازهای اجرای پروژه و وضعیت واقعی هر فاز را ثبت می‌کند. «انجام‌شده» یعنی کد/فایل در مخزن وجود دارد و تا حد امکان محلی آزموده شده است؛ «BLOCKED» یعنی به محیط واقعی، اعتبارنامه یا تأیید مالک نیاز دارد.

## فاز A — شناسایی و تصمیم‌ها

| کار | وضعیت | شواهد |
| --- | --- | --- |
| بررسی مخزن و محیط | انجام‌شده | ساختار `app`، `migrations`، `deploy`، `tests` |
| بررسی مستندات رسمی بله | انجام‌شده | [سازگاری بله](BALE_API_COMPATIBILITY.md) |
| انتخاب stack | انجام‌شده | [ADRها](ARCHITECTURE_DECISIONS.md) |
| ERD و جریان داده | انجام‌شده | [معماری](ARCHITECTURE.md) |
| ثبت محدودیت‌ها | انجام‌شده | [محدودیت‌ها](KNOWN_LIMITATIONS.md) |

## فاز B — دامنه و دیتابیس

| کار | وضعیت | شواهد |
| --- | --- | --- |
| مدل داده و migration اولیه | انجام‌شده | `migrations/001_initial.sql` |
| کاربر، عادت، زمان‌بندی، موعد، ثبت | انجام‌شده | `app/habits.py`، `app/domain.py` |
| گروه، عضویت، دعوت، چالش | انجام‌شده | `app/groups.py`، `app/group_flow.py` |
| گزارش، درصد و زنجیره | انجام‌شده | `app/views.py`، `tests/test_domain.py` |
| audit و اصلاح | انجام‌شده | `audit_log`، `habits.record` |
| تست unit/domain | انجام‌شده | `tests/test_domain.py` |

## فاز C — اتصال بله و UX

| کار | وضعیت | شواهد |
| --- | --- | --- |
| کلاینت HTTP و parse | انجام‌شده | `app/bale.py` |
| منو، دکمه‌ها، ناوبری | انجام‌شده | `app/text.py`، `app/conversation.py` |
| ویزارد عادت/گروه | انجام‌شده | `app/forms.py` |
| تاریخچه و گزارش در UI | انجام‌شده | `app/views.py` |
| قرارداد HTTP ساختگی | انجام‌شده | `tests/test_bale.py` |
| آزمون واقعی با توکن | BLOCKED | نیازمند توکن BotFather |
| deep link واقعی | UNVERIFIED | نیازمند آزمون کلاینت |

## فاز D — زمان‌بندی و صف

| کار | وضعیت | شواهد |
| --- | --- | --- |
| occurrence بر اساس timezone | انجام‌شده | `queue.generate` |
| outbox پایدار و dedupe | انجام‌شده | `queue.enqueue`، `outbox.dedupe_key` |
| claim/lease/retry/backoff | انجام‌شده | `queue.claim`، `queue.process_outbox` |
| لغو با پاسخ کاربر | انجام‌شده | `habits.record`، `habits.cancel` |
| catch-up و missed | انجام‌شده | `queue.generate`، `queue.claim` |
| زمان‌بندی مجدد با timezone | انجام‌شده | `habits.set_timezone` |
| تست صف و ۴۲۹ | انجام‌شده | `tests/test_postgres.py` |
| آزمون بار/مقیاس | انجام‌نشده | نیازمند محیط |

## فاز E — بسته‌بندی production

| کار | وضعیت | شواهد |
| --- | --- | --- |
| Dockerfile چندمرحله‌ای non-root | انجام‌شده | `Dockerfile` |
| Compose با network/volume/health | انجام‌شده | `compose.yaml` |
| migration idempotent | انجام‌شده | `app/db.py`، CI |
| health/readiness | انجام‌شده | `app/__main__.py` |
| logging ساخت‌یافته | انجام‌شده | `Structured` |
| backup/restore/drill | انجام‌شده (کد) | `deploy/scripts` |
| preflight/doctor | انجام‌شده | `deploy/scripts/preflight.sh`، `app/__main__.py` |
| استقرار واقعی | BLOCKED | نیازمند VPS |

## فاز F — CI/CD و VPS

| کار | وضعیت | شواهد |
| --- | --- | --- |
| CI (lint/type/test/build/audit) | انجام‌شده (کد) | `.github/workflows/ci.yaml` |
| Deploy با runner self-hosted | انجام‌شده (کد) | `.github/workflows/deploy.yaml` |
| release/rollback | انجام‌شده (کد) | `deploy/scripts/release.sh`، `rollback.sh` |
| نصب runner | مستندشده | [CI/CD](GITHUB_CICD.md) |
| اولین CI در GitHub | BLOCKED | نیازمند push |
| اولین deploy | BLOCKED | نیازمند VPS/runner |
| reboot test | BLOCKED | پنجرهٔ نگهداری |

## فاز G — QA و تحویل

| کار | وضعیت | شواهد |
| --- | --- | --- |
| ruff/mypy | انجام‌شده | CI و `qa.junit.xml` |
| ۱۳ تست خودکار | PASS | `qa.junit.xml` |
| migration دوبار | PASS | CI و تست‌ها |
| Docker build/uid | در CI تعریف شده | workflow |
| آزمون دستی بله | BLOCKED | توکن واقعی |
| restore drill production | BLOCKED | محیط |
| مستندات فارسی | انجام‌شده | `README.md` و `docs/` |
| راهنمای دستکاری/ریست DB | انجام‌شده | [راهنمای دیتابیس](DATABASE.md) |

## کارهای بعدی پیشنهادی

1. توکن واقعی بله را در `.env` امن قرار بده و `/start` را تست کن.
2. runner را روی VPS نصب و `preflight.sh` را سبز کن.
3. اولین انتشار را با workflow انجام بده و `doctor`/`readyz`/`/start` را ثبت کن.
4. `BACKUP_REMOTE` را تنظیم و یک drill واقعی اجرا کن.
5. cron بکاپ و `monitor.sh` را فعال کن.
6. آزمون دستی چک‌لیست [پذیرش](ACCEPTANCE_TESTS.md) را کامل کن.
7. در صورت نیاز، حذف/ناشناس‌سازی حساب را به یک فرایند رسمی با retention تبدیل کن.
8. برای مقیاس بیشتر، index/aggregate گزارش و سیاست پاک‌سازی outbox را طراحی کن.

## معیار خروج از MVP

- همهٔ موارد BLOCKED در [پذیرش](ACCEPTANCE_TESTS.md) به PASS/FAIL با شواهد تبدیل شوند.
- بکاپ بیرونی و drill موفق.
- rollback واقعی آزموده شود.
- هشدار مستقل فعال باشد.
- هیچ خطای ۴۰۱/۴۰۹/۴۲۹ پایدار در لاگ نباشد.
- مستندات با رفتار واقعی هم‌خوان باشند.
