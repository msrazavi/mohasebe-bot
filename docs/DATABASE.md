# راهنمای دیتابیس

این سند برای مشاهده، دستکاری دستی، ریست و بازیابی دیتابیس PostgreSQL پروژه است. دستورها برای دو محیط نوشته شده‌اند:

- **استقرار VPS:** با مسیر `current` و Compose project `mohasebe`.
- **توسعهٔ محلی:** با `docker compose` در ریشهٔ مخزن.

> **قبل از هر تغییر نوشتاری:** از دیتابیس بکاپ بگیر، تغییر را در تراکنش انجام بده، ابتدا با `SELECT` همان ردیف‌ها را ببین و بعد `COMMIT` کن. دستکاری مستقیم، audit و قواعد برنامه را دور می‌زند.

## ۱. ساختار کلی

| مورد | مقدار |
| --- | --- |
| موتور | PostgreSQL 17 (image دارای digest در `compose.yaml`) |
| نام دیتابیس | `mohasebe` |
| نقش برنامه | `mohasebe` (غیرمدیر، مالک دیتابیس) |
| نقش مدیریت | `postgres` (برای بکاپ، بازیابی و عملیات DDL) |
| volume | `mohasebe_pgdata` (نام پیش‌فرض Compose project) |
| schema | `public` |
| migration | `migrations/[0-9]*.sql` + جدول `schema_versions` |
| شبکه | فقط شبکهٔ داخلی `database`؛ پورتی به بیرون منتشر نشده است |

نقش `mohasebe` هنگام اولین راه‌اندازی volume خالی توسط `deploy/docker/01-init-user.sh` ساخته می‌شود. اگر volume از قبل وجود داشته باشد، این اسکریپت دوباره اجرا نمی‌شود.

## ۲. اتصال

### روی VPS (مسیر production)

```sh
ROOT=/opt/raaheroshan/mohasebe-bot
RELEASE=$(readlink -f "$ROOT/current")
compose() { docker compose --project-name mohasebe --env-file "$ROOT/.env" -f "$RELEASE/compose.yaml" "$@"; }

# نقش برنامه (کارهای معمول)
compose exec -T db psql -U mohasebe -d mohasebe

# نقش مدیریت (بکاپ، DROP/CREATE، بازیابی)
compose exec -T db psql -U postgres -d mohasebe
```

### محلی

```sh
docker compose exec db psql -U postgres -d mohasebe
docker compose exec db psql -U mohasebe -d mohasebe
```

### دستور یک‌بارمصرف

```sh
compose exec -T db psql -U postgres -d mohasebe -c '\dt'
compose exec -T db psql -U postgres -d mohasebe -c 'SELECT * FROM schema_versions;'
```

### نکات `psql`

- `\dt` فهرست جدول‌ها، `\d+ outbox` ساختار جدول، `\x` نمایش عمودی ردیف‌های عریض، `\timing` زمان اجرا، `\q` خروج.
- داخل کانتینر، اتصال local با `trust` انجام می‌شود و رمز نمی‌پرسد.
- از بیرون کانتینر پورتی باز نیست؛ برای دسترسی گرافیکی از `docker compose exec` یا تونل SSH استفاده کن، نه انتشار پورت عمومی.
- خروجی `psql` را در لاگ عمومی یا چت قرار نده؛ ممکن است دادهٔ کاربر باشد.

## ۳. نقشهٔ جدول‌ها

