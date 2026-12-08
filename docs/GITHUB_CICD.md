# GitHub Actions

دو workflow وجود دارد. `CI` روی ماشین GitHub اجرا می‌شود و بدون راز تولید، lockfile، format، lint، type، تست PostgreSQL، migration تکراری، ساخت image و audit بسته‌های قفل‌شده را می‌سنجد. `Deploy production` روی یک runner از نوع self-hosted که داخل همان VPS نصب شده اجرا می‌شود. این runner خودش از داخل سرور به GitHub وصل می‌شود، پس هیچ اتصال ورودی SSH و هیچ راز کلیدی لازم نیست و خطای `port 22 timeout` از سمت GitHub دیگر رخ نمی‌دهد.

مسیر انتشار: `push main → CI → Deploy production (runner روی VPS) → sync checkout → stage release → build → DB check → backup (اگر داده باشد) → migrate → doctor → readiness → current`.

## ۱. نصب runner روی VPS

در GitHub برو به `Settings → Actions → Runners → New self-hosted runner`، سیستم را `Linux` و معماری را مطابق سرور (`x64` در بیشتر موارد) انتخاب کن. همان صفحه دستور `curl` دانلود نسخهٔ به‌روز و توکن ثبت را نشان می‌دهد؛ همان‌ها را عیناً استفاده کن. توکن ثبت فقط حدود یک ساعت اعتبار دارد و اگر منقضی شد از همان صفحه دوباره بگیر.

روی VPS، با کاربری که مالک `/opt/raaheroshan/mohasebe-bot` است و به docker دسترسی دارد:

```sh
mkdir -p ~/actions-runner-mohasebe && cd ~/actions-runner-mohasebe
# دستور curl و tar را از همان صفحهٔ New self-hosted runner بردار، سپس:
./config.sh --url https://github.com/msrazavi/mohasebe-bot \
  --token <RUNNER_TOKEN_FROM_GITHUB> \
  --name mohasebe-vps --labels mohasebe --unattended --replace
sudo ./svc.sh install
sudo ./svc.sh start
sudo ./svc.sh status
```

این runner دوم و مستقل از runner پروژهٔ دیگر است: پوشهٔ جدا، سرویس جدا، و فقط به repository همین پروژه وصل می‌شود. به پوشه و سرویس runner پروژهٔ دیگر دست نزن. برچسب `mohasebe` فقط برای شناسایی در رابط GitHub است؛ workflow با `runs-on: self-hosted` هر runner متصل به همین repository را می‌پذیرد.

بعد از ثبت، در همان صفحه باید وضعیت runner سبز و `Idle` باشد.

## ۲. دسترسی‌ها روی VPS

کاربر سرویس runner را پیدا کن:

```sh
ps -o user= -C Runner.Listener
```

سپس با همان کاربر (نامش را جایگزین کن) مطمئن شو مسیر انتشار قابل نوشتن است و docker بدون sudo کار می‌کند:

```sh
sudo chown -R RUNNER_USER:RUNNER_USER /opt/raaheroshan/mohasebe-bot
chmod 600 /opt/raaheroshan/mohasebe-bot/.env
sudo usermod -aG docker RUNNER_USER
sudo systemctl restart actions.runner.msrazavi-mohasebe-bot.mohasebe-vps.service
```

`age`، `flock`، `git` و `docker compose` باید نصب باشند. با دستور زیر آمادگی را بدون چاپ راز بسنج (با کاربر runner):

```sh
bash /opt/raaheroshan/mohasebe-bot/deploy/scripts/preflight.sh /opt/raaheroshan/mohasebe-bot
```

## ۳. تنظیم GitHub

فقط یک متغیر اختیاری لازم است: `Settings → Secrets and variables → Actions → Variables → New repository variable` با نام `DEPLOY_PATH` و مقدار مسیر مطلق کلون. اگر مسیر `/opt/raaheroshan/mohasebe-bot` است، حتی همین هم لازم نیست چون پیش‌فرض workflow همان است.

