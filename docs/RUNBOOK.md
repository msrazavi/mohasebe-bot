# فرمان‌های بهره‌برداری

```sh
ROOT=/opt/raaheroshan/mohasebe-bot
bash "$ROOT/deploy/scripts/preflight.sh" "$ROOT"
RELEASE=$(readlink -f "$ROOT/current")
export BOT_IMAGE="mohasebe-bot:${RELEASE##*/}"
mohasebe() { docker compose -p mohasebe --env-file "$ROOT/.env" -f "$RELEASE/compose.yaml" "$@"; }
mohasebe ps
mohasebe logs --tail=100 bot
mohasebe exec -T bot python -m app status
mohasebe run --rm --no-deps bot doctor
mohasebe restart bot
mohasebe run --rm --no-deps bot get-me
mohasebe run --rm --no-deps bot webhook-status
```

`preflight.sh` آمادگی میزبان و `.env` را بدون چاپ راز می‌سنجد. `doctor` ساختار `DATABASE_URL`، اتصال DB، وضعیت migration، حالت polling، شکل توکن، پذیرش واقعی توکن با `getMe` و خاموش بودن webhook را گزارش می‌کند؛ همین دستور در `release.sh` پیش از بالا آمدن نسخهٔ جدید اجرا می‌شود و خروجی‌اش در log Actions دیده می‌شود.

برای migration تولید، پشتیبان و release را طبق [استقرار](VPS_DEPLOYMENT.md) اجرا کن. دستور پشتیبان: `bash "$RELEASE/deploy/scripts/scheduled-backup.sh" "$ROOT" daily`. Drill و چرخش توکن در [بازیابی](BACKUP_RESTORE.md) و [توکن](BALE_TOKEN_SETUP.md) هستند. برای بازگشت سازگار: `bash "$RELEASE/deploy/scripts/rollback.sh" "$ROOT" PREVIOUS_40_CHARACTER_SHA`. پس از بازگشت readiness و پیام خصوصی را چک کن. برای توقف بازو `mohasebe stop bot`؛ volume را حفظ کن.

۴۰۱ به توکن، وب‌هوک فعال به مصرف‌کنندهٔ هم‌زمان، ۴۲۹ به نرخ، و health قرمز بدون خطای HTTP معمولاً به DB یا تازگی حلقه‌ها مربوط است. در حالت polling، webhook قدیمی را تنها بعد از بررسی و توقف مصرف‌کنندهٔ قدیمی با فرمان صریح `delete-webhook` بردار. deploy و rollback تولید در محیط دارای اعتبارنامه آزموده نشده‌اند.