| جدول | نقش | ستون‌ها/قیدهای مهم |
| --- | --- | --- |
| `users` | هویت بله و تنظیمات | `id` identity، `bale_user_id` unique، `chat_id`، `name`، `username`، `timezone`، `locale`، `consent_at` |
| `groups` | گروه مستمر/چالش | `owner_id` FK، `title` ۱–۸۰، `kind`، `starts`/`ends`/`criterion`، `archived_at` |
| `memberships` | عضویت و نقش | PK `(group_id,user_id)`، `role`، `joined_at`، `left_at`؛ ایندکس یکتا برای یک مدیر فعال |
| `habits` | عادت شخصی یا مشترک | دقیقاً یکی از `owner_id`/`group_id`، `kind`، `target`، `unit`، `status`، `active_since` |
| `schedules` | تناوب و یادآوری | PK `habit_id`، `frequency`، `days`، `reminder_time`، `deadline_minutes`، `followups`، `interval_minutes` |
| `occurrences` | یک موعد در یک روز | unique `(habit_id,user_id,local_day)`، `zone`، `due_at`، `deadline_at`، `closes_at`، `status` |
| `entries` | مقدار واقعی ثبت | PK `occurrence_id`، `actor_id`، `value`، `unit`، `updated_at` |
| `audit_log` | تاریخچهٔ تغییرات | `actor_id`، `kind`، `entity_id`، `before_data`/`after_data` JSONB، `reason`، `happened_at` |
| `invitations` | کد دعوت | `digest` bytea unique (SHA-256)، `expires_at`، `max_uses`، `uses`، `revoked_at` |
| `membership_requests` | درخواست عضویت | `status` pending/approved/rejected، `consent_at`، `decided_by` |
| `incoming_updates` | صندوق ورودی | PK `update_id`، `payload` JSONB، `status`، `attempts`، `available_at` |
| `cursors` | offset و heartbeat | `name` PK، `value`، `updated_at` |
| `conversations` | وضعیت ویزارد | PK `user_id`، `flow`، `step`، `context` JSONB، `expires_at` |
| `rate_limits` | محدودیت نرخ | PK `(user_id,action)`، `since`، `attempts` |
| `outbox` | صف ارسال | `dedupe_key` unique، `occurrence_id`، `chat_id`، `body` JSONB، `run_at`، `expires_at`، `status`، `attempts`، `lease_until`، `last_error` |
| `schema_versions` | نسخه‌های migration | `version` PK (نام فایل SQL) |

### وضعیت‌های مهم

- `occurrences.status`: `completed`، `not_done`، `unanswered`.
- `habits.status`: `active`، `paused`، `archived`، `deleted`.
- `outbox.status`: `pending`، `processing`، `sent`، `failed`، `cancelled`، `missed`.
- `incoming_updates.status`: `pending`، `processed`، `failed`.
- `membership_requests.status`: `pending`، `approved`، `rejected`.

<a id="queries"></a>

## ۴. کوئری‌های مشاهده

### کاربران

```sql
SELECT id, bale_user_id, chat_id, name, username, timezone, consent_at
FROM users
ORDER BY id;
```

### عادت‌ها با زمان‌بندی

```sql
SELECT h.id, h.title, h.kind, h.status, h.owner_id, h.group_id,
       s.frequency, s.days, s.reminder_time, s.deadline_minutes,
       s.followups, s.interval_minutes
FROM habits h
LEFT JOIN schedules s ON s.habit_id = h.id
ORDER BY h.id;
```

### موعدهای امروز هر کاربر (به وقت محلی خودش)

```sql
SELECT u.id, u.name, o.id AS occurrence_id, o.local_day, o.status,
       o.due_at, o.closes_at, h.title
FROM occurrences o
JOIN users u ON u.id = o.user_id
JOIN habits h ON h.id = o.habit_id
WHERE o.local_day = (now() AT TIME ZONE u.timezone)::date
ORDER BY u.id, o.id;
```

### تاریخچهٔ یک کاربر

```sql
SELECT o.id, o.local_day, h.title, o.status, e.value, o.unit
FROM occurrences o
JOIN habits h ON h.id = o.habit_id
LEFT JOIN entries e ON e.occurrence_id = o.id
WHERE o.user_id = 123
ORDER BY o.local_day DESC, o.id DESC
LIMIT 30;
```

### صف ارسال

```sql
SELECT status, count(*) FROM outbox GROUP BY status ORDER BY status;

SELECT id, occurrence_id, chat_id, run_at, expires_at, attempts, last_error
FROM outbox
WHERE status IN ('pending', 'processing')
ORDER BY run_at, id
LIMIT 30;

SELECT id, occurrence_id, attempts, last_error, run_at
FROM outbox
WHERE status = 'failed'
ORDER BY id DESC
LIMIT 20;
```

### صندوق ورودی

```sql
SELECT status, count(*) FROM incoming_updates GROUP BY status ORDER BY status;

SELECT update_id, received_at, attempts, available_at
FROM incoming_updates
WHERE status = 'pending'
ORDER BY update_id
LIMIT 30;
```

### cursorها و heartbeatها

```sql
SELECT name, value, updated_at FROM cursors ORDER BY name;
```

- `bale_offset`: offset بعدی که باید از بله خوانده شود (`max(update_id)+1`).
- `work` و `send`: heartbeat حلقه‌ها.
- `schedule`: آخرین اجرای زمان‌بند.
- `bale_cooldown`: برای این کلید `value` صفر است و زمان پایان cooldown در ستون `updated_at` نگه داشته می‌شود؛ تا آن زمان ارسال به بله متوقف است (پس از ۴۲۹).

