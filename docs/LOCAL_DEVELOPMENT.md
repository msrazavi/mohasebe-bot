# توسعهٔ محلی

## ۱. پیش‌نیازها

- Python 3.12 (پروژه `>=3.12,<3.13` را می‌پذیرد).
- `uv` (نسخهٔ استفاده‌شده در CI و Docker `0.13.5` است).
- Docker Engine/Desktop با Compose v2 برای اجرای PostgreSQL و کانتینر.
- Git.
- روی Windows: PowerShell 7 یا جدیدتر پیشنهاد می‌شود.

```sh
uv --version
docker compose version
python --version
```

## ۲. نصب وابستگی‌ها

در ریشهٔ مخزن:

```sh
uv sync --locked
```

`--locked` تضمین می‌کند `uv.lock` بدون تغییر استفاده شود. برای اجرای دستورها بدون فعال‌سازی دستی virtualenv، از `uv run --locked ...` استفاده کن.

## ۳. کنترل کیفیت

```sh
uv run --locked ruff format --check app tests
uv run --locked ruff check app tests
uv run --locked mypy app
uv run --locked python -m pytest -m 'not integration'
```

- `ruff` فرمت و lint را بررسی می‌کند (line length 100).
- `mypy` روی `app` اجرا می‌شود.
- تست‌های unit به دیتابیس و توکن بله نیاز ندارند.
- برای اصلاح خودکار فرمت: `uv run --locked ruff format app tests`.
- برای اصلاح lintهای ساده: `uv run --locked ruff check --fix app tests`.

## ۴. تست‌های PostgreSQL

تست‌های integration با marker `integration` مشخص شده‌اند و بدون `TEST_DATABASE_URL` skip می‌شوند. یک PostgreSQL دورریختنی بالا بیاور:

```sh
docker run -d --name mohasebe-test-db \
  -p 127.0.0.1:55432:5432 \
  -e POSTGRES_PASSWORD=test_only \
  docker-mirror.liara.ir/library/postgres:17-alpine
```

سپس:

```sh
TEST_DATABASE_URL=postgresql://postgres:test_only@127.0.0.1:55432/postgres \
  uv run --locked python -m pytest
```

روی PowerShell:

```powershell
$env:TEST_DATABASE_URL = 'postgresql://postgres:test_only@127.0.0.1:55432/postgres'
uv run --locked python -m pytest
Remove-Item Env:TEST_DATABASE_URL
```

رفتار تست‌ها:

- هر تست یک schema با نام `qa_<hex>` می‌سازد.
- migration دو بار اجرا می‌شود تا idempotent بودن بررسی شود.
- در پایان schema حذف می‌شود.
- فقط از دیتابیس دورریختنی استفاده کن؛ schemaها روی دیتابیس اصلی ساخته می‌شوند و دادهٔ آن را دست نمی‌زنند، اما بهتر است محیط جدا باشد.

پاک کردن دیتابیس تست:

```sh
docker rm -f mohasebe-test-db
```

## ۵. اجرای کامل برنامه

### گزینهٔ A: Docker Compose (نزدیک به production)

```sh
cp .env.example .env
chmod 600 .env
# POSTGRES_PASSWORD، APP_DB_PASSWORD، DATABASE_URL و BALE_TOKEN را پر کن.
docker compose -f compose.yaml -f compose.dev.yaml build bot
docker compose up -d --wait db
docker compose run --rm bot migrate
docker compose run --rm bot doctor
docker compose up -d --wait bot
docker compose logs -f --tail=100 bot
```

`compose.dev.yaml` فقط `build: .` را اضافه می‌کند. بدون آن، Compose از image `BOT_IMAGE` استفاده می‌کند.

بررسی:

```sh
docker compose ps
docker compose exec -T bot python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8080/readyz').read().decode())"
```

### گزینهٔ B: اجرای مستقیم Python

برای اجرای مستقیم به PostgreSQL قابل دسترس از host نیاز داری. می‌توانی یک دیتابیس تست با پورت منتشرشده بالا بیاوری:

```sh
docker run -d --name mohasebe-dev-db \
  -p 127.0.0.1:55432:5432 \
  -e POSTGRES_PASSWORD=dev_only \
  -e POSTGRES_DB=mohasebe \
  docker-mirror.liara.ir/library/postgres:17-alpine
```

نقش برنامه را بساز (چون init script پروژه روی این کانتینر اجرا نمی‌شود):

