import os
import io
import csv
import uuid
from datetime import datetime
from flask import Flask, request, jsonify, send_from_directory, send_file, Response, session
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy.orm import joinedload
from sqlalchemy import event
from sqlalchemy.engine import Engine
from models import db, Setting, Trip, Expense, AdvancePayment, Settlement, AuditLog, ServiceLog

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app = Flask(__name__, static_folder='static', static_url_path='')
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'trili-secure-fleet-key-1405')
app.config['SQLALCHEMY_DATABASE_URI'] = f"sqlite:///{os.path.join(BASE_DIR, 'trili.db')}"
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024 # 16 MB
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'

db.init_app(app)

@event.listens_for(Engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA busy_timeout=10000")
    cursor.close()

def get_current_role():
    if session.get('role') == 'owner':
        return 'owner'
    r = request.headers.get('X-Role') or request.args.get('role')
    if r == 'owner':
        if session.get('role') == 'owner' or request.remote_addr in ('127.0.0.1', '::1', 'localhost'):
            return 'owner'
    return 'driver'

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp', 'gif'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# ----------------- QA & Data Sanitization Helpers -----------------
def normalize_digits(value):
    """Convert Persian and Arabic numerals to standard English digits."""
    if value is None:
        return ""
    if not isinstance(value, str):
        value = str(value)
    persian_digits = '۰۱۲۳۴۵۶۷۸۹'
    arabic_digits = '٠١٢٣٤٥٦٧٨٩'
    for i in range(10):
        value = value.replace(persian_digits[i], str(i)).replace(arabic_digits[i], str(i))
    return value.strip()

def parse_int_safe(value, default=0, allow_negative=False):
    """Safely parse integer from raw string, preventing negative values, float inaccuracies, and OverflowError."""
    if value is None:
        return default
    s = normalize_digits(value).replace(',', '').replace('،', '').replace('٫', '.')
    try:
        val = int(round(float(s)))
        return val if allow_negative else max(0, val)
    except (ValueError, TypeError, OverflowError):
        return default

def parse_float_safe(value, default=0.0):
    if value is None:
        return default
    s = normalize_digits(value).replace(',', '').replace('،', '').replace('٫', '.')
    try:
        val = float(s)
        return max(0.0, val)
    except (ValueError, TypeError, OverflowError):
        return default

# ----------------- Audit Trail Logging -----------------
def record_audit(action, entity_type, entity_id, actor_role, details):
    try:
        audit = AuditLog(
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            actor_role=actor_role,
            details=details
        )
        db.session.add(audit)
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        print(f"Audit log error: {e}")

# ----------------- Database Init & Auto-Migration -----------------
def init_db():
    with app.app_context():
        db.create_all()
        # Safe column migration for SQLite
        try:
            with db.engine.connect() as conn:
                existing_cols = [row[1] for row in conn.execute(db.text("PRAGMA table_info(settings)")).fetchall()]
                if 'owner_pin' not in existing_cols:
                    conn.execute(db.text("ALTER TABLE settings ADD COLUMN owner_pin VARCHAR(50) DEFAULT '1234'"))
                if 'driver_share_basis' not in existing_cols:
                    conn.execute(db.text("ALTER TABLE settings ADD COLUMN driver_share_basis VARCHAR(20) DEFAULT 'net'"))
                
                exp_cols = [row[1] for row in conn.execute(db.text("PRAGMA table_info(expenses)")).fetchall()]
                if 'liability' not in exp_cols:
                    conn.execute(db.text("ALTER TABLE expenses ADD COLUMN liability VARCHAR(30) DEFAULT 'owner_machine'"))

                pay_cols = [row[1] for row in conn.execute(db.text("PRAGMA table_info(advance_payments)")).fetchall()]
                if 'payer' not in pay_cols:
                    conn.execute(db.text("ALTER TABLE advance_payments ADD COLUMN payer VARCHAR(20) DEFAULT 'owner'"))
                if 'is_approved' not in pay_cols:
                    conn.execute(db.text("ALTER TABLE advance_payments ADD COLUMN is_approved BOOLEAN DEFAULT 1"))

                set_cols = [row[1] for row in conn.execute(db.text("PRAGMA table_info(settlements)")).fetchall()]
                if 'carried_forward_balance' not in set_cols:
                    conn.execute(db.text("ALTER TABLE settlements ADD COLUMN carried_forward_balance BIGINT DEFAULT 0"))
                if 'driver_transfers_to_owner' not in set_cols:
                    conn.execute(db.text("ALTER TABLE settlements ADD COLUMN driver_transfers_to_owner BIGINT DEFAULT 0"))
                if 'adjustment_amount' not in set_cols:
                    conn.execute(db.text("ALTER TABLE settlements ADD COLUMN adjustment_amount BIGINT DEFAULT 0"))
                if 'adjustment_desc' not in set_cols:
                    conn.execute(db.text("ALTER TABLE settlements ADD COLUMN adjustment_desc VARCHAR(255)"))
                if 'owner_net_profit' not in set_cols:
                    conn.execute(db.text("ALTER TABLE settlements ADD COLUMN owner_net_profit BIGINT DEFAULT 0"))
                if 'itemized_json' not in set_cols:
                    conn.execute(db.text("ALTER TABLE settlements ADD COLUMN itemized_json TEXT"))

                serv_cols = [row[1] for row in conn.execute(db.text("PRAGMA table_info(service_logs)")).fetchall()]
                if 'service_category' not in serv_cols:
                    conn.execute(db.text("ALTER TABLE service_logs ADD COLUMN service_category VARCHAR(50) DEFAULT 'service'"))
                if 'shop_name' not in serv_cols:
                    conn.execute(db.text("ALTER TABLE service_logs ADD COLUMN shop_name VARCHAR(150)"))

                trip_cols = [row[1] for row in conn.execute(db.text("PRAGMA table_info(trips)")).fetchall()]
                if 'has_demurrage' not in trip_cols:
                    conn.execute(db.text("ALTER TABLE trips ADD COLUMN has_demurrage BOOLEAN DEFAULT 0"))
                if 'demurrage_days' not in trip_cols:
                    conn.execute(db.text("ALTER TABLE trips ADD COLUMN demurrage_days FLOAT DEFAULT 0.0"))
                if 'demurrage_daily_rate' not in trip_cols:
                    conn.execute(db.text("ALTER TABLE trips ADD COLUMN demurrage_daily_rate BIGINT DEFAULT 0"))
                if 'demurrage_amount' not in trip_cols:
                    conn.execute(db.text("ALTER TABLE trips ADD COLUMN demurrage_amount BIGINT DEFAULT 0"))

                conn.commit()
        except Exception as e:
            print(f"Migration notice: {e}")

        # Seed default settings if empty
        if not Setting.query.first():
            default_setting = Setting(
                owner_name='مالک تریلی',
                driver_name='راننده محترم',
                plate_number='۱۲ ع ۳۴۵ ایران ۲۱',
                truck_model='تریلی ولوو FH500',
                driver_share_percent=20.0,
                driver_share_basis='net',
                owner_pin='1234'
            )
            db.session.add(default_setting)
            db.session.commit()
            record_audit('CREATE', 'Setting', default_setting.id, 'system', 'مقادیر اولیه سیستم با موفقیت ثبت شد.')

# ----------------- Static & Web Routes -----------------
@app.route('/')
def index():
    return send_from_directory('static', 'index.html')

@app.route('/sw.js')
def service_worker():
    response = send_from_directory('static', 'sw.js')
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response.headers['Content-Type'] = 'application/javascript'
    return response

@app.after_request
def set_security_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'SAMEORIGIN'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    return response

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], secure_filename(filename))