### نشست‌های مکالمه

```sql
SELECT user_id, flow, step, expires_at, context
FROM conversations
ORDER BY user_id;
```

### گروه‌ها و اعضا

```sql
SELECT g.id, g.title, g.kind, g.owner_id,
       g.starts, g.ends, g.archived_at,
       count(m.user_id) FILTER (WHERE m.left_at IS NULL) AS active_members
FROM groups g
LEFT JOIN memberships m ON m.group_id = g.id
GROUP BY g.id
ORDER BY g.id;

SELECT g.title, u.id AS user_id, u.name, m.role, m.joined_at, m.left_at
FROM memberships m
JOIN groups g ON g.id = m.group_id
JOIN users u ON u.id = m.user_id
WHERE m.group_id = 1
ORDER BY m.joined_at;
```

### دعوت‌ها و درخواست‌ها

```sql
SELECT id, group_id, expires_at, max_uses, uses, revoked_at
FROM invitations
ORDER BY id DESC;

SELECT r.id, r.group_id, u.name, r.status, r.consent_at,
       r.decided_at, r.decided_by
FROM membership_requests r
JOIN users u ON u.id = r.user_id
ORDER BY r.id DESC;
```

### audit

```sql
SELECT id, actor_id, kind, entity_id, happened_at, reason,
       before_data, after_data
FROM audit_log
ORDER BY id DESC
LIMIT 30;
```

### حجم دیتابیس و جدول‌ها

```sql
SELECT pg_size_pretty(pg_database_size(current_database())) AS db_size;

SELECT relname,
       pg_size_pretty(pg_total_relation_size(c.oid)) AS total_size,
       n_live_tup
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
LEFT JOIN pg_stat_user_tables s ON s.relid = c.oid
WHERE n.nspname = 'public' AND c.relkind = 'r'
ORDER BY pg_total_relation_size(c.oid) DESC;
```

### اتصال‌ها و قفل‌ها

```sql
SELECT pid, usename, state, wait_event_type, wait_event,
       query_start, left(query, 100) AS query
FROM pg_stat_activity
WHERE datname = current_database()
ORDER BY pid;

SELECT * FROM pg_locks WHERE locktype = 'advisory';
```

## ۵. دستکاری دستی

> این دستورها برای شرایط اضطراری یا اصلاح دادهٔ آزمایشی‌اند. در حالت عادی از خود بازو استفاده کن تا audit، لغو صف و قواعد دامنه اجرا شوند.

### تغییر منطقهٔ زمانی کاربر

```sql
BEGIN;
SELECT id, name, timezone FROM users WHERE id = 123 FOR UPDATE;
UPDATE users SET timezone = 'Asia/Tehran' WHERE id = 123;
COMMIT;
```

**هشدار:** این کار فقط ستون کاربر را عوض می‌کند و موعدها/یادآوری‌های آینده را دوباره زمان‌بندی نمی‌کند. برای تغییر صحیح از «تنظیمات» در بازو استفاده کن؛ آن مسیر `habits.set_timezone` را اجرا می‌کند.

### ثبت یا اصلاح یک موعد

ابتدا موعد را پیدا کن:

```sql
SELECT o.id, o.user_id, o.local_day, o.status, o.due_at, o.closes_at,
       h.title, h.kind
FROM occurrences o
JOIN habits h ON h.id = o.habit_id
WHERE o.user_id = 123
ORDER BY o.local_day DESC
LIMIT 10;
```

سپس در یک تراکنش:

```sql
BEGIN;
SELECT status FROM occurrences WHERE id = 456 FOR UPDATE;

UPDATE occurrences SET status = 'completed' WHERE id = 456;

-- فقط برای عادت عددی/زمانی؛ برای boolean مقدار و واحد NULL بگذار.
INSERT INTO entries (occurrence_id, actor_id, value, unit, updated_at)
VALUES (456, 123, 2.5, 'صفحه', now())
ON CONFLICT (occurrence_id) DO UPDATE
SET value = EXCLUDED.value,
    unit = EXCLUDED.unit,
    actor_id = EXCLUDED.actor_id,
    updated_at = EXCLUDED.updated_at;

UPDATE outbox
SET status = 'cancelled', body = NULL, lease_until = NULL
WHERE occurrence_id = 456 AND status IN ('pending', 'processing');

-- before_data را با وضعیت/مقدار قبلی جایگزین کن.
INSERT INTO audit_log (actor_id, kind, entity_id, before_data, after_data, reason, happened_at)
VALUES (123, 'entry', 456,
        '{"status":"unanswered","value":null,"unit":null}'::jsonb,
        '{"status":"completed","value":"2.5","unit":"صفحه"}'::jsonb,
        'اصلاح دستی اپراتور', now());

COMMIT;
```

