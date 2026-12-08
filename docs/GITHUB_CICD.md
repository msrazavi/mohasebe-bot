# GitHub Actions

روی `main` محافظت شاخه، بازبینی PR و اجباری بودن کار `validate` را تنظیم کن. CI بدون راز تولید، lockfile، format، lint، type، تست PostgreSQL و قرارداد، migration تکراری، ساخت image و audit بسته‌های قفل‌شده را اجرا می‌کند. XML تست در artifact قرار می‌گیرد.

## Environment و رازها

در GitHub: `Settings → Environments → New environment` با نام دقیق `production`. اگر می‌خواهی هر push بدون دخالت منتشر شود، required reviewers را خاموش بگذار؛ با فعال بودن آن هر انتشار منتظر تأیید دستی می‌ماند. سپس پنج Environment secret بساز:

| نام | مقدار |
| --- | --- |
| `VPS_HOST` | دامنه یا IP میزبان |
| `VPS_USER` | کاربر SSH مخصوص انتشار |
| `VPS_SSH_PRIVATE_KEY` | محتوای کامل کلید خصوصی `mohasebe_actions` (شامل خطوط BEGIN/END) |
| `VPS_KNOWN_HOSTS` | محتوای فایل `mohasebe_known_hosts` که با `ssh-keyscan` ساختی |
| `DEPLOY_PATH` | مسیر مطلق کلون، مثلاً `/srv/mohasebe` |

با `gh` (اگر نصب است) می‌توانی همان رازها را از خط فرمان بگذاری:

```sh
gh secret set VPS_HOST --env production --body 'HOST'
gh secret set VPS_USER --env production --body 'USER'
gh secret set DEPLOY_PATH --env production --body '/srv/mohasebe'
gh secret set VPS_KNOWN_HOSTS --env production < mohasebe_known_hosts
gh secret set VPS_SSH_PRIVATE_KEY --env production < ~/.ssh/mohasebe_actions
```

روی Windows PowerShell معادل دو خط آخر:

```powershell
gh secret set VPS_KNOWN_HOSTS --env production --body (Get-Content -Raw .\mohasebe_known_hosts)
gh secret set VPS_SSH_PRIVATE_KEY --env production --body (Get-Content -Raw $env:USERPROFILE\.ssh\mohasebe_actions)
```

توکن بله و رمزهای DB فقط روی VPS در `.env` می‌مانند و هرگز در GitHub گذاشته نمی‌شوند. fingerprint میزبان را از کانالی مستقل بررسی کن. workflow مقدار `StrictHostKeyChecking=yes` می‌خواهد؛ `no` پذیرفته نمی‌شود و `VPS_KNOWN_HOSTS` باید کلید میزبان واقعی را داشته باشد.

## مسیر انتشار

CI اول را در PR ببین. پس از push مجاز به main و CI موفق، workflow `Deploy production` همان commit را با SSH ارسال می‌کند و روی VPS `release.sh` را اجرا می‌کند: build، بررسی DB همین پروژه، پشتیبان رمزگذاری‌شده (اگر DB داده داشته باشد)، migration، `doctor`، readiness و جابه‌جایی اتمیک `current`. اولین انتشار روی volume خالی پشتیبان نمی‌گیرد؛ از انتشار دوم به بعد `age` و `BACKUP_AGE_RECIPIENT` لازم است.

اگر job در مرحلهٔ `Publish validated SHA over SSH` شکست خورد، یعنی یکی از این‌ها غلط است: رازهای Environment، دسترسی کلید، `VPS_KNOWN_HOSTS`، یا `DEPLOY_PATH`. با همان دستور `ssh -i ... -o StrictHostKeyChecking=yes` در [استقرار](VPS_DEPLOYMENT.md) اتصال را بیرون از Actions آزمایش کن.

در اولین اجرا log ساخت، backup، migration، `doctor` و readiness را بازبینی کن؛ سپس /start انجام بده. Secret و URL خام بله را چاپ نکن. برای چرخش، کلید جدید را در VPS و Environment تنظیم و امتحان کن و سپس کلید قبلی را لغو کن. [بازگشت نسخه](RUNBOOK.md) به image قبلی و migration سازگار با آن نیاز دارد.
