# سازگاری API بازوی بله

مرجع رسمی: <https://docs.bale.ai/> — آخرین بررسی ثبت‌شده: ۸ دسامبر ۲۰۲۶.

این سند فقط قابلیت‌هایی را ثبت می‌کند که در کد استفاده می‌شوند یا صریحاً بررسی شده‌اند. هر موردی که با محیط واقعی آزموده نشده، `UNVERIFIED` یا `BLOCKED` می‌ماند.

## ۱. قرارداد HTTP

- همهٔ درخواست‌ها `HTTPS POST` با بدنهٔ `JSON` و `UTF-8` هستند.
- base URL: `https://tapi.bale.ai/bot<TOKEN>/<method>`
- توکن داخل path قرار می‌گیرد؛ لاگ‌ها URL را چاپ نمی‌کنند.
- پاسخ موفق باید `ok: true` و کلید `result` داشته باشد؛ در غیر این صورت خطا است.
- خطا می‌تواند `error_code`، `description` و `parameters.retry_after` داشته باشد.
- کلاینت `trust_env=False` و `follow_redirects=False` دارد تا proxy محیطی و redirect ناخواسته رفتار را عوض نکند.
- timeout پیش‌فرض ۸ ثانیه است؛ `getUpdates` به‌اندازهٔ `timeout + 8` صبر می‌کند و `answerCallbackQuery` timeout کوتاه ۳ ثانیه دارد.

## ۲. متدهای استفاده‌شده