# ----------------- Auth & Settings API -----------------
@app.route('/api/auth/verify-owner-pin', methods=['POST'])
def verify_owner_pin():
    data = request.json or {}
    pin = normalize_digits(data.get('pin', ''))
    s = Setting.query.first()
    stored_pin = s.owner_pin if s and s.owner_pin else '1234'
    
    is_valid = False
    if stored_pin.startswith(('scrypt:', 'pbkdf2:')):
        is_valid = check_password_hash(stored_pin, pin)
    else:
        is_valid = (pin == normalize_digits(stored_pin))
        if is_valid and s:
            # Upgrade plaintext pin to hash automatically
            s.owner_pin = generate_password_hash(pin)
            db.session.commit()

    if is_valid:
        session['role'] = 'owner'
        session.permanent = True
        record_audit('LOGIN', 'Auth', s.id if s else 0, 'owner', 'ورود موفق به پنل مدیریت مالک')
        return jsonify({'status': 'success', 'message': 'رمز عبور صحیح است'})
    
    record_audit('LOGIN_FAILED', 'Auth', s.id if s else 0, 'driver', 'تلاش ناموفق برای ورود به پنل مالک با رمز اشتباه')
    return jsonify({'status': 'error', 'message': 'رمز عبور پنل مالک نادرست است'}), 401

@app.route('/api/auth/logout', methods=['POST', 'GET'])
def logout_owner():
    session.pop('role', None)
    return jsonify({'status': 'success', 'message': 'با موفقیت خارج شدید'})

@app.route('/api/settings', methods=['GET'])
def get_settings():
    s = Setting.query.first()
    if not s:
        s = Setting()
        db.session.add(s)
        db.session.commit()
    return jsonify(s.to_dict())

@app.route('/api/settings', methods=['POST'])
def update_settings():
    actor_role = get_current_role()
    if actor_role != 'owner':
        return jsonify({'status': 'error', 'message': 'فقط مالک مجاز به تغییر تنظیمات قرارداد است.'}), 403
    s = Setting.query.first()
    if not s:
        s = Setting()
        db.session.add(s)
    data = request.json or {}
    
    s.owner_name = (data.get('owner_name') or s.owner_name or '').strip()
    s.driver_name = (data.get('driver_name') or s.driver_name or '').strip()
    s.plate_number = normalize_digits(data.get('plate_number') or s.plate_number or '').strip()
    s.truck_model = (data.get('truck_model') or s.truck_model or '').strip()
    s.driver_share_percent = parse_float_safe(data.get('driver_share_percent'), s.driver_share_percent)
    s.driver_share_basis = data.get('driver_share_basis') or s.driver_share_basis
    
    new_pin = normalize_digits(data.get('owner_pin') or '').strip()
    if new_pin:
        s.owner_pin = generate_password_hash(new_pin)
        
    db.session.commit()
    record_audit('UPDATE', 'Setting', s.id, actor_role, f"تنظیمات قرارداد و خودرو به‌روزرسانی شد. درصد: {s.driver_share_percent}٪")
    return jsonify({'status': 'success', 'settings': s.to_dict()})

