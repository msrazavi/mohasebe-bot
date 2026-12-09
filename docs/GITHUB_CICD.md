# GitHub Actions و CI/CD

## ۱. نمای کلی

دو workflow وجود دارد:

| workflow | اجرا روی | نقش |
| --- | --- | --- |
| `CI` | GitHub-hosted runner | formatter، lint، type، تست unit/integration، migration تکراری، Docker build، بررسی uid و audit بسته‌ها |
| `Deploy production` | self-hosted runner داخل VPS | sync checkout، stage release، build، بکاپ، migration، doctor، readiness و جابه‌جایی `current` |

`CI` بدون راز production اجرا می‌شود و از توکن ساختگی `0:MOCK_ONLY_NOT_USED_NETWORK` استفاده می‌کند.

## ۲. CI

فایل: `.github/workflows/ci.yaml`

رویدادها: `push` و `pull_request` روی همهٔ شاخه‌ها.

گام‌ها:

1. checkout با `persist-credentials: false`.
2. Python 3.12 و `uv 0.13.5`.
3. `uv sync --locked`.
4. `ruff format --check app tests`.
5. `ruff check app tests`.
6. `mypy app`.
7. `pytest -m 'not integration'` با گزارش JUnit.
8. `pytest -m integration` با سرویس PostgreSQL.
9. اجرای دوبارهٔ `python -m app migrate` برای بررسی idempotent بودن.
10. `docker build --tag mohasebe-bot:ci .`.
11. بررسی اینکه کاربر container برابر `10001` است.
12. `pip-audit` روی بسته‌های runtime قفل‌شده.
13. آپلود `*.junit.xml` به‌عنوان artifact.

سرویس PostgreSQL:

```yaml
image: docker-mirror.liara.ir/library/postgres:17-alpine@sha256:...
env:
  POSTGRES_PASSWORD: qa_db_password
ports: [5432:5432]
```

`TEST_DATABASE_URL` به همان سرویس اشاره می‌کند. هر تست schema موقت می‌سازد و آن را حذف می‌کند.

### اجرای محلی معادل CI

```sh
uv sync --locked
uv run --locked ruff format --check app tests
uv run --locked ruff check app tests
uv run --locked mypy app
uv run --locked python -m pytest -m 'not integration'
TEST_DATABASE_URL='postgresql://postgres:test_only@127.0.0.1:55432/postgres' \
  uv run --locked python -m pytest -m integration
DATABASE_URL='postgresql://postgres:test_only@127.0.0.1:55432/postgres' \
  uv run --locked python -m app migrate
uv run --locked python -m app migrate
docker build --tag mohasebe-bot:ci .
docker run --rm --entrypoint id mohasebe-bot:ci -u
```

## ۳. Deploy production

فایل: `.github/workflows/deploy.yaml`

رویدادها:

- پس از موفقیت `CI` روی `main` (`workflow_run`).
- اجرای دستی `workflow_dispatch` روی `main`.

شرط job:

```text
(workflow_dispatch && ref == refs/heads/main)
یا
(workflow_run && conclusion == success && event == push &&
 head_branch == main && head_repository == همین repository)
```

`concurrency.group = mohasebe-production` و `cancel-in-progress: false` است تا دو انتشار هم‌زمان رخ ندهد.

`DEPLOY_PATH` از repository variable خوانده می‌شود و پیش‌فرض آن:

```text
/opt/raaheroshan/mohasebe-bot
```

### گام ۱: Sync deploy checkout

روی runner محلی:

- بررسی می‌کند `DEPLOY_PATH` یک checkout با `compose.yaml` است.
- اگر فایل tracked تغییرکرده باشد، با پیام `Tracked local changes exist` متوقف می‌شود.
- `git fetch` و `reset --hard <sha>` انجام می‌شود.
- `.env` و `backups/` tracked نیستند و دست نمی‌خورند.

### گام ۲: Stage release و deploy

