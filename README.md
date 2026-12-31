# Fast Viewshed Studio Ultra · 3.7.4

**کیت یکپارچهٔ مالک برای ساخت و صدور آفلاین در ویندوز x64**

[دریافت بستهٔ کامل ۳٫۷٫۴](https://github.com/davidkordmir-source/AD/releases/download/v3.7.4/FastViewshed-Studio-Ultra-3.7.4-Windows-x64.zip) · [راهنمای نصب و بازسازی](docs/BUILD_FA.md) · [راهنمای صدور و تعویض مجوز](docs/LICENSE_FA.md) · [آزمون‌ها](docs/TESTS_FA.md)

## نشان و صفحهٔ آغاز

<img src="design/Summit.svg" width="112" alt="Summit"/>

[سورس برداری](design/Summit.svg) · [آیکون ده‌اندازهٔ ویندوز](design/Summit.ico) · [تصاویر قبل و بعد](https://github.com/davidkordmir-source/AD/tree/main/docs/3.7.4) · [هش فایل‌ها](MANIFEST.json)

لوگوی PNG در مرکز صفحهٔ آغاز قرار می‌گیرد. قله و خطوط تراز، نشان ثابت برنامه‌اند. تصویر مشتری فقط روی شروع اثر دارد. خط نورانی نشان‌دهندهٔ ادامهٔ کار است و درصدی را تخمین نمی‌زند. با تنظیم کاهش حرکت، تصویر ثابت می‌ماند. انتقال به پنجرهٔ اصلی زمان انتظار اجباری ندارد.

در نمای اصلی، کشیدن سریع پس‌زمینه با دکمهٔ چپ ماوس به‌آرامی متوقف می‌شود. کلیک یا چرخاندن چرخ ماوس حرکت را قطع می‌کند. از «تنظیمات ← حرکت نرم پس از رها کردن ماوس» می‌توانید آن را خاموش کنید. کاهش حرکت ویندوز اولویت دارد.

### اولین بار از کجا شروع کنم؟

ZIP کامل را در یک پوشهٔ محلی قابل نوشتن استخراج کنید. جابه‌جایی به درایو خاصی لازم نیست. **`FVS-Studio\Build.exe`** را باز کنید و روی **مدیریت هویت و صدور لایسنس** بزنید. پنجرهٔ صدور از داخل همان ابزار باز می‌شود. برای ساخت فایل نصب نیازی به لایسنس مشتری نیست.

| وضعیت | مسیر |
|---|---|
| قبلاً مجوز صادر کرده‌اید | در حساب و رایانهٔ قبلی، «انتخاب پوشهٔ صادرکنندهٔ قبلی» و سپس `License_OwnerData` را انتخاب کنید. |
| اولین هویت مستقل | فقط با آگاهی از ناسازگاری با مشتریان قبلی، «ایجاد هویت تازه…» را تأیید کنید. در دفعات بعد «باز کردن هویت محلی» را بزنید. |
| ساخت نصب‌کننده | «استفاده در ساخت نصب‌کننده»، «انتخاب PNG»، «ساخت خروجی» و «پوشهٔ خروجی» را به‌ترتیب بزنید. |
| صدور مجوز | درخواست `.fvrequest`، نام مشتری و تعداد روز یا «نامحدود» را انتخاب کنید. پس از کنترل دستگاه، سند `.fvlicense` را جداگانه ذخیره کنید. |

مالک و مشتری از همان `FastViewshed-Setup.exe` و مجوز معتبر مخصوص هر دستگاه استفاده می‌کنند. نشان برنامه ثابت است. PNG فقط تصویر آغاز را تغییر می‌دهد. نصب قبلی یا Update لازم نیست.

در کیت عمومی هیچ کلید شخصی، لوگوی اختصاصی یا مجوز آماده وجود ندارد. کلید خصوصی در اختیار حساب ویندوز مالک می‌ماند. فایل ZIP خودکار Source code فقط سورس را در بر دارد.

[منشأ وابستگی‌ها](docs/DEPENDENCIES_FA.md) · [فهرست سورس](MANIFEST.json) · [وضعیت نسخه](CURRENT_VERSION.json) · [تغییرات](CHANGELOG.md)

### تنظیمات نمایش

زبان برنامه را در «تنظیمات» به فارسی یا English تغییر دهید. برای پیش‌نمایش قلم‌های سیستم و قلم‌های همراه Vazirmatn و Inter از «قلم رابط…» استفاده کنید. انتخاب زبان و قلم برای همین حساب حفظ می‌شود. پنجرهٔ اصلی بعد از صفحهٔ آغاز در اندازهٔ بیشینه با امکان بازگردانی اندازه باز می‌شود.

### English quick start

Extract the complete ZIP to a writable local folder on your chosen drive. Open `FVS-Studio\Build.exe`, choose **English**, then **Identity and license issuer**. For an established issuer, open the original `License_OwnerData` under the same Windows account on the issuer PC. A public key can build the installer but cannot issue licenses. Creating an independent identity requires explicit approval and is incompatible with earlier licenses.

Use **Use for installer build**, select the startup PNG and choose **Build installer**. Provide only the customer setup and checksum in the new output folder. After installation the customer sends their device request privately. Select that `.fvrequest` in the issuer, enter the name, choose days from first activation or Unlimited, and save the `.fvlicense` outside the kit. Return that file privately to the same customer. Never distribute your issuer folder.

**Settings** changes language and interface font. Both bundled fonts are licensed under SIL OFL 1.1. See [dependencies](docs/DEPENDENCIES_FA.md) and the two license files in `app/fonts`.


The Summit artwork is supplied as editable SVG and ten Windows ICO frames. The owner image is centered on the opening screen only. The light indicates activity while the workspace is prepared. A system reduced-motion preference suppresses both animation and fade. This update keeps the existing Windows application identity and offline activation requirements.

For the main canvas, **Settings → Glide after mouse release** controls inertial hand scrolling. A click, a wheel gesture or new navigation stops it. Item interaction, modified drags, selection and reduced motion do not start a glide.