# ----------------- Summary / Dashboard API -----------------
@app.route('/api/summary', methods=['GET'])
def get_summary():
    setting = Setting.query.first()
    driver_pct = setting.driver_share_percent if setting else 20.0
    role = request.args.get('role', 'driver')

    # Unsettled records query with index efficiency
    unsettled_trips = Trip.query.filter_by(is_settled=False).all()
    unsettled_expenses = Expense.query.filter_by(is_settled=False).all()
    unsettled_payments = AdvancePayment.query.filter_by(is_settled=False).all()

    total_freight_unsettled = sum(t.total_freight or 0 for t in unsettled_trips)
    net_freight_unsettled = sum(t.net_freight or 0 for t in unsettled_trips)
    driver_share_unsettled = sum(t.driver_share_amount or 0 for t in unsettled_trips)
    owner_share_unsettled = sum(t.owner_share_amount or 0 for t in unsettled_trips)
    driver_cash_collected = sum(t.cash_received_by_driver or 0 for t in unsettled_trips)

    # Driver expenses (Owner liability paid by driver from pocket -> Credited to Driver)
    driver_paid_expenses = sum(e.amount for e in unsettled_expenses if e.paid_by == 'driver')
    owner_paid_expenses = sum(e.amount for e in unsettled_expenses if e.paid_by == 'owner')
    
    # Two-way payments:
    # 1. Driver transfers to Owner (واریزی راننده به حساب صاحب ماشین -> فقط موارد تایید شده به بستانکاری اضافه می‌شوند)
    driver_transfers_to_owner = sum(p.amount for p in unsettled_payments if getattr(p, 'payer', 'owner') == 'driver' and getattr(p, 'is_approved', True))
    pending_driver_transfers_list = [p for p in unsettled_payments if getattr(p, 'payer', 'owner') == 'driver' and not getattr(p, 'is_approved', True)]
    pending_driver_transfers = sum(p.amount for p in pending_driver_transfers_list)
    pending_transfers_count = len(pending_driver_transfers_list)

    # 2. Advances paid by Owner to Driver (مساعده مالک به راننده -> بدهکاری راننده)
    advances_paid_by_owner = sum(p.amount for p in unsettled_payments if getattr(p, 'payer', 'owner') != 'driver')

    # Strict Accounting Formula:
    # Driver Credit (طلب راننده) = Earned Share + Road Expenses Paid by Driver + Money transferred to Owner (Approved)
    driver_total_credit = driver_share_unsettled + driver_paid_expenses + driver_transfers_to_owner
    # Driver Debit (بدهی راننده) = Cash collected by Driver on waybills + Advances paid by Owner
    driver_total_debit = driver_cash_collected + advances_paid_by_owner
    # Final Balance (+ Owner owes driver, - Driver owes owner)
    final_balance = driver_total_credit - driver_total_debit

    # Latest oil change reminder (BUG-01 & search resiliency)
    latest_oil = ServiceLog.query.filter(ServiceLog.service_type.contains('روغن')).order_by(ServiceLog.id.desc()).first()
    if not latest_oil:
        latest_oil = ServiceLog.query.order_by(ServiceLog.id.desc()).first()
    latest_oil_dict = latest_oil.to_dict() if latest_oil else None

    # Data Masking for Driver Role (Strict Security & Privacy)
    if role == 'driver':
        latest_settlement = Settlement.query.order_by(Settlement.id.desc()).first()
        carried_forward = latest_settlement.final_balance if latest_settlement else 0
        return jsonify({
            'role': 'driver',
            'driver_percent': driver_pct,
            'unsettled_trips_count': len(unsettled_trips),
            'driver_share_unsettled': driver_share_unsettled,
            'driver_cash_collected': driver_cash_collected,
            'driver_paid_expenses': driver_paid_expenses,
            'driver_transfers_to_owner': driver_transfers_to_owner,
            'pending_driver_transfers': pending_driver_transfers,
            'pending_transfers_count': pending_transfers_count,
            'advances_paid': advances_paid_by_owner,
            'driver_total_credit': driver_total_credit,
            'driver_total_debit': driver_total_debit,
            'final_balance': final_balance,
            'carried_forward_balance': carried_forward,
            'net_profit': 0,
            'latest_oil_service': latest_oil_dict
        })

    # Carry-forward balance from previous settlements
    latest_settlement = Settlement.query.order_by(Settlement.id.desc()).first()
    carried_forward = latest_settlement.final_balance if latest_settlement else 0

    # Owner Full Analytics
    all_trips = Trip.query.all()
    all_expenses = Expense.query.all()
    total_lifetime_freight = sum(t.net_freight or 0 for t in all_trips)
    total_lifetime_expenses = sum(e.amount for e in all_expenses)
    total_lifetime_driver_share = sum(t.driver_share_amount or 0 for t in all_trips)
    # Deduct driver share from net freight for accurate owner truck profit
    net_truck_profit = total_lifetime_freight - total_lifetime_driver_share - total_lifetime_expenses

    return jsonify({
        'role': 'owner',
        'driver_percent': driver_pct,
        'unsettled_trips_count': len(unsettled_trips),
        'total_freight_unsettled': total_freight_unsettled,
        'net_freight_unsettled': net_freight_unsettled,
        'total_net_freight_unsettled': net_freight_unsettled,
        'total_expenses_unsettled': driver_paid_expenses + owner_paid_expenses,
        'driver_share_unsettled': driver_share_unsettled,
        'owner_share_unsettled': owner_share_unsettled,
        'driver_cash_collected': driver_cash_collected,
        'driver_paid_expenses': driver_paid_expenses,
        'owner_paid_expenses': owner_paid_expenses,
        'driver_transfers_to_owner': driver_transfers_to_owner,
        'pending_driver_transfers': pending_driver_transfers,
        'pending_transfers_count': pending_transfers_count,
        'advances_paid': advances_paid_by_owner,
        'driver_total_credit': driver_total_credit,
        'driver_total_debit': driver_total_debit,
        'final_balance': final_balance,
        'carried_forward_balance': carried_forward,
        'net_profit': net_truck_profit,
        'latest_oil_service': latest_oil_dict,
        'lifetime': {
            'total_trips': len(all_trips),
            'total_net_freight': total_lifetime_freight,
            'total_expenses': total_lifetime_expenses,
            'total_driver_share': total_lifetime_driver_share,
            'net_profit': net_truck_profit
        }
    })

