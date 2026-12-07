# پروپوزال و سند جامع مشخصات فنی پروژه
## طراحی و پیاده‌سازی سامانه حسابداری، تسویه‌حساب و مدیریت نگهداری ناوگان سنگین (**Trili**)
### *Design and Implementation of an Offline-First Heavy Fleet Accounting, Settlement, and Maintenance Management System (PWA)*

---

## ۱. شناسنامه پروژه (Project Profile)

| مشخصه | جزئیات |
|:---|:---|
| **عنوان فارسی پروژه** | سامانه حسابداری، تسویه‌حساب و دفترچه نگهداری ناوگان تریلی و راننده (تریلی / Trili) |
| **عنوان انگلیسی پروژه** | Trili: Offline-First Heavy Fleet Accounting, Settlement & Preventive Maintenance PWA |
| **حوزه کاربردی** | مهندسی نرم‌افزار، سیستم‌های اطلاعاتی مالی (FinTech)، حمل‌ونقل هوشمند (Smart Logistics) |
| **نوع سامانه** | اپلیکیشن وب پیش‌رونده (Progressive Web App - PWA) با معماری Local-First و موبایل‌محور (Mobile-First RTL) |
| **فناوری‌های سمت سرور (Backend)** | Python 3.12، Flask 3.0.3، Flask-SQLAlchemy 3.1.1، SQLite 3 (WAL Mode)، Pillow 13.0.0، Gunicorn 22.0.0 |
| **فناوری‌های سمت کلاینت (Frontend)** | HTML5، CSS3 (RTL اختصاصی)، Vanilla JavaScript (ES6+)، Service Worker (v22)، IndexedDB (`TriliIDB`) |
| **حجم کل کدنویسی پروژه** | حدود **۹,۸۷۱ خط کد** (بک‌اند، مدل‌ها، فرانت‌اند، استایل، سرویس‌ورکر و تست‌های خودکار) |
| **وضعیت فعلی پروژه** | پیاده‌سازی کامل و آماده بهره‌برداری (Production-Ready) |

---

## ۲. چکیده (Abstract)

صنعت حمل‌ونقل بار جاده‌ای شریان حیاتی اقتصاد ایران بوده و بیش از ۹۰ درصد جابه‌جایی کالاهای کشور از این طریق انجام می‌شود. با این حال، نظام مالی و حسابداری میان **مالکان کشنده‌ها** و **رانندگان تریلی** همچنان مبتنی بر دفترچه‌های کاغذی، توافقات شفاهی و رسیدهای حرارتی آسیب‌پذیر است. این ساختار سنتی منجر به اختلافات شدید مالی بر سر سهم درصدی راننده، کمیسیون باربری، حق خواب (دموراژ)، هزینه‌های نقدی بین‌راهی و فراموشی سرویس‌های دوره‌ای موتور می‌شود. از سوی دیگر، قطعی مداوم اینترنت در جاده‌های کویری و مرزهای کشور، استفاده از سامانه‌های کاملاً ابری را در عمل غیرممکن می‌سازد.

پروژه **«تریلی (Trili)»** یک سامانه جامع حسابداری و مدیریت ناوگان سنگین است که بر پایه معماری **Local-First PWA** طراحی و پیاده‌سازی شده است. این سامانه با بهره‌گیری از **Service Worker** و پایگاه داده داخلی مرورگر (**IndexedDB**)، امکان ثبت بارنامه‌ها، محاسبه خودکار حق خواب (دموراژ)، ثبت مخارج جاده‌ای به همراه عکس فشرده‌شده فاکتور، تایید دوطرفه واریزی‌ها، تسویه‌حساب قطعی دوره‌ای (با انجماد اسناد در قالب JSON) و پایش کیلومتر تعویض روغن را به صورت **۱۰۰٪ آفلاین** فراهم می‌کند.

---

## ۳. بیان مسئله و ضرورت انجام پروژه (Problem Statement)

