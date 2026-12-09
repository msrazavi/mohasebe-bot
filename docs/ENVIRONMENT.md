# تنظیمات محیطی

تنظیمات از متغیرهای محیطی خوانده می‌شوند. فایل `.env` منبع اصلی در Docker Compose است و باید خارج از Git و با دسترسی محدود (روی Linux: mode 600) نگهداری شود. `.env.example` فقط نمونهٔ بدون راز است.

## ۱. متغیرهای برنامه

| متغیر | اجباری | پیش‌فرض | مصرف‌کننده | توضیح |
| --- | --- | --- | --- | --- |
| `DATABASE_URL` | بله | — | همهٔ دستورهای برنامه | نشانی PostgreSQL با نقش برنامه. قالب: `postgresql://mohasebe:PASSWORD@db:5432/mohasebe` |
| `BALE_TOKEN` | برای `run`، `get-me`، `doctor` و دستورهای وب‌هوک | — | `app/bale.py` | توکن `@botfather`؛ قالب `[0-9]+:[A-Za-z0-9_-]+` |
| `UPDATE_MODE` | خیر | `polling` | `__main__.run` و `doctor` | فقط `polling` پیاده شده است |
| `BALE_DEEP_LINK_TEMPLATE` | خیر | خالی | `run` و `group_flow` | الگوی HTTPS روی `ble.ir` با دقیقاً یک `{code}` |
| `HEALTH_HOST` | خیر | `127.0.0.1` | `__main__.run` | فقط در اجرای مستقیم Python؛ در Compose پاس داده نمی‌شود |
| `BOT_IMAGE` | خیر | `mohasebe-bot:dev` | Compose | تگ image؛ `release.sh` آن را با SHA تنظیم می‌کند |

### نکات `DATABASE_URL`

