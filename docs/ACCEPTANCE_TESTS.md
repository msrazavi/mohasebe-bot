# وضعیت پذیرش

راهنمای وضعیت:

- **PASS** — در این مخزن با تست خودکار یا اجرای محلی واقعی تأیید شده است.
- **FAIL** — اجرا شده و ناموفق بوده است.
- **BLOCKED** — به توکن واقعی بله، VPS، دامنه، GitHub Actions یا مقصد بکاپ نیاز دارد و در این محیط اجرا نشده است.
- **UNVERIFIED** — قرارداد یا رفتار پیاده شده اما با محیط واقعی سنجیده نشده است.

> آخرین شواهد خودکار موجود در مخزن: `qa.junit.xml` با **۱۳ تست موفق**، بدون failure/skip، در تاریخ ۹ دسامبر ۲۰۲۶. اجرای CI در GitHub به اولین push مجاز وابسته است.

## ۱. سناریوهای محصول

| # | سناریو | شواهد محلی | بله/تولید |
| --- | --- | --- | --- |
| ۱ | `/start`، رضایت و منطقهٔ زمانی | PASS — تست inbox و ویزارد با Update ساختگی؛ `test_duplicate_inbox_and_wizard_restart` | BLOCKED برای UI واقعی |
| ۲ | ساخت عادت بله/خیر، عددی و زمانی | PASS برای فرم بله/خیر و ثبت عددی با DB؛ فرم کامل زمانی در تست خودکار پوشش کامل ندارد | BLOCKED برای آزمون دستی |
| ۳ | ثبت امروز | PASS — تراکنش و رقابت دو ثبت (`test_concurrent_revisions_and_report`) | BLOCKED |
| ۴ | مشاهده و اصلاح تاریخچه | PASS — audit دو نسخه و reason (`test_concurrent_revisions_and_report`) | BLOCKED برای تجربهٔ کلاینت |
| ۵ | یادآوری اولیه و پیگیری | PASS — ساخت occurrence/outbox و retry با ۴۲۹ ساختگی (`test_catchup_outbox_retry_and_timezone`) | BLOCKED برای ارسال واقعی |
| ۶ | پایان مهلت و بی‌پاسخ | PASS — وضعیت با گذشت زمان عوض نشد | BLOCKED |
| ۷ | ساخت گروه و چالش | PASS برای چالش در DB (`test_group_consent_expiry_approval_and_permissions`)؛ فرم کامل گروه مستمر آزمون دستی نشده | BLOCKED |
| ۸ | دعوت، رضایت، تأیید و رد | PASS — کد، انقضا، مصرف سهمیه و تصمیم در DB؛ deep link UNVERIFIED | BLOCKED |
| ۹ | مشاهدهٔ عملکرد دو عضو | PASS — occurrence برای هر دو عضو؛ نمایش در کلاینت آزمون نشده | BLOCKED |
| ۱۰ | منع تغییر عملکرد دیگران | PASS — حتی مدیر گروه (`test_group_consent_expiry_approval_and_permissions`) | BLOCKED برای آزمون دستی |
| ۱۱ | گزارش فردی و گروهی | PASS برای محاسبهٔ فردی و مرزهای شمسی؛ گزارش کامل در کلاینت آزمون نشده | BLOCKED |
| ۱۲ | restart و حفظ داده/نشست | PASS — بازیابی نشست ویزارد از DB در تست؛ restart کانتینر/VPS اجرا نشده | BLOCKED برای restart روی VPS |
| ۱۳ | deploy و rollback بدون اتلاف | migration و DB محلی PASS؛ build image، release و rollback واقعی اجرا نشده | BLOCKED |
| ۱۴ | پشتیبان و بازیابی | PASS برای `pg_dump`/`pg_restore` محلی با دادهٔ نمونه؛ رمزگشایی age و اجرای `restore-drill.sh` در این محیط آزمون نشده (age نصب نیست) | BLOCKED برای cron، مقصد بیرونی و تولید |
| ۱۵ | آمادگی API | PASS برای قرارداد HTTP ساختگی؛ شبکه/TLS واقعی در این محیط آزمون نشده | BLOCKED برای `getMe`، پیام، callback و deep link واقعی |

## ۲. تست‌های خودکار

| فایل | تست | چه چیزی را ثابت می‌کند |
| --- | --- | --- |
| `tests/test_bale.py` | `test_token_shape_validation` | قالب توکن و رد توکن نامعتبر |
| | `test_official_payloads` | متد، path، payload و پاسخ `getMe`/`getWebhookInfo`/`getUpdates`/`answerCallbackQuery`/`sendMessage` |
| | `test_error_parsing_and_token_redaction` | timeout، ۴۰۱، ۴۲۹، `retry_after` و عدم افشای توکن |
| | `test_callback_identity_and_group_rejection` | هویت callback و رد چت گروهی |
| `tests/test_domain.py` | `test_active_days` | روزانه/هفتگی/ماهانه و روز ۳۱ |
| | `test_jalali_conversion_and_period_boundaries` | تبدیل شمسی، شروع هفته/ماه و ساعت تهران |
| | `test_dst_and_timezones` | DST نیویورک و تهران |
| | `test_reminder_expiration_and_maximum` | تعداد و انقضای یادآوری و سقف ۳ |
| | `test_report_and_measurement` | درصد/زنجیره، عدد فارسی و `NaN` |
| `tests/test_postgres.py` | `test_concurrent_revisions_and_report` | migration دوبار، ثبت هم‌زمان، audit، لغو outbox و گزارش |
| | `test_group_consent_expiry_approval_and_permissions` | دعوت، انقضا، رضایت، تأیید/رد، عضویت و منع ثبت دیگران |
| | `test_catchup_outbox_retry_and_timezone` | ۴۲۹، retry، انقضا، missed، timezone و reschedule |
| | `test_duplicate_inbox_and_wizard_restart` | Update تکراری، offset، زنجیرهٔ callback و restart ویزارد |

