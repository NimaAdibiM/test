# گزارش وضعیت مرحلهٔ اول فاز سوم | ۱۰ دسامبر ۲۰۲۶

**زیرساخت P0 تا P3 و runner خطی اختیاری P4 ساخته و روی دادهٔ مصنوعی آزموده شدند. هر ۳۰ آزمون گذشت. اجرای رسمی روی دادهٔ پروژه مسدود است.** ۱۱۵ فایل `03_PHASE2_CURRENT` عیناً در ریشهٔ بسته کپی شده‌اند. تغییرات، مستندات و شواهد جدید در `phase3/` قرار دارند. راهنمای شروع `phase3/README_FA.md` است.

## آنچه واقعاً اجرا شد

| اجرا | نتیجه | شاهد در phase3/evidence |
|---|---|---|
| کنترل SHA-256 بستهٔ مرجع و کپی فاز دوم | ۶۷۳ عضو مانیفست مرجع و ۱۱۵ فایل مبنا تطبیق داشتند | `input_audit/source_check.json` |
| preflight روی مسیر خروجی prepare در بستهٔ تحویلی | کد خروج ۲، BLOCKED؛ فایل‌های کامل ویژگی، برچسب، سند متن و رسیدهای آن‌ها غایب‌اند | `input_audit/recorded_preflight.json` و `tests/preflight.log` |
| استخراج هدفمند A03 | ۵۱۲ کلید و ۵۱۲ والد یکتا؛ از هر دسته ۱۲۸؛ split قدیمی همه Train. دو جدول با کلید و هش مستقل تطبیق یافتند | `historical/historical_receipt.json` و فهرست کلید خصوصی کنار آن |
| آزمون خودکار | **۳۰ PASS، ۰ FAIL، ۰ ERROR، ۰ SKIP**؛ زمان گزارش‌شده توسط unittest برابر **۶٫۱۶۴ ثانیه** | `tests/tests.log` و `tests/environment_and_runs.json` |
| اجرای سرتاسری مستقل مصنوعی | ۸۰ ردیف، ۷۷ والد؛ ۵۶ Train، ۱۲ Validation و ۱۲ Test؛ هم‌پوشانی والد بین بخش‌ها صفر. برای Test پیش‌بینی نوشته نشد | `SYNTHETIC_TEST_ONLY/split_manifest.json` و `assignments.csv` |
| آموزش و ارزیابی مصنوعی | B0/B1 و B2 برای چهار دسته روی ۱۲ ردیف Validation؛ برای B2 مجموعاً ۸ trial کوچک. در بازوهای S/T/ST/B2+T در این اجرا فقط پیش‌پردازش انجام شد | `SYNTHETIC_TEST_ONLY/linear/`، `fit/`، سه فایل پیش‌بینی و `validation_metrics.json` |

فرمان آزمون از ریشهٔ پروژه `python -m unittest discover -s phase3/tests -v` بود. فرایند کامل آزمون ۸٫۲۰۳ ثانیه و فرمان مستقل demo برابر ۴٫۹۸۰ ثانیه طول کشید. محیط Linux x86_64، Python 3.12.16، NumPy 2.3.5، pandas 2.2.3 و scikit-learn 1.8.0 بود. زمان شروع UTC، نسخه‌های تکمیلی و فرمان‌ها در رسید اجرا ثبت شده‌اند. بذر fixture، پیشنهادهای خطی و ترتیب epoch برابر ۴۲ است. آزمون مرجع تقسیم از چند بذر ثابت اضافی استفاده می‌کند. مسیر دارای فاصله و حروف فارسی و CSV/JSON با UTF-8 آزموده شد. اجرای بومی Windows 11 انجام نشده است.

## ماتریس پیاده‌سازی