# ----------------- Trips API -----------------
@app.route('/api/trips', methods=['GET'])
def get_trips():
    status_filter = request.args.get('status', 'all')
    query = Trip.query.options(joinedload(Trip.expenses)).order_by(Trip.id.desc())
    if status_filter == 'unsettled':
        query = query.filter_by(is_settled=False)
    elif status_filter == 'settled':
        query = query.filter_by(is_settled=True)
    trips = query.all()
    return jsonify([t.to_dict() for t in trips])

@app.route('/api/trips', methods=['POST'])
def add_trip():
    data = request.json or {}
    actor_role = get_current_role()
    setting = Setting.query.first()
    default_pct = setting.driver_share_percent if setting else 20.0
    basis = setting.driver_share_basis if setting else 'net'

    pct = parse_float_safe(data.get('driver_share_percent'), default_pct)
    has_demurrage = bool(data.get('has_demurrage'))
    demurrage_days = parse_float_safe(data.get('demurrage_days'))
    demurrage_daily_rate = parse_int_safe(data.get('demurrage_daily_rate'))

    trip = Trip(
        trip_number=normalize_digits(data.get('trip_number')),
        bill_number=normalize_digits(data.get('bill_number')),
        origin=(data.get('origin') or '').strip(),
        destination=(data.get('destination') or '').strip(),
        cargo_type=(data.get('cargo_type') or '').strip(),
        weight_tons=parse_float_safe(data.get('weight_tons')),
        loading_date=normalize_digits(data.get('loading_date')),
        discharge_date=normalize_digits(data.get('discharge_date')),
        total_freight=parse_int_safe(data.get('total_freight')),
        commission_fee=parse_int_safe(data.get('commission_fee')),
        has_demurrage=has_demurrage,
        demurrage_days=demurrage_days,
        demurrage_daily_rate=demurrage_daily_rate,
        driver_share_percent=pct,
        cash_received_by_driver=parse_int_safe(data.get('cash_received_by_driver')),
        notes=(data.get('notes') or '').strip()
    )
    trip.calculate_shares(basis=basis)
    db.session.add(trip)
    db.session.commit()
    
    demurrage_info = f" [با حق خواب: {trip.demurrage_amount:,} تومان]" if trip.has_demurrage and trip.demurrage_amount > 0 else ""
    record_audit('CREATE', 'Trip', trip.id, actor_role, f"ثبت بارنامه {trip.bill_number}: {trip.origin} به {trip.destination} (کرایه: {trip.total_freight:,} تومان{demurrage_info})")
    return jsonify({'status': 'success', 'trip': trip.to_dict()})

@app.route('/api/trips/<int:trip_id>', methods=['DELETE'])
def delete_trip(trip_id):
    actor_role = get_current_role()
    if actor_role != 'owner':
        return jsonify({'status': 'error', 'message': 'فقط مالک مجاز به حذف بارنامه است.'}), 403

    trip = Trip.query.get_or_404(trip_id)
    if trip.is_settled:
        return jsonify({'status': 'error', 'message': 'بارنامه‌های تسویه شده قابل حذف نیستند.'}), 400

    info = f"حذف بارنامه {trip.bill_number}: {trip.origin} به {trip.destination}"
    for exp in trip.expenses:
        exp.trip_id = None
    db.session.delete(trip)
    db.session.commit()
    
    record_audit('DELETE', 'Trip', trip_id, actor_role, info)
    return jsonify({'status': 'success'})

# ----------------- Expenses API -----------------
@app.route('/api/expenses', methods=['GET'])
def get_expenses():
    role = request.args.get('role', 'driver')
    status_filter = request.args.get('status', 'all')
    paid_by_filter = request.args.get('paid_by', 'all')
    query = Expense.query.order_by(Expense.id.desc())
    
    # Driver only sees their out-of-pocket expenses
    if role == 'driver':
        query = query.filter_by(paid_by='driver')
    elif paid_by_filter in ['driver', 'owner']:
        query = query.filter_by(paid_by=paid_by_filter)
        
    if status_filter == 'unsettled':
        query = query.filter_by(is_settled=False)
    elif status_filter == 'settled':
        query = query.filter_by(is_settled=True)
    expenses = query.all()
    return jsonify([e.to_dict() for e in expenses])

@app.route('/api/expenses', methods=['POST'])
def add_expense():
    data = request.json or {}
    actor_role = get_current_role()
    
    trip_id = data.get('trip_id')
    if trip_id in ['', 'none', None]:
        trip_id = None
    else:
        trip_id = parse_int_safe(trip_id)

    paid_by = 'driver' if actor_role == 'driver' else (data.get('paid_by') or 'driver')
    exp = Expense(
        trip_id=trip_id,
        category=(data.get('category') or 'متفرقه').strip(),
        amount=parse_int_safe(data.get('amount')),
        paid_by=paid_by,
        liability=data.get('liability') or 'owner_machine',
        expense_date=normalize_digits(data.get('expense_date')),
        description=(data.get('description') or '').strip(),
        receipt_image=data.get('receipt_image')
    )
    db.session.add(exp)
    db.session.commit()
    
    record_audit('CREATE', 'Expense', exp.id, actor_role, f"ثبت هزینه {exp.category} به مبلغ {exp.amount:,} تومان (پرداخت: {exp.paid_by})")
    return jsonify({'status': 'success', 'expense': exp.to_dict()})

