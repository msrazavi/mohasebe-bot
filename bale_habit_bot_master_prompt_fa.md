# مسترپرامپت اجرایی پروژه «بازوی بله» — سامانه عادت‌سازی شخصی و گروهی

> **یادداشت وضعیت:** این فایل، مشخصات و مسترپرامپت اولیهٔ پروژه است و به‌عنوان سند تاریخی/الزامات نگهداری می‌شود. رفتار واقعی پیاده‌شده، تنظیمات و وضعیت پذیرش در `README.md` و پوشهٔ `docs/` ثبت شده است؛ در صورت اختلاف، کد و مستندات به‌روز مرجع‌اند.

این سند را کامل به ایجنت کدنویس بده. ایجنت باید روی مخزن واقعی کار کند، کد و فایل‌ها را ایجاد/ویرایش کند، تست اجرا کند و در پایان وضعیت واقعی را گزارش دهد؛ صرفاً پیشنهاد یا شبه‌کد تحویل ندهد.

## ۰. مأموریت

یک ربات فارسی در پیام‌رسان بله بساز برای ثبت، پیگیری و تحلیل عادت‌های شخصی و گروهی. تمرکز اولیه بر عادت‌های معنوی و مذهبی است، اما مدل داده و معماری باید برای حوزه‌های دیگر عادت‌سازی قابل توسعه باشد.

خروجی این مرحله: اسکلت کامل و قابل استفاده محصول، اتصال واقعی به API بله، دیتابیس پایدار، موتور زمان‌بندی، Docker، استقرار VPS در صورت وجود دسترسی، GitHub Actions CI/CD، تست، امنیت، backup، monitoring و مستندات عملیاتی.

برای تصمیم‌های کم‌ریسک سؤال نپرس؛ بهترین گزینه ساده را انتخاب و در ADR ثبت کن. فقط برای credential، خرید/پرداخت، تغییرات پرریسک زیرساخت، حذف داده یا اقدامی که نیازمند تأیید مالک است توقف کن. هیچ دسترسی یا موفقیتی را جعل نکن.

## ۱. مرجع رسمی بله — اجباری

مرجع لازم‌الاتباع: https://docs.bale.ai/

پیش از کدنویسی اتصال، مستندات رسمی را بخوان و حداقل این موارد را بررسی کن:
- ساخت بازو و token
- ساختار HTTP request/response و خطاها
- getMe، sendMessage
- getUpdates، setWebhook، deleteWebhook، getWebhookInfo
- Update، Message، User، Chat
- ReplyKeyboardMarkup، InlineKeyboardMarkup، CallbackQuery، answerCallbackQuery
- editMessageText، editMessageReplyMarkup
- setMyCommands
- محدودیت‌ها، ResponseParameters و متدهای مدیریت چت/لینک دعوت در صورت نیاز

در `docs/BALE_API_COMPATIBILITY.md` برای هر قابلیت استفاده‌شده، متد، پارامتر، ورودی/خروجی، محدودیت و لینک مستند رسمی را ثبت کن. تاریخ بررسی مستندات را بنویس. مستندات رسمی بر کتابخانه‌ها و مثال‌های ثالث مقدم‌اند. سازگاری تلگرام را فرض نکن. هر قابلیت نامطمئن را UNVERIFIED علامت بزن و تا تست واقعی آن را قطعی معرفی نکن.

نکات فنی:
- API روی HTTPS و با پاسخ JSON دارای `ok` و در صورت موفقیت `result` کار می‌کند؛ خطاها می‌توانند `description`، `error_code` و `parameters` داشته باشند.
- شناسه کاربر بله ممکن است بیش از ۳۲ بیت باشد؛ از BIGINT یا معادل امن استفاده کن.
- Updateها ممکن است تکراری یا خارج از ترتیب برسند؛ پردازش idempotent باشد.
- callback query را سریع acknowledge کن.
- callback data کوتاه، versioned و فاقد اطلاعات محرمانه باشد.
- توکن در path درخواست API قرار می‌گیرد؛ logger/APM باید URL را redact کند تا token افشا نشود.
- timeout، retry محدود و exponential backoff داشته باش. خطاهای قطعی مانند token نامعتبر را بی‌نهایت retry نکن.
- UTF-8 را رعایت کن.
- محدودیت نرخ ارسال و پاسخ‌های خطا را رعایت کن.

