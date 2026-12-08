# همراه عادت؛ بازوی بله

بازوی فارسی برای ثبت عادت‌های شخصی و مشترک، مرور سوابق، یادآوری و گزارش. تاریخ‌ها شمسی‌اند، هفته از شنبه شروع می‌شود و ساعت پیش‌فرض تهران است. هستهٔ Python و PostgreSQL از بله مستقل است؛ پیام‌ها از Long Polling دریافت می‌شوند.

برای توسعه [راهنمای محلی](docs/LOCAL_DEVELOPMENT.md) را باز کن. برای اجرای Docker:

```sh
cp .env.example .env
chmod 600 .env
# مقدارهای نمونه را با رمزهای جداگانه و توکن خودت جایگزین کن.
docker compose -f compose.yaml -f compose.dev.yaml build bot
docker compose up -d --wait db
docker compose run --rm bot migrate
docker compose run --rm bot get-me
docker compose up -d --wait bot
```

روی PowerShell، برای ساخت فایل تنظیمات از `Copy-Item .env.example .env` استفاده کن و دسترسی به فایل را در Windows محدود کن. هر دو image خارجی از میرور لیارا می‌آیند. برای اجرای هم‌زمان محلی و VPS از دو توکن متفاوت استفاده کن تا pollerها با هم رقابت نکنند.

- [قواعد محصول](docs/PRODUCT_RULES.md) · [معماری و ERD](docs/ARCHITECTURE.md) · [تصمیم‌ها](docs/ARCHITECTURE_DECISIONS.md)
- [سازگاری بله](docs/BALE_API_COMPATIBILITY.md) · [دریافت توکن](docs/BALE_TOKEN_SETUP.md) · [تنظیمات](docs/ENVIRONMENT.md)
- [استقرار](docs/VPS_DEPLOYMENT.md) · [GitHub Actions](docs/GITHUB_CICD.md) · [فرمان‌های عملیات](docs/RUNBOOK.md)
- [امنیت](docs/SECURITY.md) · [پایش](docs/MONITORING.md) · [پشتیبان و بازیابی](docs/BACKUP_RESTORE.md)
- [نتیجهٔ پذیرش](docs/ACCEPTANCE_TESTS.md) · [محدودیت‌ها](docs/KNOWN_LIMITATIONS.md)