| اولویت و الزام | فایل، تابع یا فرمان | وضعیت و حدود شاهد |
|---|---|---|
| P0 ـ تشخیص فایل، scope، سرآیند و هش کامل | `audit.inspect/verify_manifest/verify_tables`، `preflight` | IMPLEMENTED_AND_TESTED برای کنترل قرارداد، فایل غایب، نمونه و دستکاری هش؛ تأیید مثبت یک export واقعی کامل BLOCKED |
| P0 ـ اعتبار کلید، زمان UTC، بلوغ، شمار/نسبت، join | `contracts.keyed/aligned/clocks/targets` | IMPLEMENTED_AND_TESTED؛ ورودی نامعتبر، کلید اضافه/کم/تکراری، ترتیب و مرز بلوغ آزمایش شد |
| P0 ـ A02 | `reconcile`، `source_check.check` | IMPLEMENTED_AND_TESTED برای اختلاف مجموعه‌های مصنوعی و بازخوانی شمارهای واقعی؛ تطبیق کامل تاریخی و انتخاب دانشجو BLOCKED |
| P0 ـ A03 | `history`، `audit.overlap/exposure_approval` | IMPLEMENTED_AND_TESTED برای فهرست واقعی و برخورد مثبت ساختگی میان دو دسته؛ هم‌پوشانی Test واقعی BLOCKED |
| P1 ـ جست‌وجوی ماهانهٔ تمام جفت‌ها، تخصیص جهانی و دلایل حذف | `split.optimize/assign`، `test_split.py` | IMPLEMENTED_AND_TESTED؛ برابری امتیاز کسری دقیق، مرزها، همهٔ تخصیص‌ها و تعداد جفت‌های مجاز با مرجع مستقل؛ تساوی و نبود جفت مجاز نیز آزموده شد |
| P1 ـ قفل انتشار split و جدایی هدف | `audit-split/finalize-split`، `read_label_partition` | IMPLEMENTED_AND_TESTED برای رد اجرای زودرس، اتصال تصمیم به هش و منع دریافت Test؛ اجرای مثبت رسمی روی دادهٔ بازیابی‌شده BLOCKED |
| P2 ـ ساخت schema، بازسازی میراث، پنج بازو، منع ستون آینده | `contracts.from_cohort/raw_features`، `model_input.arm_table` | IMPLEMENTED_AND_TESTED؛ تطبیق با دیکشنری، pstdev، پاک‌سازی متن و ترتیب کلیدها |
| P2 ـ E5 کلیددار، منبع/نسخه و متن کاملاً خالی | `load_e5`، `config/vectors.example.json` | IMPLEMENTED_AND_TESTED برای رابط مصنوعی، بردار غایب، صفر نامعتبر و کلید غلط؛ ورود واقعی کامل BLOCKED. استخراج E5 و fallback جدید NOT_IMPLEMENTED |
| P2 ـ fit مختص دسته، pre-transform، مقیاس، مد، mask، ثابت و NaN | `model_input.fit/transform`، `test_data.py` | IMPLEMENTED_AND_TESTED برای خطی، MLP و HGB در سطح پیش‌پردازش؛ تغییر محتوای خارج Train و تغییر y تقسیم یا fit را عوض نکرد |
| P3 ـ B0/B1، خروجی کلیدی و منع دسترسی Test | `evaluation.baselines/predictions`، `validation-baselines` | IMPLEMENTED_AND_TESTED روی fixture و در مسیر رد اجرای رسمی؛ اجرای واقعی مثبت BLOCKED |
| P3 ـ معیارهای قبل/بعد clip و اختلاف جفت‌شده | `evaluation.metrics/paired`، `test_models.py` | IMPLEMENTED_AND_TESTED؛ محاسبه دستی Macro/Micro نامتوازن، جهت اختلاف، R² نامعین، کنترل هویت/هدف و خروجی پیوسته |
| P4 ـ LAD+L2 دسته‌ای، alpha=0، دنبالهٔ مشترک و توقف | `linear.proposals/train_candidate` | IMPLEMENTED_AND_TESTED با SGDRegressor واقعی و Validation بیرونی. ترمیم بهترین epoch با آخرین epoch متفاوت آزموده شد. برای تفکیک آستانهٔ patience از بهترین MAE، یک آزمون جدا مسیر کنترل‌شدهٔ امتیاز دارد. |
| مسیر مثبت `finalize-split` و `validation-baselines` با رسیدهای کامل واقعی | `audit.split_audit/validation_baselines` | IMPLEMENTED_NOT_TESTED در حالت موفق واقعی؛ شرط‌های منفی و الگوریتم‌های داخلی آزموده شدند |
| سایر خانواده‌ها، جست‌وجوی رسمی، Test، CI و تحلیل خطا | D19–30 | NOT_IMPLEMENTED برای runnerهای HGB/MLP و تحلیل پس از freeze؛ آموزش و نتیجهٔ علمی BLOCKED |