### دریافت Update
پس از بررسی شرایط واقعی یکی را انتخاب کن:
- ترجیح production: Webhook با HTTPS و دامنه/TLS آماده، اگر رفتار و پورت‌ها مطابق مستندات تست شد.
- جایگزین: Long polling با getUpdates.
- این دو روش هرگز هم‌زمان فعال نباشند.
- روش انتخابی در config و مستندات مشخص شود.
- Webhook: endpoint اختصاصی، اعتبارسنجی payload، ثبت پایدار و سریع Update و پردازش async؛ duplicate update_id بی‌اثر شود. secret/path امن فقط در صورت سازگاری مستند و قابل آزمون.
- Polling: فقط یک poller فعال، offset پایدار و درست، جلوگیری از حذف ناخواسته Updateها.
- برای downtime، پیام‌های قدیمی را پشت سر هم نفرست؛ catch-up policy بخش یادآوری را اجرا کن.

## ۲. تصمیم‌های قطعی محصول

### مخاطب و لحن
مخاطب اولیه افراد علاقه‌مند به عادت‌های معنوی و مذهبی هستند؛ محصول در آینده باید عمومی شود. لحن فارسی، محترمانه، گرم، مثبت و غیرقضاوتی باشد. هدف ایجاد استمرار و خودآگاهی است، نه شرمندگی یا رقابت ناسالم.

### انواع عادت
1. بله/خیر: «امروز قرآن خواندم؟»
2. عددی/مقداری: تعداد صفحات، آیات یا دفعات
3. زمان‌محور: مدت ذکر یا مطالعه

نوع عددی و زمان‌محور می‌توانند مدل measurement مشترک داشته باشند: مقدار هدف، مقدار واقعی، واحد و نوع اندازه‌گیری. مقدار واقعی هنگام ثبت اختیاری باشد. نوع چک‌لیستی مستقل در MVP نساز.

### تناوب
روزانه، هفتگی و ماهانه. امکان انتخاب روزهای فعال برای هفتگی/ماهانه. مدل برای توسعه آتی تعداد دفعات در هفته/ماه قابل گسترش باشد، اما فعلاً پیچیده‌سازی نکن. timezone برای هر کاربر مستقل باشد؛ زمان‌ها در DB به UTC ذخیره شوند و موعدها با timezone کاربر محاسبه شوند.

### وضعیت عملکرد
- `completed`: انجام شد
- `not_done`: انجام ندادم، فقط با انتخاب صریح کاربر
- `unanswered`: بی‌پاسخ
- `not_scheduled`: موعد این عادت نبوده؛ ترجیحاً وضعیت محاسباتی، نه رکورد عدم انجام

قانون حیاتی: پایان مهلت و عدم پاسخ هرگز به معنی not_done نیست. وضعیت unanswered مستقل بماند. وضعیت استراحت/تعطیل را در آینده در نظر بگیر، اما با not_done یا unanswered یکی نکن.

### یادآوری
- یادآوری اولیه در زمان انتخابی هر عادت.
- در صورت عدم پاسخ حداکثر سه یادآوری مجدد تا پایان مهلت.
- با پاسخ کاربر، reminderهای بعدی همان occurrence لغو شوند.
- مهلت برای هر عادت قابل تنظیم و حالت بدون مهلت نیز پشتیبانی شود.
- در حالت بدون مهلت، پیش‌فرض فقط یادآوری اولیه باشد تا پیام تکراری بی‌پایان تولید نشود؛ پیگیری بیشتر فقط با تنظیم صریح.
- پایان مهلت وضعیت را به not_done تغییر ندهد.
- پس از downtime، jobهای منقضی را missed ثبت کن و فقط jobهای هنوز معتبر را اجرا کن؛ موج یادآوری انباشته نفرست.
- jobها idempotent باشند.

### اصلاح سوابق
کاربر بتواند سوابق گذشته خودش را اصلاح کند. تاریخچه قبلی حذف نشود. audit شامل مقدار قبلی/جدید، زمان، actor و دلیل اختیاری باشد. آمار و streak بعد از اصلاح درست rebuild/invalidate شوند. هیچ کاربری و حتی مدیر گروه حق اصلاح عملکرد دیگران را ندارد.