@app.route('/api/expenses/<int:exp_id>', methods=['DELETE'])
def delete_expense(exp_id):
    actor_role = get_current_role()
    if actor_role != 'owner':
        return jsonify({'status': 'error', 'message': 'فقط مالک مجاز به حذف هزینه است.'}), 403

    exp = Expense.query.get_or_404(exp_id)
    if exp.is_settled:
        return jsonify({'status': 'error', 'message': 'هزینه‌های تسویه شده قابل حذف نیستند.'}), 400

    info = f"حذف هزینه {exp.category} به مبلغ {exp.amount:,} تومان"
    db.session.delete(exp)
    db.session.commit()
    
    record_audit('DELETE', 'Expense', exp_id, actor_role, info)
    return jsonify({'status': 'success'})

# ----------------- Advance Payments API -----------------
@app.route('/api/payments', methods=['GET'])
def get_payments():
    status_filter = request.args.get('status', 'all')
    query = AdvancePayment.query.order_by(AdvancePayment.id.desc())
    if status_filter == 'unsettled':
        query = query.filter_by(is_settled=False)
    elif status_filter == 'settled':
        query = query.filter_by(is_settled=True)
    payments = query.all()
    return jsonify([p.to_dict() for p in payments])

@app.route('/api/payments', methods=['POST'])
def add_payment():
    actor_role = get_current_role()
    data = request.json or {}
    
    amount = parse_int_safe(data.get('amount'))
    payment_date = normalize_digits(data.get('payment_date'))
    tracking_code = normalize_digits(data.get('tracking_code'))
    confirm_duplicate = data.get('confirm_duplicate', False)

    # Determine payer and initial approval status:
    # If submitted by driver: payer is 'driver' and is_approved is False (needs owner verification)
    # If submitted by owner: owner can enter advances or direct deposits, is_approved is True
    if actor_role == 'driver':
        payer = 'driver'
        is_approved = False
    else:
        payer = data.get('payer', 'owner')
        is_approved = True

    # 1. Protection against duplicate tracking code on unsettled payments
    if tracking_code:
        existing_by_track = AdvancePayment.query.filter(
            AdvancePayment.tracking_code == tracking_code,
            AdvancePayment.is_settled == False
        ).first()
        if existing_by_track:
            if existing_by_track.payer == 'driver' and actor_role == 'owner':
                return jsonify({
                    'status': 'error',
                    'message': f'این واریزی با کد پیگیری {tracking_code} قبلاً توسط راننده در سیستم ثبت شده است. نیازی به ثبت مجدد ندارید؛ کافیست از لیست واریزی‌ها دکمه «تایید» را بزنید تا دوبار در حساب محاسبه نشود.'
                }), 400
            else:
                return jsonify({
                    'status': 'error',
                    'message': f'یک واریزی با شماره پیگیری {tracking_code} قبلاً در سیستم ثبت شده است و امکان ثبت دوباره آن وجود ندارد.'
                }), 400

    # 2. Protection against duplicate amount and date (Warn if same amount was entered)
    if not confirm_duplicate and amount > 0:
        match = AdvancePayment.query.filter(
            AdvancePayment.amount == amount,
            AdvancePayment.payment_date == payment_date,
            AdvancePayment.is_settled == False
        ).first()
        if match:
            if match.payer == 'driver' and actor_role == 'owner':
                msg = f"توجه: یک واریزی با مبلغ {amount:,} تومان در تاریخ {payment_date} قبلاً توسط راننده ثبت شده است.\n\nاگر این همان واریزی است، نیازی به ثبت مجدد ندارید؛ کافیست از لیست واریزی‌ها دکمه «تایید» را بزنید تا دوبار محاسبه نشود.\n\nآیا مطمئن هستید که این یک واریزی دیگر و جداگانه است؟"
            else:
                msg = f"توجه: یک واریزی با مبلغ {amount:,} تومان در تاریخ {payment_date} قبلاً در سیستم ثبت شده است.\n\nآیا مطمئن هستید که این یک واریزی دیگر است و می‌خواهید ثبت شود؟"
            return jsonify({'status': 'duplicate_warning', 'message': msg}), 409

    pay = AdvancePayment(
        payer=payer,
        amount=amount,
        payment_date=payment_date,
        payment_method=data.get('payment_method') or 'کارت به کارت',
        tracking_code=tracking_code,
        description=(data.get('description') or '').strip(),
        receipt_image=data.get('receipt_image'),
        is_approved=is_approved
    )
    db.session.add(pay)
    db.session.commit()
    
    if pay.payer == 'driver':
        log_desc = f"ثبت واریزی راننده به کارت مالک به مبلغ {pay.amount:,} تومان (منتظر تایید مالک)"
    else:
        log_desc = f"ثبت مساعده مالک به راننده به مبلغ {pay.amount:,} تومان"
        
    record_audit('CREATE', 'AdvancePayment', pay.id, actor_role, log_desc)
    return jsonify({'status': 'success', 'payment': pay.to_dict()})

