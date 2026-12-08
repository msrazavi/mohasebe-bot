# پشتیبان و بازیابی

در دستگاه بازیاب با `age-keygen -o identity.txt` هویت بساز. فقط نتیجهٔ عمومی `age-keygen -y identity.txt` را در `BACKUP_AGE_RECIPIENT` بگذار. `BACKUP_DIR` بیرون از Git با mode 700 باشد؛ `BACKUP_REMOTE` به مقصد جداگانهٔ rclone با دسترسی محدود و سیاست انقضا اشاره کند. کلید خصوصی روی VPS لازم نیست.

```sh
ROOT=/opt/raaheroshan/mohasebe-bot
bash "$ROOT/current/deploy/scripts/scheduled-backup.sh" "$ROOT" daily
bash "$ROOT/current/deploy/scripts/scheduled-backup.sh" "$ROOT" weekly
bash "$ROOT/current/deploy/scripts/restore-drill.sh" /safe/backup.dump.age /safe/identity.txt
```

نمونهٔ cron در `deploy/monitoring/crontab.example` است. خطای مقصد خارجی مانع ثبت علامت موفقیت است. پشتیبان بدون مقصد مستقل موقت است. Drill یک DB شبکه‌بسته می‌سازد و migration و شمار داده را بررسی می‌کند. برای تولید ابتدا صحت drill، توقف نوشتن، حفظ دادهٔ جاری و یک DB تازه را منظور کن؛ روی volume جاری بازگردانی نکن.
