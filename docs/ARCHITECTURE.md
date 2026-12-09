# معماری

## ۱. اصول

- **Modular Monolith:** یک برنامهٔ Python با مرزهای روشن؛ دامنه از بله و HTTP جدا است.
- **PostgreSQL تنها منبع حقیقت:** داده، صف ورودی، صف خروجی، نشست مکالمه و محدودیت نرخ همه در یک دیتابیس تراکنشی هستند.
- **بدون broker جدا:** Redis، RabbitMQ و Celery وجود ندارند. هماهنگی با advisory lock، `FOR UPDATE SKIP LOCKED` و کلیدهای یکتا انجام می‌شود.
- **سه حلقهٔ مستقل:** poller، پردازشگر Update و ارسال‌کننده. هر سه در یک process اما با اتصال و مسئولیت جدا اجرا می‌شوند.
- **Long Polling:** هیچ پورت ورودی از سمت بله لازم نیست. webhook فعال باشد، poller عمداً متوقف می‌شود.
- **زمان UTC در ذخیره‌سازی، زمان محلی در محاسبه:** `timestamptz` برای لحظه‌ها و `date` برای روز محلی.

## ۲. نقشهٔ ماژول‌ها

| فایل | مسئولیت | وابستگی مهم |
| --- | --- | --- |
| `app/__main__.py` | CLI، preflight، `run`، `migrate`، `status`، `doctor`، دستورهای وب‌هوک و health HTTP | `bale`, `db`, `runtime` |
| `app/bale.py` | کلاینت HTTPS بله، اعتبارسنجی شکل توکن، parse کردن Update، ساخت پیام/دکمه، تقسیم متن | `httpx` |
| `app/runtime.py` | poller، ingest، work_update، heartbeat، حلقهٔ background، پاک‌سازی دوره‌ای | `queue`, `conversation` |
| `app/db.py` | اتصال psycopg، helperهای `one`/`all_rows`، اجرای migration | `psycopg` |
| `app/domain.py` | قوانین خالص: `Schedule`، `measurement`، `summarize`، `Summary` | `calendar` |
| `app/calendar.py` | تبدیل شمسی/میلادی، شمارهٔ روز هفته، شروع هفته/ماه، فرمت فارسی | `jdatetime` |
| `app/conversation.py` | روتر اصلی: start، منو، دکمه‌ها، تنظیمات، ثبت، گزارش و اتصال به flowها | `habits`, `groups`, `views`, `forms` |
| `app/forms.py` | ویزارد ساخت/ویرایش عادت و گروه، اعتبارسنجی ورودی، ذخیرهٔ نشست | `habits`, `groups` |
| `app/group_flow.py` | جریان دعوت، ورود کد، رضایت، درخواست عضویت، تأیید/رد و مدیریت گروه | `groups`, `views` |
| `app/groups.py` | عضویت، نقش، دعوت، throttle، درخواست، تصمیم، حذف/انتقال/بایگانی | `habits` (audit/cancel) |
| `app/habits.py` | پیکربندی عادت، ثبت/اصلاح، تغییر وضعیت، گزارش، تغییر timezone، audit | `domain` |
| `app/queue.py` | ساخت occurrence، enqueue، claim، ارسال outbox، retry و لغو | `bale`, `habits` |
| `app/views.py` | داشبورد امروز، جزئیات عادت، تاریخچه، گزارش فردی/گروهی، roster | `groups`, `habits` |
| `app/text.py` | متن‌های فارسی، دکمه‌های ناوبری و پیام‌های مشترک | `bale` |
| `migrations/001_initial.sql` | کل schema اولیه | PostgreSQL |
| `deploy/scripts/*.sh` | preflight، release، rollback، backup، restore drill و monitoring | Docker, age, flock |
| `.github/workflows/*.yaml` | CI و استقرار | GitHub Actions |

## ۳. جریان یک Update