| قابلیت | درخواست | پاسخ/بررسی | وضعیت |
| --- | --- | --- | --- |
| احراز هویت [getMe](https://docs.bale.ai/#getme) | بدون پارامتر | دیکشنری با `id` صحیح | تست قرارداد PASS؛ واقعی BLOCKED |
| دریافت Update [getUpdates](https://docs.bale.ai/#getupdates) | `offset`, `limit=50`, `timeout=20` | آرایهٔ Update | تست قرارداد PASS؛ واقعی BLOCKED |
| وضعیت webhook [getWebhookInfo](https://docs.bale.ai/#getwebhookinfo) | بدون پارامتر | `url` رشته | تست قرارداد PASS؛ واقعی BLOCKED |
| حذف webhook [deleteWebhook](https://docs.bale.ai/#deletewebhook) | بدون پارامتر | `true` | فقط فرمان صریح اپراتور |
| ارسال پیام [sendMessage](https://docs.bale.ai/#sendmessage) | `chat_id`, `text`, `reply_markup?` | `Message` | تست قرارداد PASS؛ واقعی BLOCKED |
| پاسخ callback [answerCallbackQuery](https://docs.bale.ai/#answercallbackquery) | `callback_query_id` | `true` | پس از commit و با timeout کوتاه |
| منوی فرمان [setMyCommands](https://docs.bale.ai/#setmycommands) | `commands: [{command, description}]` | `true` | سراسری؛ بدون scope/language_code |
| دکمهٔ inline [InlineKeyboardMarkup](https://docs.bale.ai/#inlinekeyboardmarkup) | `inline_keyboard` از ردیف‌های `{text, callback_data}` | — | `callback_data` حداکثر ۶۴ بایت |
| دریافت داده | [Update](https://docs.bale.ai/#update)، [Message](https://docs.bale.ai/#message)، [User](https://docs.bale.ai/#user)، [Chat](https://docs.bale.ai/#chat) | — | فقط متن/callback در چت خصوصی |

متدهایی که عمداً استفاده نمی‌شوند:

- `setWebhook` — polling تنها حالت پیاده‌شده است.
- `editMessageText` / `editMessageReplyMarkup` — نتیجه همیشه با پیام تازه ارسال می‌شود.
- `createChatInviteLink` / `exportChatInviteLink` — گروه منطقی برنامه معادل چت بله نیست.
- `ReplyKeyboardMarkup` — همهٔ تعامل‌ها با inline keyboard است.

## ۳. پردازش Update

`app/bale.py` فقط این شکل‌ها را می‌پذیرد:

- `message` با `chat.type == "private"` و `from.is_bot == false`.
- متن `message.text` رشته و حداکثر ۱۰۰۰ نویسه (کوتاه می‌شود).
- `callback_query` با `id` رشته (۱ تا ۲۰۰ نویسه) و `data` حداکثر ۶۴ نویسه.
- `user.id` و `chat.id` باید `int` و در بازهٔ `1 .. 2^63-1` باشند.
- `first_name` و `username` اختیاری‌اند؛ نام پیش‌فرض «همراه» است.
- کاراکتر NUL حذف می‌شود و متن با UTF-8 جایگزین‌پذیر پاک‌سازی می‌شود.
- پیام گروه، sticker، عکس، ویس و هر Update بدون متن/callback نادیده گرفته می‌شود.

نکته‌های سازگاری:

- `update_id` به `BIGINT` نگاشت می‌شود؛ شناسهٔ بله ممکن است از ۳۲ بیت بزرگ‌تر باشد.
- Update تکراری با `update_id` یکتا و `ON CONFLICT DO NOTHING` بی‌اثر می‌شود.
- offset پس از هر دسته در همان تراکنش ذخیره می‌شود.
- callbackها بعد از commit با `answerCallbackQuery` پاسخ داده می‌شوند؛ متن نتیجهٔ نهایی همیشه با `sendMessage` می‌آید.

## ۴. خطا، retry و نرخ

| کد/شرایط | رفتار |
| --- | --- |
| timeout/خطای شبکه (`BaleError(0)`) | retryable؛ backoff نمایی |
| `401` | توکن رد شده؛ retry با فاصلهٔ طولانی (۳۰۰ ثانیه) و راهنمای چرخش توکن |
| `403` | دسترسی ممنوع؛ مثل ۴۰۱ با فاصلهٔ طولانی |
| `409` | تعارض webhook/polling؛ poller عمداً متوقف می‌شود |
| `429` | `retry_after` رعایت می‌شود؛ `bale_cooldown` در `cursors` ثبت می‌شود |
| `5xx` | retryable با backoff |
| پاسخ JSON نامعتبر | `BaleError(502)` |

در ارسال outbox:

- حداکثر ۵ تلاش.
- اگر خطا retryable و زمان retry قبل از `expires_at` باشد، job به `pending` برمی‌گردد؛ وگرنه `missed` می‌شود.
- خطای قطعی `failed` می‌شود و `last_error` کد خطا را نگه می‌دارد.
- `sendMessage` هیچ کلید idempotency مستند ندارد؛ در ابهام شبکه ممکن است یک پیام دوبار ارسال شود.

## ۵. متن و دکمه

- متن `sendMessage` طبق مرجع حداکثر ۴۰۹۶ نویسه است؛ برنامه با `split_text` در مرز خط جدید و سقف ۳۹۰۰ نویسه تقسیم می‌کند.
- `callback_data` باید ۱ تا ۶۴ بایت باشد؛ `button()` این را قبل از ساخت keyboard بررسی می‌کند.
- payload نسخه‌دار است: `1:<action>:<args...>`. نسخهٔ ۱ در router بررسی می‌شود.
- دادهٔ حساس (توکن، شناسهٔ دعوت خام، متن پیام) در callback قرار نمی‌گیرد؛ فقط شناسهٔ داخلی.
- دکمهٔ ناوبری مشترک: خانه (`1:home`)، بازگشت (`1:back`)، لغو (`1:cancel`).

## ۶. Deep link

`BALE_DEEP_LINK_TEMPLATE` اختیاری است و فقط پس از تأیید عملی فعال شود. اعتبارسنجی:

- `https` و host دقیقاً `ble.ir`.
- دقیقاً یک `{code}`.
- کد ۲۴ نویسهٔ `[A-Za-z0-9_-]` است.

وضعیت: **UNVERIFIED** — رفتار باز شدن لینک و پارامتر `start` در نسخه‌های مختلف کلاینت بله آزموده نشده است. اگر پشتیبانی نشود، کاربر می‌تواند کد را دستی در بازو وارد کند.

## ۷. Webhook

در این نسخه پیاده نشده است. اگر در آینده اضافه شد:

- endpoint اختصاصی HTTPS، احراز هدر/secret مطابق مستندات رسمی، محدودیت اندازه/نرخ و ثبت سریع Update لازم است.
- webhook و polling هرگز هم‌زمان فعال نشوند.
- `doctor` باید وضعیت را بررسی کند.

## ۸. تست قرارداد

`tests/test_bale.py` با `httpx.MockTransport` این موارد را بررسی می‌کند:

- مسیر `/bot<token>/<method>` و متد POST.
- payloadهای `getMe`، `getWebhookInfo`، `getUpdates`، `answerCallbackQuery` و `sendMessage`.
- خطای timeout، ۴۰۱، ۴۲۹ و `retry_after`.
- redaction توکن در پیام خطا و لاگ.
- parse کردن callback و رد چت گروهی.

این تست‌ها ثابت می‌کنند قرارداد HTTP درست ساخته می‌شود؛ ثابت نمی‌کنند بله واقعی همان پاسخ را می‌دهد. برای اثبات نهایی به توکن واقعی و آزمون دستی نیاز است.