نکته‌ها:

- اگر وضعیت `not_done` یا `unanswered` باشد، مقدار باید `NULL` باشد.
- اگر عادت `boolean` باشد، `entries.value` و `entries.unit` باید `NULL` باشند.
- ثبت دستی، audit را خودکار نمی‌سازد؛ باید خودت ردیف audit را بنویسی.
- لغو outbox ضروری است، وگرنه یادآوری قدیمی ممکن است ارسال شود.

### لغو همهٔ یادآوری‌های یک کاربر

```sql
UPDATE outbox j
SET status = 'cancelled', body = NULL, lease_until = NULL
FROM occurrences o
WHERE j.occurrence_id = o.id
  AND o.user_id = 123
  AND j.status IN ('pending', 'processing');
```

### توقف یا بایگانی دستی یک عادت

```sql
BEGIN;
SELECT id, status FROM habits WHERE id = 789 FOR UPDATE;
UPDATE habits SET status = 'paused', active_since = now() WHERE id = 789;

UPDATE outbox j
SET status = 'cancelled', body = NULL, lease_until = NULL
FROM occurrences o
WHERE j.occurrence_id = o.id
  AND o.habit_id = 789
  AND j.status IN ('pending', 'processing');

INSERT INTO audit_log (actor_id, kind, entity_id, before_data, after_data, reason, happened_at)
VALUES (123, 'habit_status', 789,
        '{"status":"active"}'::jsonb,
        '{"status":"paused"}'::jsonb,
        'توقف دستی اپراتور', now());
COMMIT;
```

### پاک کردن نشست مکالمه

```sql
DELETE FROM conversations WHERE user_id = 123;
```

بعد از آن، پیام بعدی کاربر از منوی اصلی شروع می‌شود.

### رها کردن یا تلاش دوبارهٔ یک Update گیرکرده

```sql
-- تلاش دوباره
UPDATE incoming_updates
SET available_at = now(), attempts = 0
WHERE update_id = 123456 AND status = 'pending';

-- رها کردن کامل
UPDATE incoming_updates
SET status = 'failed', payload = NULL, available_at = now()
WHERE update_id = 123456;
```

اگر `payload` قبلاً `NULL` شده باشد، نمی‌توانی آن Update را دوباره پردازش کنی؛ باید منتظر Update جدید بمانی.

### تنظیم دستی offset بله

```sql
SELECT value FROM cursors WHERE name = 'bale_offset';

-- شروع دوباره از صفر؛ خطر پردازش دوبارهٔ Updateهای اخیر وجود دارد.
INSERT INTO cursors(name, value, updated_at)
VALUES ('bale_offset', 0, now())
ON CONFLICT(name) DO UPDATE
SET value = EXCLUDED.value, updated_at = now();
```

برای رد کردن Updateهای قدیمی، می‌توانی آخرین `update_id` را از API بله بگیری و مقدار را `update_id + 1` بگذاری. این کار را داخل کانتینر انجام بده تا توکن در command line میزبان چاپ نشود:

```sh
compose exec -T bot python - <<'PY'
import os
import httpx

response = httpx.post(
    f"https://tapi.bale.ai/bot{os.environ['BALE_TOKEN']}/getUpdates",
    json={"offset": -1, "limit": 1},
    timeout=15,
)
response.raise_for_status()
updates = response.json().get("result", [])
print(updates[-1]["update_id"] + 1 if updates else 0)
PY
```

سپس مقدار چاپ‌شده را در `cursors` بگذار. رفتار `offset=-1` را با نسخهٔ API بله بسنج؛ اگر پشتیبانی نشد، از `offset=0` و بیشترین `update_id` استفاده کن.

### لغو دعوت‌های یک گروه

```sql
BEGIN;
UPDATE invitations
SET revoked_at = now()
WHERE group_id = 1 AND revoked_at IS NULL;

INSERT INTO audit_log (actor_id, kind, entity_id, before_data, after_data, reason, happened_at)
VALUES (123, 'invites_revoked', 1, NULL, NULL, 'لغو دستی اپراتور', now());
COMMIT;
```

