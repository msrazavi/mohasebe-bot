# استقرار روی VPS مشترک

این سند مسیر استقرار production را توصیف می‌کند. پروژه با Compose project `mohasebe`، شبکه‌های جدا و volume جدا اجرا می‌شود و به سرویس‌های پروژه‌های دیگر دست نمی‌زند.

> **وضعیت:** اسکریپت‌ها و workflow نوشته و بررسی شده‌اند، اما استقرار واقعی روی VPS، اجرای GitHub Actions، بکاپ بیرونی و reboot در این محیط اجرا نشده‌اند. در [وضعیت پذیرش](ACCEPTANCE_TESTS.md) این موارد `BLOCKED` هستند. پیش از production، همهٔ مراحل را روی محیط آزمون تکرار کن.

## ۱. پیش‌نیازهای میزبان

- Linux (Ubuntu 24.04 پیشنهاد شده).
- Docker Engine و Compose plugin.
- `git`، `bash`، `flock`، `age`، `curl`.
- `rclone` فقط اگر `BACKUP_REMOTE` تنظیم می‌شود.
- کاربر deploy/runner با دسترسی به Docker و مسیر `/opt/raaheroshan/mohasebe-bot`.
- دسترسی خروجی HTTPS به `tapi.bale.ai`، `pypi.org` و `docker-mirror.liara.ir`.
- فضای دیسک کافی برای image، releases و بکاپ‌ها.
- RAM کافی: سقف ۲۵۶MiB برای DB و ۱۹۲MiB برای bot؛ build و backup به فضای موقت بیشتری نیاز دارند.

## ۲. بررسی اولیهٔ میزبان

فقط بخوان و با وضعیت قبل مقایسه کن؛ سرویس دیگری را restart یا prune نکن:

```sh
free -h
df -h
docker compose ls
docker ps --format '{{.Names}} {{.Status}}'
docker stats --no-stream
curl -sS -o /dev/null --max-time 15 -w 'HTTP=%{http_code} TLS=%{time_appconnect} Total=%{time_total}\n' https://tapi.bale.ai/
```

- پاسخ ۴۰۴ در ریشهٔ `tapi.bale.ai` طبیعی است و فقط دسترسی شبکه/TLS را نشان می‌دهد.
- اگر `tapi.bale.ai` از VPS پاسخ نداد، polling کار نمی‌کند؛ ابتدا شبکهٔ خروجی را حل کن.
- به Nginx، DNS، firewall، شبکه و سرویس‌های پروژه‌های دیگر دست نزن.
- Docker daemon مشترک را برای تغییر mirror دوباره راه‌اندازی نکن.

## ۳. ساختار مسیر

```text
/opt/raaheroshan/mohasebe-bot/
  .env                      # رازها؛ mode 600
  .git/                     # checkout اصلی
  releases/<sha>/           # هر نسخهٔ staged
  current -> releases/<sha> # symlink فعال
  backups/                  # پیش‌فرض BACKUP_DIR
  deploy/                   # اسکریپت‌ها
```

- workflow روی runner self-hosted یک checkout دارد و release را از `git archive` می‌سازد.
- `release.sh` فقط پس از موفقیت، `current` را عوض می‌کند.
- `current` باید همیشه به یک release کامل و قابل خواندن اشاره کند.

## ۴. آماده‌سازی `.env`

```sh
cd /opt/raaheroshan/mohasebe-bot
cp .env.example .env
chmod 600 .env
```

نمونهٔ امن (دو رمز متفاوت و hex):

```dotenv
POSTGRES_PASSWORD=<hex-random-1>
APP_DB_PASSWORD=<hex-random-2>
DATABASE_URL=postgresql://mohasebe:<hex-random-2>@db:5432/mohasebe
BALE_TOKEN=<token-from-botfather>
UPDATE_MODE=polling
BALE_DEEP_LINK_TEMPLATE=
BOT_IMAGE=mohasebe-bot:dev
BACKUP_AGE_RECIPIENT=age1...
BACKUP_DIR=/opt/raaheroshan/mohasebe-bot/backups
BACKUP_REMOTE=
BACKUP_DAILY_KEEP=14
BACKUP_WEEKLY_KEEP=8
```

