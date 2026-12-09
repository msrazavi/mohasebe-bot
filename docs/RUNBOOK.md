# فرمان‌های بهره‌برداری

## ۱. آماده‌سازی wrapper

روی VPS:

```sh
ROOT=/opt/raaheroshan/mohasebe-bot
RELEASE=$(readlink -f "$ROOT/current")
export BOT_IMAGE="mohasebe-bot:${RELEASE##*/}"
mohasebe() {
  docker compose --project-name mohasebe --env-file "$ROOT/.env" \
    -f "$RELEASE/compose.yaml" "$@"
}
```

- بعد از هر انتشار، `RELEASE` و `BOT_IMAGE` را دوباره تنظیم کن.
- `BOT_IMAGE` برای این است که Compose همان image تگ SHA را ببیند.
- همهٔ فرمان‌های زیر با همین wrapper نوشته شده‌اند.

محلی، بدون release:

```sh
mohasebe() { docker compose "$@"; }
```

## ۲. بررسی روزانه

```sh
mohasebe ps
mohasebe exec -T bot python -m app status
mohasebe exec -T bot python -c \
  "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8080/readyz').read().decode())"
mohasebe logs --tail=100 bot
docker stats --no-stream
df -h "$ROOT"
```

`status` باید `ready: true` و heartbeatهای تازه داشته باشد. صف `pending` نباید به‌طور پایدار رشد کند.

## ۳. چرخهٔ عمر

```sh
mohasebe up -d --wait bot        # شروع/به‌روزرسانی با تنظیمات فعلی
mohasebe restart bot             # restart بدون تغییر تنظیمات
mohasebe stop bot                # توقف بازو؛ DB حفظ می‌شود
mohasebe start bot               # شروع دوباره
mohasebe logs -f --tail=100 bot  # دنبال کردن لاگ
```

- `stop bot` برای کارهای نوشتاری روی DB (TRUNCATE/DROP/restore) لازم است.
- `docker compose down` را بدون هماهنگی اجرا نکن؛ سرویس DB و شبکه هم متوقف می‌شوند.
- `docker compose down -v` داده‌ها را حذف می‌کند؛ فقط با بکاپ و تأیید صریح.

## ۴. migration

```sh
mohasebe run --rm --no-deps bot migrate
```

- idempotent است و زیر advisory lock اجرا می‌شود.
- `doctor` بعد از آن وضعیت schema را نشان می‌دهد.
- migration جدید را در `migrations/` با شمارهٔ بعدی بساز؛ فایل قبلی را تغییر نده.
- migration باید با نسخهٔ قبلی سازگار باشد تا rollback ممکن بماند.

بررسی وضعیت:

```sh
mohasebe run --rm --no-deps bot doctor
mohasebe exec -T db psql -U postgres -d mohasebe -c 'SELECT * FROM schema_versions ORDER BY version;'
```

## ۵. doctor

```sh
mohasebe run --rm --no-deps bot doctor
```

بررسی می‌کند:

- قالب `DATABASE_URL`.
- اتصال DB.
- وضعیت migration (`pending`/`unknown`).
- `UPDATE_MODE`.
- شکل `BALE_TOKEN`.
- پذیرش واقعی توکن با `getMe`.
- خاموش بودن webhook.

این دستور در `release.sh` هم قبل از بالا آمدن نسخهٔ جدید اجرا می‌شود.

## ۶. توکن و webhook

```sh
mohasebe run --rm --no-deps bot get-me
mohasebe run --rm --no-deps bot webhook-status
mohasebe run --rm --no-deps bot delete-webhook   # فقط با تأیید و توقف مصرف‌کنندهٔ قبلی
mohasebe run --rm --no-deps bot set-commands
```