## تفاوت ۱۰۱ محصول و مواجههٔ تاریخی

| دسته | شمار فاز اول | شمار تاریخی فاز دوم | اختلاف | conflict_excluded فاز اول |
|---|---:|---:|---:|---:|
| All_Beauty | ۸٬۳۷۰ | ۸٬۳۷۰ | ۰ | ۰ |
| Appliances | ۱۷٬۸۷۸ | ۱۷٬۸۷۹ | ۱ | ۱ |
| Beauty_and_Personal_Care | ۱۸۹٬۲۱۷ | ۱۸۹٬۲۶۱ | ۴۴ | ۴۴ |
| Electronics | ۳۰۲٬۱۴۱ | ۳۰۲٬۱۹۷ | ۵۶ | ۵۶ |
| جمع | ۵۱۷٬۶۰۶ | ۵۱۷٬۷۰۷ | ۱۰۱ | ۱۰۱ |

این اعداد از `VERIFIED_REPORT_METRICS.json` و عضو تاریخی `real_inputs/representation_audit/evidence/real_full.json` دوباره خوانده شدند. تطابق عددی کامل، سیاست تعارض را توضیح محتمل می‌کند. بدون شواهد شناسه‌ای، علت تک‌تک موارد معلوم نیست. فهرست ۵۱۲تایی به A03 تعلق دارد و اختلاف A02 را حل نمی‌کند. هم‌پوشانی صفر گزارش‌شده در demo فقط برای گروه‌های fixture است. مواجههٔ تاریخی با Test جدید تا تعیین مرز واقعی مجهول است.

## پوشش ۱۴ الزام تحلیلی سند درس

وضعیت زیر به شواهد موجود برای اجرای پژوهش اشاره دارد. آزمون‌های فنی به‌تنهایی تکمیل benchmark علمی را اثبات نمی‌کنند.

| بند صفحات ۱۰–۱۱ | پیوند اجرایی | وضعیت |
|---|---|---|
| هدف، واحد و زمان تصمیم | `CONTRACT_FA.md`، clocks/targets | IMPLEMENTED_AND_TESTED برای قرارداد؛ دادهٔ نهایی BLOCKED |
| مبنای ساده | B0/B1 و runner B2 | IMPLEMENTED_AND_TESTED روی دادهٔ مصنوعی |
| طراحی ارزیابی | optimize، قفل A02/A03 | IMPLEMENTED_AND_TESTED برای موتور؛ نتیجهٔ رسمی BLOCKED |
| کنترل نشت | whitelist، fit و read_label_partition | IMPLEMENTED_AND_TESTED برای آزمون‌ها؛ ممیزی دادهٔ کامل BLOCKED |
| مقایسهٔ سه خانواده | linear، HGB، MLP | NOT_IMPLEMENTED برای مقایسهٔ کامل |
| tuning و انتخاب | proposals، train_candidate، ذخیرهٔ بهترین checkpoint | IMPLEMENTED_AND_TESTED برای نمونهٔ خطی کوچک؛ بودجهٔ علمی BLOCKED |
| چند معیار | metrics، before/after clipping | IMPLEMENTED_AND_TESTED؛ جدول علمی BLOCKED |
| عدم قطعیت | D28–29، والد جهانی و خطاهای جفت‌شده | NOT_IMPLEMENTED برای bootstrap و بازه‌ها |
| تحلیل خطا | D30 | NOT_IMPLEMENTED |
| baseline ساخت‌یافته | arm_table(S) و B2 | IMPLEMENTED_AND_TESTED برای ورودی S و runner خطی B2؛ عملکرد واقعی BLOCKED |
| baseline متنی | arm_table(T)، load_e5 | IMPLEMENTED_AND_TESTED برای ورودی مصنوعی؛ آموزش روی متن واقعی BLOCKED |
| مدل ترکیبی و fusion | arm_table(ST/B2+T) | IMPLEMENTED_AND_TESTED برای الحاق؛ مقایسهٔ واقعی BLOCKED |
| split امن کالا | والد جهانی و کنترل بلوغ | IMPLEMENTED_AND_TESTED روی fixture؛ استقلال کاربر ادعا نشده است |
| ارزش افزودهٔ متن و تفاوت دسته‌ها | paired، D09.1/D29 | IMPLEMENTED_AND_TESTED برای اختلاف دستی؛ استنباط دسته‌ای و پاسخ پژوهشی BLOCKED |

