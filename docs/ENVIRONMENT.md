# تنظیمات محیطی

`BALE_TOKEN` توکن بله، `DATABASE_URL` نشانی DB برنامه، `POSTGRES_PASSWORD` رمز اولیهٔ postgres و `APP_DB_PASSWORD` رمز نقش غیرمدیر `mohasebe` است. رمز داخل URL باید URL-encoded و معادل رمز نقش برنامه باشد. فایل راز با mode 600 خارج از Git نگهداری شود. تغییر فایل روی volume موجود رمز نقش‌ها را تغییر نمی‌دهد.

`UPDATE_MODE=polling` تنها شیوهٔ فعال است. `BALE_DEEP_LINK_TEMPLATE` اختیاری، HTTPS روی ble.ir، با یک `{code}` و نیازمند تأیید عملی است. `BOT_IMAGE` برچسب توسعه یا SHA انتشار؛ `HEALTH_HOST` در اجرای مستقیم پیش‌فرض loopback است.

`BACKUP_DIR` مسیر مطلق؛ `BACKUP_AGE_RECIPIENT` کلید عمومی age؛ `BACKUP_REMOTE` مقصد rclone؛ `BACKUP_DAILY_KEEP` و `BACKUP_WEEKLY_KEEP` شمار نسخه‌های محلی‌اند. مقادیر بکاپ را به شکل `KEY=value` ساده بنویس. `TEST_DATABASE_URL` فقط DB آزمایشی است.