- `umask 022` برای خوانا بودن release.
- `git archive <sha> | tar -x -C releases/.incoming.XXXXXX`.
- انتقال به `releases/<sha>` و `chmod -R a+rX`.
- اجرای `deploy/scripts/release.sh` با `DEPLOY_PATH` و SHA.

### `release.sh` چه می‌کند؟

```text
قفل deploy.lock
  → ساخت image با تگ mohasebe-bot:<sha>
  → بالا آوردن db
  → بررسی وجود schema_versions
  → بکاپ deploy (اگر داده باشد)
  → توقف bot
  → migrate
  → doctor
  → up bot با readiness
  → در شکست: rollback به release قبلی
  → در موفقیت: current → release جدید
```

- migration با نقش برنامه و روی DB همین پروژه اجرا می‌شود.
- `doctor` قبل از بالا آمدن نسخهٔ جدید اجرا می‌شود.
- readiness با `--wait --wait-timeout 150` بررسی می‌شود.
- اگر migration/doctor/readiness شکست بخورد، bot قبلی برمی‌گردد.

### گام ۳: گزارش شکست

در صورت `failure()`:

- `docker compose ls --all`
- `ps -a` پروژه
- ۸۰ خط آخر لاگ bot

این اطلاعات در log Actions برای عیب‌یابی نمایش داده می‌شود.

## ۴. نصب runner روی VPS

1. در GitHub: `Settings → Actions → Runners → New self-hosted runner`.
2. سیستم `Linux` و معماری سرور (`x64` در بیشتر موارد).
3. دستور `curl`/`tar` و توکن ثبت را از همان صفحه بردار. توکن حدود یک ساعت اعتبار دارد.
4. با کاربری که مالک مسیر deploy است:

```sh
mkdir -p ~/actions-runner-mohasebe && cd ~/actions-runner-mohasebe
# دستور دانلود و extract را از صفحهٔ GitHub بردار
./config.sh --url https://github.com/msrazavi/mohasebe-bot \
  --token <RUNNER_TOKEN_FROM_GITHUB> \
  --name mohasebe-vps --labels mohasebe --unattended --replace
sudo ./svc.sh install
sudo ./svc.sh start
sudo ./svc.sh status
```

- این runner باید مستقل از runner پروژه‌های دیگر باشد: پوشه، سرویس و نام جدا.
- workflow با `runs-on: self-hosted` هر runner متصل به همین repository را می‌پذیرد؛ label `mohasebe` فقط برای شناسایی است.
- وضعیت در GitHub باید `Idle` و سبز باشد.

### دسترسی‌ها

کاربر سرویس runner:

```sh
ps -o user= -C Runner.Listener
```

با همان کاربر:

```sh
sudo chown -R RUNNER_USER:RUNNER_USER /opt/raaheroshan/mohasebe-bot
chmod 600 /opt/raaheroshan/mohasebe-bot/.env
sudo usermod -aG docker RUNNER_USER
sudo systemctl restart actions.runner.msrazavi-mohasebe-bot.mohasebe-vps.service
```

- `age`، `flock`، `git` و `docker compose` باید نصب باشند.
- دسترسی Docker معادل دسترسی مدیریتی روی میزبان است؛ کاربر runner را محدود و اختصاصی نگه دار.
- `preflight.sh` را با کاربر runner و بدون چاپ راز اجرا کن.

## ۵. تنظیم GitHub

فقط یک متغیر اختیاری:

```text
Settings → Secrets and variables → Actions → Variables → New repository variable
Name: DEPLOY_PATH
Value: /opt/raaheroshan/mohasebe-bot
```

اگر مسیر پیش‌فرض است، نیازی به آن نیست.

هیچ secret ای برای deploy لازم نیست:

- توکن بله در `.env` روی VPS است.
- رمزهای DB در `.env` روی VPS هستند.
- کلید age خصوصی روی VPS نیست.

## ۶. اولین اجرا

1. CI را روی PR ببین و سبز کن.
2. `Actions → Deploy production → Run workflow` روی `main` را بزن، یا commit به `main` push کن.
3. job باید روی runner داخل VPS اجرا شود.
4. log باید build، backup (در انتشارهای بعدی)، migrate، doctor و readiness را نشان دهد.
5. بعد از سبز شدن: `compose ps`، `status`، `get-me` و `/start` را بررسی کن.