<a id="change-passwords"></a>

### تغییر رمز نقش‌ها

روی volume موجود، عوض کردن `.env` رمز دیتابیس را تغییر نمی‌دهد. با نقش `postgres`:

```sql
ALTER ROLE mohasebe WITH PASSWORD 'NEW_APP_PASSWORD';
ALTER ROLE postgres WITH PASSWORD 'NEW_POSTGRES_PASSWORD';
```

سپس:

1. `APP_DB_PASSWORD` و `DATABASE_URL` را در `.env` هماهنگ کن.
2. `POSTGRES_PASSWORD` را هم به‌روز کن.
3. کانتینر `bot` را restart کن.
4. `doctor` و `get-me` را اجرا کن.

اگر رمز شامل کاراکترهای خاص است، در `DATABASE_URL` آن را URL-encode کن.

<a id="delete-user"></a>

## ۶. حذف یا ناشناس‌سازی کاربر

حذف فیزیکی کامل کاربر در schema فعلی ساده نیست، چون `audit_log.actor_id`، `entries.actor_id`، `membership_requests.decided_by` و `groups.owner_id` به `users` ارجاع می‌دهند و audit باید برای مسئولیت‌پذیری باقی بماند. روش پیشنهادی، **حذف دادهٔ عملیاتی و ناشناس‌سازی ردیف کاربر** است:

```sql
BEGIN;

-- 0) قبل از شروع، مطمئن شو گروهی که این کاربر مالک آن است منتقل یا بایگانی شده است.
SELECT id, title FROM groups WHERE owner_id = 123;

-- 1) لغو و حذف ارسال‌های مربوط به کاربر
UPDATE outbox j
SET status = 'cancelled', body = NULL, lease_until = NULL
FROM occurrences o
WHERE j.occurrence_id = o.id AND o.user_id = 123
  AND j.status IN ('pending', 'processing');

DELETE FROM outbox
WHERE chat_id = (SELECT chat_id FROM users WHERE id = 123);

-- 2) نشست و محدودیت نرخ
DELETE FROM conversations WHERE user_id = 123;
DELETE FROM rate_limits WHERE user_id = 123;

-- 3) عضویت‌ها و درخواست‌ها
DELETE FROM membership_requests WHERE user_id = 123;
UPDATE memberships SET left_at = now()
WHERE user_id = 123 AND left_at IS NULL;

-- 4) ثبت‌ها و موعدهای شخصی
DELETE FROM entries
WHERE occurrence_id IN (SELECT id FROM occurrences WHERE user_id = 123);
DELETE FROM outbox
WHERE occurrence_id IN (SELECT id FROM occurrences WHERE user_id = 123);
DELETE FROM occurrences WHERE user_id = 123;

-- 5) عادت‌های شخصی و زمان‌بندی
DELETE FROM schedules
WHERE habit_id IN (SELECT id FROM habits WHERE owner_id = 123);
DELETE FROM habits WHERE owner_id = 123;

-- 6) ناشناس‌سازی ردیف کاربر (برای حفظ FKهای audit)
UPDATE users
SET name = 'حساب حذف‌شده',
    username = NULL,
    chat_id = -id,
    timezone = 'UTC',
    consent_at = NULL
WHERE id = 123;

COMMIT;
```

نکته‌ها:

- اگر کاربر مالک گروهی با اعضای دیگر است، ابتدا از طریق بازو مدیریت را منتقل کن. اگر گروه تک‌نفره است، می‌توانی گروه را بایگانی کنی یا ردیف‌های آن را با ترتیب زیر حذف کنی:
  ```sql
  BEGIN;
  DELETE FROM outbox WHERE occurrence_id IN (
    SELECT o.id FROM occurrences o JOIN habits h ON h.id = o.habit_id
    WHERE h.group_id = 1
  );
  DELETE FROM entries WHERE occurrence_id IN (
    SELECT o.id FROM occurrences o JOIN habits h ON h.id = o.habit_id
    WHERE h.group_id = 1
  );
  DELETE FROM occurrences WHERE habit_id IN (SELECT id FROM habits WHERE group_id = 1);
  DELETE FROM schedules WHERE habit_id IN (SELECT id FROM habits WHERE group_id = 1);
  DELETE FROM habits WHERE group_id = 1;
  DELETE FROM membership_requests WHERE group_id = 1;
  DELETE FROM invitations WHERE group_id = 1;
  DELETE FROM memberships WHERE group_id = 1;
  DELETE FROM groups WHERE id = 1;
  COMMIT;
  ```
