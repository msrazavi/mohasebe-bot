# معماری

دامنهٔ مستقل در `app/domain.py`؛ سناریوهای کاربردی در `habits`، `groups`، `forms` و `conversation`؛ ذخیره‌سازی و صف در `db`، `queue` و migration؛ مرز HTTP بله در `bale`، خواندن Update و اجرا در `runtime` و متن‌ها در `text`، `forms` و `views`. برنامه، poller، پردازشگر و ارسال‌کننده را با اتصال‌های مستقل به PostgreSQL اجرا می‌کند.

```mermaid
erDiagram
    USER ||--o| CONVERSATION : continues
    USER ||--o{ HABIT : owns
    USER ||--o{ MEMBERSHIP : joins
    GROUP ||--o{ MEMBERSHIP : contains
    GROUP ||--o| HABIT : shares
    GROUP ||--o{ INVITATION : issues
    INVITATION ||--o{ MEMBERSHIP_REQUEST : authorizes
    HABIT ||--|| SCHEDULE : follows
    HABIT ||--o{ OCCURRENCE : creates
    USER ||--o{ OCCURRENCE : tracks
    OCCURRENCE ||--o| ENTRY : contains
    OCCURRENCE ||--o{ OUTBOX : reminds
    USER ||--o{ AUDIT_LOG : acts
```

```mermaid
flowchart LR
    A[بله] -->|getUpdates| B[Poller]
    B -->|ثبت دسته و offset در یک تراکنش| C[(Inbox)]
    C --> D[پردازش و نشست مکالمه]
    D --> E[(دادهٔ اصلی و audit)]
    F[زمان‌بند] --> E
    F --> G[(Outbox)]
    D --> G
    G -->|claim و ارسال| A
```

کلیدهای یکتا و lock دیتابیس مرز هم‌زمانی‌اند. پردازش و پیام خروجی در یک تراکنش نوشتاری هستند. گزارش cache ندارد. `/healthz` زنده‌بودن HTTP و `/readyz` اخیراً موفق بودن حلقه‌های بله، پردازش، ارسال و دسترسی DB را می‌سنجد.