```sh
docker exec -i mohasebe-dev-db psql -U postgres -d mohasebe <<'SQL'
CREATE ROLE mohasebe LOGIN PASSWORD 'dev_app_only';
ALTER DATABASE mohasebe OWNER TO mohasebe;
SQL
```

سپس:

```sh
export DATABASE_URL='postgresql://mohasebe:dev_app_only@127.0.0.1:55432/mohasebe'
export BALE_TOKEN='0:MOCK_ONLY_NOT_USED_NETWORK'
uv run --locked python -m app migrate
uv run --locked python -m app doctor
uv run --locked python -m app run
```

روی PowerShell:

```powershell
$env:DATABASE_URL = 'postgresql://mohasebe:dev_app_only@127.0.0.1:55432/mohasebe'
$env:BALE_TOKEN = '0:MOCK_ONLY_NOT_USED_NETWORK'
uv run --locked python -m app migrate
uv run --locked python -m app run
```

نکته‌ها:

- `python -m app run` روی `127.0.0.1:8080` سلامت‌سنجی می‌کند؛ `HEALTH_HOST` را فقط اگر لازم است عوض کن.
- اگر توکن واقعی نداری، `run` با توکن ساختگی به بله وصل نمی‌شود و poller خطا می‌دهد. برای تست منطق، از تست‌های unit/integration استفاده کن.
- **هر توکن فقط یک poller:** اگر نسخهٔ production با همان توکن در حال اجراست، محلی را با توکن جدا اجرا کن یا production را متوقف کن؛ در غیر این صورت دو poller با هم رقابت می‌کنند و offset خراب می‌شود.
- `BALE_TOKEN` ساختگی فقط برای `doctor`/تست است و پیام واقعی نمی‌فرستد.

## ۶. کار با دیتابیس در توسعه

```sh
docker compose exec db psql -U postgres -d mohasebe
```

یا برای دیتابیس مستقیم:

```sh
docker exec -it mohasebe-dev-db psql -U postgres -d mohasebe
```

ریست سریع داده‌ها، بازیابی و کوئری‌های نمونه در [راهنمای دیتابیس](DATABASE.md) آمده است.

## ۷. عیب‌یابی

| مشکل | بررسی |
| --- | --- |
| `uv sync` خطای lock می‌دهد | `uv lock --check` و نسخهٔ `uv` را بررسی کن؛ `uv.lock` را دستی ویرایش نکن |
| تست integration skip می‌شود | `TEST_DATABASE_URL` تنظیم نشده یا دیتابیس در دسترس نیست |
| `password authentication failed` | رمز `DATABASE_URL` با نقش دیتابیس یکی نیست؛ در اجرای Compose با `APP_DB_PASSWORD` هماهنگ کن |
| `BALE_TOKEN is missing or malformed` | قالب باید `[0-9]+:[A-Za-z0-9_-]+` باشد؛ توکن ساختگی `0:MOCK_ONLY_NOT_USED_NETWORK` برای تست است |
| `a webhook is active` | یک مصرف‌کنندهٔ دیگر روی همان توکن webhook دارد؛ `webhook-status` و `delete-webhook` را با احتیاط اجرا کن |
| `readyz` برابر ۵۰۳ | DB یا heartbeatها را ببین: `python -m app status`، `docker compose logs bot` |
| پورت ۸۰۸۰ اشغال است | `HEALTH_HOST`/پورت را عوض کن یا process قبلی را ببند؛ پورت داخل کانتینر منتشر نشده است |
| فایل‌ها روی Windows اجرا نمی‌شوند | از PowerShell استفاده کن و مسیرها را با کوتیشن بده؛ `chmod` را با `icacls` معادل کن |

## ۸. ساختار تست‌ها

| فایل | پوشش |
| --- | --- |
| `tests/test_bale.py` | توکن، payloadهای رسمی، خطا و redaction، callback و رد گروه |
| `tests/test_domain.py` | روزهای فعال، شمسی، DST، یادآوری/انقضا، درصد/زنجیره و measurement |
| `tests/test_postgres.py` | مهاجرت تکراری، ثبت هم‌زمان، گروه/دعوت/تأیید، outbox/retry/timezone، inbox تکراری و restart ویزارد |

آخرین نتیجهٔ ثبت‌شده در `qa.junit.xml` سیزده تست موفق است. برای گزارش تازه:

```sh
uv run --locked python -m pytest --junitxml=qa.junit.xml
```

فایل `*.junit.xml` در Git ignore است.
