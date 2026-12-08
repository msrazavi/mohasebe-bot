# GitHub Actions

روی `main` محافظت شاخه، بازبینی PR و اجباری بودن کار `validate` را تنظیم کن. CI بدون راز تولید، lockfile، format، lint، type، تست PostgreSQL و قرارداد، migration تکراری، ساخت image و audit بسته‌های قفل‌شده را اجرا می‌کند. XML تست در artifact قرار می‌گیرد.

یک Environment به نام `production` با شاخهٔ مجاز main و در صورت دسترسی required reviewers بساز. رازهای محیط: `VPS_HOST`، `VPS_USER`، `VPS_SSH_PRIVATE_KEY`، `VPS_KNOWN_HOSTS` و `DEPLOY_PATH`. fingerprint میزبان را از کانالی مستقل بررسی کن. توکن بله و رمزهای DB فقط روی VPS نگهداری می‌شوند.

CI اول را در PR ببین. پس از push مجاز به main و CI موفق، workflow همان commit را با SSH ارسال می‌کند. در اولین اجرا log ساخت، backup، migration و readiness را بازبینی کن؛ سپس /start انجام بده. Secret و URL خام بله را چاپ نکن. برای چرخش، کلید جدید را در VPS و Environment تنظیم و امتحان کن و سپس کلید قبلی را لغو کن. [بازگشت نسخه](RUNBOOK.md) به image قبلی و migration سازگار با آن نیاز دارد.