بررسی میدانی زیست‌بوم حمل‌ونقل سنگین در ایران نشان‌دهنده ۵ چالش ساختاری کلیدی است:

1. **اختلافات مالی در محاسبه سهم راننده و صافی کرایه:** در عرف باربری ایران، سهم راننده درصدی (معمولاً ۲۰٪ یا ۲۵٪) از «صافی کرایه پس از کسر کمیسیون پایانه» است. وجود پیش‌کرایه‌های نقدی دست راننده، مخارج پرداختی از جیب راننده و حق خواب (توقف در گمرک یا انبار) باعث پیچیدگی تراز پایان ماه و بروز تنش و بی‌اعتمادی میان مالک و راننده می‌شود.
2. **قطعی اینترنت در کریدورهای ترانزیتی:** رانندگان در مسیرهای بیابانی (مانند کریدور بندرعباس–تهران) و صفوف گمرکات مرزی بخش قابل‌توجهی از زمان خود را بدون پوشش شبکه سپری می‌کنند.
3. **نابودی اسناد و فاکتورهای حرارتی:** فیش‌های کارت‌خوان و پمپ‌بنزین روی کاغذ حرارتی چاپ می‌شوند و در گرمای داشبورد کامیون یا تماس با دست‌های روغنی طی چند روز کاملاً محو و ناخوانا می‌گردند.
4. **هزینه‌های سنگین استهلاک فنی:** کشنده‌های سنگین مدرن از سرمایه‌های بسیار گران‌قیمت به شمار می‌روند و فراموشی موعد تعویض روغن موتور یا فیلترها می‌تواند خسارت‌های فنی بسیار سنگینی به همراه داشته باشد.
5. **عدم انطباق نرم‌افزارهای حسابداری عمومی:** نرم‌افزارهایی مانند هلو یا سپیدار برای حسابداری دوبل شرکتی و دسکتاپ طراحی شده‌اند و از نظر ارگونومی کابین، اصطلاحات بومی باربری و کارکرد آفلاین موبایل برای رانندگان سنگین کاربردی ندارند.

---

## ۴. اهداف پروژه (Objectives)

### ۴.۱. هدف کلی
طراحی و پیاده‌سازی یک سامانه هوشمند، امن، سبک و کاملاً آفلاین برای شفاف‌سازی روابط مالی میان مالک تریلی و راننده، مدیریت هزینه‌های جاده‌ای و پایش نگهداری فنی کشنده‌های سنگین.

### ۴.۲. اهداف جزئی و کاربردی
- تفکیک امن سطح دسترسی بین **راننده** (ورود سریع بدون رمز برای ثبت عملیات روزانه) و **مالک** (محافظت‌شده با پین‌کد هش‌شده برای مدیریت قرارداد، تایید واریزی‌ها، تسویه و مشاهده سود خالص).
- خودکارسازی فرمول‌های بومی حمل‌ونقل شامل **کرایه ناخالص، کمیسیون باربری، کرایه صافی، حق خواب (دموراژ) متغیر و سهم درصدی طرفین**.
- پیاده‌سازی مکانیزم **تایید دوطرفه واریزی‌ها** با تشخیص هوشمند تراکنش‌های تکراری (Anti-Collision) بر اساس کد پیگیری بانکی.
- رفع محدودیت ۵ مگابایتی حافظه مرورگر با استقرار پایگاه داده **IndexedDB** برای نگهداری آفلاین صدها عکس فاکتور فشرده‌شده.
- ارائه **دفترچه سرویس دوره‌ای بر اساس کیلومتر** همراه با پل ارتباطی خودکار به بخش مخارج (Auto-Expense Bridge).
- تولید **صورت‌حساب رسمی و منجمدشده (`itemized_json`)** با قابلیت اشتراک‌گذاری یک‌کلیکی در پیام‌رسان‌های بومی (ایتا، روبیکا، واتساپ) و خروجی اکسل (CSV).

---