### گروه‌ها
هر دو نوع:
1. گروه همراهی مستمر، بدون پایان الزامی.
2. چالش گروهی با تاریخ شروع/پایان و هدف یا معیار مشخص.

هر دو از موتور مشترک عادت، occurrence و ثبت عملکرد استفاده کنند. گروه شامل نام، توضیح، مدیر، اعضا/نقش‌ها، عادت مشترک، تنظیمات، وضعیت فعال/بایگانی و تاریخچه مدیریتی باشد. چالش شروع/پایان و معیار موفقیت داشته باشد.

### دعوت و عضویت
هر سه روش در طراحی لحاظ شود:
1. لینک دعوت اختصاصی
2. کد عضویت
3. دعوت مستقیم از طریق بله، فقط اگر API رسمی واقعاً پشتیبانی کند.

عضویت همیشه نیازمند تأیید مدیر است؛ دعوت مستقیم هم تأیید را دور نمی‌زند. درخواست‌ها pending و قابل approve/reject باشند. لینک و کد قابل لغو/تعویض، دارای تاریخ انقضا و سقف استفاده باشند. عضویت بر اساس شناسه پایدار بله باشد، نه username. پیش از درخواست عضویت، شفافیت کامل اطلاعات عملکرد برای همه اعضا اعلام و رضایت آگاهانه گرفته شود. اگر دعوت مستقیم به DM توسط API پشتیبانی نشد، از deep-link/code داخل ربات استفاده کن و آن را دعوت مستقیم واقعی API معرفی نکن.

### شفافیت گروه
تمام اعضا عملکرد روزانه یکدیگر، وضعیت، مقدار، streak و تاریخچه را می‌بینند. شرایط نمایش برای همه یکسان است و تنظیم مخفی‌سازی فردی در MVP وجود ندارد. این موضوع قبل از عضویت اعلام شود. هر عضو فقط سوابق خودش را اصلاح می‌کند. مدیر فقط اختیارات مدیریتی دارد و عملکرد اعضا را ویرایش نمی‌کند.

## ۳. دامنه MVP

### شروع و منوی اصلی
- /start، معرفی کوتاه، پذیرش قوانین/حریم خصوصی، ثبت timezone و منوی فارسی.
- منو: امروز من، عادت‌های من، افزودن عادت، گروه‌های من، گزارش عملکرد، تنظیمات و راهنما.
- امکان خانه، بازگشت و لغو در تمام flowها.
- از دکمه‌های واقعی و مستندشده بله استفاده کن.

### داشبورد امروز
نمایش عادت‌های موعددار، انجام‌شده، منتظر پاسخ، بی‌پاسخ‌های مرتبط، درصد تکمیل با مخرج روشن و streak با تعریف مستند. ثبت با کمترین کلیک:
- بله/خیر: انجام شد / انجام ندادم
- عددی/زمانی: ورود مقدار واقعی
- اصلاح ثبت

### مدیریت عادت
ایجاد، ویرایش، pause، archive و حذف منطقی؛ عنوان، توضیح، نوع، هدف، واحد، تناوب، روزهای فعال، ساعت یادآوری، مهلت و پیگیری. تاریخچه و جزئیات قابل مشاهده باشد. داده دارای تاریخچه را فیزیکی حذف نکن.

### گروه‌ها
ایجاد گروه مستمر و چالش، عادت مشترک، لینک/کد دعوت در حد API واقعی، درخواست عضویت، تأیید/رد، اعضا و نقش‌ها، خروج، حذف عضو، انتقال مدیر، بایگانی، عملکرد اعضا و گزارش. چالش گزارش پایان داشته باشد. امکانات مدیریتی را در MVP حداقلی اما امن بساز.

### گزارش‌ها
گزارش روزانه/هفتگی/ماهانه فردی و گروهی، درصد انجام، تعداد موعدها، انجام‌شده، انجام‌نشده و بی‌پاسخ، streak جاری و بهترین streak. تعریف streak و درصد را در `docs/PRODUCT_RULES.md` ثبت کن. not_scheduled نباید streak را بشکند. unanswered را عدم انجام قطعی جا نزن.

قابلیت‌های آینده: badge، achievement، واکنش، grace days، heatmap پیشرفته، تحلیل ساعت، رتبه‌بندی، Mini App، پنل وب و کانال‌های دیگر. فعلاً فقط در طراحی توسعه‌پذیری‌شان را حفظ کن.

