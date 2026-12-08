# توکن بازو

۱. در بله، `@botfather` رسمی را باز کن، ایجاد بازو را از منو آغاز کن و پس از انتخاب نام و نام‌کاربری توکن را دریافت کن. ظاهر منو ممکن است عوض شود.

۲. روی VPS با `umask 077` و فایل `$DEPLOY_PATH/.env` با mode 600، فقط در ویرایشگر امن مقدار `BALE_TOKEN` را وارد کن. توکن را در چت، تاریخچهٔ shell، URL دستی، لاگ یا GitHub نگذار.

۳. در مسیر نسخه، با `BOT_IMAGE=mohasebe-bot:<SHA>` فرمان `docker compose -p mohasebe --env-file /opt/raaheroshan/mohasebe-bot/.env run --rm --no-deps bot get-me` را اجرا کن. فقط موفقیت و شناسه چاپ می‌شود. `webhook-status` باید غیرفعال باشد؛ حذف اتصال قبلی با `delete-webhook` اقدامی جدا و آگاهانه است.

۴. برای چرخش، مصرف‌کنندهٔ قبلی را متوقف کن، توکن قبلی را در BotFather باطل و جدید را در همان فایل عوض کن. get-me و بازسازی کانتینر bot را انجام بده و در گفت‌وگوی خصوصی /start را امتحان کن. offset و DB را پاک نکن.