از پنج خروجی رسمی صفحهٔ ۱۲، کد و پیکربندی مرحلهٔ اول موجود است. گزارش benchmark و جدول نتیجهٔ همهٔ مدل‌ها هنوز قابل تولید نیست. برچسب phase-3 ساخته نشده است. ارسال به GitHub یا CW انجام نشده است.

## مبنای بازبینی و انتخاب‌های فنی

اولویت منابع رعایت شد. در صفحات ۱۰–۱۲ `01_OFFICIAL_SOURCES/da_p.pdf` الزامات مشترک، مسیر B و تحویل‌های رسمی جدا تعریف شده‌اند. کارت‌های پروژه بخش ۶ و گزارش فاز اول به‌ویژه صفحات ۱۶–۱۹، واحد، جامعه، بلوغ و مبنای مقایسه را روشن می‌کنند. گزارش و `results/` فاز دوم فقط شواهد توصیفی و اجرای قبلی هستند. اسلاید ۷ صفحهٔ ۳۰ برای معیار رگرسیون و اسلاید ۱۰ صفحات ۵ و ۴۰ برای نقش داده و tuning مرجع درسی‌اند. اجرای حاضر از دفترچهٔ تصمیم نسخهٔ ۴۲ و ممیزی A01–A06 استفاده می‌کند. در اختلاف با قرارداد تاریخی squared-loss، D01 جدید Macro MAE را تعیین می‌کند. R02، R05 و R08 به‌ترتیب معماری مستقل، تثبیت سه ستون B2 و فضای L2 شامل alpha=0 را تعیین می‌کنند.

در کد مبنا، ingest پنجره و tie مرزی، prepare ترتیب خروجی‌ها، features محاسبهٔ ستون‌ها و split_scale منطق قدیمی را تعیین می‌کنند. aggregation، semantic و pipeline فاز دوم مرجع هندسه و هویت E5 هستند. هیچ scaler، واژگان یا split قدیمی برای fit جدید وارد نشد. قرارداد لایهٔ جدید، قاعدهٔ تساوی تقویمی و مد دودویی، schemaهای JSON، اندازهٔ بودجهٔ fixture و محدودیت خواندن CSV در `CONTRACT_FA.md` ثبت شده‌اند. رفتار partial_fit نیز در نسخهٔ نصب‌شده با آزمون فراخوانی یک‌epoch و کنترل دادهٔ ورودی بررسی شد. [مستندات رسمی scikit-learn 1.8](https://scikit-learn.org/1.8/modules/generated/sklearn.linear_model.SGDRegressor.html)

در توسعه، یک fixture تصادفی در یکی از بذرها والد مشترکِ مورد انتظار را تولید نکرد. حضور آن والد در fixture تثبیت شد و مجموعهٔ آزمون نهایی دوباره اجرا شد. فایل `SHA256SUMS.txt` در پوشهٔ phase3 برای تمام فایل‌های بسته، به‌جز خود فهرست، هش مسیر نسبی از ریشهٔ پروژه را نگه می‌دارد. پیاده‌سازی و تدوین این تحویل با کمک AI انجام شده است.