- نقش `mohasebe` یک نقش غیرمدیر (NOSUPERUSER) است که مالک دیتابیس `mohasebe` می‌شود.
- رمز داخل URL باید با `APP_DB_PASSWORD` یکی باشد. اگر رمز شامل `@`، `:`، `/`، `?`، `#` یا `%` است، آن را URL-encode کن یا از رمز hex استفاده کن.
- `preflight.sh` قالب دقیق `postgresql://mohasebe:...@db:5432/mohasebe` را بررسی می‌کند.
- `connect_timeout=5` و `autocommit=True` در `app/db.py` تنظیم شده‌اند؛ `DATABASE_URL` نباید این‌ها را بازنویسی کند.
- تغییر رمز در `.env` روی volume موجود، رمز نقش دیتابیس را عوض نمی‌کند. برای تغییر واقعی به [راهنمای دیتابیس](DATABASE.md#change-passwords) مراجعه کن.

### نکات `BALE_TOKEN`

- فقط شکل توکن بررسی می‌شود؛ پذیرش واقعی با `get-me` یا `doctor` مشخص می‌شود.
- توکن در مسیر URL درخواست‌های بله قرار می‌گیرد و در لاگ‌ها چاپ نمی‌شود.
- برای محیط محلی و VPS از دو توکن جدا استفاده کن تا دو poller روی یک توکن با هم رقابت نکنند.
- جزئیات ساخت و چرخش در [دریافت توکن](BALE_TOKEN_SETUP.md).

### `BALE_DEEP_LINK_TEMPLATE`

نمونه:

```dotenv
BALE_DEEP_LINK_TEMPLATE=https://ble.ir/your_bot?start={code}
```

اعتبارسنجی `run`:

- scheme باید `https` باشد.
- host باید دقیقاً `ble.ir` باشد.
- رشته باید دقیقاً یک `{code}` داشته باشد.

اگر تنظیم نشود، کد دعوت به‌تنهایی نمایش داده می‌شود. رفتار واقعی deep link در نسخه‌های مختلف کلاینت بله تأیید نشده است؛ آن را `UNVERIFIED` در نظر بگیر.

## ۲. متغیرهای راه‌اندازی دیتابیس (Compose)

| متغیر | اجباری | مصرف‌کننده | توضیح |
| --- | --- | --- | --- |
| `POSTGRES_PASSWORD` | بله | سرویس `db` | رمز کاربر `postgres` |
| `APP_DB_PASSWORD` | بله | سرویس `db` و `deploy/docker/01-init-user.sh` | رمز نقش `mohasebe` |
| `POSTGRES_DB` | ثابت | سرویس `db` | در `compose.yaml` مقدار `mohasebe` است |

- این دو رمز باید متفاوت باشند؛ `preflight.sh` تفاوت را بررسی می‌کند.
- `01-init-user.sh` فقط وقتی اجرا می‌شود که volume دیتابیس **خالی** باشد. نقش `mohasebe` را می‌سازد، مالک دیتابیس می‌کند و دسترسی `PUBLIC` را می‌گیرد.
- اگر volume از قبل وجود دارد، عوض کردن این دو مقدار در `.env` اثری روی نقش‌ها ندارد.

## ۳. متغیرهای پشتیبان‌گیری

این‌ها را برنامه نمی‌خواند؛ `deploy/scripts/backup.sh` و `monitor.sh` از `.env` می‌خوانند.

| متغیر | اجباری | پیش‌فرض | توضیح |
| --- | --- | --- | --- |
| `BACKUP_AGE_RECIPIENT` | برای بکاپ | — | کلید عمومی age با پیشوند `age1...` |
| `BACKUP_DIR` | برای بکاپ | — | مسیر مطلق محلی، مثل `/opt/raaheroshan/mohasebe-bot/backups` |
| `BACKUP_REMOTE` | خیر | خالی | مقصد rclone، مثل `remote:mohasebe-backups` |
| `BACKUP_DAILY_KEEP` | خیر | `14` | تعداد نسخهٔ روزانهٔ محلی |
| `BACKUP_WEEKLY_KEEP` | خیر | `8` | تعداد نسخهٔ هفتگیٔ محلی |

- مقادیر را به شکل سادهٔ `KEY=value` بنویس؛ اسکریپت‌ها با `sed` خط اول/آخر را می‌خوانند.
- `BACKUP_DIR` باید بیرون از Git و با mode 700 باشد.
- اگر `BACKUP_REMOTE` تنظیم نشود، بکاپ فقط محلی می‌ماند و اسکریپت هشدار می‌دهد.
- کلید خصوصی age هرگز روی VPS یا در مخزن قرار نمی‌گیرد.

## ۴. متغیرهای تست

| متغیر | مصرف‌کننده | توضیح |
| --- | --- | --- |
| `TEST_DATABASE_URL` | `tests/test_postgres.py` | اتصال به PostgreSQL دورریختنی؛ هر تست schema موقت می‌سازد |
| `BALE_TOKEN` | CI و تست‌های قرارداد | در CI مقدار ساختگی `0:MOCK_ONLY_NOT_USED_NETWORK` استفاده می‌شود |
| `PGOPTIONS` | fixture تست | برای `search_path` schema موقت؛ در تولید تنظیم نکن |

تست‌های unit به دیتابیس و توکن واقعی نیاز ندارند. تست‌های integration بدون `TEST_DATABASE_URL` skip می‌شوند.

## ۵. نمونهٔ کامل `.env`

```dotenv
# --- دیتابیس ---
POSTGRES_PASSWORD=<hex-random-1>
APP_DB_PASSWORD=<hex-random-2>
DATABASE_URL=postgresql://mohasebe:<hex-random-2>@db:5432/mohasebe

# --- بله ---
BALE_TOKEN=<token-from-botfather>
UPDATE_MODE=polling
BALE_DEEP_LINK_TEMPLATE=

# --- استقرار ---
BOT_IMAGE=mohasebe-bot:dev

# --- پشتیبان ---
BACKUP_AGE_RECIPIENT=age1...
BACKUP_DIR=/opt/raaheroshan/mohasebe-bot/backups
BACKUP_REMOTE=
BACKUP_DAILY_KEEP=14
BACKUP_WEEKLY_KEEP=8
```

## ۶. اولویت و بارگذاری

- Docker Compose فایل `.env` کنار `compose.yaml` را خودکار می‌خواند. در استقرار، `--env-file "$ROOT/.env"` صریحاً استفاده می‌شود.
- متغیر محیطی shell بر مقدار `.env` اولویت دارد. `release.sh` مقدار `BOT_IMAGE` را export می‌کند تا تگ SHA بر مقدار فایل غالب شود.
- برنامه فقط متغیرهای محیطی process را می‌بیند؛ فایل `.env` را خودش parse نمی‌کند.
- `deploy/scripts` فایل `.env` را با `sed` می‌خواند و آن را source نمی‌کند؛ بنابراین کاراکترهای خاص shell در مقدارها باید ساده بمانند.

## ۷. اعتبارسنجی تنظیمات

```sh
# روی VPS، بدون چاپ راز
bash "$ROOT/deploy/scripts/preflight.sh" "$ROOT"

# داخل کانتینر
docker compose --project-name mohasebe --env-file "$ROOT/.env" \
  -f "$RELEASE/compose.yaml" run --rm --no-deps bot doctor
```

`preflight.sh` بررسی می‌کند:

- وجود و mode 600 فایل.
- پر بودن `POSTGRES_PASSWORD`، `APP_DB_PASSWORD`، `DATABASE_URL` و `BALE_TOKEN`.
- تفاوت دو رمز.
- قالب `DATABASE_URL` و تطابق رمز آن با `APP_DB_PASSWORD`.
- شکل `BALE_TOKEN` و مقدار `UPDATE_MODE`.
- نصب `docker`، `flock`، `age` و compose plugin.
- دسترسی daemon و writable بودن مسیر.
- تنظیم `BACKUP_AGE_RECIPIENT` و `BACKUP_DIR`.
- دسترسی شبکه به `tapi.bale.ai`، PyPI و mirror.

`doctor` بررسی می‌کند:

- قالب `DATABASE_URL` و اتصال واقعی.
- وضعیت migration (pending/unknown).
- `UPDATE_MODE`.
- شکل و پذیرش واقعی توکن با `getMe`.
- خاموش بودن webhook.

## ۸. تغییر تنظیمات

| تغییر | کار لازم |
| --- | --- |
| توکن بله | به‌روزرسانی `.env`، `compose up -d bot` یا restart، سپس `get-me` |
| رمز نقش برنامه | `ALTER ROLE mohasebe PASSWORD ...` و هماهنگ کردن `DATABASE_URL` و `APP_DB_PASSWORD` |
| رمز postgres | `ALTER ROLE postgres PASSWORD ...` و به‌روزرسانی `.env` |
| مسیر بکاپ | تغییر `BACKUP_DIR` و اطمینان از دسترسی نوشتن |
| mirror image | تغییر digest در `compose.yaml`، `Dockerfile` و workflow؛ نیازمند بازسازی image |
| deep link | تنظیم الگو، تست دستی با چند کلاینت، سپس استفاده |
| memory limit | تغییر `mem_limit` در `compose.yaml` و بررسی منابع میزبان |

پس از هر تغییر: `preflight`، `doctor`، `ps`، `logs` و یک `/start` واقعی را بررسی کن.