هیچ secret ای برای deploy لازم نیست. توکن بله و رمزهای DB فقط در `.env` روی VPS می‌مانند.

## ۴. پاک‌سازی روش قدیمی SSH

روش قبلی به این رازها نیاز داشت و دیگر هیچ‌کدام استفاده نمی‌شوند: `VPS_HOST`، `VPS_USER`، `VPS_SSH_PRIVATE_KEY`، `VPS_KNOWN_HOSTS` و راز `DEPLOY_PATH`. در `Settings → Environments → production` (و در صورت وجود، `Settings → Secrets and variables → Actions → Secrets`) همه را حذف کن. خود Environment دیگر لازم نیست و می‌توانی پاکش کنی.

کلید SSH مخصوص همین پروژه هم بی‌مصرف شده است. اول اثر انگشت را روی ویندوز بگیر و نگه دار، بعد پاک کن:

```powershell
ssh-keygen -lf $env:USERPROFILE\.ssh\mohasebe_actions.pub
Remove-Item $env:USERPROFILE\.ssh\mohasebe_actions, $env:USERPROFILE\.ssh\mohasebe_actions.pub -Force
Remove-Item .\mohasebe_known_hosts -Force -ErrorAction SilentlyContinue
```

روی VPS، همان خط را از `authorized_keys` بردار. ابتدا نسخهٔ پشتیبان بگیر و نشست فعلی SSH را نبند تا مطمئن شوی قفل نشده‌ای:

```sh
cp ~/.ssh/authorized_keys ~/.ssh/authorized_keys.bak
ssh-keygen -lf ~/.ssh/authorized_keys
sed -i '<LINE_NUMBER>d' ~/.ssh/authorized_keys
```

اگر شمارهٔ خط مطمئن نیست، با محتوای کلید عمومی حذف کن:

```sh
grep -vF "$(cat mohasebe_actions.pub)" ~/.ssh/authorized_keys > /tmp/ak && mv /tmp/ak ~/.ssh/authorized_keys
chmod 600 ~/.ssh/authorized_keys
```

کلیدهای `raaheroshan_actions` و `hefzbot_deploy_key` به این پروژه مربوط نیستند. `hefzbot_deploy_key` هنوز توسط deploy مبتنی بر SSH همان پروژه استفاده می‌شود؛ فقط اگر پروژه‌ای کاملاً به runner مهاجرت کرده و مطمئنی دیگر SSH لازم ندارد، کلیدش را با همین روش حذف کن.

## ۵. اجرا و عیب‌یابی

اولین انتشار را با `Actions → Deploy production → Run workflow` روی شاخهٔ `main` بزن، یا یک commit به `main` پوش کن. job باید روی runner داخل VPS اجرا شود و log ساخت، پشتیبان، migration، `doctor` و readiness را نشان دهد.

اگر job در حالت `Queued` ماند، runner آنلاین نیست یا سرویسش بالا نیامده است: `sudo ./svc.sh status` و `journalctl -u actions.runner.msrazavi-mohasebe-bot.mohasebe-vps.service -n 50`. اگر `permission denied` روی `/var/run/docker.sock` دیدی، کاربر runner در گروه `docker` نیست. اگر خطای نوشتن در `releases` دیدی، مالکیت `/opt/raaheroshan/mohasebe-bot` برای کاربر runner درست نیست. اگر job با پیام «Tracked local changes exist» متوقف شد، یعنی روی VPS فایل‌های نسخه‌بندی‌شده دستی تغییر کرده‌اند و باید commit یا discard شوند؛ `.env` و `backups/` tracked نیستند و دست نمی‌خورند.

CI اول را در PR ببین. برای چرخش راز، دیگر کلید SSH وجود ندارد؛ فقط `.env` روی VPS و توکن بله را عوض کن. [بازگشت نسخه](RUNBOOK.md) به image قبلی و migration سازگار با آن نیاز دارد.