@app.route('/api/payments/<int:pay_id>/approve', methods=['POST'])
def approve_payment(pay_id):
    actor_role = get_current_role()
    if actor_role != 'owner':
        return jsonify({'status': 'error', 'message': 'فقط مالک مجاز به تایید دریافت واریزی است.'}), 403

    pay = AdvancePayment.query.get_or_404(pay_id)
    if pay.is_settled:
        return jsonify({'status': 'error', 'message': 'این واریزی قبلاً تسویه شده است.'}), 400

    pay.is_approved = True
    db.session.commit()

    record_audit('APPROVE', 'AdvancePayment', pay.id, actor_role, f"مالک دریافت واریزی {pay.amount:,} تومانی راننده (پیگیری: {pay.tracking_code or '---'}) را تایید کرد.")
    return jsonify({'status': 'success', 'payment': pay.to_dict()})

@app.route('/api/payments/<int:pay_id>/reject', methods=['POST'])
def reject_payment(pay_id):
    actor_role = get_current_role()
    if actor_role != 'owner':
        return jsonify({'status': 'error', 'message': 'فقط مالک مجاز به رد واریزی است.'}), 403

    pay = AdvancePayment.query.get_or_404(pay_id)
    if pay.is_settled:
        return jsonify({'status': 'error', 'message': 'واریزی‌های تسویه شده قابل حذف نیستند.'}), 400

    info = f"رد و ابطال واریزی راننده به مبلغ {pay.amount:,} تومان توسط مالک"
    db.session.delete(pay)
    db.session.commit()

    record_audit('REJECT', 'AdvancePayment', pay_id, actor_role, info)
    return jsonify({'status': 'success'})

@app.route('/api/payments/<int:pay_id>', methods=['DELETE'])
def delete_payment(pay_id):
    actor_role = get_current_role()
    if actor_role != 'owner':
        return jsonify({'status': 'error', 'message': 'فقط مالک مجاز به حذف واریزی است.'}), 403

    pay = AdvancePayment.query.get_or_404(pay_id)
    if pay.is_settled:
        return jsonify({'status': 'error', 'message': 'مساعده‌ها و واریزی‌های تسویه شده قابل حذف نیستند.'}), 400

    info = f"حذف واریزی به مبلغ {pay.amount:,} تومان"
    db.session.delete(pay)
    db.session.commit()
    
    record_audit('DELETE', 'AdvancePayment', pay_id, actor_role, info)
    return jsonify({'status': 'success'})

@app.route('/api/payments/export/csv', methods=['GET'])
def export_payments_csv():
    payments = AdvancePayment.query.order_by(AdvancePayment.id.desc()).all()
    output = io.StringIO()
    # UTF-8 BOM so Excel opens Persian text with proper character encoding
    output.write('\ufeff')
    writer = csv.writer(output)
    writer.writerow(['ردیف', 'تاریخ واریز', 'نوع تراکنش', 'مبلغ (تومان)', 'روش پرداخت', 'کد پیگیری / ارجاع', 'وضعیت تایید', 'وضعیت دوره', 'توضیحات'])
    for idx, p in enumerate(payments, 1):
        type_str = 'واریز راننده به کارت مالک' if p.payer == 'driver' else 'مساعده مالک به راننده'
        appr_str = 'تایید شده' if getattr(p, 'is_approved', True) else 'در انتظار تایید'
        set_str = 'تسویه شده' if p.is_settled else 'جاری (تسویه نشده)'
        writer.writerow([idx, p.payment_date or '', type_str, p.amount, p.payment_method or '', p.tracking_code or '', appr_str, set_str, p.description or ''])
    
    csv_bytes = output.getvalue().encode('utf-8')
    return Response(
        csv_bytes,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-disposition": "attachment; filename=gozaresh_variziha.csv"}
    )

# ----------------- Settlements API -----------------
@app.route('/api/settlements', methods=['GET'])
def get_settlements():
    settlements = Settlement.query.order_by(Settlement.id.desc()).all()
    return jsonify([s.to_dict() for s in settlements])