## ۷. بازگشت نسخه

workflow جدا برای rollback وجود ندارد. روی VPS:

```sh
ROOT=/opt/raaheroshan/mohasebe-bot
PREVIOUS=REPLACE_WITH_PREVIOUS_40_CHARACTER_SHA
bash "$ROOT/current/deploy/scripts/rollback.sh" "$ROOT" "$PREVIOUS"
```

- `rollback.sh` قفل می‌گیرد، وجود image قبلی را بررسی می‌کند، bot را با release قبلی بالا می‌آورد و `current` را عوض می‌کند.
- migration به عقب برنمی‌گردد.
- بعد از rollback، `readyz` و `/start` را بررسی کن.

## ۸. چرخش راز

- **توکن بله:** [راهنمای توکن](BALE_TOKEN_SETUP.md#چرخش-توکن).
- **رمز DB:** [راهنمای دیتابیس](DATABASE.md#change-passwords).
- **کلید age:** [پشتیبان و بازیابی](BACKUP_RESTORE.md).
- هیچ کلید SSH مخصوص Actions وجود ندارد؛ روش قدیمی SSH حذف شده است.

اگر هنوز secretهای قدیمی در GitHub داری (`VPS_HOST`، `VPS_USER`، `VPS_SSH_PRIVATE_KEY`، `VPS_KNOWN_HOSTS`، `DEPLOY_PATH` secret)، آن‌ها را از `Settings → Secrets and variables → Actions` و `Settings → Environments` حذف کن. Environment `production` دیگر لازم نیست.

## ۹. عیب‌یابی

| نشانه | بررسی |
| --- | --- |
| job در `Queued` | runner آنلاین نیست: `sudo ./svc.sh status`، journalctl سرویس |
| `permission denied` روی docker socket | کاربر runner در گروه `docker` نیست؛ `usermod -aG docker` و restart |
| `DEPLOY_PATH is not a checkout` | مسیر یا `.git`/`compose.yaml` اشتباه است |
| `Tracked local changes exist` | فایل tracked روی VPS دستی تغییر کرده؛ commit یا discard کن |
| build شکست | دسترسی PyPI/mirror؛ `preflight.sh` |
| backup شکست | `BACKUP_AGE_RECIPIENT`، `BACKUP_DIR`، فضای دیسک، rclone |
| migrate شکست | `doctor`، رمز DB، migration ناسازگار |
| readiness شکست | `compose logs bot`، `/readyz`، heartbeatها |
| rollback شکست | image قبلی موجود نیست یا release ناقص است |

## ۱۰. امنیت runner

- runner self-hosted کد repository را روی میزبان اجرا می‌کند؛ فقط به repository مورد اعتماد وصل کن.
- `pull_request` از forkها نباید به runner دسترسی پیدا کند؛ workflow فعلی deploy فقط روی `main` و پس از CI موفق اجرا می‌شود.
- branch protection روی `main` را فعال کن و حداقل یک بازبینی بخواه.
- توکن runner را در جای امن نگه دار و پس از نصب، سرویس را با کاربر اختصاصی اجرا کن.
- دسترسی Docker را به کاربر runner محدود کن؛ این دسترسی معادل root است.
- لاگ Actions را برای راز بررسی کن؛ برنامه توکن را چاپ نمی‌کند، اما `docker compose config` یا دستور دستی می‌تواند لو بدهد.

## ۱۱. محدودیت‌ها

- deploy واقعی در این محیط اجرا نشده است.
- workflow فعلی فقط `runs-on: self-hosted` است و به label خاصی مقید نیست؛ اگر چند runner به repository وصل باشند، هر کدام می‌تواند job را بگیرد.
- rollback خودکار schema وجود ندارد.
- backup پیش از deploy فقط اگر `schema_versions` وجود داشته باشد اجرا می‌شود.
- CI به شبکهٔ GitHub و mirror/PyPI نیاز دارد.