نکته‌ها:

- رمز داخل `DATABASE_URL` باید **عیناً** `APP_DB_PASSWORD` باشد.
- اگر رمز شامل `@ : / ? # %` است، URL-encode کن یا hex بگیر.
- `POSTGRES_PASSWORD` و `APP_DB_PASSWORD` باید متفاوت باشند.
- `BOT_IMAGE` را در production دستی تنظیم نکن؛ `release.sh` آن را با SHA export می‌کند.
- `BALE_DEEP_LINK_TEMPLATE` را فقط پس از آزمون عملی فعال کن.

بررسی بدون چاپ راز:

```sh
bash /opt/raaheroshan/mohasebe-bot/deploy/scripts/preflight.sh /opt/raaheroshan/mohasebe-bot
```

تا وقتی خط `FAIL` باقی است جلو نرو. `WARN`های مربوط به backup را قبل از انتشار دوم حل کن.

### تغییر رمز بعد از اولین اجرا

volume موجود، رمز نقش‌ها را از `.env` نمی‌خواند. اگر رمز را عوض کردی، باید با `ALTER ROLE` روی دیتابیس هم عوض کنی. جزئیات در [راهنمای دیتابیس](DATABASE.md#change-passwords).

## ۵. کلید بکاپ age

روی **دستگاه امن خودت** (نه VPS) هویت بساز:

```sh
age-keygen -o mohasebe-backup.key
age-keygen -y mohasebe-backup.key
```

خط دوم کلید عمومی `age1...` است. آن را در `.env` روی VPS بگذار:

```dotenv
BACKUP_AGE_RECIPIENT=age1...
```

- کلید خصوصی را در password manager یا رسانهٔ آفلاین نگه دار.
- کلید خصوصی را روی VPS یا در Git نگذار.
- بدون کلید خصوصی، بکاپ قابل بازیابی نیست.
- `BACKUP_DIR` باید مسیر مطلق و mode 700 باشد.
- `BACKUP_REMOTE` با rclone به مقصد خارج از VPS اشاره کند؛ بدون آن بکاپ فقط محلی است.

جزئیات: [پشتیبان و بازیابی](BACKUP_RESTORE.md).

## ۶. runner و GitHub

یک runner self-hosted روی همان VPS نصب کن. جزئیات کامل در [CI/CD](GITHUB_CICD.md). خلاصه:

```sh
mkdir -p ~/actions-runner-mohasebe && cd ~/actions-runner-mohasebe
# دستور دانلود و config را از صفحهٔ New self-hosted runner بردار
./config.sh --url https://github.com/msrazavi/mohasebe-bot \
  --token <RUNNER_TOKEN> \
  --name mohasebe-vps --labels mohasebe --unattended --replace
sudo ./svc.sh install
sudo ./svc.sh start
```

- کاربر runner باید به Docker و مسیر `/opt/raaheroshan/mohasebe-bot` دسترسی داشته باشد.
- در GitHub فقط متغیر اختیاری `DEPLOY_PATH` لازم است؛ اگر مسیر پیش‌فرض است، حتی آن هم لازم نیست.
- هیچ secret SSH لازم نیست.
- runner پروژه‌های دیگر را تغییر نده.

## ۷. اولین انتشار

از GitHub: `Actions → Deploy production → Run workflow` روی `main` یا یک push روی `main`.

مسیر:

```text
push main
  → CI
  → Deploy production (runner داخل VPS)
  → sync checkout
  → stage release
  → build image
  → DB check
  → backup (اگر داده باشد)
  → migrate
  → doctor
  → readiness
  → current
```

`release.sh`:

1. قفل `deploy.lock` می‌گیرد.
2. image با تگ SHA می‌سازد.
3. DB را بالا می‌آورد و وجود `schema_versions` را بررسی می‌کند.
4. اگر داده وجود دارد، بکاپ `deploy` می‌گیرد.
5. bot را متوقف می‌کند.
6. `migrate`، `doctor` و `up bot` را اجرا می‌کند.
7. در شکست، نسخهٔ قبلی را برمی‌گرداند.
8. در موفقیت، `current` را عوض می‌کند.

اولین انتشار روی volume خالی بدون بکاپ انجام می‌شود، چون داده‌ای وجود ندارد. از انتشار دوم به بعد، بکاپ ناموفق باعث توقف انتشار می‌شود.

## ۸. انتشار دستی اضطراری

اگر Actions در دسترس نیست:

```sh
ROOT=/opt/raaheroshan/mohasebe-bot
SHA=REPLACE_WITH_40_CHARACTER_COMMIT_SHA
test -d "$ROOT/releases/$SHA"
bash "$ROOT/releases/$SHA/deploy/scripts/release.sh" "$ROOT" "$SHA"
```

نسخه باید از قبل در `releases/<sha>` staged شده باشد. بعد از موفقیت:

```sh
RELEASE=$(readlink -f "$ROOT/current")
compose() { docker compose --project-name mohasebe --env-file "$ROOT/.env" -f "$RELEASE/compose.yaml" "$@"; }
compose ps
compose run --rm --no-deps bot get-me
compose exec -T bot python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8080/readyz').read().decode())"
```

سپس در بله `/start` را در یک حساب آزمایشی بزن.

## ۹. بررسی بعد از انتشار

- job در GitHub سبز است.
- `docker compose -p mohasebe ps` هر دو سرویس را healthy نشان می‌دهد.
- `/readyz` مقدار ۲۰۰ و `{"ready": true}` می‌دهد.
- `get-me` شناسهٔ درست را برمی‌گرداند.
- `/start` در بله پاسخ می‌دهد.
- `current` به SHA جدید اشاره می‌کند.
- `status` صف و heartbeatها را سالم نشان می‌دهد.
- سرویس‌های پروژه‌های دیگر تغییری نکرده‌اند.
- حجم RAM/disk در محدودهٔ قبل است.

```sh
ROOT=/opt/raaheroshan/mohasebe-bot
RELEASE=$(readlink -f "$ROOT/current")
compose() { docker compose --project-name mohasebe --env-file "$ROOT/.env" -f "$RELEASE/compose.yaml" "$@"; }
compose ps
compose logs --tail=100 bot
compose exec -T bot python -m app status
compose run --rm --no-deps bot doctor
readlink -f "$ROOT/current"
docker stats --no-stream
```

## ۱۰. بازگشت به نسخهٔ قبلی

```sh
ROOT=/opt/raaheroshan/mohasebe-bot
PREVIOUS=REPLACE_WITH_PREVIOUS_40_CHARACTER_SHA
bash "$ROOT/current/deploy/scripts/rollback.sh" "$ROOT" "$PREVIOUS"
```

- image قبلی باید هنوز وجود داشته باشد.
- rollback فقط bot را با image/release قبلی بالا می‌آورد؛ migration را برنمی‌گرداند.
- migration جدید باید با نسخهٔ قبلی سازگار باشد، وگرنه rollback امن نیست.
- بعد از rollback، `readyz` و `/start` را بررسی کن.

## ۱۱. پشتیبان و cron

نمونهٔ crontab در `deploy/monitoring/crontab.example`:

```cron
MAILTO=ops@example.invalid
20 2 * * * /bin/bash /opt/raaheroshan/mohasebe-bot/current/deploy/scripts/scheduled-backup.sh /opt/raaheroshan/mohasebe-bot daily
45 2 * * 0 /bin/bash /opt/raaheroshan/mohasebe-bot/current/deploy/scripts/scheduled-backup.sh /opt/raaheroshan/mohasebe-bot weekly
```

- `/opt/raaheroshan/mohasebe-bot` را با `DEPLOY_PATH` واقعی عوض کن.
- `MAILTO` را به یک آدرس واقعی یا سامانهٔ هشدار مستقل وصل کن.
- `scheduled-backup.sh` قفل `deploy.lock` را با `flock -w 900` می‌گیرد.
- بدون `BACKUP_REMOTE`، بکاپ فقط محلی است.

## ۱۲. پایش و هشدار

```sh
bash /opt/raaheroshan/mohasebe-bot/current/deploy/scripts/monitor.sh /opt/raaheroshan/mohasebe-bot
```

این اسکریپت `ps`، `status`، `uptime`، حافظه، دیسک، تازگی بکاپ روزانه و `readyz` را بررسی می‌کند. هشدار را از سامانه‌ای جدا از بازو بفرست. جزئیات در [پایش](MONITORING.md).

## ۱۳. توقف، حذف و نگهداری

### توقف موقت

```sh
compose stop bot
```

DB و volume حفظ می‌شوند.

### توقف کامل بدون حذف داده

```sh
compose down
```

### حذف کامل (فقط با تأیید صریح)

```sh
compose down -v
```

این کار volume `pgdata` را حذف می‌کند و همهٔ داده از بین می‌رود. قبل از آن بکاپ بگیر و مطمئن شو فقط پروژهٔ `mohasebe` هدف است.

### پاک‌سازی imageهای قدیمی

بدون `docker system prune` عمومی:

```sh
docker image ls 'mohasebe-bot:*'
# فقط تگ‌های قدیمی و غیرفعال را حذف کن.
docker image rm mohasebe-bot:<old-sha>
```

## ۱۴. عیب‌یابی

| نشانه | علت محتمل | اقدام |
| --- | --- | --- |
| job در `Queued` می‌ماند | runner آنلاین نیست | `sudo ./svc.sh status` و journalctl سرویس runner |
| `permission denied` روی `/var/run/docker.sock` | کاربر runner در گروه docker نیست | `usermod -aG docker` و restart سرویس |
| `Tracked local changes exist` | فایل tracked روی VPS دستی تغییر کرده | commit یا discard؛ `.env` و `backups/` tracked نیستند |
| build شکست می‌خورد | PyPI/mirror در دسترس نیست | `preflight.sh` و شبکه را بررسی کن |
| migration شکست می‌خورد | DB یا رمز | `doctor`، `DATABASE_URL` و `ALTER ROLE` را بررسی کن |
| `doctor` توکن را رد می‌کند | توکن باطل/اشتباه | [چرخش توکن](BALE_TOKEN_SETUP.md#چرخش-توکن) |
| `readyz` ۵۰۳ | heartbeat/DB | `status` و `logs` را ببین |
| بکاپ deploy متوقف می‌شود | age/مسیر/فضا | `BACKUP_AGE_RECIPIENT`، `BACKUP_DIR` و دیسک را بررسی کن |
| سرویس دیگری مختل شده | شبکه/منابع مشترک | فوراً متوقف کن و وضعیت قبل را مقایسه کن |

برای خطاهای دیتابیس: [راهنمای دیتابیس](DATABASE.md). برای خطاهای رایج برنامه: [فرمان‌های بهره‌برداری](RUNBOOK.md).

## ۱۵. کارهایی که هرگز در استقرار انجام نده

- `docker system prune` عمومی یا `docker volume prune`.
- `docker compose down -v` روی پروژهٔ مشترک بدون بررسی.
- تغییر Nginx/DNS/firewall یا restart Docker daemon بدون هماهنگی.
- حذف `pgdata` یا restore روی volume زنده بدون بکاپ ایمنی.
- چاپ `.env`، توکن یا رمز در log/Actions.
- اجرای migration جدید بدون سازگاری با نسخهٔ قبلی.
- استفاده از `latest` به‌جای SHA/digest.