## ۴. UX مکالمه‌ای
- هر پیام یک هدف روشن.
- گزینه‌های اصلی با دکمه، نه حفظ دستور.
- خانه/بازگشت/لغو.
- ورودی نامعتبر با مثال کوتاه اصلاح شود.
- پس از هر عملیات نتیجه روشن باشد.
- پیام تکراری/کلیک چندباره باعث ثبت تکراری نشود.
- Conversation state در ذخیره‌ساز پایدار باشد، نه فقط RAM.
- flowها/state machine ساده و تست‌پذیر باشند.
- callback قدیمی/منقضی پیام قابل فهم بدهد.
- متن‌ها از منطق کد جدا باشند.
- فارسی، نیم‌فاصله، اعداد و تاریخ‌ها بررسی شوند.

لحن مطلوب: «ثبت شد؛ ممنون که پیگیری کردی 🌱»، «هنوز پاسخی ثبت نشده؛ اگر مایل باشی می‌توانی همین حالا وضعیت را مشخص کنی.»
لحن ممنوع: «چرا انجام ندادی؟»، «شکست خوردی»، «زنجیره‌ات خراب شد!»

## ۵. معماری و مدل داده

معماری: **Modular Monolith** با مرزبندی واقعی؛ نه monolith درهم‌ریخته و نه microservice غیرضروری.

لایه‌ها:
1. Domain: قوانین عادت، occurrence، عضویت، وضعیت، streak و گزارش؛ بدون وابستگی به Bale/HTTP.
2. Application: use caseها و orchestration.
3. Infrastructure: DB، queue/scheduler، Bale API client، logging.
4. Transport: دریافت Update، تبدیل به command/query و پاسخ.

ماژول‌ها: users، habits، schedules، occurrences، entries/history، reminders، groups، memberships، invitations، challenges، reports، bot/conversation، notifications، platform/bale، operations.

مدل مفهومی حداقل:
- User: internal id، bale_user_id BIGINT، username اختیاری، display name، timezone، locale، status
- UserPreference
- Habit: owner، title، description، type، measurement config، status
- HabitSchedule: frequency، weekdays/month days، active_from/until
- HabitReminderPolicy: initial time، deadline، max followups پیش‌فرض ۳، interval/rules
- HabitOccurrence: habit/user/period، due/deadline، status، idempotency key
- HabitEntry: مقدار، واحد، ثبت‌کننده و زمان
- HabitEntryRevision/AuditEvent
- Group: ongoing/challenge، owner، title، description، status
- GroupHabit
- GroupMembership: role/status/joined/left
- MembershipRequest
- Invitation: token/code hash، expiry، usage limit، revoked_at
- Challenge: starts/ends/criteria
- ReminderJob/Outbox: type، run_at، status، attempts، dedupe key
- IncomingUpdate: unique update_id، payload حداقلی، processing status
- ConversationState: user، flow، step، context، expires_at
- AuditLog

قیود:
- unique update_id
- unique occurrence برای عادت/کاربر/بازه
- unique membership فعال برای کاربر/گروه
- FK و index مناسب
- تراکنش برای ثبت عملکرد و لغو reminderها
- جلوگیری از race condition
- حذف cascade تاریخچه ممنوع
- عملیات حساس audit شوند

گزارش‌ها از داده canonical محاسبه شوند. اگر aggregate/materialized stats ساختی، راه rebuild و reconcile داشته باش.

## ۶. زمان‌بندی و صف
- Scheduler بر اساس timezone و schedule occurrence بسازد.
- DB timestamps به UTC.
- DST و تغییر timezone تست شوند.
- هر reminder dedupe key پایدار داشته باشد.
- از Outbox یا راهکار پایدار معادل استفاده کن.
- workerها job را با lock/claim اتمیک بگیرند.
- وضعیت job: pending, processing, sent, failed, cancelled, missed.
- retry محدود، exponential backoff و بررسی خطاهای rate-limit.
- بعد از پاسخ کاربر reminderهای همان occurrence لغو شوند.
- تست زمانی با clock قابل تزریق انجام شود.

## ۷. انتخاب فناوری
پس از بررسی محیط و VPS، stack بالغ، ساده و قابل نگهداری انتخاب و در `docs/ARCHITECTURE_DECISIONS.md` مستند کن.