- `audit_log` باقی می‌ماند چون `actor_id` به کاربر ناشناس‌شده ارجاع می‌دهد. اگر مقررات شما حذف audit را هم لازم می‌داند، این schema پاسخگو نیست و باید طراحی retention/erasure جداگانه اضافه شود.
- حذف کامل و فیزیکی کاربر بدون ناشناس‌سازی، به حذف audit یا تغییر schema نیاز دارد؛ آن را بدون طراحی و تأیید انجام نده.

<a id="reset-data"></a>
<a id="ریست-دادهها"></a>

## ۷. ریست داده‌ها

چهار سطح ریست وجود دارد. دستورها از همان wrapper بخش ۲ استفاده می‌کنند. قبل از هر کدام بکاپ بگیر:

```sh
bash "$ROOT/current/deploy/scripts/scheduled-backup.sh" "$ROOT" daily
```

یا برای محیط محلی:

```sh
docker compose exec -T db pg_dump -Fc -U postgres mohasebe > backup-before-reset.dump
```

> در PowerShell همین دستور dump باینری را خراب می‌کند؛ داخل کانتینر `-f /tmp/...` بگیر و با `docker compose cp db:/tmp/... .` بیرون بیاور.

### گزینهٔ ۱: پاک کردن داده‌ها و نگه داشتن schema

این گزینه سریع‌ترین راه برای شروع دوباره با همان migrationهاست. **ابتدا bot را متوقف کن** تا نوشتن هم‌زمان رخ ندهد:

```sh
compose stop bot
```

```sql
BEGIN;
TRUNCATE TABLE
  audit_log,
  entries,
  outbox,
  occurrences,
  schedules,
  habits,
  membership_requests,
  invitations,
  memberships,
  groups,
  conversations,
  rate_limits,
  incoming_updates,
  cursors,
  users
RESTART IDENTITY CASCADE;
COMMIT;
```

- `RESTART IDENTITY` شمارنده‌های identity را از ۱ شروع می‌کند.
- `schema_versions` دست‌نخورده می‌ماند؛ migration دوباره اجرا نمی‌شود.
- `cursors` هم پاک می‌شود؛ بنابراین offset بله از صفر شروع می‌شود.
- اگر می‌خواهی Updateهای قدیمی بله دوباره پردازش نشوند، قبل از شروع bot مقدار `bale_offset` را روی `last_update_id + 1` بگذار (روش گرفتن آن در بخش قبل آمده است). چون `cursors` خالی شده، از `INSERT ... ON CONFLICT` استفاده کن:
  ```sql
  INSERT INTO cursors(name, value, updated_at)
  VALUES ('bale_offset', 123456789, now())
  ON CONFLICT(name) DO UPDATE
  SET value = EXCLUDED.value, updated_at = now();
  ```
- سپس:
  ```sh
  compose start bot
  compose exec -T bot python -m app status
  ```

### گزینهٔ ۲: حذف و ساخت دوبارهٔ دیتابیس

schema و داده هر دو از بین می‌روند، اما role، volume و تنظیمات PostgreSQL می‌مانند:

```sh
compose stop bot
compose exec -T db psql -U postgres -d postgres -c \
  "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='mohasebe' AND pid <> pg_backend_pid();"
compose exec -T db psql -U postgres -d postgres -c \
  "DROP DATABASE mohasebe WITH (FORCE);"
compose exec -T db psql -U postgres -d postgres -c \
  "CREATE DATABASE mohasebe OWNER mohasebe;"
compose run --rm --no-deps bot migrate
compose start bot
```

`WITH (FORCE)` اتصال‌های باقی‌مانده را قطع می‌کند. بعد از ساخت دیتابیس، `migrate` همهٔ فایل‌ها را از ابتدا اجرا می‌کند.

### گزینهٔ ۳: حذف volume (ریست کامل)

همهٔ داده، roleها و تنظیمات دیتابیس از بین می‌رود و `01-init-user.sh` دوباره اجرا می‌شود:

```sh
compose down
docker volume rm mohasebe_pgdata
compose up -d --wait db
compose run --rm --no-deps bot migrate
compose up -d bot
```

اگر نام volume را نمی‌دانی:

```sh
docker volume ls | grep pgdata
```

> هرگز `docker compose down -v` را روی پروژهٔ مشترک بدون بررسی اجرا نکن؛ فقط volume همین پروژه باید حذف شود.

### گزینهٔ ۴: ریست schema بدون حذف دیتابیس (محیط توسعه)

```sh
compose exec -T db psql -U postgres -d mohasebe -c \
  "DROP SCHEMA public CASCADE; CREATE SCHEMA public AUTHORIZATION mohasebe;"
compose run --rm --no-deps bot migrate
```

این گزینه برای محیط توسعه مناسب است. در تولید از گزینهٔ ۲ یا ۳ استفاده کن و اول بکاپ بگیر.

### مقایسه

| گزینه | داده | schema | migration | role/volume | offset بله |
| --- | --- | --- | --- | --- | --- |
| TRUNCATE | پاک | می‌ماند | اجرا نمی‌شود | می‌ماند | پاک/صفر |
| DROP/CREATE DATABASE | پاک | دوباره ساخته می‌شود | دوباره اجرا می‌شود | می‌ماند | پاک/صفر |
| حذف volume | پاک | دوباره ساخته می‌شود | دوباره اجرا می‌شود | دوباره ساخته می‌شود | پاک/صفر |
| DROP SCHEMA | پاک | دوباره ساخته می‌شود | دوباره اجرا می‌شود | می‌ماند | پاک/صفر |
| بازیابی بکاپ | جایگزین | از dump | از dump | می‌ماند | از dump |

### چک‌لیست بعد از ریست

```sh
compose run --rm --no-deps bot migrate
compose run --rm --no-deps bot doctor
compose run --rm --no-deps bot get-me
compose run --rm --no-deps bot set-commands   # اختیاری
compose up -d bot
compose exec -T bot python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8080/readyz').read().decode())"
```

سپس در بله `/start` را بزن و مسیر رضایت/منطقهٔ زمانی/ساخت عادت را بررسی کن.

## ۸. بازیابی از بکاپ

نسخهٔ کامل و امن در [پشتیبان و بازیابی](BACKUP_RESTORE.md) آمده است. خلاصهٔ دستی برای محیط محلی:

```sh
compose stop bot
# بکاپ ایمنی قبل از بازیابی
compose exec -T db pg_dump -Fc -U postgres mohasebe > before-restore.dump

# بازیابی با نقش مالک اشیا؛ --clean اشیای موجود را پاک می‌کند.
cat backup.dump | compose exec -T db pg_restore -U mohasebe -d mohasebe --clean --if-exists

compose run --rm --no-deps bot doctor
compose start bot
```

برای بکاپ رمزگذاری‌شدهٔ age:

```sh
age -d -i /safe/identity.txt backup.dump.age | \
  compose exec -T db pg_restore -U mohasebe -d mohasebe --clean --if-exists
```

اگر مجبوری با `-U postgres` بازیابی کنی، `--no-owner` استفاده نکن یا بعد از بازیابی مالکیت اشیا را به `mohasebe` برگردان؛ وگرنه نقش برنامه به جدول‌ها دسترسی ندارد.

> در PowerShell فایل dump را با `docker compose cp .\backup.dump db:/tmp/backup.dump` داخل کانتینر کپی کن و سپس `pg_restore ... /tmp/backup.dump` را اجرا کن؛ pipe کردن باینری در PowerShell آن را خراب می‌کند.

**روی volume زندهٔ تولید بازگردانی نکن** مگر در پنجرهٔ نگهداری و با بکاپ ایمنی. روش پیشنهادی: بازیابی در دیتابیس تازه، بررسی، سپس تغییر `DATABASE_URL` یا swap.

## ۹. نگهداری دوره‌ای

### VACUUM و ANALYZE

```sql
VACUUM (ANALYZE);
```

### حذف ردیف‌های تمام‌شدهٔ قدیمی صف

برنامه این کار را خودکار انجام نمی‌دهد. در صورت نیاز و با سیاست نگهداری مشخص:

```sql
DELETE FROM outbox
WHERE status IN ('sent', 'failed', 'cancelled', 'missed')
  AND run_at < now() - interval '30 days';

DELETE FROM incoming_updates
WHERE status IN ('processed', 'failed')
  AND processed_at < now() - interval '30 days';
```