@app.route('/api/settlements', methods=['POST'])
def create_settlement():
    actor_role = get_current_role()
    if actor_role != 'owner':
        return jsonify({'status': 'error', 'message': 'فقط مالک مجاز به بستن و صدور قطعی تسویه حساب است.'}), 403

    data = request.json or {}
    settlement_date = normalize_digits(data.get('settlement_date')) or datetime.now().strftime('%Y/%m/%d')
    title = data.get('title') or f"تسویه حساب کارکرد مورخ {settlement_date}"
    
    unsettled_trips = Trip.query.filter_by(is_settled=False).all()
    unsettled_expenses = Expense.query.filter_by(is_settled=False).all()
    unsettled_payments = AdvancePayment.query.filter_by(is_settled=False).all()

    if not unsettled_trips and not unsettled_expenses and not unsettled_payments:
        return jsonify({'status': 'error', 'message': 'هیچ رکوردی برای تسویه حساب وجود ندارد.'}), 400

    total_net_freight = sum(t.net_freight or 0 for t in unsettled_trips)
    driver_earned_share = sum(t.driver_share_amount or 0 for t in unsettled_trips)
    driver_paid_expenses = sum(e.amount for e in unsettled_expenses if e.paid_by == 'driver')
    driver_cash_collected = sum(t.cash_received_by_driver or 0 for t in unsettled_trips)
    
    # Separate driver transfers to owner from owner advances to driver (ONLY APPROVED TRANSFERS COUNT!)
    driver_transfers_to_owner = sum(p.amount for p in unsettled_payments if getattr(p, 'payer', 'owner') == 'driver' and getattr(p, 'is_approved', True))
    advances_paid_by_owner = sum(p.amount for p in unsettled_payments if getattr(p, 'payer', 'owner') != 'driver')

    # Granular manual adjustment (Bonus / Penalty)
    adj_type = data.get('adjustment_type', 'none') # 'none', 'bonus', 'penalty'
    adj_val = parse_int_safe(data.get('adjustment_amount'))
    adj_desc = (data.get('adjustment_desc') or '').strip()

    if adj_type == 'bonus':
        adjustment_amount = adj_val
    elif adj_type == 'penalty':
        adjustment_amount = -abs(adj_val)
    else:
        adjustment_amount = 0

    # Total operational expenses of the truck
    total_expenses = sum(e.amount for e in unsettled_expenses)
    owner_paid_expenses = sum(e.amount for e in unsettled_expenses if e.paid_by == 'owner')

    # Calculate credits & debits with manual adjustment included
    driver_credit_adj = adjustment_amount if adjustment_amount > 0 else 0
    driver_debit_adj = abs(adjustment_amount) if adjustment_amount < 0 else 0

    total_driver_credit = driver_earned_share + driver_paid_expenses + driver_transfers_to_owner + driver_credit_adj
    total_driver_debit = driver_cash_collected + advances_paid_by_owner + driver_debit_adj
    final_balance = total_driver_credit - total_driver_debit

    # Owner's Net Profit from this period:
    # Net freight from trips minus driver earned share minus all machine expenses minus bonus
    owner_net_profit = (total_net_freight - driver_earned_share) - total_expenses - adjustment_amount

    # Build permanent itemized JSON snapshot for full audit & offline recall
    import json
    itemized_snapshot = {
        'trips': [t.to_dict() for t in unsettled_trips],
        'expenses': [e.to_dict() for e in unsettled_expenses],
        'payments': [p.to_dict() for p in unsettled_payments if getattr(p, 'is_approved', True)],
        'driver_expenses': [e.to_dict() for e in unsettled_expenses if e.paid_by == 'driver'],
        'owner_expenses': [e.to_dict() for e in unsettled_expenses if e.paid_by != 'driver'],
        'adjustment_type': adj_type,
        'adjustment_amount': adjustment_amount,
        'adjustment_desc': adj_desc,
        'owner_net_profit': owner_net_profit,
        'summary': {
            'total_net_freight': total_net_freight,
            'driver_earned_share': driver_earned_share,
            'driver_paid_expenses': driver_paid_expenses,
            'owner_paid_expenses': owner_paid_expenses,
            'total_expenses': total_expenses,
            'driver_transfers_to_owner': driver_transfers_to_owner,
            'advances_paid_by_owner': advances_paid_by_owner,
            'driver_cash_collected': driver_cash_collected,
            'final_balance': final_balance
        }
    }
    itemized_json_str = json.dumps(itemized_snapshot, ensure_ascii=False)

    settlement = Settlement(
        title=title,
        settlement_date=settlement_date,
        total_trips_count=len(unsettled_trips),
        total_net_freight=total_net_freight,
        driver_earned_share=driver_earned_share,
        driver_paid_expenses=driver_paid_expenses,
        driver_transfers_to_owner=driver_transfers_to_owner,
        total_driver_credit=total_driver_credit,
        driver_cash_collected=driver_cash_collected,
        advances_paid_by_owner=advances_paid_by_owner,
        total_driver_debit=total_driver_debit,
        adjustment_amount=adjustment_amount,
        adjustment_desc=adj_desc,
        owner_net_profit=owner_net_profit,
        itemized_json=itemized_json_str,
        final_balance=final_balance,
        status='تسویه شده',
        notes=(data.get('notes') or '').strip()
    )
    db.session.add(settlement)
    db.session.flush()

    for t in unsettled_trips:
        t.is_settled = True
        t.settlement_id = settlement.id
    for e in unsettled_expenses:
        e.is_settled = True
        e.settlement_id = settlement.id
    for p in unsettled_payments:
        if getattr(p, 'is_approved', True):
            p.is_settled = True
            p.settlement_id = settlement.id

    db.session.commit()
    record_audit('SETTLE', 'Settlement', settlement.id, actor_role, f"بستن قطعی حساب دوره. مانده نهایی: {final_balance:,} تومان")
    return jsonify({'status': 'success', 'settlement': settlement.to_dict()})

@app.route('/api/settlements/<int:settlement_id>', methods=['DELETE'])
def delete_settlement(settlement_id):
    actor_role = get_current_role()
    if actor_role != 'owner':
        return jsonify({'status': 'error', 'message': 'فقط مالک مجاز به لغو و حذف تسویه‌حساب است.'}), 403

    settlement = Settlement.query.get_or_404(settlement_id)
    title = settlement.title
    
    # Re-open all linked trips, expenses, and payments
    for t in settlement.trips:
        t.is_settled = False
        t.settlement_id = None
    for e in settlement.expenses:
        e.is_settled = False
        e.settlement_id = None
    for p in settlement.payments:
        p.is_settled = False
        p.settlement_id = None

    db.session.delete(settlement)
    db.session.commit()
    record_audit('DELETE', 'Settlement', settlement_id, actor_role, f"لغو و حذف تسویه حساب '{title}'. تمام بارها و خرج‌ها به وضعیت تسویه نشده بازگشتند.")
    return jsonify({'status': 'success', 'message': 'تسویه حساب با موفقیت لغو شد و بارها و خرج‌ها به وضعیت تسویه نشده بازگشتند.'})

# ----------------- Service & Workshop Maintenance API -----------------
@app.route('/api/services', methods=['GET'])
def get_services():
    category = request.args.get('category')
    query = ServiceLog.query.order_by(ServiceLog.id.desc())
    if category in ['service', 'repair']:
        query = query.filter_by(service_category=category)
    services = query.all()
    return jsonify([s.to_dict() for s in services])

