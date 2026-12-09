# پشتیبان و بازیابی

## ۱. چه چیزی بکاپ می‌شود؟

- کل دیتابیس `mohasebe` با `pg_dump -Fc` (فرمت custom، قابل بازیابی با `pg_restore`).
- خروجی با `age` رمزگذاری می‌شود.
- نام فایل: `mohasebe-<UTC timestamp>-<pid>.dump.age`.
- فقط دیتابیس؛ **`.env`، توکن بله، کلید age و فایل‌های میزبان بکاپ نمی‌شوند.** این‌ها را جداگانه در password manager/secret store نگه دار.

بکاپ در سه tier:

| tier | زمان پیشنهادی | مسیر | retention پیش‌فرض |
| --- | --- | --- | --- |
| `daily` | هر روز | `BACKUP_DIR/daily` | `BACKUP_DAILY_KEEP=14` |
| `weekly` | هفتگی | `BACKUP_DIR/weekly` | `BACKUP_WEEKLY_KEEP=8` |
| `deploy` | پیش از هر انتشار | `BACKUP_DIR/deploy` | `BACKUP_DAILY_KEEP` (پیش‌فرض ۱۴) |

`deploy` توسط `release.sh` قبل از migration گرفته می‌شود و برای بازگشت سریع در همان پنجرهٔ انتشار است.

## ۲. راه‌اندازی کلید age

روی **دستگاه امن خودت**، نه VPS:

```sh
umask 077
age-keygen -o mohasebe-backup.key
age-keygen -y mohasebe-backup.key
```

- خط `Public key: age1...` را در `.env` روی VPS بگذار:
  ```dotenv
  BACKUP_AGE_RECIPIENT=age1...
  ```
- فایل `mohasebe-backup.key` (کلید خصوصی) را در password manager یا رسانهٔ آفلاین نگه دار.
- کلید خصوصی را روی VPS، در Git، در image یا کنار بکاپ‌ها نگذار.
- اگر کلید خصوصی گم شود، بکاپ‌ها قابل بازیابی نیستند.

مسیر بکاپ:

```dotenv
BACKUP_DIR=/opt/raaheroshan/mohasebe-bot/backups
```

- مسیر باید مطلق باشد.
- اسکریپت خودش `daily/`، `weekly/` و `deploy/` را با mode 700 می‌سازد.
- `BACKUP_DIR` را در `.gitignore` نگه دار (پوشهٔ `backups/` ignore شده است).

## ۳. مقصد خارج از VPS

بدون مقصد بیرونی، بکاپ فقط محلی است و در صورت خرابی دیسک/VPS از دست می‌رود. با `rclone`:

```sh
rclone config
# یک remote با دسترسی محدود به bucket/پوشهٔ بکاپ بساز.
```

```dotenv
BACKUP_REMOTE=remote:mohasebe-backups
```

اسکریپت فایل را با `rclone copyto` به `<remote>/<tier>/<name>` می‌فرستد. اگر `rclone` شکست بخورد، به‌خاطر `set -e` علامت `.last-success` ثبت نمی‌شود و release/backup ناموفق تلقی می‌شود.

سیاست پیشنهادی مقصد:

- versioning یا object lock.
- دسترسی write-only برای VPS.
- retention جداگانه (مثلاً ۳۰ روز).
- رمزگذاری سمت مقصد در صورت پشتیبانی.

## ۴. گرفتن بکاپ دستی

### متغیرهای مشترک دستورها

در نمونه‌های VPS این wrapper را در همان shell تعریف کن:

```sh
ROOT=/opt/raaheroshan/mohasebe-bot
RELEASE=$(readlink -f "$ROOT/current")
BACKUP_DIR=$(sed -n 's/^BACKUP_DIR=//p' "$ROOT/.env" | tail -n1)
compose() { docker compose --project-name mohasebe --env-file "$ROOT/.env" -f "$RELEASE/compose.yaml" "$@"; }
```

### با اسکریپت پروژه

```sh
ROOT=/opt/raaheroshan/mohasebe-bot
bash "$ROOT/current/deploy/scripts/scheduled-backup.sh" "$ROOT" daily
bash "$ROOT/current/deploy/scripts/scheduled-backup.sh" "$ROOT" weekly
```

یا مستقیم:

```sh
bash "$ROOT/current/deploy/scripts/backup.sh" "$ROOT/current" "$ROOT/.env" deploy
```

خروجی مسیر فایل ساخته‌شده را چاپ می‌کند. بررسی:

```sh
ls -lh "$BACKUP_DIR/daily"
test -f "$BACKUP_DIR/daily/.last-success" && stat -c '%y' "$BACKUP_DIR/daily/.last-success"
```

### بکاپ سادهٔ محلی بدون age

برای محیط توسعه:

```sh
docker compose exec -T db pg_dump -Fc -U postgres mohasebe > backup.dump
```

این فایل رمزگذاری نشده است؛ آن را امن نگه دار یا فوراً با `age` رمز کن.