```mermaid
sequenceDiagram
    participant B as بله
    participant P as Poller
    participant DB as PostgreSQL
    participant W as Worker
    participant S as Sender
    B->>P: getUpdates(offset, limit=50, timeout=20)
    P->>DB: INSERT incoming_updates ... ON CONFLICT DO NOTHING
    P->>DB: UPDATE cursors.bale_offset = max(...)
    P-->>B: answerCallbackQuery (برای callbackها، پس از commit)
    W->>DB: SELECT pending ... FOR UPDATE
    W->>W: route(event) → پاسخ
    W->>DB: INSERT outbox (dedupe_key)
    W->>DB: UPDATE incoming_updates status=processed, payload=NULL
    S->>DB: claim outbox (SKIP LOCKED, lease 45s)
    S->>B: sendMessage
    S->>DB: status=sent/failed/missed/cancelled, body=NULL
```

نکات:

- `ingest` کل دستهٔ Updateها و offset را در **یک تراکنش** ثبت می‌کند؛ یا همه ثبت می‌شوند یا هیچ‌کدام.
- `update_id` کلید اصلی است؛ Update تکراری با `ON CONFLICT DO NOTHING` بی‌اثر می‌شود.
- callbackها بعد از commit و با ThreadPool کوچک ACK می‌شوند تا پاسخ به کاربر سریع باشد.
- پاسخ‌های متنی بلند با `split_text` به قطعات حداکثر ۳۹۰۰ نویسه‌ای شکسته می‌شوند و هر قطعه یک ردیف outbox با کلید `u:<update_id>:<n>` می‌گیرد.
- خطای پردازش یک Update باعث retry با فاصلهٔ نمایی (`2^attempts`) تا ۵ تلاش می‌شود؛ بعد از آن `status='failed'` و `payload=NULL`.
- خطای ارسال بله: ۴۲۹ باعث `bale_cooldown` می‌شود؛ خطاهای retryable تا ۵ تلاش و فقط تا `expires_at` دوباره تلاش می‌شوند؛ خطای قطعی `failed`.

## ۴. چرخهٔ زمان‌بندی

هر ۳۰ ثانیه (و همچنین هنگام باز کردن «امروز من»، گزارش فردی/گروهی و پایان ویزارد عادت):

1. `generate` قفل advisory `913701` می‌گیرد.
2. مقدار `cursors.updated_at` برای `schedule` خوانده می‌شود؛ `since` حداکثر ۳۰ روز قبل است. اگر cursor وجود نداشته باشد، `since = now` است و backfill اولیه انجام نمی‌شود.
3. برای هر عادت فعال با schedule، هر کاربر واجد شرایط (مالک یا عضو فعال گروه، با رضایت) بررسی می‌شود.
4. `day` از `max(active_since/joined_at, since-1)` تا `min(today, group.ends)` جلو می‌رود و روزهای مطابق schedule را می‌سازد.
5. `INSERT ... ON CONFLICT (habit_id,user_id,local_day) DO NOTHING` از موعد تکراری جلوگیری می‌کند.
6. برای موعد تازه، نوبت‌های یادآوری با `dedupe_key = r:<occ>:<ordinal>` در outbox ثبت می‌شوند.
7. cursor `schedule` به `now` به‌روز می‌شود (فقط در اجرای عمومی، نه اجرای مخصوص یک کاربر).

پس از downtime، حداکثر ۳۰ روز عقب‌افتادگی ساخته می‌شود. موعدهای قدیمی‌تر از `expires_at` ارسال نمی‌شوند و `missed` می‌شوند.

## ۵. قفل‌ها و هماهنگی

| کلید | نوع | استفاده |
| --- | --- | --- |
| `913700` | advisory xact | اجرای migration؛ فقط یک migration هم‌زمان |
| `913701` | advisory xact | تولید occurrence و outbox |
| `913702` | advisory session | فقط یک poller فعال |
| `913703` | advisory session | فقط یک worker پردازش Update |
| `913704` | advisory session | فقط یک sender |