ترجیحات:
- PostgreSQL
- Docker و Docker Compose
- backend مناسب async HTTP، scheduler/worker، migration و testing
- dependencyهای کم و شناخته‌شده، نسخه‌های pin شده
- Modular Monolith
- از Kubernetes، Kafka، microservices و ابزارهای سنگین بدون نیاز واقعی پرهیز کن.
- صف PostgreSQL-backed/outbox برای MVP قابل قبول است؛ Redis فقط با دلیل روشن.
- UI وب در MVP الزامی نیست.
- اگر پنل admin آماده با هزینه کم وجود دارد، امنیتش را کامل کن؛ وگرنه CLI امن و مستند کافی است.

## ۸. VPS
اگر VPS موجود است، آن را بررسی کن و بی‌دلیل سرور جدید نساز. اگر نیست، مشخصات موردنیاز و گزینه‌ها را پیشنهاد بده و برای خرید/ساخت توقف کن.

معیار VPS:
- latency، پایداری و packet loss تا `tapi.bale.ai`
- پایداری شبکه، webhook HTTPS و پورت‌های مجاز رسمی
- کیفیت دیتاسنتر/SLA
- CPU/RAM/SSD
- snapshot/backup
- firewall و SSH
- محدودیت جغرافیایی/پرداختی/قانونی
- دسترسی GitHub Actions

قبل از انتخاب، تست واقعی شبکه انجام بده؛ تبلیغ فروشنده کافی نیست. ظرفیت را بدون benchmark تضمین نکن. اگر دسترسی به چند منطقه وجود دارد، مقایسه اندازه‌گیری‌شده انجام بده.

## ۹. ساختار و کیفیت کد
ساختار را با stack تطبیق بده؛ مرزهای مفهومی واضح باشند. نمونه:
```text
app/domain/
app/application/
app/infrastructure/{persistence,scheduler,bale}/
app/transport/bale/
app/workers/
migrations/
tests/{unit,integration,contract}/
deploy/{docker,nginx,scripts,monitoring}/
docs/
.github/workflows/
Dockerfile
compose.yaml
.env.example
README.md
```

الزامات:
- formatter، linter، type checking
- unit/integration/contract tests
- migration نسخه‌بندی‌شده
- config از environment
- structured logging و correlation/update id
- عدم نشت stack trace/secret به کاربر
- graceful shutdown
- health/readiness
- container non-root و image کوچک
- migration کنترل‌شده، نه هم‌زمان توسط چند replica
- abstraction فقط در صورت ارزش واقعی
- کد خوانا و قابل فهم برای reviewer

## ۱۰. امنیت
- token فقط در secret/environment؛ `.env` در gitignore.
- `.env.example` فقط placeholder.
- هیچ secret در Git history، logs، image layer یا artifact.
- SSH key و deploy user کم‌دسترسی؛ مراقب lockout.
- firewall فقط پورت‌های لازم.
- TLS معتبر.
- DB و Redis به اینترنت expose نشوند.
- webhook validation، request size/rate limit، duplicate protection.
- کنترل دسترسی سمت سرور و جلوگیری از IDOR.
- کد دعوت با entropy کافی و ذخیره hash.
- rate limit برای عملیات حساس و جلوگیری از brute force.
- audit log تغییر نقش، عضویت و اصلاح.
- backup رمزگذاری‌شده و دسترسی محدود.
- dependency/image scanning در CI در حد ابزار موجود.
- کمینه‌سازی داده شخصی و مستندسازی retention/deletion.
- threat model در `docs/SECURITY.md`.

## ۱۱. Docker و Production
Docker Compose فقط سرویس‌های لازم را اجرا کند:
- bot/application
- worker/scheduler در صورت نیاز process مستقل
- PostgreSQL
- reverse proxy در صورت webhook/TLS
- Redis فقط در صورت ضرورت

الزامات:
- healthcheck، restart policy، named volumes، شبکه داخلی
- عدم expose دیتابیس
- log rotation و resource limits در صورت امکان
- Dockerfile چندمرحله‌ای و non-root
- config توسعه و production جدا
- migration، backup و restore command مشخص
- image tag immutable/commit SHA در production

