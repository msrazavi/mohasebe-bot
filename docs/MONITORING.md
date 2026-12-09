# پایش

## ۱. health و readiness

برنامه روی `HEALTH_HOST:8080` یک HTTP server سبک اجرا می‌کند (پیش‌فرض `127.0.0.1`). در Compose پورت منتشر نمی‌شود و healthcheck از داخل کانتینر استفاده می‌کند.

| مسیر | پاسخ | معنی |
| --- | --- | --- |
| `/healthz` | `200 {"alive": true}` | process زنده است؛ DB را بررسی نمی‌کند |
| `/readyz` | `200 {"ready": true}` یا `503 {"ready": false}` | DB در دسترس و heartbeat حلقه‌ها تازه است |

`/readyz` موفق است اگر:

- اتصال DB برقرار باشد.
- heartbeatهای `bale_offset`، `work` و `send` بعد از `max(started_at, now-120s)` به‌روز شده باشند.

`bale_offset` با هر دستهٔ `getUpdates` به‌روز می‌شود. `work` و `send` هر ۳۰ ثانیه. اگر poller متوقف باشد، `bale_offset` قدیمی می‌شود و readiness قرمز می‌شود.

بررسی دستی:

```sh
compose exec -T bot python -c \
  "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8080/healthz').read().decode())"

compose exec -T bot python -c \
  "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8080/readyz').read().decode())"
```

## ۲. دستور `status`

```sh
compose exec -T bot python -m app status
```

خروجی JSON شامل:

| کلید | معنی |
| --- | --- |
| `ready` | همان محاسبهٔ `/readyz` |
| `heartbeats` | زمان `updated_at` برای `bale_offset`، `work`، `send`، `schedule` |
| `last_update` | آخرین `processed_at` در `incoming_updates` |
| `updates` | تعداد Updateها به تفکیک `pending`/`processed`/`failed` |
| `jobs` | تعداد outbox به تفکیک وضعیت |

نمونه:

```json
{
  "ready": true,
  "heartbeats": {
    "bale_offset": "2026-12-09T10:00:00+00:00",
    "work": "2026-12-09T10:00:00+00:00",
    "send": "2026-12-09T10:00:00+00:00",
    "schedule": "2026-12-09T09:59:45+00:00"
  },
  "last_update": "2026-12-09T09:59:58+00:00",
  "updates": [{"status": "processed", "count": 120}],
  "jobs": [{"status": "sent", "count": 340}, {"status": "pending", "count": 3}]
}
```

