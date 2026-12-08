# فرمان‌های بهره‌برداری

```sh
ROOT=/srv/mohasebe
RELEASE=$(readlink -f "$ROOT/current")
export BOT_IMAGE="mohasebe-bot:${RELEASE##*/}"
mohasebe() { docker compose -p mohasebe --env-file "$ROOT/.env" -f "$RELEASE/compose.yaml" "$@"; }
mohasebe ps
mohasebe logs --tail=100 bot
mohasebe exec -T bot python -m app status
mohasebe restart bot
mohasebe run --rm --no-deps bot get-me
mohasebe run --rm --no-deps bot webhook-status
```

برای migration تولید، پشتیبان و release را طبق [استقرار](VPS_DEPLOYMENT.md) اجرا کن. دستور پشتیبان: `bash "$RELEASE/deploy/scripts/scheduled-backup.sh" "$ROOT" daily`. Drill و چرخش توکن در [بازیابی](BACKUP_RESTORE.md) و [توکن](BALE_TOKEN_SETUP.md) هستند. برای بازگشت سازگار: `bash "$RELEASE/deploy/scripts/rollback.sh" "$ROOT" PREVIOUS_40_CHARACTER_SHA`. پس از بازگشت readiness و پیام خصوصی را چک کن. برای توقف بازو `mohasebe stop bot`؛ volume را حفظ کن.

۴۰۱ به توکن، وب‌هوک فعال به مصرف‌کنندهٔ هم‌زمان، ۴۲۹ به نرخ، و health قرمز بدون خطای HTTP معمولاً به DB یا تازگی حلقه‌ها مربوط است. در حالت polling، webhook قدیمی را تنها بعد از بررسی و توقف مصرف‌کنندهٔ قدیمی با فرمان صریح `delete-webhook` بردار. deploy و rollback تولید در محیط دارای اعتبارنامه آزموده نشده‌اند.