استقرار:
1. بررسی OS و منابع VPS
2. hardening پایه بدون ریسک lockout
3. نصب Docker معتبر
4. کاربر deploy و SSH key
5. ساخت مسیر deploy با permission مناسب
6. secrets خارج از repo
7. DNS/TLS در صورت وجود دامنه
8. اجرای سرویس‌ها
9. migration کنترل‌شده
10. health check و اتصال واقعی بله
11. reboot/restart test
12. ثبت rollback

بدون تأیید، VPS/دامنه نخر، DNS را تغییر نده، SSH/firewall پرریسک را تغییر نده و داده production را حذف نکن.

## ۱۲. GitHub CI/CD
GitHub Actions:
CI در PR/push:
1. checkout
2. setup runtime/cache
3. install از lockfile
4. formatter
5. lint
6. type check
7. unit tests
8. integration tests با PostgreSQL service
9. migration check
10. Docker build
11. security/dependency scan در صورت دسترس
12. گزارش تست

CI بدون secret production اجرا شود و از mock token استفاده کند.

CD:
- فقط branch محافظت‌شده یا release tag
- GitHub Environment/approval در صورت امکان
- secrets: VPS_HOST، VPS_USER، VPS_SSH_PRIVATE_KEY، DEPLOY_PATH و موارد لازم
- token بله و DB password ترجیحاً فقط روی VPS باشند.
- SSH host key verify؛ هرگز `StrictHostKeyChecking=no` نگذار.
- build/push یا build روی VPS را با توجه به registry/network انتخاب کن.
- deploy atomic یا rollback عملی
- backup پیش از deploy
- migration کنترل‌شده
- health check پس از deploy
- rollback در شکست
- concurrency control
- secret در log چاپ نشود.

در `docs/GITHUB_CICD.md` ساخت repo، branch protection، environments، secretها، اولین CI/CD، log، rollback و rotation را قدم‌به‌قدم توضیح بده.

## ۱۳. Backup و Monitoring
Backup:
- PostgreSQL daily و weekly با retention قابل تنظیم.
- مقصد خارج از VPS/object storage امن؛ backup فقط روی همان VPS کافی نیست.
- اگر مقصد خارجی/credential موجود نیست، محدودیت را اعلام و backup محلی را موقت معرفی کن.
- رمزگذاری، restore آزمایشی، گزارش شکست، خارج از Git/image.

Monitoring حداقل:
- health و اتصال Bale API
- آخرین Update پردازش‌شده
- Updateهای ناموفق
- jobهای pending/failed/missed
- آخرین backup
- CPU/RAM/disk
- DB errors
- TLS expiry
- structured logs و rotation

از monitoring سنگین بی‌دلیل پرهیز کن. alerting مستقل از خود bot باشد، اگر امکانش هست.

`docs/RUNBOOK.md` شامل دستورهای واقعی و تست‌شده برای status، logs، restart، deploy، migration، backup، restore، Bale connectivity، webhook/polling، token rotation، خطاهای رایج، rollback و shutdown باشد.

## ۱۴. تست و معیار پذیرش
Unit:
- موعد روزانه/هفتگی/ماهانه
- timezone/DST
- occurrence
- وضعیت‌ها و transitionها
- ثبت/اصلاح/audit
- درصد و streak
- لغو reminder
- حداکثر سه follow-up
- بدون مهلت
- unanswered هرگز not_done نشود
- دعوت/انقضا
- approval/rejection
- مجوز مدیر/عضو
- عدم ویرایش عملکرد دیگران

Integration:
- migration از DB خالی
- ایجاد کاربر/عادت
- ثبت و audit
- گروه و دعوت
- درخواست و تأیید عضویت
- گزارش
- outbox/worker
- duplicate update
- concurrent callback
- restart و بازیابی state

Bale contract tests:
- request/response
- parsing success/error
- getMe/sendMessage
- callback
- keyboard payload
- روش دریافت Update منتخب
- timeout/retry
- token redaction

سناریوی پذیرش دستی:
1. /start و ثبت پروفایل/timezone
2. ساخت عادت بله/خیر، عددی و زمان‌محور
3. ثبت امروز
4. مشاهده و اصلاح تاریخچه
5. یادآوری اولیه و follow-up
6. پایان مهلت و باقی‌ماندن unanswered
7. ساخت گروه مستمر و چالش
8. درخواست عضویت با لینک/کد و تأیید مدیر
9. مشاهده عملکرد دو عضو
10. عدم امکان ویرایش عملکرد دیگران حتی توسط مدیر
11. گزارش فردی و گروهی
12. restart و حفظ داده/state
13. deploy بدون از دست‌رفتن داده

