# پایش

`/healthz` زنده‌بودن HTTP و `/readyz` تازگی کار poller، worker، ارسال‌کننده و DB را بررسی می‌کنند. در Compose هر دو فقط از loopback کانتینر در دسترس‌اند. `python -m app status` آخرین Update و شمار وضعیت صف را بدون محتوا می‌دهد.

```sh
bash /opt/raaheroshan/mohasebe-bot/current/deploy/scripts/monitor.sh /opt/raaheroshan/mohasebe-bot
```

هشدار را از سامانه‌ای جدا از بازو بفرست. رشد صف، خطای DB، ۴۲۹ مکرر، فشار CPU/RAM/دیسک و پشتیبان روزانهٔ قدیمی‌تر از ۲۶ ساعت را پیگیری کن. polling گواهی ورودی ندارد؛ اعتبار TLS بله را روی VPS با curl بررسی کن.
