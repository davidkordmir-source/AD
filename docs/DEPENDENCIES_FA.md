# وابستگی‌ها، منبع داده و مجوزهای همراه

[فهرست ۱۱۶ فایل ورودی](../dependencies/windows-x64.json) نام، اندازه و SHA-256 تک‌تک فایل‌ها را تعیین می‌کند. مرجع تأییدشده، پوشهٔ `FVS-Studio/Dependencies` در [بستهٔ عمومی ۳٫۷٫۳](https://github.com/davidkordmir-source/AD/releases/tag/v3.7.3) با شناسهٔ 976183872 است. برای ساخت معمول، این پوشه همراه همین کیت است و دریافت جداگانه لازم نیست.

| داده | مشخصات |
|---|---|
| آرشیو مرجع | 577444502 بایت |
| SHA-256 آرشیو مرجع | `29cdb0a64ae4322dbfd233262e94903d32d243cc6d3959754d57146a40838628` |
| محیط اجرای ویندوز x64 | `runtime_win64.zip` با 22844 مدخل |
| SHA-256 محیط اجرا | `84a3990ce3075c79a257f829defda063a23338bc57ceca78641c53ad45f39b38` |
| آیکون چنداندازهٔ تولیدشده از سورس ۳٫۷٫۴ | `c8c31cc3d76a6d8bb493a86154092a1e3d8c677e0e2ce51521eb822a8387cf94` |

- [مشخصات محیط](../app/RUNTIME_MANIFEST.json) و [نسخه‌های بسته‌ها](../app/DEPENDENCIES.json) جزئیات اجرا را ثبت می‌کنند. مجوزها و اطلاعیه‌های کتابخانه‌ها بدون تغییر در `Dependencies/THIRD_PARTY_LICENSES` و محیط اجرای همراه قرار دارند. کپی نصب‌شده، پوشهٔ `THIRD_PARTY_LICENSES` را حفظ می‌کند. مجوز مستقل هر جزء را رعایت کنید.
- دادهٔ نمایش مرز کشورها از © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) تحت [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) است. فایل‌های `assets/OSM_SOURCE.json` و `assets/ODbL-1.0.txt` منشأ، تغییرات و شرایط را توضیح می‌دهند. لایه‌های نمایشی نقشهٔ جهان و توضیح منبع آن‌ها در `assets/default_map` از بستهٔ عمومی پیشین همین پروژه حفظ شده‌اند.
- محیط اجرا، نقشه‌ها و اطلاعیه‌ها عیناً از مخزن پیشین می‌آیند. آرشیو کامل مرجع، فعال‌سازی، تنظیم مدیریتی، تصویر اختصاصی و دادهٔ عمومی تأییدکنندهٔ صادرکننده در کیت عمومی بازنشر نمی‌شوند.
- ساخت از روی پوشهٔ `Dependencies` هیچ بسته‌ای از شبکه دریافت نمی‌کند. به محیط توسعه یا اینترنت فقط در صورت انتخاب صریح دستور `download` برای دریافت اولیهٔ آرشیو مرجع نیاز است.

## ابزار ساخت بستهٔ عمومی

برای تولید `Build.exe` توسعه‌دهنده از Microsoft.Net.Compilers.Toolset 4.8.0 و Microsoft.NETFramework.ReferenceAssemblies.net472 1.0.3 تنها در محیط ساخت استفاده می‌کند. [اسکریپت ابزار](../tools/builder.py) منبع NuGet، طول و SHA-256 آن‌ها را ثبت کرده است. فایل‌های NuGet و ابزار توسعه در ZIP عمومی همراه نشده‌اند. صاحب نرم‌افزار برای ساخت نصب‌کننده از کامپایلر ‎.NET Framework خود ویندوز استفاده می‌کند.

## قلم‌های همراه

دو قلم متغیر از [مخزن Google Fonts در بازبینی ثابت](https://github.com/google/fonts/tree/d50d12f162efc7bde4ce60f64b03949c56c9f317/ofl) بدون تغییر محتوای فایل برداشته شده‌اند. هر دو تحت SIL Open Font License 1.1 هستند. نام‌های فایل مقصد کوتاه شده‌اند. فایل قلم و متن کامل مجوز آن هم در سورس و هم در پوشهٔ `fonts` نصب قرار دارند. این دو فقط در فرایند برنامه بارگذاری می‌شوند و در ویندوز نصب سراسری ندارند. هیچ قلم اختصاصی ویندوز توزیع نمی‌شود.

| قلم و منبع | مجوز و حق‌نشر | SHA-256 فایل TTF |
|---|---|---|
| [Vazirmatn](https://github.com/google/fonts/blob/d50d12f162efc7bde4ce60f64b03949c56c9f317/ofl/vazirmatn/Vazirmatn%5Bwght%5D.ttf) | [Vazirmatn Project Authors](../app/fonts/Vazirmatn-OFL.txt) | `696249a2c74b39ffdef55de4df2809c5b639d3ff80d618d8160a095d2fd49dca` |
| [Inter](https://github.com/google/fonts/blob/d50d12f162efc7bde4ce60f64b03949c56c9f317/ofl/inter/Inter%5Bopsz%2Cwght%5D.ttf) | [Inter Project Authors](../app/fonts/Inter-OFL.txt) | `29160a80ff49ddcab2c97711247e08b1fab27a484a329ce8b813d820dc559031` |
