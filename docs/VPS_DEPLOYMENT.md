# استقرار روی VPS مشترک

این بازو با پروژهٔ Compose به نام `mohasebe` و شبکه‌ها و volume جدا اجرا می‌شود. `bot` و `db` پورت منتشر نمی‌کنند. به Nginx، دامنه، DNS، فایروال، شبکه و سرویس‌های سایت دیگر دست نزن. Docker daemon مشترک را برای تغییر mirror دوباره راه‌اندازی نکن. تمام imageهای بیرونی در فایل‌ها صریحاً از `docker-mirror.liara.ir` و با digest خوانده می‌شوند. برای نصب بسته‌های Python، جداگانه باید PyPI یا cache سازمان در دسترس باشد.

## اولین فعال‌سازی

هدف این ترتیب: یک بار تنظیم روی VPS و GitHub، سپس هر push روی `main` بدون هیچ دستور دستی روی VPS منتشر شود. تا وقتی مرحلهٔ ۶ سبز نشده، بازو فعال نیست.

۱. وضعیت میزبان را فقط بخوان و با قبل مقایسه کن:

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

۴۰۴ در ریشهٔ بله فقط شبکه و TLS را نشان می‌دهد. اگر `tapi.bale.ai` از VPS پاسخ نداد، استقرار به نتیجه نمی‌رسد و باید اول شبکهٔ خروجی حل شود. سقف حافظه ۲۵۶ MiB برای DB و ۱۹۲ MiB برای بازو است؛ هنگام build و پشتیبان‌گیری فضای RAM و دیسک اضافه لازم است.

۲. فایل `.env` را کامل و دقیق کن. کلید `DATABASE_URL` باید رمز `APP_DB_PASSWORD` را عیناً در خود داشته باشد؛ اگر رمز شامل `@ : / ? # %` است آن را URL-encode کن یا از رمز hex استفاده کن. نمونهٔ امن (دو رمز را متفاوت بگیر):

```dotenv
POSTGRES_PASSWORD=<hex-random-1>
APP_DB_PASSWORD=<hex-random-2>
DATABASE_URL=postgresql://mohasebe:<hex-random-2>@db:5432/mohasebe
BALE_TOKEN=<token-from-botfather>
UPDATE_MODE=polling
BALE_DEEP_LINK_TEMPLATE=
BOT_IMAGE=mohasebe-bot:dev
BACKUP_AGE_RECIPIENT=age1...
BACKUP_DIR=/srv/mohasebe/backups
BACKUP_REMOTE=
BACKUP_DAILY_KEEP=14
BACKUP_WEEKLY_KEEP=8
```

```sh
chmod 600 /srv/mohasebe/.env
bash /srv/mohasebe/deploy/scripts/preflight.sh /srv/mohasebe
```

`preflight.sh` هیچ رازی چاپ نمی‌کند و فقط آمادگی را می‌سنجد. تا وقتی خط `FAIL` باقی است جلو نرو. اگر رمز `POSTGRES_PASSWORD` یا `APP_DB_PASSWORD` را بعد از اولین اجرا عوض کردی، volume موجود رمز نقش‌ها را تغییر نمی‌دهد و باید یا رمز قبلی را برگردانی یا با `ALTER ROLE` روی DB موجود رمز را عوض کنی.

۳. پشتیبان رمزگذاری‌شده را یک بار آماده کن. اولین انتشار روی volume خالی بدون پشتیبان انجام می‌شود چون داده‌ای وجود ندارد؛ از انتشار دوم به بعد بدون پشتیبان موفق، انتشار متوقف می‌شود. روی VPS:

```sh
sudo apt-get install -y age
cd /tmp && umask 077 && age-keygen -o mohasebe-backup.key
```

خط `Public key: age1...` را در `BACKUP_AGE_RECIPIENT` بگذار. فایل کلید خصوصی را فوراً از VPS بردار و همان‌جا پاک کن:

```sh
# از کامپیوتر خودت
scp USER@HOST:/tmp/mohasebe-backup.key .
# روی VPS
shred -u /tmp/mohasebe-backup.key
```

کلید خصوصی فقط روی کامپیوتر خودت (و مقصد امن) می‌ماند؛ بدون آن پشتیبان قابل بازیابی نیست. مقصد خارج از VPS با `BACKUP_REMOTE` و `rclone` تنظیم می‌شود؛ تا وقتی تنظیم نشده، پشتیبان فقط محلی است و این یک محدودیت شناخته‌شده است.

۴. کلید SSH مخصوص Actions بساز. روی کامپیوتر خودت:

```sh
ssh-keygen -t ed25519 -a 100 -N '' -f ~/.ssh/mohasebe_actions
ssh-copy-id -i ~/.ssh/mohasebe_actions.pub USER@HOST
```

اثر انگشت میزبان را از کانالی مستقل (کنسول پنل VPS) بگیر و با مقدار زیر مقایسه کن:

```sh
ssh-keyscan -t ed25519 HOST > mohasebe_known_hosts
ssh-keygen -lf mohasebe_known_hosts
```

سپس اتصال غیرتعاملی را با همان تنظیمات workflow آزمایش کن:

```sh
ssh -i ~/.ssh/mohasebe_actions -o IdentitiesOnly=yes -o BatchMode=yes \
  -o StrictHostKeyChecking=yes -o UserKnownHostsFile=./mohasebe_known_hosts \
  USER@HOST 'cd /srv/mohasebe && git rev-parse HEAD && docker version && age --version'
```

کاربر SSH باید به `docker`، `bash`، `flock`، `age` و مسیر `/srv/mohasebe` دسترسی داشته باشد. دسترسی Docker قدرت مدیریتی روی میزبان مشترک می‌دهد؛ اگر حساب محدود است، اپراتور میزبان مسیر انتشار را خودش اجرا کند.

۵. پنج راز را در GitHub Environment به نام `production` بگذار (`VPS_HOST`، `VPS_USER`، `VPS_SSH_PRIVATE_KEY`، `VPS_KNOWN_HOSTS`، `DEPLOY_PATH`). دستورهای دقیق در [CI/CD](GITHUB_CICD.md) است. اگر required reviewers فعال باشد، هر انتشار منتظر تأیید دستی می‌ماند؛ برای انتشار خودکار آن را خاموش بگذار.

۶. اولین انتشار را با rerun کردن workflow ناموفق یا با push بعدی روی `main` انجام بده. مسیر واقعی: `push main → CI → Deploy production → SSH → build → DB check → backup (اگر داده باشد) → migrate → doctor → readiness → current`. موفقیت یعنی job سبز، `docker compose -p mohasebe ps` سالم و پاسخ `/start` در بله.

## انتشار دستی (فقط در شرایط اضطراری)

اگر Actions در دسترس نیست، محتوای نسخه را به `$ROOT/releases/$SHA` منتقل کن و بزن:

```sh
ROOT=/srv/mohasebe
SHA=REPLACE_WITH_40_CHARACTER_COMMIT_SHA
bash "$ROOT/releases/$SHA/deploy/scripts/release.sh" "$ROOT" "$SHA"
```

فرایند image را می‌سازد، فقط DB همین پروژه را بررسی می‌کند، پشتیبان می‌گیرد و سپس migration، `doctor` و readiness نسخهٔ جدید را می‌سنجد. بعد از موفقیت، `get-me` و /start را اجرا کن؛ نام و وضعیت سرویس‌های سایت را دوباره با خروجی قبل مقایسه کن. برای آزمون بقا فقط کانتینر بازو را restart کن. Reboot کل VPS به پنجرهٔ نگهداری سایت نیاز دارد. هیچ فرمان عمومی prune یا down با حذف volume در استقرار اجرا نمی‌شود.