- قفل‌های session روی اتصال باز نگه داشته می‌شوند؛ اگر process بمیرد، PostgreSQL آن‌ها را آزاد می‌کند.
- claim صف با `FOR UPDATE SKIP LOCKED` انجام می‌شود؛ چند sender هم‌زمان یک job را نمی‌گیرند.
- lease هر job ۴۵ ثانیه است. اگر sender بمیرد، job پس از lease دوباره قابل claim است.
- `outbox.dedupe_key` یکتاست؛ ارسال دوبارهٔ همان نوبت ساخته نمی‌شود.
- `occurrences (habit_id,user_id,local_day)` یکتاست؛ موعد تکراری ساخته نمی‌شود.
- `memberships_one_owner` تضمین می‌کند هر گروه حداکثر یک مدیر فعال دارد.
- `membership_one_pending` از چند درخواست pending هم‌زمان جلوگیری می‌کند.

## ۶. مدل داده

```mermaid
erDiagram
    USER ||--o| CONVERSATION : continues
    USER ||--o{ HABIT : owns
    USER ||--o{ MEMBERSHIP : joins
    USER ||--o{ OCCURRENCE : tracks
    USER ||--o{ ENTRY : records
    USER ||--o{ AUDIT_LOG : acts
    GROUP ||--o{ MEMBERSHIP : contains
    GROUP ||--o| HABIT : shares
    GROUP ||--o{ INVITATION : issues
    INVITATION ||--o{ MEMBERSHIP_REQUEST : authorizes
    HABIT ||--|| SCHEDULE : follows
    HABIT ||--o{ OCCURRENCE : creates
    OCCURRENCE ||--o| ENTRY : contains
    OCCURRENCE ||--o{ OUTBOX : reminds
```

جدول‌های اصلی:

| جدول | نقش | نکتهٔ کلیدی |
| --- | --- | --- |
| `users` | هویت بله و تنظیمات کاربر | `bale_user_id` یکتا، `chat_id`، `timezone`، `consent_at` |
| `groups` | گروه مستمر/چالش | `owner_id`، `archived_at`، قید بازه و معیار چالش |
| `memberships` | نقش و عضویت | یک مدیر فعال در هر گروه، `left_at` برای خروج |
| `habits` | عادت شخصی یا مشترک | دقیقاً یکی از `owner_id`/`group_id`، حداکثر یک عادت مشترک در گروه |
| `schedules` | تناوب و یادآوری | یک ردیف به ازای هر عادت |
| `occurrences` | یک موعد برای یک کاربر در یک روز | یکتا روی عادت/کاربر/روز |
| `entries` | مقدار واقعی ثبت | یک ردیف به ازای occurrence |
| `audit_log` | تاریخچهٔ تغییرات | before/after به‌صورت JSONB |
| `invitations` | کد دعوت | فقط hash، انقضا، سقف استفاده و ابطال |
| `membership_requests` | درخواست عضویت | وضعیت pending/approved/rejected |
| `incoming_updates` | صندوق ورودی Update | `update_id` یکتا، payload موقت |
| `cursors` | offset و heartbeat | `bale_offset`، `work`، `send`، `schedule`، `bale_cooldown` |
| `conversations` | وضعیت ویزارد | `flow`، `step`، `context` JSONB، انقضای ۳۰ دقیقه |
| `rate_limits` | محدودیت نرخ | کلید `(user_id, action)` |
| `outbox` | صف ارسال | dedupe یکتا، lease، attempts، وضعیت‌ها |
| `schema_versions` | نسخه‌های migration | نام فایل SQL |

جزئیات ستون‌ها، کوئری‌های مفید و دستکاری دستی در [راهنمای دیتابیس](DATABASE.md).

## ۷. وضعیت‌های outbox

