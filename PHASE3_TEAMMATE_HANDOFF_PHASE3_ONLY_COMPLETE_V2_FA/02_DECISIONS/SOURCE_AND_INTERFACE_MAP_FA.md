# نقشهٔ منابع و اتصال اجزای فاز سوم
این فایل راهبری است؛ schema واقعی را با خود کد و فایل‌ها تطبیق بده. نام‌های پیشنهادی artifactهای فاز سوم در پرامپت قرارداد فنی هستند، نه شواهد موجود یا تصمیم‌های علمی تازه.

| نیاز | مسیر نسبت به ریشه بسته | نقش |
|---|---|---|
| الزام رسمی | 01_OFFICIAL_SOURCES/da_p.pdf صفحات ۱۰–۱۲ | مرجع درجه یک؛ ۹ الزام مشترک، ۵ الزام مسیر B، پنج خروجی تحویل |
| مباحث درس | 01_OFFICIAL_SOURCES/lecture01.pdf، slides02.pdf تا slides10.pdf، data_analytics_course_fa.ipynb.ipynb | آموزش و منابع |
| سؤال و واحد تحلیل | 02_PHASE1_AS_SUBMITTED/amazon-reviews-analytics/PROJECT_CARD.md و 03_PHASE2_CURRENT/PROJECT_CARD.md، بخش ۶ | کارت‌های نهایی |
| گزارش فاز اول و دوم | 02_PHASE1_AS_SUBMITTED/amazon-reviews-analytics/reports/phase1.pdf و 03_PHASE2_CURRENT/reports/phase2.pdf | گزارش تحویل‌شده |
| اختلاف معیار تاریخی | 02_PHASE1_AS_SUBMITTED/amazon-reviews-analytics/reports/phase1/eda/full/RESEARCH_CONTRACT_E01.json | paired squared loss تاریخی؛ D01 جدید مقدم |
| اختلاف شمار | 02_PHASE1_AS_SUBMITTED/amazon-reviews-analytics/reports/phase1/eda/VERIFIED_REPORT_METRICS.json و reports/phase1.md (در همان شاخه پروژه) | conflict_excluded و سناریوی حفظ تعارض؛ ممیزی A02 |
| اعتبار و cohort | 03_PHASE2_CURRENT/data_preparation/ingest.py، scan_reviews.py؛ prepare.py؛ data/README_PHASE2.md | مسیر واقعی تولید cohort و خروجی raw |
| محاسبه ویژگی | 03_PHASE2_CURRENT/data_preparation/features.py و documentation/FEATURE_DICTIONARY.csv | make_features، FEATURE_GROUPS، FEATURE_PRE_TRANSFORMS؛ ۴۰ ستون |
| تقسیم و scaler قدیم | 03_PHASE2_CURRENT/data_preparation/split_scale.py | بررسی فرق split هش seed42 با D04؛ استفاده مجدد از آمار قدیمی ممنوع |
| بازنمایی و قرارداد | 03_PHASE2_CURRENT/feature_representation/aggregation.py، semantic.py، pipeline.py، classical.py، numeric.py، contracts.py، partner.py | E5_M_l2؛ wrapperهای قدیمی split hash و scaled input دارند؛ adapter جدید لازم |
| نسخه وابستگی | 03_PHASE2_CURRENT/requirements.txt، requirements-representation.txt، requirements-embedding-models.txt | نسخه‌های مبنا، نه الزام نصب مدل سنگین امشب |
| نتیجه تاریخی | 03_PHASE2_CURRENT/results/RESULTS_MATCHED.csv، SAMPLE_DESCRIPTIVES.json، posthoc_next_ten.csv و config/analysis/CLUSTERING_ANALYSIS_PLAN.json | صرفاً شواهد توصیفی؛ نه پیش‌بینی |
| داده کوچک و شواهد | 06_PRIVATE_EVIDENCE_ARCHIVE/PHASE1_PHASE2_FULL_HISTORICAL_PRIVATE.zip | زیرمسیر real_inputs/representation_audit/samples/balanced/ شامل reviews_cohort.jsonl، sampling_manifest.json و features_scaled.csv.gz؛ محدود به ۵۱۲ Train تاریخی |
| رسیدهای سراسری | همان ZIP تاریخی: real_inputs/representation_audit/evidence/real_full.json و runs/full/manifest.json | رسید، نه full vectors یا dataset کامل |
| تصمیم‌های جدید | 07_PHASE3_TONIGHT/PHASE3_SCIENTIFIC_DECISION_LOG_FA.md | نسخه ۴۲؛ تمام دلایل و منابع، ۳۰ تصمیم اصلی/تکمیلی و بازنگری‌ها |
| ممیزی جدید | 07_PHASE3_TONIGHT/PHASE3_DESIGN_AUDIT_FA.md | موانع A01–A06 و ماتریس الزام‌ها |

## رابط پیشنهادی برای ادامه گروهی
ورودی واقعی ابتدا با منشأ و سیاست cohort تأیید شود. `category,parent_asin` کلید ردیف؛ `parent_asin` گروه جهانی. تاریخ‌های t5/t15 و label در sidecar جدا، نه X. ترتیب پایدار کلید و join صریح. `old_split` اگر آمده صرفاً برای trace؛ `split` جدید پس از gate. هر model runner دسته/بازو/خانواده، X Train/Val و y جدا، preprocessing artifact و schema یکسان، فایل config، predictions keyed و logs را مصرف/تولید کند؛ test در مرحله جدا پس از freeze.
الزامات فعلی: preflight، split، preprocessing، B0/B1 و metrics. B2 در صورت زمان. runner سایر مدل‌ها، E5 full، tuning واقعی، bootstrap، تحلیل خطا و گزارش نهایی بعد از امشب. تصمیم‌ها و فضای tuning بعدی در دفترچهٔ همراه ثبت شده‌اند.
## مرزهای حل‌نشده
A01 فایل کامل در دسترس این بسته نیست؛ A02 سیاست نهایی تعارض جامعه؛ A03 همپوشانی تاریخی Test و نحوه برخورد؛ امکان‌پذیری جفت مرز واقعی و سرعت استخراج/مدل‌ها. هیچ عدد جدیدی قطعی نیست. نحوه انتخاب و وضعیت gate را شفاف به دانشجو منتقل کن. 
