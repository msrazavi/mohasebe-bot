# سازگاری API بازوی بله

مرجع رسمی در ۸ دسامبر ۲۰۲۶ از https://docs.bale.ai/ بررسی شد. همهٔ درخواست‌های این پروژه HTTPS POST با JSON و UTF-8 هستند. مسیر `/bot<token>/<method>` فقط داخل کلاینت ساخته می‌شود. پاسخ موفق باید `ok: true` و `result` داشته باشد. در خطا `error_code` و در صورت وجود `parameters.retry_after` پردازش می‌شوند. متن خام خطا و URL ثبت نمی‌شوند.

| قابلیت | درخواست → نتیجه | محدودیت / وضعیت |
| --- | --- | --- |
| احراز ([getMe](https://docs.bale.ai/#getme)) | بدون پارامتر → `User` با `id` | توکن نامعتبر ۴۰۱؛ تست واقعی BLOCKED |
| دریافت ([getUpdates](https://docs.bale.ai/#getupdates)) | `offset,limit=50,timeout=20` → آرایهٔ `Update` | حد مستند ۱–۱۰۰؛ offset غیرمنفی و پس از ثبت پایدار؛ آخرین ۲۰۰۰ پیام تا ۲۴ ساعت طبق مرجع |
| وضعیت ([getWebhookInfo](https://docs.bale.ai/#getwebhookinfo)) | بدون پارامتر → `WebhookInfo.url` | URL غیرخالی polling را متوقف می‌کند؛ خام گزارش نمی‌شود |
| حذف ([deleteWebhook](https://docs.bale.ai/#deletewebhook)) | بدون پارامتر → `true` | فقط فرمان صریح اپراتور؛ حذف آپدیت معوق ارسال نمی‌شود |
| ارسال ([sendMessage](https://docs.bale.ai/#sendmessage)) | `chat_id,text,reply_markup?` → `Message` | ۱–۴۰۹۶ نویسه؛ متن بلند پیش از ارسال تقسیم می‌شود |
| دریافت داده | [Update](https://docs.bale.ai/#update)، [Message](https://docs.bale.ai/#message)، [User](https://docs.bale.ai/#user)، [Chat](https://docs.bale.ai/#chat) | فقط متن و callback در گفت‌وگوی خصوصی؛ شناسه‌ها BIGINT |
| دکمه | [InlineKeyboardMarkup](https://docs.bale.ai/#inlinekeyboardmarkup): `inline_keyboard` از ردیف‌های `{text,callback_data}` | حد مستند ۱–۶۴ بایت؛ payload با نسخهٔ ۱ و شناسهٔ داخلی؛ [ReplyKeyboardMarkup](https://docs.bale.ai/#replykeyboardmarkup) مستند است ولی استفاده نمی‌شود |
| پاسخ دکمه | [CallbackQuery](https://docs.bale.ai/#callbackquery)، [answerCallbackQuery](https://docs.bale.ai/#answercallbackquery) با `callback_query_id` → `true` | پس از ثبت دریافت، ACK با timeout کوتاه؛ متن نتیجه همیشه با sendMessage؛ اعلان روی بعضی نسخه‌های قدیمی پشتیبانی نمی‌شود |
| منوی فرمان ([setMyCommands](https://docs.bale.ai/#setmycommands)) | `commands: [{command,description}]` → `true` | یک فهرست سراسری؛ پارامتر scope یا language_code ارسال نمی‌شود |
| خطا و نرخ ([ResponseParameters](https://docs.bale.ai/#responseparameters)) | `retry_after` به ثانیه | ۴۲۹ و زمان اعلامی رعایت می‌شود؛ سقف عملی دقیق باید با ترافیک واقعی سنجیده شود |
| وب‌هوک ([setWebhook](https://docs.bale.ai/#setwebhook)) | `url` → `true`؛ HTTPS POST ورودی | در مرجع ۴۴۳ و ۸۸؛ در این نسخه فعال نیست؛ پشتیبانی secret header فرض نشده |
| ویرایش پیام | [editMessageText](https://docs.bale.ai/#editmessagetext): `chat_id,message_id,text,reply_markup?`؛ [editMessageReplyMarkup](https://docs.bale.ai/#editmessagereplymarkup): `chat_id,message_id,reply_markup?` | مستندات مرور شد؛ بازو برای نتیجه پیام تازه می‌فرستد |
| دعوت گروه بله | [createChatInviteLink](https://docs.bale.ai/#createchatinvitelink) و [exportChatInviteLink](https://docs.bale.ai/#exportchatinvitelink) برای چت بله | گروه منطقی برنامه معادل چت بله نیست؛ دعوت مستقیم کاربر و تحویل پارامتر deep link: UNVERIFIED |

قرارداد API با HTTP ساختگی آزموده شده است. هیچ فرضی از تلگرام برای وب‌هوک، گروه‌ها و پارامترهای ویژه وارد زمان اجرا نشده است. تنظیم اختیاری `BALE_DEEP_LINK_TEMPLATE` فقط بعد از تأیید عملی الگو با نسخه‌های هدف کلاینت فعال شود.
