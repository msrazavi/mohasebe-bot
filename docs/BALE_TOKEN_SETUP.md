# دریافت و نگهداری توکن بله

## ۱. ساخت بازو در BotFather

1. در بله، حساب رسمی `@botfather` را باز کن. فقط حساب رسمی؛ حساب‌های مشابه و کانال‌های غیررسمی را قبول نکن.
2. از منو فرمان ساخت بازو (`/newbot` یا گزینهٔ معادل) را بزن.
3. نام نمایشی و نام‌کاربری بازو را انتخاب کن. نام‌کاربری باید یکتا باشد.
4. BotFather توکنی شبیه زیر می‌دهد:

```text
123456789:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw
```

5. توکن را فوراً در یک password manager یا فایل امن ذخیره کن. توکن را در چت، ایمیل، issue، commit، اسکرین‌شات یا تاریخچهٔ shell نگذار.

قالب مورد انتظار برنامه:

```text
[0-9]+:[A-Za-z0-9_-]+
```

برنامه فقط **شکل** توکن را بررسی می‌کند؛ پذیرش واقعی با `getMe` مشخص می‌شود.

## ۲. قرار دادن توکن روی سیستم

### روی VPS

```sh
cd /opt/raaheroshan/mohasebe-bot
cp .env.example .env        # فقط اگر .env وجود ندارد
chmod 600 .env
# با ویرایشگر امن، BALE_TOKEN را جایگزین کن.
```

- فایل باید مالک کاربر runner/اپراتور باشد و mode آن `600` بماند.
- `.env` در `.gitignore` است و هرگز commit نمی‌شود.
- توکن را در `compose.yaml`، `Dockerfile` یا image layer قرار نده.

### محلی

همان `.env` را در ریشهٔ مخزن استفاده کن. برای اجرای مستقیم Python:

```sh
export BALE_TOKEN='...'
```

روی PowerShell:

```powershell
$env:BALE_TOKEN = '...'
```

اگر از `export` در shell استفاده می‌کنی، توجه کن که تاریخچهٔ shell ممکن است فرمان را ذخیره کند. بهتر است توکن را در `.env` نگه داری و فایل را محدود کنی.

## ۳. آزمون بدون افشای توکن

### `get-me`

```sh
ROOT=/opt/raaheroshan/mohasebe-bot
RELEASE=$(readlink -f "$ROOT/current")
docker compose --project-name mohasebe --env-file "$ROOT/.env" \
  -f "$RELEASE/compose.yaml" run --rm --no-deps bot get-me
```

خروجی موفق فقط شناسه و نام‌کاربری را چاپ می‌کند:

```json
{"ok": true, "id": 123456789, "username": "your_bot"}
```

### `doctor`

```sh
docker compose --project-name mohasebe --env-file "$ROOT/.env" \
  -f "$RELEASE/compose.yaml" run --rm --no-deps bot doctor
```

`doctor` قالب URL، اتصال DB، migration، `UPDATE_MODE`، شکل توکن، پذیرش واقعی با `getMe` و خاموش بودن webhook را بررسی می‌کند.

### وضعیت webhook

```sh
docker compose ... run --rm --no-deps bot webhook-status
```

خروجی باید `{"active": false}` باشد. اگر `true` بود، یک مصرف‌کنندهٔ دیگر روی همان توکن فعال است.

### حذف webhook

فقط وقتی مطمئنی مصرف‌کنندهٔ قبلی متوقف شده و می‌خواهی polling را فعال کنی:

```sh
docker compose ... run --rm --no-deps bot delete-webhook
```

این کار آگاهانه است و می‌تواند Updateهای معوق webhook را از دست بدهد. اول `webhook-status` و وضعیت سرویس قبلی را بررسی کن.

## ۴. منوی فرمان‌ها

برای ثبت منوی `/start` و `/help` در کلاینت بله:

```sh
docker compose ... run --rm --no-deps bot set-commands
```

این فرمان یک فهرست سراسری ثبت می‌کند و scope یا language_code ارسال نمی‌کند. اجرای دوباره بی‌خطر است.

<a id="rotate-token"></a>
<a id="چرخش-توکن"></a>

## ۵. چرخش توکن

اگر توکن لو رفت یا می‌خواهی توکن جدید بگیری:

1. **مصرف‌کنندهٔ قبلی را متوقف کن** (کانتینر bot یا هر poller دیگر با همان توکن).
2. در BotFather توکن قبلی را باطل/revoke کن و توکن جدید بگیر.
3. در `.env` روی VPS مقدار `BALE_TOKEN` را عوض کن.
4. کانتینر را با تنظیمات جدید بالا بیاور:
   ```sh
   docker compose --project-name mohasebe --env-file "$ROOT/.env" \
     -f "$RELEASE/compose.yaml" up -d --no-deps bot
   ```
5. `get-me` و `doctor` را اجرا کن.
6. در بله `/start` را در یک حساب آزمایشی بزن و ارسال/دریافت را بررسی کن.
7. **offset و دیتابیس را پاک نکن**؛ توکن جدید با همان offset ادامه می‌دهد.

اگر توکن قدیمی هنوز فعال است و مصرف‌کنندهٔ دیگری دارد، دو poller با هم رقابت می‌کنند و ممکن است Updateها گم یا تکراری شوند.

## ۶. توکن جدا برای محیط‌ها

- production و local نباید یک توکن داشته باشند.
- CI از توکن ساختگی `0:MOCK_ONLY_NOT_USED_NETWORK` استفاده می‌کند و به شبکهٔ بله وصل نمی‌شود.
- تست‌های unit/integration به توکن واقعی نیاز ندارند.
- اگر می‌خواهی روی یک VPS دو نسخه (staging/production) داشته باشی، برای هر کدام بازوی جدا و توکن جدا بساز.

## ۷. خطاهای رایج

| خطا | معنا | اقدام |
| --- | --- | --- |
| `BALE_TOKEN is missing or malformed` | توکن خالی یا قالب اشتباه | مقدار `.env` و قالب `id:secret` را بررسی کن |
| `Bale API error [401]` | توکن رد شد | توکن را در BotFather بررسی/بازسازی کن؛ `doctor` را ببین |
| `Bale API error [403]` | دسترسی ممنوع | توکن/بازو را بررسی کن؛ ممکن است توکن باطل شده باشد |
| `Bale API error [409]` | تعارض webhook/polling | `webhook-status` را ببین و مصرف‌کنندهٔ دیگر را متوقف کن |
| `Bale API error [429]` | محدودیت نرخ | صبر کن؛ برنامه `retry_after` را رعایت می‌کند و cooldown می‌گذارد |
| `a webhook is active` در لاگ | webhook روی بازو فعال است | `delete-webhook` فقط پس از توقف مصرف‌کنندهٔ قبلی |

## ۸. قواعد امنیتی

- توکن را در GitHub Secrets نگه ندار؛ روی VPS در `.env` کافی است.
- توکن را در URL دستی، `curl` تعاملی یا مرورگر نگذار؛ URL شامل توکن است.
- خروجی `ps`، لاگ Docker و تاریخچهٔ shell را بررسی کن؛ توکن نباید در آن‌ها باشد.
- در صورت لو رفتن، فوراً revoke و rotate کن؛ فرض کن پیام‌ها و دسترسی بازو compromised شده‌اند.
- کلید بکاپ age را با توکن بله در یک جا نگه ندار.
- دسترسی `.env` را فقط به کاربر runner/اپراتور بده.