## ۳. اجرای کنترل کیفیت

در CI و محلی:

```sh
uv run --locked ruff format --check app tests
uv run --locked ruff check app tests
uv run --locked mypy app
uv run --locked python -m pytest -m 'not integration'
TEST_DATABASE_URL='postgresql://postgres:test_only@127.0.0.1:55432/postgres' \
  uv run --locked python -m pytest -m integration
DATABASE_URL='postgresql://postgres:test_only@127.0.0.1:55432/postgres' \
  uv run --locked python -m app migrate
uv run --locked python -m app migrate
```

نتیجهٔ ثبت‌شده: ۱۳ تست، ۰ failure، ۰ error، ۰ skip (با فرض در دسترس بودن DB تست).

## ۴. چک‌لیست آزمون دستی با بله واقعی

این موارد تا تأمین توکن واقعی `BLOCKED` هستند. پس از تأمین، به ترتیب اجرا و نتیجه را در همین جدول ثبت کن:

- [ ] `/start` و مشاهدهٔ متن رضایت.
- [ ] پذیرش و انتخاب `Asia/Tehran`.
- [ ] ساخت عادت بله/خیر روزانه با یادآوری نزدیک.
- [ ] ساخت عادت عددی با هدف و واحد.
- [ ] ساخت عادت زمان‌محور.
- [ ] ثبت «انجام شد» از «امروز من».
- [ ] ثبت «انجام ندادم» و مشاهدهٔ تفاوت با بی‌پاسخ.
- [ ] ثبت مقدار واقعی عددی و `-`.
- [ ] مشاهدهٔ تاریخچه و اصلاح یک رکورد.
- [ ] بررسی audit با SQL.
- [ ] دریافت یادآوری و یک پیگیری.
- [ ] پاسخ به یادآوری و لغو پیگیری بعدی.
- [ ] پایان مهلت و باقی ماندن `unanswered`.
- [ ] ساخت گروه مستمر و چالش.
- [ ] ساخت کد دعوت و ورود با کد.
- [ ] تأیید و رد درخواست توسط مدیر.
- [ ] مشاهدهٔ عملکرد دو عضو.
- [ ] تلاش برای اصلاح رکورد عضو دیگر (باید رد شود).
- [ ] گزارش روزانه/هفتگی/ماهانه.
- [ ] گزارش پایان چالش.
- [ ] restart کانتینر و حفظ نشست/داده.
- [ ] `get-me`، `doctor`، `webhook-status`.
- [ ] `set-commands` و مشاهدهٔ منو.

## ۵. چک‌لیست استقرار

- [ ] `preflight.sh` بدون FAIL.
- [ ] `release.sh` روی محیط آزمون موفق.
- [ ] `migrate` روی DB موجود بدون خطا.
- [ ] `doctor` سبز.
- [ ] `/readyz` ۲۰۰.
- [ ] `/start` واقعی.
- [ ] rollback به SHA قبلی.
- [ ] backup + drill.
- [ ] cron بکاپ.
- [ ] monitor.sh.
- [ ] reboot/restart میزبان (در پنجرهٔ نگهداری).

## ۶. موارد BLOCKED فعلی

| مورد | دلیل | پیش‌نیاز |
| --- | --- | --- |
| اتصال واقعی بله | توکن واقعی در محیط امن نیست | توکن BotFather |
| UI واقعی / callback | نیازمند کلاینت بله | آزمون دستی |
| deep link | رفتار کلاینت تأیید نشده | آزمون چند نسخه |
| deploy production | VPS/runner در دسترس این محیط نیست | دسترسی میزبان |
| GitHub Actions | اولین push/runner | دسترسی repository |
| بکاپ بیرونی | مقصد rclone تنظیم نشده | bucket/credential |
| هشدار مستقل | سامانهٔ هشدار جدا تنظیم نشده | SMTP/monitoring |
| restore production | محیط تولیدی آزمون نشده | پنجرهٔ نگهداری |

## ۷. نتیجه‌گیری

هستهٔ دامنه، دیتابیس، صف، قرارداد HTTP، بسته‌بندی و اسکریپت‌های عملیاتی با تست و بازبینی محلی پوشش دارند. ادعای «production آماده» بدون تأمین موارد BLOCKED پذیرفته نیست. هر مورد پس از اجرای واقعی باید از `BLOCKED` به `PASS` یا `FAIL` با شواهد تغییر کند.