## ۵. نوآوری‌ها و وجوه تمایز پروژه (Innovations)

| محور نوآوری | شرح فنی و کاربردی |
|:---|:---|
| **معماری Local-First + IndexedDB** | برخلاف وب‌اپلیکیشن‌های عادی، هسته `LocalDB` با پشتوانه `TriliIDB` (IndexedDB) و حافظه نهان هم‌زمان (In-Memory Sync Cache) عمل می‌کند؛ یعنی حتی در صورت نبود کامل اینترنت و پر شدن سقف `localStorage`، سامانه بدون خطا و با سرعت آنی کار می‌کند. |
| **محاسبه‌گر پویای حق خواب (Demurrage)** | تعبیه چک‌باکس تعاملی در فرم بارنامه برای ثبت نرخ توافقی هر ۲۴ ساعت و تعداد روزهای توقف (حتی نیم‌روز) و افزودن خودکار آن به صافی بار بدون کسر کمیسیون باربری. |
| **انجماد اسناد تسویه (`itemized_json`)** | هنگام بستن حساب دوره، تصویر کامل و تغییرناپذیر کلیه بارنامه‌ها، مخارج و واریزی‌ها در ستون JSON ذخیره می‌شود تا تاریخچه مالی در آینده قابل تحریف نباشد (با امکان Rollback کنترل‌شده توسط مالک). |
| **پل خودکار سرویس به حسابداری** | اگر راننده هزینه تعویض روغن یا تعمیرگاه را در دفترچه سرویس ثبت کند و پرداخت‌کننده «راننده» باشد، سیستم به صورت خودکار یک سند هزینه در بخش مخارج ایجاد می‌کند تا طلب راننده تضمین شود. |
| **فشرده‌سازی تصویر سمت کلاینت** | کاهش حجم عکس‌های دوربین گوشی از ~۱۰ مگابایت به ۱۵۰–۳۰۰ کیلوبایت با استفاده از HTML5 Canvas قبل از ذخیره در IndexedDB یا ارسال در شبکه ضعیف جاده. |
| **بومی‌سازی کامل صنف باربری ایران** | پشتیبانی از تاریخ شمسی بومی، تبدیل خودکار ارقام فارسی/عربی، نمایش حروفی زنده مبالغ به تومان و پلاک زرد عمومی (حرف «ع») در هدر سامانه. |

---

## ۶. معماری سیستم و پشته فناوری (System Architecture)

سامانه از معماری **سه لایه ترکیبی (Hybrid Local-First Client + RESTful Flask Backend)** بهره می‌برد:

```mermaid
flowchart TB
    subgraph Client["لایه کلاینت (Mobile-First PWA)"]
        UI["رابط کاربری RTL (index.html + style.css)"]
        APP["هسته منطقی فرانت‌اند (app.js - 4437 خط)"]
        SW["Service Worker v22 (Cache-First Assets)"]
        IDB[("IndexedDB - TriliIDB\n(ذخیره آفلاین نامحدود عکس و داده)")]
        CANVAS["موتور فشرده‌سازی تصویر (HTML5 Canvas)"]
    end

    subgraph Server["لایه سرور (Python Flask API)"]
        API["RESTful API (app.py - 29 Endpoint)"]
        AUTH["احراز هویت و کنترل نقش (RBAC + PIN Hash)"]
        ORM["مدل‌های داده (SQLAlchemy ORM - models.py)"]
        AUDIT["موتور ثبت ممیزی (Audit Trail)"]
    end

    subgraph Storage["لایه پایداری سرور"]
        DB[("SQLite 3 (WAL Mode)\ntrili.db")]
        FS["پوشه آپلود تصاویر (/uploads)"]
    end

    UI <--> APP
    APP <--> CANVAS
    APP <--> IDB
    UI <--> SW
    APP -- "همگام‌سازی پس‌زمینه (JSON/REST)" --> API
    API --> AUTH
    API --> ORM
    API --> AUDIT
    ORM <--> DB
    API <--> FS
```

