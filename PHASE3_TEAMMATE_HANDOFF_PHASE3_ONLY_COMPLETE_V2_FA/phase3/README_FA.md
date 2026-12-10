# اجرای مرحلهٔ اول فاز سوم روی Windows 11

بسته را در یک پوشهٔ تازه استخراج کنید. ریشهٔ درست پوشه‌ای است که `phase3`، `data_preparation` و `results` کنار هم قرار دارند. ۱۱۵ فایل نسخهٔ فعلی فاز دوم همراه بسته‌اند. برای ادغام با نسخهٔ خودتان فقط پوشهٔ جدید `phase3` را کنار این دو پوشه در نسخهٔ یکسانِ `03_PHASE2_CURRENT` کپی کنید. داده و خروجی جدید را بیرون از کد نگه دارید.

## اجرای قابل تکرار همین تحویل

در PowerShell از ریشهٔ پروژه اجرا کنید. Python نسخهٔ ۳٫۱۲ و بسته‌های مستقیم با نسخه‌های آزموده‌شده در فایل نیازمندی‌ها آمده‌اند. pandas برای اتصال یک‌به‌یک جداول و خواندن قطعه‌ای CSV اضافه شده است. آزمون از unittest استاندارد استفاده می‌کند. نصب محیط جدید به دسترسی به بسته‌ها یا مخزن آفلاین نیاز دارد.

```powershell
py -3.12 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r ".\phase3\requirements.txt"
$env:PYTHONDONTWRITEBYTECODE = "1"
$env:PYTHONUTF8 = "1"
& $py -m unittest discover -s phase3/tests -v
& $py -m phase3 demo --out "..\runs\SYNTHETIC_TEST_ONLY_01"
```

این اجرا دادهٔ تعیین‌پذیر با بذر ۴۲ می‌سازد، schema، هش و کلیدها را کنترل می‌کند، تقسیم زمانی را به دست می‌آورد، پنج بازو را برای هر دسته پیش‌پردازش می‌کند و پیش‌بینی Validation سه مبنا را می‌نویسد. گزارش معیارها در `validation_metrics.json` است. در `linear/<category>.json` تاریخچهٔ هر epoch، نامزد برنده و پارامترهای پیش‌بینی همان checkpoint ذخیره می‌شود. `fit/<category>/<arm>.json` قرارداد مرتب ستون‌هاست. پوشهٔ خروجی باید تازه باشد. اجرای توزیع‌شده در `phase3/evidence/SYNTHETIC_TEST_ONLY/` آمادهٔ بازرسی است.

## بررسی یک خروجی بازیابی‌شده

متغیرهای زیر را به مسیرهای واقعی خود تغییر دهید. `$data` پوشهٔ **خروجی prepare** است، نه پوشهٔ فایل‌های JSONL خام. حالت سریع فقط سرآیند و حداکثر یک ردیف هر جدول اصلی، اندازه و رسیدِ اعلام‌شده را می‌خواند. کد ۲ همراه JSON در این حالت انتظار می‌رود. برای بررسی کامل باید صریحاً `--full` بدهید. این حالت فایل‌های درج‌شده در مانیفست prepare را کامل هش می‌کند و کلیدها، مقادیر و هم‌ترازی سه جدول اصلی را می‌سنجد. به حافظه برای جدول خام و چند نمای فشردهٔ آن نیاز دارد.

```powershell
$data = "D:\Amazon project\prepared"
$raw = "D:\Amazon project\raw"
$runs = "D:\Amazon project\phase3 runs"
& $py -m phase3 preflight --root "$data" --raw-root "$raw" --report "$runs\quick-01.json"
$LASTEXITCODE
Copy-Item ".\phase3\config\approval.example.json" "$runs\approval.json"
& $py -m phase3 preflight --root "$data" --config "$runs\approval.json" --full --report "$runs\full-01.json"
$LASTEXITCODE
```

فرم خالی عمداً اجرای رسمی را بسته نگه می‌دارد. `coverage_end_utc_ms` باید زمان مستند پایان پوشش باشد. بیشینهٔ t15 یا تاریخ ساعت رایانه مبنای تأیید پوشش نیست. فیلدهای فرم در `CONTRACT_FA.md` توضیح داده شده‌اند. هیچ فرمانی خودکار داده یا وزن E5 را دریافت نمی‌کند.

## بررسی شواهد تاریخی و تطبیق دو جامعه

```powershell
$handoff = "D:\Amazon project\original handoff"
& $py -m phase3 check-handoff --root "$handoff" --out "$runs\handoff-01"
& $py -m phase3 history --archive "$handoff\06_PRIVATE_EVIDENCE_ARCHIVE\PHASE1_PHASE2_FULL_HISTORICAL_PRIVATE.zip" --out "$runs\history-01"
& $py -m phase3 reconcile --phase1 "$runs\phase1_keys.csv" --phase2 "$runs\phase2_keys.csv" --out "$runs\reconcile-01"
```

فرمان اول هزینهٔ خواندن کل فایل‌های بستهٔ مرجع را دارد. فرمان دوم فقط اعضای مشخص آرشیو را می‌خواند و کلیدهای تاریخی خصوصی را می‌دهد. فرمان سوم در صورت وجود دو فهرست مستقل، فایل تفاوت دوطرفهٔ کلیدها و شمار دسته‌ای را تولید می‌کند. برای تهیهٔ فهرست فاز اول، خروجی واقعی همان قاعدهٔ تعارض لازم است.

## اجرای آینده پس از بازیابی و تصمیم دانشجو

```powershell
& $py -m phase3 audit-split --root "$data" --config "$runs\approval.json" --out "$runs\split-audit-01"
Get-Content -Raw -Encoding utf8 "$runs\split-audit-01\manifest.json"
& $py -m phase3 finalize-split --root "$data" --config "$runs\approval.json" --out "$runs\split-approved-01"
& $py -m phase3 validation-baselines --root "$data" --config "$runs\approval.json" --out "$runs\baseline-validation-01"
```

بین فرمان اول و دوم، دانشجو باید هم‌پوشانی تاریخی و پوشش هر دسته را بررسی و تصمیم مرتبط با همان هش‌ها را در `exposure_review` ثبت کند. تغییر جامعه یا حذف والد مستلزم محاسبه و بررسی دوباره است. مرحلهٔ نهایی فقط پذیرش همان تقسیم بررسی‌شده را پیاده می‌کند. آخرین فرمان B0 و B1 را روی Validation واقعیِ مجاز خواهد سنجید. B2 در این تحویل runner پایتون و آزمون کوچک دارد. مسیر CLI برای پیش‌بینی روی Test وجود ندارد.

جزئیات اهداف و محدودیت هر مسیر در `IMPLEMENTATION_STATUS_FA.md`، ترتیب ادامهٔ دو نفره در `NEXT_STEPS_FA.md` و فرمول‌ها و شِما در `CONTRACT_FA.md` آمده‌اند.