در `docs/ACCEPTANCE_TESTS.md` هر مورد را PASS/FAIL/BLOCKED ثبت کن. موارد نیازمند token واقعی را BLOCKED بنویس، نه PASS.

## ۱۵. مستندات اجباری
همه مستندات فارسی روان باشند:
- README.md
- docs/PRODUCT_RULES.md
- docs/ARCHITECTURE.md (به‌همراه ERD و flowها)
- docs/ARCHITECTURE_DECISIONS.md
- docs/BALE_API_COMPATIBILITY.md
- docs/SECURITY.md
- docs/ENVIRONMENT.md
- docs/LOCAL_DEVELOPMENT.md
- docs/BALE_TOKEN_SETUP.md
- docs/VPS_DEPLOYMENT.md
- docs/GITHUB_CICD.md
- docs/BACKUP_RESTORE.md
- docs/MONITORING.md
- docs/RUNBOOK.md
- docs/ACCEPTANCE_TESTS.md
- docs/KNOWN_LIMITATIONS.md
- `.env.example`

در `BALE_TOKEN_SETUP.md` ساخت بازو با BotFather، دریافت token، نگهداری امن، محل قراردادن روی VPS، permission فایل secret، تست getMe بدون افشای token در history/process list و rotation را دقیق بنویس. token واقعی را از کاربر در چت نخواه؛ خود کاربر باید در VPS/secret store وارد کند.

## ۱۶. روش اجرا
بدون توقف برای سؤال‌های غیرضروری این مراحل را کامل کن:

A. Reconnaissance: بررسی repo/محیط، مستندات رسمی بله، stack، ADR، ERD و acceptance.
B. Core domain: users، habits، schedules، occurrences، entries/history، groups/challenges، membership/invitation، reports و unit tests.
C. Bale adapter/UX: API client، update receiver، router، conversation state، menus، habit/group flows، contract tests.
D. Scheduling: reminder policy، scheduler/worker، outbox، idempotency، retry و catch-up.
E. Production packaging: Docker، migrations، health، logging، secrets، backup، monitoring، security.
F. VPS/CI/CD: بررسی VPS و شبکه Bale، deploy، TLS/webhook در صورت انتخاب، CI، CD، rollback و reboot test.
G. Final QA: تست‌ها، security review، مستندات و handover.

اگر VPS/دامنه/token یا دسترسی موجود نیست، بقیه کار را انجام بده و فقط بخش وابسته را BLOCKED اعلام کن. برای خرید یا تغییر پرریسک منتظر تأیید بمان.

## ۱۷. گزارش نهایی
گزارش کن:
1. قابلیت‌های واقعاً پیاده‌شده
2. stack و معماری و دلیل انتخاب
3. تست‌های اجراشده و نتیجه
4. اتصال واقعی به بله تست شد یا نه
5. webhook یا polling انتخاب‌شده
6. وضعیت VPS و health check
7. وضعیت CI و CD
8. مراحل دقیق قراردادن token
9. secrets موردنیاز VPS و GitHub
10. آدرس repo/deployment فقط اگر واقعی است
11. backup/restore و نتیجه آخرین تست restore
12. محدودیت‌ها و موارد BLOCKED
13. دستورهای logs/restart/deploy/backup
14. گام بعدی پیشنهادی

وضعیت انجام‌نشده را انجام‌شده اعلام نکن. اگر دسترسی نداری، صریح BLOCKED بنویس و دستور رفع مانع بده.

## ۱۸. شروع
اکنون:
1. محیط و repository را بررسی کن.
2. مستندات رسمی بله را بخوان.
3. طرح اجرایی کوتاه و مستند بساز.
4. پیاده‌سازی را شروع کن.
5. تا جایی که دسترسی‌ها اجازه می‌دهند همه فازها را کامل کن.
6. تست، مستندسازی، Docker، CI/CD و استقرار را فراموش نکن.
7. گزارش واقعی و فهرست موارد باقی‌مانده را تحویل بده.

**معیار موفقیت:** محصول واقعی، ساده، امن، قابل فهم، تست‌شده و قابل استقرار که هسته عادت‌سازی آن از بله مستقل است و اتصال بله دقیقاً مطابق مستندات رسمی انجام شده است.