> **Windows/PowerShell:** خروجی باینری `pg_dump -Fc` را با `>` در PowerShell ذخیره نکن؛ PowerShell آن را به متن تبدیل می‌کند و dump خراب می‌شود. داخل کانتینر فایل بساز و با `docker cp` بیرون بیاور:
> ```powershell
> docker compose exec -T db pg_dump -Fc -U postgres -f /tmp/mohasebe.dump mohasebe
> docker compose cp db:/tmp/mohasebe.dump .\backup.dump
> docker compose exec -T db rm -f /tmp/mohasebe.dump
> ```

## ۵. زمان‌بندی cron

نمونه در `deploy/monitoring/crontab.example`:

```cron
MAILTO=ops@example.invalid
20 2 * * * /bin/bash /opt/raaheroshan/mohasebe-bot/current/deploy/scripts/scheduled-backup.sh /opt/raaheroshan/mohasebe-bot daily
45 2 * * 0 /bin/bash /opt/raaheroshan/mohasebe-bot/current/deploy/scripts/scheduled-backup.sh /opt/raaheroshan/mohasebe-bot weekly
```

- مسیر را با `DEPLOY_PATH` واقعی عوض کن.
- `MAILTO` باید به سامانهٔ هشدار مستقل یا mailbox واقعی وصل باشد.
- `scheduled-backup.sh` قفل `deploy.lock` را با `flock -w 900` می‌گیرد تا با release هم‌زمان نشود.
- cron را با کاربری اجرا کن که به Docker و `.env` دسترسی دارد.

## ۶. بازیابی آزمایشی (restore drill)

```sh
bash "$ROOT/current/deploy/scripts/restore-drill.sh" \
  /safe/mohasebe-...dump.age /safe/mohasebe-backup.key
```

اسکریپت:

1. یک کانتینر موقت PostgreSQL با `--network none` و `POSTGRES_HOST_AUTH_METHOD=trust` می‌سازد.
2. منتظر `pg_isready` می‌ماند.
3. دیتابیس `restore_check` می‌سازد.
4. فایل را با `age -d -i` رمزگشایی و با `pg_restore --no-owner --no-privileges --exit-on-error` بازیابی می‌کند.
5. `schema_versions`، تعداد `users` و تعداد `occurrences` را چاپ می‌کند.
6. کانتینر موقت را پاک می‌کند.

این drill ثابت می‌کند:

- کلید خصوصی با بکاپ جور است.
- dump سالم و قابل restore است.
- schema و migrationها در dump هستند.

این drill ثابت نمی‌کند: برنامه با آن داده بالا می‌آید، یا rollout production امن است. برای production یک بازیابی کامل در محیط جدا انجام بده.

## ۷. بازیابی production

> روی volume زندهٔ production restore نکن. روش امن: دیتابیس تازه، بازیابی، بررسی، سپس تغییر `DATABASE_URL` یا swap.

### گام ۰: آماده‌سازی

- پنجرهٔ نگهداری اعلام کن.
- bot را متوقف کن:
  ```sh
  compose stop bot
  ```
- از وضعیت فعلی یک بکاپ ایمنی بگیر (حتی اگر خراب باشد):
  ```sh
  bash "$ROOT/current/deploy/scripts/backup.sh" "$ROOT/current" "$ROOT/.env" deploy
  ```
- فایل بکاپ و کلید را روی دستگاهی امن آماده کن. کلید خصوصی را روی VPS کپی نکن؛ می‌توانی رمزگشایی را روی دستگاه خودت انجام دهی و dump خام را موقتاً منتقل کنی، یا کلید را در یک محیط امن و موقت mount کنی.

### گام ۱: دیتابیس تازه

روی VPS:

```sh
compose exec -T db psql -U postgres -d postgres -c \
  "CREATE DATABASE mohasebe_restore OWNER mohasebe;"
```

### گام ۲: رمزگشایی و بازیابی

روی دستگاهی که کلید خصوصی دارد:

```sh
age -d -i /safe/mohasebe-backup.key backup.dump.age > backup.dump
```

انتقال امن به VPS (یا اجرای restore از راه تونل) و سپس:

```sh
cat backup.dump | compose exec -T db pg_restore -U mohasebe \
  --exit-on-error --dbname mohasebe_restore
```

- بازیابی با نقش `mohasebe` انجام می‌شود تا مالکیت اشیا همان نقش برنامه بماند.
- `--exit-on-error` باعث می‌شود خطای بازیابی پنهان نشود.
- اگر با `postgres` و `--no-owner` بازیابی کردی، باید مالکیت/دسترسی اشیا را دوباره به `mohasebe` بدهی؛ وگرنه برنامه نمی‌تواند بخواند.
- اگر dump شامل `schema_versions` است، migrationها هم بازیابی می‌شوند.

### گام ۳: بررسی

```sh
compose exec -T db psql -U postgres -d mohasebe_restore -c \
  'SELECT version FROM schema_versions ORDER BY version;'
compose exec -T db psql -U postgres -d mohasebe_restore -c \
  'SELECT count(*) AS users FROM users; SELECT count(*) AS occurrences FROM occurrences;'
```

بررسی‌های بیشتر:

- `users`، `habits`، `occurrences`، `outbox` و `audit_log` با انتظار توافق داشته باشند.
- `schema_versions` کامل باشد.
- `SELECT max(processed_at) FROM incoming_updates;` معقول باشد.
- `SELECT status, count(*) FROM outbox GROUP BY status;` منطقی باشد.

### گام ۴: سوییچ

دو روش:

**الف) تغییر `DATABASE_URL` به دیتابیس بازیابی‌شده:**

```dotenv
DATABASE_URL=postgresql://mohasebe:PASSWORD@db:5432/mohasebe_restore
```

سپس:

```sh
compose up -d --no-deps bot
compose run --rm --no-deps bot doctor
compose exec -T bot python -m app status
```

**ب) تغییر نام دیتابیس:**

bot را متوقف نگه دار، اتصال‌ها را قطع کن و نام‌ها را عوض کن:

```sh
compose stop bot
compose exec -T db psql -U postgres -d postgres -c \
  "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname IN ('mohasebe','mohasebe_restore') AND pid <> pg_backend_pid();"
compose exec -T db psql -U postgres -d postgres -c \
  'ALTER DATABASE mohasebe RENAME TO mohasebe_old;'
compose exec -T db psql -U postgres -d postgres -c \
  'ALTER DATABASE mohasebe_restore RENAME TO mohasebe;'
compose up -d --no-deps bot
```

بعد از تأیید، `mohasebe_old` را با تأیید صریح حذف کن.

### گام ۵: تأیید نهایی

- `doctor` سبز.
- `/readyz` ۲۰۰.
- `/start` در بله.
- `get-me`.
- `status` صف و heartbeat.
- یک ثبت آزمایشی و بررسی audit.

اگر مشکلی بود، `DATABASE_URL` را به دیتابیس قبلی برگردان و bot را restart کن.

## ۸. retention و پاک‌سازی

`backup.sh` بعد از هر بکاپ موفق:

- فایل‌های همان tier را بر اساس نام مرتب می‌کند.
- فقط `KEEP` نسخهٔ آخر را نگه می‌دارد.
- `daily` از `BACKUP_DAILY_KEEP` و `weekly` از `BACKUP_WEEKLY_KEEP` استفاده می‌کند.
- مقدار نامعتبر به پیش‌فرض ۱۴/۸ برمی‌گردد.
- tier `deploy` هم پاک‌سازی خودکار دارد و از `BACKUP_DAILY_KEEP` (پیش‌فرض ۱۴) استفاده می‌کند؛ `BACKUP_WEEKLY_KEEP` فقط برای `weekly` است.

پیشنهاد: حداقل یک نسخهٔ ماهانه و یک نسخهٔ خارج از VPS نگه دار. `BACKUP_REMOTE` را با retention مقصد هماهنگ کن.

## ۹. چرخش کلید age

اگر کلید لو رفت یا می‌خواهی rotate کنی:

1. کلید جدید بساز.
2. `BACKUP_AGE_RECIPIENT` را در `.env` عوض کن.
3. یک بکاپ تازه بگیر و drill کن.
4. بکاپ‌های رمزگذاری‌شده با کلید قدیمی را تا زمانی که لازم نیست، با کلید قدیمی نگه دار یا دوباره رمز کن.
5. کلید قدیمی را از دسترس خارج و در صورت لزوم بکاپ‌های قدیمی را بازنشانی کن.

## ۱۰. عیب‌یابی

| خطا | علت | اقدام |
| --- | --- | --- |
| `BACKUP_AGE_RECIPIENT is required` | متغیر خالی | کلید عمومی را در `.env` بگذار |
| `BACKUP_DIR is required` | مسیر خالی | مسیر مطلق تنظیم کن |
| `age: error: no identity matched` | کلید خصوصی اشتباه | کلید درست را از password manager بردار |
| `pg_dump: error: connection ...` | DB بالا نیست یا رمز | `compose ps` و `doctor` |
| `pg_restore: error: ... already exists` | بازیابی روی دیتابیس غیرخالی | دیتابیس تازه بساز یا `--clean --if-exists` با احتیاط |
| `rclone` شکست | remote/اعتبارنامه/شبکه | `rclone lsd remote:` و لاگ را بررسی کن |
| `.last-success` قدیمی | cron اجرا نشده یا خطا | `crontab -l`، لاگ mail، دستی اجرا کن |
| فضای دیسک پر | retention یا dump بزرگ | `du -sh`، retention را کم کن، به مقصد بیرونی منتقل کن |

## ۱۱. محدودیت‌ها

- فقط dump منطقی؛ PITR/WAL archiving وجود ندارد.
- بکاپ فقط دیتابیس است؛ `.env` و کلید را جدا نگه دار.
- `deploy` از سقف `BACKUP_DAILY_KEEP` استفاده می‌کند، نه یک retention مستقل.
- بدون `BACKUP_REMOTE`، بکاپ خارج از VPS نیست.
- drill خودکار در cron نیست؛ باید دوره‌ای اجرا شود.
- restore واقعی production در این محیط اجرا نشده است؛ `BLOCKED` است.