- `get-me` فقط شناسه/نام‌کاربری را چاپ می‌کند.
- `webhook-status` باید `{"active": false}` باشد.
- `delete-webhook` می‌تواند Updateهای معوق webhook را از دست بدهد.
- چرخش توکن: [راهنمای توکن](BALE_TOKEN_SETUP.md#چرخش-توکن).

## ۷. پشتیبان و بازیابی

```sh
bash "$ROOT/current/deploy/scripts/scheduled-backup.sh" "$ROOT" daily
bash "$ROOT/current/deploy/scripts/scheduled-backup.sh" "$ROOT" weekly
bash "$ROOT/current/deploy/scripts/restore-drill.sh" /safe/backup.dump.age /safe/identity.txt
```

- backup روزانه/هفتگی را در cron بگذار.
- `restore-drill.sh` یک DB شبکه‌بسته می‌سازد و migration/شمار داده را بررسی می‌کند.
- برای بازیابی production، [پشتیبان و بازیابی](BACKUP_RESTORE.md) را بخوان.
- هرگز روی volume زنده بدون بکاپ ایمنی restore نکن.

## ۸. دیتابیس

```sh
mohasebe exec -T db psql -U mohasebe -d mohasebe
mohasebe exec -T db psql -U postgres -d mohasebe
```

- مشاهده، دستکاری، ریست و حذف کاربر: [راهنمای دیتابیس](DATABASE.md).
- قبل از `TRUNCATE`/`DROP`/restore: `mohasebe stop bot`.
- `schema_versions` را دستی حذف نکن.

## ۹. استقرار و بازگشت

```sh
# استقرار دستی اضطراری
SHA=REPLACE_WITH_40_CHARACTER_SHA
bash "$ROOT/releases/$SHA/deploy/scripts/release.sh" "$ROOT" "$SHA"

# بازگشت
PREVIOUS=REPLACE_WITH_PREVIOUS_40_CHARACTER_SHA
bash "$ROOT/current/deploy/scripts/rollback.sh" "$ROOT" "$PREVIOUS"
```

- `release.sh` بکاپ deploy، migration، doctor و readiness را اجرا می‌کند.
- `rollback.sh` image قبلی را بالا می‌آورد؛ migration را برنمی‌گرداند.
- بعد از هر کدام: `ps`، `status`، `readyz`، `get-me` و `/start`.
- جزئیات: [استقرار](VPS_DEPLOYMENT.md) و [CI/CD](GITHUB_CICD.md).

## ۱۰. عیب‌یابی خطاهای رایج

| نشانه | علت محتمل | اقدام |
| --- | --- | --- |
| `Bale API error [401]` | توکن باطل/اشتباه | توکن را rotate کن؛ `get-me` |
| `Bale API error [403]` | دسترسی/توکن | توکن و وضعیت بازو را بررسی کن |
| `Bale API error [409]` | webhook/مصرف‌کنندهٔ دیگر | `webhook-status`؛ مصرف‌کننده را متوقف کن |
| `Bale API error [429]` | نرخ ارسال | صبر؛ `bale_cooldown` و `retry_after` خودکار است |
| `a webhook is active` | webhook فعال | `delete-webhook` فقط پس از توقف مصرف‌کنندهٔ قبلی |
| `database_check_failed` | DB/رمز/شبکه | `doctor`، `DATABASE_URL`، `ALTER ROLE` |
| `password authentication failed` | رمز URL با نقش یکی نیست | `.env` و `ALTER ROLE` را هماهنگ کن |
| `relation ... does not exist` | migration اجرا نشده | `migrate` |
| `readyz` ۵۰۳ | heartbeat/DB | `status`، `cursors`، لاگ `background_error` |
| `outbox` در `processing` | sender مرده/retry | ۴۵ ثانیه صبر؛ `last_error` و لاگ `bale_send` |
| صف `pending` رشد می‌کند | sender/شبکه/۴۲۹ | `status`، `bale_send`، `bale_cooldown` |
| `incoming_updates` failed | خطای پردازش | `update_error`؛ Update در دسترس نیست، منتظر پیام جدید بمان |
| `no migration found` | مسیر `migrations/` در image نیست | image/release را بررسی کن |
| `disk full` | بکاپ/لاگ/داده | `docker system df`، retention، پاک‌سازی امن |
| `permission denied` روی docker socket | کاربر در گروه docker نیست | `usermod -aG docker` و restart سرویس |

### توقف اضطراری

```sh
mohasebe stop bot
mohasebe ps
mohasebe logs --tail=200 bot
```

اگر مشکل از DB است، bot را متوقف نگه دار و طبق [راهنمای دیتابیس](DATABASE.md) بررسی کن. اگر مشکل از انتشار جدید است، `rollback.sh` را اجرا کن.

## ۱۱. تغییر رمزها

1. با `postgres`:
   ```sql
   ALTER ROLE mohasebe WITH PASSWORD 'NEW_APP_PASSWORD';
   ```
2. `APP_DB_PASSWORD` و `DATABASE_URL` را در `.env` هماهنگ کن.
3. `mohasebe restart bot`.
4. `doctor` و `get-me`.

جزئیات: [راهنمای دیتابیس](DATABASE.md#change-passwords).

## ۱۲. افزودن migration

1. فایل جدید با شمارهٔ بعدی بساز: `migrations/002_...sql`.
2. فقط forward migration بنویس؛ `DROP`/تغییر مخرب را با احتیاط و سازگاری با نسخهٔ قبلی طراحی کن.
3. روی دیتابیس تست، `migrate` را دو بار اجرا کن.
4. `doctor` و تست‌های integration را اجرا کن.
5. commit، push و انتشار از مسیر CI/CD.
6. قبل از انتشار، بکاپ deploy گرفته می‌شود.
7. بعد از انتشار، `doctor` و `status` را بررسی کن.

## ۱۳. خاموش کردن کامل

```sh
mohasebe stop bot
mohasebe down
```

- `down` کانتینرها و شبکه را حذف می‌کند اما volume `pgdata` را نگه می‌دارد.
- برای حذف داده: `down -v` فقط با بکاپ و تأیید صریح.
- قبل از خاموشی، بکاپ تازه بگیر.

## ۱۴. چه کاری نکن

- `docker system prune` عمومی.
- `docker volume prune`.
- `docker compose down -v` بدون بررسی پروژه.
- restore روی volume زنده بدون بکاپ.
- حذف `schema_versions` یا فایل migration اجراشده.
- چاپ `.env`/توکن در ترمینال یا issue.
- restart Docker daemon مشترک بدون هماهنگی.
- اجرای دو poller با یک توکن.