@app.route('/api/services', methods=['POST'])
def add_service():
    actor_role = get_current_role()
    data = request.json or {}

    service_type = (data.get('service_type') or 'تعویض روغن موتور').strip()
    service_category = (data.get('service_category') or 'service').strip()
    service_date = normalize_digits(data.get('service_date')) or datetime.now().strftime('%Y/%m/%d')
    current_km = parse_int_safe(data.get('current_km'))
    next_km = parse_int_safe(data.get('next_km'))
    oil_brand = (data.get('oil_brand') or '').strip()
    filters_replaced = (data.get('filters_replaced') or '').strip()
    cost = parse_int_safe(data.get('cost'))
    paid_by = data.get('paid_by') or 'owner'
    shop_name = (data.get('shop_name') or '').strip()
    description = (data.get('description') or '').strip()
    receipt_image = data.get('receipt_image')

    service = ServiceLog(
        service_type=service_type,
        service_category=service_category,
        service_date=service_date,
        current_km=current_km,
        next_km=next_km,
        oil_brand=oil_brand,
        filters_replaced=filters_replaced,
        cost=cost,
        paid_by=paid_by,
        shop_name=shop_name,
        description=description,
        receipt_image=receipt_image
    )
    db.session.add(service)

    # If paid by driver, automatically create a corresponding Expense so driver gets credited in settlement!
    if paid_by == 'driver' and cost > 0:
        desc_expense = f"{'تعمیرگاه' if service_category == 'repair' else 'سرویس'} {service_type} در کیلومتر {current_km:,}"
        if shop_name:
            desc_expense += f" ({shop_name})"
        elif oil_brand:
            desc_expense += f" ({oil_brand})"
            
        exp_category = 'تعمیرات' if service_category == 'repair' or 'تعمیر' in service_type or 'لنت' in service_type else 'روغن'
        exp = Expense(
            category=exp_category,
            amount=cost,
            liability='owner_machine',
            paid_by='driver',
            expense_date=service_date,
            description=desc_expense,
            receipt_image=receipt_image
        )
        db.session.add(exp)

    db.session.commit()

    record_audit('CREATE', 'ServiceLog', service.id, actor_role, 
                 f"ثبت {'تعمیرگاه' if service_category == 'repair' else 'سرویس'} {service_type} در کیلومتر {current_km:,} هزینه: {cost:,} تومان پرداخت: {paid_by}")
    return jsonify({'status': 'success', 'service': service.to_dict()})

@app.route('/api/services/<int:service_id>', methods=['DELETE'])
def delete_service(service_id):
    actor_role = get_current_role()
    if actor_role != 'owner':
        return jsonify({'status': 'error', 'message': 'فقط مالک مجاز به حذف سوابق سرویس است.'}), 403

    service = ServiceLog.query.get_or_404(service_id)
    info = f"حذف سابقه سرویس {service.service_type} مورخ {service.service_date} (کیلومتر {service.current_km})"

    # Automatically clean up any auto-created expense linked to this service
    if service.paid_by == 'driver' and service.cost > 0:
        linked_exp = Expense.query.filter(
            Expense.paid_by == 'driver',
            Expense.amount == service.cost,
            Expense.expense_date == service.service_date,
            Expense.is_settled == False
        ).first()
        if linked_exp:
            db.session.delete(linked_exp)

    db.session.delete(service)
    db.session.commit()

    record_audit('DELETE', 'ServiceLog', service_id, actor_role, info)
    return jsonify({'status': 'success'})

@app.route('/api/audit-logs', methods=['GET'])
def get_audit_logs():
    role = request.args.get('role', 'driver')
    if role != 'owner':
        return jsonify({'status': 'error', 'message': 'فقط مالک به تاریخچه تغییرات دسترسی دارد.'}), 403
    logs = AuditLog.query.order_by(AuditLog.id.desc()).limit(100).all()
    return jsonify([l.to_dict() for l in logs])

# ----------------- Secure File Upload -----------------
@app.route('/api/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return jsonify({'status': 'error', 'message': 'فایلی انتخاب نشده است'}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({'status': 'error', 'message': 'نام فایل نامعتبر است'}), 400
    if file and allowed_file(file.filename):
        ext = file.filename.rsplit('.', 1)[1].lower()
        unique_name = f"{uuid.uuid4().hex[:12]}.{ext}"
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], unique_name)
        file.save(filepath)
        return jsonify({'status': 'success', 'filename': unique_name, 'url': f"/uploads/{unique_name}"})
    return jsonify({'status': 'error', 'message': 'فرمت فایل مجاز نیست (فقط تصاویر)'}), 400

# ----------------- Database Backup & Export -----------------
@app.route('/api/backup/download', methods=['GET'])
def download_backup():
    actor_role = request.args.get('role', 'driver')
    if actor_role != 'owner':
        return jsonify({'status': 'error', 'message': 'فقط مالک مجاز به دانلود فایل پشتیبان دیتابیس است.'}), 403

    db_path = os.path.join(BASE_DIR, 'trili.db')
    if not os.path.exists(db_path):
        return jsonify({'status': 'error', 'message': 'فایل دیتابیس یافت نشد.'}), 404

    date_str = datetime.now().strftime('%Y%m%d_%H%M')
    filename = f"trili_database_backup_{date_str}.db"
    return send_file(db_path, as_attachment=True, download_name=filename)

if __name__ == '__main__':
    init_db()
    port = int(os.environ.get('PORT', 5050))
    print(f"Fleet Accounting Server is running on port {port}")
    app.run(host='0.0.0.0', port=port, debug=False)