`status` بدون schema یا با DB قطع، خطا می‌دهد. برای بررسی دقیق‌تر از SQLهای [راهنمای دیتابیس](DATABASE.md#queries) استفاده کن.

## ۳. لاگ ساخت‌یافته

لاگ برنامه JSON است:

```json
{
  "time": "2026-12-09T10:00:00+00:00",
  "severity": "WARNING",
  "event": "poll_error",
  "code": 429,
  "hint": "..."
}
```

فیلدهای ممکن:

- `job_id` — شناسهٔ outbox.
- `update_id` — شناسهٔ Update.
- `code` — کد خطای Bale.
- `kind` — نوع خطا/رویداد.
- `hint` — راهنمای عملیاتی (بدون راز).

رویدادهای مهم:

| event | معنی |
| --- | --- |
| `invalid_update` | Update بدون `update_id` معتبر نادیده گرفته شد |
| `poll_error` | خطای getUpdates؛ `code` را ببین |
| `webhook_active` | webhook فعال است؛ poller متوقف شده |
| `ack_error` | خطای answerCallbackQuery |
| `update_error` | خطای پردازش یک Update؛ retry می‌شود |
| `bale_send` | خطای ارسال؛ `job_id` و `code` |
| `background_error` | خطای حلقهٔ worker/sender |
| `database_check_failed` | DB در شروع در دسترس نبود |
| `command_failed` | خطای CLI با `kind`/`code`/`hint` |

لاگ Docker:

```sh
compose logs --tail=200 bot
compose logs -f --since=10m bot
```

log driver `json-file` با `max-size=10m` و `max-file=3` تنظیم شده است؛ لاگ قدیمی خودکار چرخش می‌کند.

## ۴. اسکریپت monitor

```sh
bash /opt/raaheroshan/mohasebe-bot/current/deploy/scripts/monitor.sh \
  /opt/raaheroshan/mohasebe-bot
```

بررسی می‌کند:

- `compose ps`.
- `python -m app status`.
- `uptime`.
- `free -m`.
- `df -h`.
- وجود و تازگی `BACKUP_DIR/daily/.last-success` (حداکثر ۲۶ ساعت).
- `/readyz`.

اگر هر کدام شکست بخورد، اسکریپت با خطا خارج می‌شود. آن را در cron/سامانهٔ هشدار جدا اجرا کن.

## ۵. هشدارهای پیشنهادی

| شاخص | آستانه | معنی/اقدام |
| --- | --- | --- |
| `/readyz` | ۳ بار متوالی ۵۰۳ یا ۵ دقیقه | poller/worker/DB را بررسی کن |
| `status.ready` | `false` | heartbeatها و DB |
| `incoming_updates.pending` | رشد پایدار > ۱۰۰ | worker گیرکرده یا خطای مکرر |
| `incoming_updates.failed` | > ۰ و در حال رشد | `payload` پاک شده؛ علت را از لاگ پیدا کن |
| `outbox.pending` | رشد پایدار > ۵۰۰ | sender یا محدودیت بله |
| `outbox.failed` | > ۰ و در حال رشد | خطای قطعی Bale/داده |
| `outbox.missed` | رشد ناگهانی | downtime یا expires_at |
| `bale_send` با ۴۲۹ | مکرر | نرخ ارسال/سقف بله |
| `poll_error` با ۴۰۱/۴۰۳ | هر مورد | توکن را rotate کن |
| `webhook_active` | هر مورد | مصرف‌کنندهٔ دیگر را متوقف کن |
| `last_update` | قدیمی‌تر از ۱۰ دقیقه در ساعات فعال | poller/DB/شبکه |
| بکاپ روزانه | قدیمی‌تر از ۲۶ ساعت | cron/age/rclone/فضا |
| دیسک | > ۸۰٪ | بکاپ/لاگ/داده |
| RAM | نزدیک `mem_limit` | OOM/restart |
| TLS `tapi.bale.ai` | خطای گواهی | شبکه/گواهی میزبان |

## ۶. کوئری‌های پایش

```sql
-- شمار وضعیت‌ها
SELECT status, count(*) FROM incoming_updates GROUP BY status;
SELECT status, count(*) FROM outbox GROUP BY status;

-- قدیمی‌ترین jobهای منتظر
SELECT id, occurrence_id, run_at, expires_at, attempts
FROM outbox
WHERE status IN ('pending', 'processing')
ORDER BY run_at
LIMIT 10;

-- خطاهای اخیر ارسال
SELECT id, occurrence_id, attempts, last_error, run_at
FROM outbox
WHERE status = 'failed'
ORDER BY id DESC
LIMIT 20;

-- heartbeatها
SELECT name, value, updated_at FROM cursors ORDER BY name;

-- آخرین Update پردازش‌شده
SELECT max(processed_at) FROM incoming_updates;

-- حجم دیتابیس
SELECT pg_size_pretty(pg_database_size(current_database()));
```

## ۷. پایش بیرونی

- هشدار را از سامانه‌ای مستقل از بازو بفرست (مثلاً cron + mail، Uptime Kuma، سامانهٔ مانیتورینگ سازمانی).
- اگر فقط به `readyz` داخلی تکیه کنی، خرابی کل کانتینر را نمی‌بینی. یک probe خارجی روی همان میزبان یا شبکهٔ امن لازم است.
- برای TLS، گواهی `tapi.bale.ai` را دوره‌ای با `curl -v` یا ابزار monitor بررسی کن.
- لاگ‌ها را به یک مقصد مرکزی (در صورت وجود) بفرست؛ log محلی با چرخش ۳۰MB محدود است.

## ۸. محدودیت‌ها

- Prometheus metrics یا dashboard وجود ندارد.
- `status` شمار رخدادها را می‌دهد، نه تأخیر یا نرخ خطای تاریخی.
- لاگ‌ها JSON هستند اما correlation ID کامل (trace) ندارند؛ `update_id`/`job_id` نزدیک‌ترین شناسه است.
- `monitor.sh` فقط snapshot است و هشدار فعال نمی‌فرستد.
- پایش production و هشدار بیرونی در این محیط اجرا نشده است.