- `outbox`های حذف‌شده دیگر برای dedupe استفاده نمی‌شوند، اما موعدها یکتا هستند و `generate` برای موعد موجود دوباره outbox نمی‌سازد.
- `incoming_updates` حذف‌شده باعث می‌شود همان `update_id` در صورت دریافت دوباره، دوباره پردازش شود. پس از حذف، offset را جلو نگه دار.
- `audit_log` را فقط با سیاست retention سازمانی حذف کن.

### بررسی حجم و رشد

```sql
SELECT relname, n_live_tup, n_dead_tup,
       pg_size_pretty(pg_total_relation_size(relid)) AS size
FROM pg_stat_user_tables
ORDER BY pg_total_relation_size(relid) DESC;
```

### اتصال‌های زیاد

`max_connections=20` در `compose.yaml` تنظیم شده است. اگر خطای `too many connections` دیدی:

```sql
SELECT pid, usename, state, query_start, left(query, 80)
FROM pg_stat_activity
WHERE datname = current_database();
```

اتصال idle in transaction را پس از بررسی با `pg_terminate_backend(pid)` ببند. ابتدا مطمئن شو اتصال متعلق به bot یا ابزار خودت است.

## ۱۰. عیب‌یابی

| خطا | علت رایج | راه‌حل |
| --- | --- | --- |
| `password authentication failed for user "mohasebe"` | `DATABASE_URL` با `APP_DB_PASSWORD` یکی نیست، یا volume قدیمی رمز قبلی را دارد | رمز را هماهنگ کن؛ با `ALTER ROLE` عوض کن |
| `role "mohasebe" does not exist` | volume قدیمی و init اجرا نشده | نقش را با `postgres` بساز و مالک دیتابیس کن |
| `permission denied for schema public` | مالکیت schema درست نیست | `ALTER SCHEMA public OWNER TO mohasebe;` و `GRANT ALL ON SCHEMA public TO mohasebe;` |
| `relation "users" does not exist` | migration اجرا نشده | `python -m app migrate` |
| `duplicate key value violates unique constraint "schema_versions_pkey"` | فایل migration دستی تغییر کرده یا نیمه‌کاره اجرا شده | وضعیت را با `SELECT * FROM schema_versions` بررسی کن؛ بدون بکاپ دستی حذف نکن |
| `could not obtain lock` / deadlock | عملیات هم‌زمان یا تراکنش رهاشده | bot را موقتاً stop کن؛ `pg_stat_activity` و `pg_locks` را ببین |
| `outbox` در `processing` مانده | sender مرده یا در حال retry | ۴۵ ثانیه صبر کن؛ سپس لاگ `bale_send` و `last_error` را ببین |
| `/readyz` برابر ۵۰۳ | heartbeat قدیمی یا DB قطع | `status`، `cursors` و لاگ `background_error` را بررسی کن |
| `too many connections` | اتصال‌های باز زیاد | `pg_stat_activity` را بررسی و اتصال idle را ببند |
| دیسک پر | بکاپ‌های محلی یا log حجم گرفته‌اند | `docker system df`، `du -sh` بکاپ‌ها و retention را بررسی کن |

### ساخت نقش برنامه به‌صورت دستی

اگر volume قدیمی است و نقش `mohasebe` وجود ندارد:

```sql
CREATE ROLE mohasebe LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD 'APP_PASSWORD';
ALTER DATABASE mohasebe OWNER TO mohasebe;
REVOKE ALL ON DATABASE mohasebe FROM PUBLIC;
GRANT ALL ON SCHEMA public TO mohasebe;
```

سپس `DATABASE_URL` را با همان رمز هماهنگ کن.

## ۱۱. قواعد طلایی

1. **همیشه بکاپ بگیر**؛ `pg_dump` سبک است و از پشیمانی ارزان‌تر است.
2. **در تراکنش بنویس** و اول با `SELECT ... FOR UPDATE` ردیف را قفل کن.
3. **audit را فراموش نکن** اگر تغییر از مسیر بازو نیست.
4. **`schema_versions` را دستی حذف نکن**؛ migration جدید بساز.
5. **وقتی bot در حال کار است، `TRUNCATE` یا `DROP` نزن**؛ اول `stop bot`.
6. **رمز و توکن را در تاریخچهٔ shell، چت یا لاگ نگذار**.
7. **روی production بدون پنجرهٔ نگهداری و بکاپ ایمنی restore نکن**.
8. **حذف فیزیکی کاربر را با ناشناس‌سازی و بررسی FK انجام بده**، نه با `DELETE FROM users` ساده.