### ساختار فایل‌ها و آمار سورس‌کد

| فایل | نقش در سامانه | تعداد خطوط |
|:---|:---|:---:|
| [app.py](file:///c:/Users/Raahbar/.gemini/antigravity/scratch/trili/app.py) | سرور Flask، ۲۹ مسیر REST API، احراز هویت، مهاجرت خودکار دیتابیس و خروجی‌ها | ۹۵۸ خط |
| [models.py](file:///c:/Users/Raahbar/.gemini/antigravity/scratch/trili/models.py) | تعریف ۷ جدول پایگاه‌داده SQLAlchemy و منطق محاسبه سهم و دموراژ | ۳۳۶ خط |
| [static/index.html](file:///c:/Users/Raahbar/.gemini/antigravity/scratch/trili/static/index.html) | ساختار SPA، داشبوردها، تب‌ها و مودال‌های ثبت بارنامه، خرج، واریزی، تسویه و سرویس | ۱,۴۸۳ خط |
| [static/js/app.js](file:///c:/Users/Raahbar/.gemini/antigravity/scratch/trili/static/js/app.js) | موتور `TriliIDB` و `LocalDB`، مدیریت وضعیت، محاسبات زنده، تقویم شمسی و اشتراک‌گذاری | ۴,۴۳۷ خط |
| [static/css/style.css](file:///c:/Users/Raahbar/.gemini/antigravity/scratch/trili/static/css/style.css) | طراحی واکنش‌گرا، موبایل‌محور، راست‌به‌چپ و هویت بصری پلاک سنگین ایران | ۲,۰۵۳ خط |
| [static/sw.js](file:///c:/Users/Raahbar/.gemini/antigravity/scratch/trili/static/sw.js) | سرویس‌ورکر نسخه ۲۲ با استراتژی Cache-First برای فایل‌های ایستا و عبور مستقیم API | ۹۷ خط |
| [tests/test_challenger_verification.py](file:///c:/Users/Raahbar/.gemini/antigravity/scratch/trili/tests/test_challenger_verification.py) | مجموعه ۱۵ آزمون واحد و یکپارچه‌سازی برای صحت فرمول‌ها، امنیت و دموراژ | ۵۰۷ خط |

---

## ۷. طراحی پایگاه داده (Database Schema & ERD)

پایگاه داده سامانه در SQLite 3 (با فعال‌سازی `PRAGMA journal_mode=WAL` جهت هم‌زمانی بالا و جلوگیری از قفل شدن دیتابیس) شامل **۷ موجودیت اصلی** است:

```mermaid
erDiagram
    SETTING {
        int id PK
        string owner_name
        string driver_name
        string plate_number
        string truck_model
        float driver_share_percent
        string driver_share_basis
        string owner_pin
    }
    TRIP {
        int id PK
        string bill_number
        string origin
        string destination
        bigint total_freight
        bigint commission_fee
        bool has_demurrage
        float demurrage_days
        bigint demurrage_daily_rate
        bigint demurrage_amount
        bigint net_freight
        bigint driver_share_amount
        bigint owner_share_amount
        bigint cash_received_by_driver
        bool is_settled
        int settlement_id FK
    }
    EXPENSE {
        int id PK
        int trip_id FK
        string category
        bigint amount
        string paid_by
        string receipt_image
        bool is_settled
        int settlement_id FK
    }
    ADVANCE_PAYMENT {
        int id PK
        string payer
        bigint amount
        string tracking_code
        bool is_approved
        bool is_settled
        int settlement_id FK
    }
    SETTLEMENT {
        int id PK
        string title
        string settlement_date
        bigint total_driver_credit
        bigint total_driver_debit
        bigint adjustment_amount
        bigint final_balance
        bigint owner_net_profit
        text itemized_json
    }
    SERVICE_LOG {
        int id PK
        string service_type
        string service_category
        bigint current_km
        bigint next_km
        bigint cost
        string paid_by
    }
    AUDIT_LOG {
        int id PK
        string action
        string entity_type
        int entity_id
        string actor_role
        text details
    }

    SETTLEMENT ||--o{ TRIP : "شامل بارنامه‌ها"
    SETTLEMENT ||--o{ EXPENSE : "شامل مخارج"
    SETTLEMENT ||--o{ ADVANCE_PAYMENT : "شامل واریزی‌ها"
    TRIP ||--o{ EXPENSE : "مخارج مرتبط با بار"
```

---

## ۸. منطق ریاضی و فرمول‌های مالی سامانه

تمامی محاسبات مالی در هر دو سمت کلاینت (`app.js`) و سرور (`models.py` و `app.py`) به صورت هم‌سان و با محافظت در برابر مقادیر منفی (`max(0, ...)`) پیاده‌سازی شده‌اند:

1. **حق خواب (دموراژ):**
   $$\text{Demurrage} = \begin{cases} \text{round}(\text{Days} \times \text{DailyRate}) & \text{if } \text{has\_demurrage} = \text{True} \\ 0 & \text{otherwise} \end{cases}$$

2. **کرایه صافی بارنامه (Net Freight):**
   $$\text{NetFreight} = \max(0, \text{TotalFreight} - \text{CommissionFee}) + \text{Demurrage}$$

3. **سهم راننده و سهم مالک:**
   $$\text{DriverShare} = \begin{cases} \text{round}(\text{NetFreight} \times \frac{P}{100}) & \text{مبنای صافی (استاندارد)} \\ \text{round}((\text{TotalFreight} + \text{Demurrage}) \times \frac{P}{100}) & \text{مبنای ناخالص} \end{cases}$$
   $$\text{OwnerShare} = \max(0, \text{NetFreight} - \text{DriverShare})$$

4. **تراز نهایی تسویه‌حساب دوره‌ای (Settlement Balance):**
   $$\text{TotalDriverCredit} = \sum \text{DriverShare} + \sum \text{DriverPaidExpenses} + \sum \text{ApprovedDriverTransfers} + \text{Bonus}$$
   $$\text{TotalDriverDebit} = \sum \text{CashCollectedByDriver} + \sum \text{OwnerAdvances} + \text{Penalty}$$
   $$\text{FinalBalance} = \text{TotalDriverCredit} - \text{TotalDriverDebit}$$
   *(مقدار مثبت = مالک به راننده بدهکار است؛ مقدار منفی = راننده باید به مالک بازگرداند)*

5. **سود خالص مالک تریلی در دوره:**
   $$\text{OwnerNetProfit} = (\sum \text{NetFreight} - \sum \text{DriverShare}) - \sum \text{AllExpenses} - \text{Adjustment}$$

---

## ۹. مشخصات رابط برنامه‌نویسی (REST API Endpoints)

سامانه دارای **۲۹ مسیر (Endpoint)** استاندارد RESTful است:

| گروه عملیاتی | مسیرها (Endpoints) | متدها | سطح دسترسی |
|:---|:---|:---:|:---|
| **احراز هویت و تنظیمات** | `/api/auth/verify-owner-pin`, `/api/auth/logout`, `/api/settings` | `GET`, `POST` | عمومی / مالک |
| **داشبورد و خلاصه مالی** | `/api/summary` | `GET` | راننده و مالک (خروجی تفکیکی) |
| **مدیریت بارنامه‌ها** | `/api/trips`, `/api/trips/<id>` | `GET`, `POST`, `DELETE` | ثبت: هر دو / حذف: فقط مالک |
| **مخارج جاده‌ای** | `/api/expenses`, `/api/expenses/<id>` | `GET`, `POST`, `DELETE` | ثبت: هر دو / حذف: فقط مالک |
| **واریزی‌ها و مساعده** | `/api/payments`, `/api/payments/<id>/approve`, `/reject`, `/export/csv` | `GET`, `POST`, `DELETE` | تایید/رد/اکسل: فقط مالک |
| **تسویه‌حساب دوره‌ای** | `/api/settlements`, `/api/settlements/<id>` | `GET`, `POST`, `DELETE` | مشاهده: هر دو / صدور و لغو: مالک |
| **دفترچه سرویس فنی** | `/api/services`, `/api/services/<id>` | `GET`, `POST`, `DELETE` | ثبت: هر دو / حذف: فقط مالک |
| **ممیزی، آپلود و بکاپ** | `/api/audit-logs`, `/api/upload`, `/api/backup/download` | `GET`, `POST` | لاگ و بکاپ: فقط مالک |

---

## ۱۰. امنیت و آزمون‌های نرم‌افزار (Security & Testing)

### ۱۰.۱. سازوکارهای امنیتی
- **هش کردن رمز عبور مالک:** استفاده از `werkzeug.security` (`generate_password_hash` / `check_password_hash`) و نشست ایمن Flask.
- **حفاظت در برابر دستکاری نقش:** بررسی مجوز `owner` در سمت سرور برای عملیات حساس (حذف اسناد، تایید واریزی، صدور یا لغو تسویه، دانلود دیتابیس و تغییر تنظیمات).
- **پیشگیری از حملات XSS و فایل‌های مخرب:** ایمن‌سازی خروجی‌های HTML در فرانت‌اند (`escapeHTML`) و محدودسازی آپلود به فرمت‌های مجاز تصویری با نام‌گذاری تصادفی UUID.
- **ممیزی کامل (`AuditLog`):** ثبت خودکار تمام رویدادهای ایجاد، ویرایش، حذف، تایید و تسویه با ذکر نقش کاربر و زمان دقیق.

### ۱۰.۲. آزمون‌های خودکار (Automated Testing)
فایل [tests/test_challenger_verification.py](file:///c:/Users/Raahbar/.gemini/antigravity/scratch/trili/tests/test_challenger_verification.py) شامل **۱۵ تست جامع** است که همگی با موفقیت ۱۰۰٪ اجرا شده‌اند:
- تست حالات مرزی ریاضی (کمیسیون بزرگ‌تر یا مساوی کرایه، ورودی‌های منفی، مبنای خالص و ناخالص).
- تست پروتکل ضد تکرار واریزی‌ها (HTTP 400 برای کد پیگیری تکراری و HTTP 409 برای مبلغ و تاریخ مشابه).
- تست تفکیک دسترسی مالک و راننده (مسدودسازی عملیات غیرمجاز راننده با HTTP 403).
- تست سناریوی کامل تسویه‌حساب ماهانه، پاداش، انجماد `itemized_json` و بازگردانی (Rollback).
- تست پل خودکار ثبت هزینه از دفترچه سرویس (`Auto-Expense Bridge`).
- تست کامل محاسبه‌گر حق خواب و دموراژ (در حالت فعال، غیرفعال و از طریق API).

---

## ۱۱. چشم‌انداز توسعه آینده (Future Work)

فازهای توسعه‌ای آتی سامانه شامل موارد زیر است:
1. **ثبت صوتی بارنامه و مخارج (Voice Logging):** استفاده از Web Speech API برای ثبت بدون تایپ در تاریکی کابین.
2. **نویسه‌خوان هوشمند فاکتورها (OCR):** استخراج خودکار مبلغ و کد پیگیری از روی عکس فیش پوز و بارنامه.
3. **ردیاب هوشمند سهمیه سوخت گازوئیل:** تفکیک سهمیه یارانه‌ای از گازوئیل آزاد بر اساس پیمایش بارنامه‌ها.
4. **مدیریت ناوگان چندکامیونه (Multi-Truck) و راننده کمکی (Co-Driver):** پشتیبانی از چند کشنده در یک پنل برای شرکت‌ها و تقسیم کارکرد بین دو راننده.