```text
pending ──claim──> processing ──send ok──> sent
   │                    │
   │                    ├── خطای موقت ──> pending (تا ۵ تلاش)
   │                    ├── خطای قطعی ──> failed
   │                    ├── انقضا ──────> missed
   │                    └── پاسخ کاربر/توقف عادت/خروج عضو/بایگانی ──> cancelled
   │
   └── انقضا پیش از claim ──> missed
```

- `processing` با lease ۴۵ ثانیه‌ای محافظت می‌شود.
- `attempts >= 5` و lease تمام‌شده به `failed` می‌رود.
- اگر job مربوط به occurrence باشد و کاربر پاسخ داده باشد، یا عادت دیگر active نباشد، یا گروه بایگانی شده باشد، یا عضو خارج شده باشد، `cancelled` می‌شود.
- ارسال‌های بدون occurrence (پاسخ‌های تعاملی) زودتر claim می‌شوند.

## ۸. Health و readiness

دو endpoint روی `HEALTH_HOST:8080` (پیش‌فرض `127.0.0.1`):

| مسیر | معنی | بدنه |
| --- | --- | --- |
| `/healthz` | process زنده است | `{"alive": true}` با ۲۰۰ |
| `/readyz` | حلقه‌ها و DB تازه‌اند | `{"ready": true/false}` با ۲۰۰/۵۰۳ |

`/readyz` از `snapshot` استفاده می‌کند:

- heartbeatهای `bale_offset`، `work` و `send` باید بعد از `max(started_at, now-120s)` به‌روز شده باشند.
- `bale_offset` با هر دستهٔ getUpdates به‌روز می‌شود؛ `work` و `send` هر ۳۰ ثانیه.
- اگر DB در دسترس نباشد یا heartbeat قدیمی باشد، ۵۰۳ برمی‌گردد.
- `schedule` در readiness شرط نیست؛ کار آن در همان worker انجام می‌شود.

در Compose، healthcheck داخلی از `127.0.0.1:8080/readyz` استفاده می‌کند و پورتی به بیرون منتشر نمی‌شود.

## ۹. Migration

- فایل‌ها با الگوی `migrations/[0-9]*.sql` و ترتیب نام اجرا می‌شوند.
- جدول `schema_versions` نام فایل‌های اجراشده را نگه می‌دارد.
- کل migration در یک تراکنش و زیر advisory lock `913700` اجرا می‌شود؛ اجرای هم‌زمان یا تکرار بی‌خطر است.
- migration فقط رو به جلوست؛ rollback خودکار schema وجود ندارد. برای بازگشت نسخه باید migration جدید سازگار با نسخهٔ قبلی بنویسی.
- `python -m app migrate` از مسیر `migrations/` کنار پکیج `app` استفاده می‌کند، نه مسیر جاری shell.

## ۱۰. مرزهای استقرار

```text
compose project: mohasebe
  db   → شبکهٔ internal، بدون پورت منتشرشده، volume pgdata
  bot  → شبکهٔ database + outbound، read_only، non-root (uid 10001)، بدون capability
```

- DB فقط از شبکهٔ داخلی `database` در دسترس است؛ شبکهٔ `outbound` برای HTTPS به بله و PyPI (در build) است.
- bot با `read_only: true` و `tmpfs` کوچک اجرا می‌شود؛ نوشتن روی فایل‌سیستم لازم ندارد.
- image با digest از mirror لیارا و Python 3.12 slim ساخته می‌شود.
- migration و `doctor` در release پیش از بالا آمدن نسخهٔ جدید اجرا می‌شوند.

## ۱۱. چیزهایی که عمداً وجود ندارند

- webhook و endpoint عمومی.
- Redis/Kafka/Celery.
- ORM و لایهٔ abstraction اضافی؛ SQL مستقیم و قابل خواندن است.
- cache گزارش؛ منبع حقیقت همیشه occurrence/entry است.
- پنل ادمین؛ عملیات با CLI، SQL و اسکریپت‌های مستند انجام می‌شود.
