# استقرار روی VPS مشترک

این بازو با پروژهٔ Compose به نام `mohasebe` و شبکه‌ها و volume جدا اجرا می‌شود. `bot` و `db` پورت منتشر نمی‌کنند. به Nginx، دامنه، DNS، فایروال، شبکه و سرویس‌های سایت دیگر دست نزن. Docker daemon مشترک را برای تغییر mirror دوباره راه‌اندازی نکن. تمام imageهای بیرونی در فایل‌ها صریحاً از `docker-mirror.liara.ir` و با digest خوانده می‌شوند. برای نصب بسته‌های Python، جداگانه باید PyPI یا cache سازمان در دسترس باشد.

ابتدا فقط وضعیت را بخوان:

```sh
free -h
df -h
docker compose ls
docker ps --format '{{.Names}} {{.Status}}'
docker stats --no-stream
for i in 1 2 3 4 5; do
  curl -sS -o /dev/null --max-time 15 -w 'HTTP=%{http_code} TLS=%{time_appconnect} Total=%{time_total}\n' https://tapi.bale.ai/
done
```

۴۰۴ در ریشهٔ بله فقط شبکه و TLS را نشان می‌دهد. دسترسی به میرور، PyPI و SSH را از همان VPS بررسی کن. VPS موجود را اول بسنج. اگر جا ندارد، یک میزبان آزمایشی در هر منطقهٔ نامزد را از نظر تاخیر، خطا، ظرفیت، snapshot و SLA مقایسه کن. برای خرید تصمیم جدا لازم است. سقف زمان اجرا ۲۵۶ MiB برای DB و ۱۹۲ MiB برای بازو است؛ هنگام build و پشتیبان گیری باید فضای RAM و دیسک اضافه داشته باشی.

در حساب مجاز، مسیر خصوصی مثل `/srv/mohasebe` بساز و فایل `.env` با mode 600 را از نمونه پر کن. قبل از اولین استقرار `age`، کلید عمومی پشتیبان و مقصد را آماده کن. کاربر SSH اختصاصی از کلید مخصوص پروژه استفاده کند. دسترسی Docker قدرت مدیریتی روی میزبان مشترک می‌دهد؛ اگر حساب محدود است، اپراتور میزبان مسیر انتشار را خودش اجرا کند.

برای انتشار دستی یک SHA واقعی، محتوای نسخه را به `$ROOT/releases/$SHA` منتقل کن و بزن:

```sh
ROOT=/srv/mohasebe
SHA=REPLACE_WITH_40_CHARACTER_COMMIT_SHA
bash "$ROOT/releases/$SHA/deploy/scripts/release.sh" "$ROOT" "$SHA"
```

فرایند image را می‌سازد، فقط DB همین پروژه را بررسی می‌کند، پشتیبان می‌گیرد و سپس migration و readiness نسخهٔ جدید را می‌سنجد. بعد از موفقیت، `get-me` و /start را اجرا کن؛ نام و وضعیت سرویس‌های سایت را دوباره با خروجی قبل مقایسه کن. برای آزمون بقا فقط کانتینر بازو را restart کن. Reboot کل VPS به پنجرهٔ نگهداری سایت نیاز دارد. هیچ فرمان عمومی prune یا down با حذف volume در استقرار اجرا نمی‌شود.
