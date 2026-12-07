import os
import unittest
import tempfile
import json
from datetime import datetime

# Configure temporary test database before importing app
test_db_file = tempfile.NamedTemporaryFile(suffix='.db', delete=False)
test_db_file.close()

os.environ['SQLALCHEMY_DATABASE_URI'] = f"sqlite:///{test_db_file.name}"

from app import app, db
from models import Setting, Trip, Expense, AdvancePayment, Settlement, ServiceLog

class TestChallengerVerification(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.config['TESTING'] = True
        app.config['SQLALCHEMY_DATABASE_URI'] = f"sqlite:///{test_db_file.name}"
        cls.client = app.test_client()

    def setUp(self):
        with app.app_context():
            db.drop_all()
            db.create_all()
            # Initialize default setting
            setting = Setting(
                owner_name='مالک آزمایشی',
                driver_name='راننده آزمایشی',
                driver_share_percent=20.0,
                driver_share_basis='net',
                owner_pin='1234'
            )
            db.session.add(setting)
            db.session.commit()

    def tearDown(self):
        with app.app_context():
            db.session.remove()
            db.drop_all()

    @classmethod
    def tearDownClass(cls):
        if os.path.exists(test_db_file.name):
            try:
                os.remove(test_db_file.name)
            except Exception:
                pass

    # =========================================================================
    # 1. Edge Case: Commission >= Freight
    # =========================================================================
    def test_commission_equal_to_freight(self):
        """When commission == freight, net freight and shares should be 0, not negative."""
        with app.app_context():
            trip = Trip(
                origin='بندرعباس',
                destination='تهران',
                total_freight=10_000_000,
                commission_fee=10_000_000,
                driver_share_percent=20.0
            )
            trip.calculate_shares(basis='net')
            db.session.add(trip)
            db.session.commit()

            self.assertEqual(trip.net_freight, 0)
            self.assertEqual(trip.driver_share_amount, 0)
            self.assertEqual(trip.owner_share_amount, 0)

    def test_commission_greater_than_freight(self):
        """When commission > freight, net freight must be clamped to 0 by max(0, ...)."""
        with app.app_context():
            trip = Trip(
                origin='بندرعباس',
                destination='تهران',
                total_freight=10_000_000,
                commission_fee=15_000_000,
                driver_share_percent=20.0
            )
            trip.calculate_shares(basis='net')
            db.session.add(trip)
            db.session.commit()

            self.assertEqual(trip.net_freight, 0, "net_freight must not be negative!")
            self.assertEqual(trip.driver_share_amount, 0)
            self.assertEqual(trip.owner_share_amount, 0, "owner_share_amount must not be negative!")

    def test_commission_greater_than_freight_in_gross_basis(self):
        """When commission > freight in gross basis: driver gets % of gross, owner clamped to 0."""
        with app.app_context():
            trip = Trip(
                origin='بندرعباس',
                destination='تهران',
                total_freight=10_000_000,
                commission_fee=15_000_000,
                driver_share_percent=20.0
            )
            trip.calculate_shares(basis='gross')
            db.session.add(trip)
            db.session.commit()

            self.assertEqual(trip.net_freight, 0)
            self.assertEqual(trip.driver_share_amount, 2_000_000)
            # models.py:72 clamps owner share: max(0, self.net_freight - self.driver_share_amount) = max(0, 0 - 2M) = 0
            self.assertEqual(trip.owner_share_amount, 0, "Owner share must be clamped to 0 and not negative")

    def test_negative_freight_sanitization(self):
        """Negative freight inputs should be sanitized to 0."""
        with app.app_context():
            trip = Trip(
                origin='بندرعباس',
                destination='تهران',
                total_freight=-5_000_000,
                commission_fee=-2_000_000,
                driver_share_percent=20.0
            )
            trip.calculate_shares(basis='net')
            db.session.add(trip)
            db.session.commit()

            self.assertEqual(trip.total_freight, 0)
            self.assertEqual(trip.commission_fee, 0)
            self.assertEqual(trip.net_freight, 0)
            self.assertEqual(trip.driver_share_amount, 0)
            self.assertEqual(trip.owner_share_amount, 0)

    # =========================================================================
    # 2. Edge Case: Duplicate Tracking Code & Anti-Collision
    # =========================================================================
    def test_duplicate_tracking_code_by_driver(self):
        """Driver submitting duplicate tracking code should receive HTTP 400."""
        # 1. First submission by driver
        res1 = self.client.post('/api/payments', json={
            'payer': 'driver',
            'amount': 2_000_000,
            'tracking_code': 'TRK-100200',
            'payment_date': '1405/08/17'
        }, headers={'X-Role': 'driver'})
        self.assertEqual(res1.status_code, 200)
        data1 = res1.get_json()
        self.assertFalse(data1['payment']['is_approved'], "Driver payments must default to is_approved=False")

        # 2. Second submission with SAME tracking code by driver
        res2 = self.client.post('/api/payments', json={
            'payer': 'driver',
            'amount': 2_000_000,
            'tracking_code': 'TRK-100200',
            'payment_date': '1405/08/17'
        }, headers={'X-Role': 'driver'})
        self.assertEqual(res2.status_code, 400)
        data2 = res2.get_json()
        self.assertEqual(data2['status'], 'error')
        self.assertIn('یک واریزی با شماره پیگیری', data2['message'])

    def test_duplicate_tracking_code_by_owner_pointing_to_driver(self):
        """Owner attempting to re-record driver's tracking code gets specific guidance."""
        # 1. Driver records payment
        self.client.post('/api/payments', json={
            'payer': 'driver',
            'amount': 5_000_000,
            'tracking_code': 'TRK-777888',
            'payment_date': '1405/08/17'
        }, headers={'X-Role': 'driver'})

        # 2. Owner attempts to record the same tracking code
        res = self.client.post('/api/payments', json={
            'payer': 'owner',
            'amount': 5_000_000,
            'tracking_code': 'TRK-777888',
            'payment_date': '1405/08/17'
        }, headers={'X-Role': 'owner'})
        self.assertEqual(res.status_code, 400)
        data = res.get_json()
        self.assertEqual(data['status'], 'error')
        self.assertIn('قبلاً توسط راننده در سیستم ثبت شده است', data['message'])
        self.assertIn('کافیست از لیست واریزی‌ها دکمه «تایید» را بزنید', data['message'])

    def test_duplicate_amount_and_date_warning(self):
        """Duplicate amount and date without tracking code returns 409 duplicate_warning."""
        res1 = self.client.post('/api/payments', json={
            'payer': 'owner',
            'amount': 3_500_000,
            'payment_date': '1405/08/17'
        }, headers={'X-Role': 'owner'})
        self.assertEqual(res1.status_code, 200)

        res2 = self.client.post('/api/payments', json={
            'payer': 'owner',
            'amount': 3_500_000,
            'payment_date': '1405/08/17',
            'confirm_duplicate': False
        }, headers={'X-Role': 'owner'})
        self.assertEqual(res2.status_code, 409)
        data2 = res2.get_json()
        self.assertEqual(data2['status'], 'duplicate_warning')

        # When confirmed, it succeeds
        res3 = self.client.post('/api/payments', json={
            'payer': 'owner',
            'amount': 3_500_000,
            'payment_date': '1405/08/17',
            'confirm_duplicate': True
        }, headers={'X-Role': 'owner'})
        self.assertEqual(res3.status_code, 200)

    # =========================================================================
    # 3. Edge Case: Driver Role Security & Net Profit Masking
    # =========================================================================
    def test_driver_summary_masks_owner_net_profit(self):
        """Driver role must see net_profit=0 on /api/summary."""
        with app.app_context():
            trip = Trip(
                origin='بندر امام',
                destination='اصفهان',
                total_freight=20_000_000,
                commission_fee=2_000_000,
                driver_share_percent=20.0
            )
            trip.calculate_shares()
            db.session.add(trip)
            db.session.commit()

        # Call summary as driver
        res_driver = self.client.get('/api/summary?role=driver')
        self.assertEqual(res_driver.status_code, 200)
        data_driver = res_driver.get_json()
        self.assertEqual(data_driver['role'], 'driver')
        self.assertEqual(data_driver['net_profit'], 0, "net_profit must be masked to 0 for driver!")

        # Call summary as owner
        res_owner = self.client.get('/api/summary?role=owner')
        self.assertEqual(res_owner.status_code, 200)
        data_owner = res_owner.get_json()
        self.assertEqual(data_owner['role'], 'owner')
        self.assertGreater(data_owner['net_profit'], 0, "net_profit must be visible to owner!")

    def test_driver_forbidden_actions(self):
        """Driver role must be blocked (HTTP 403) from destructive/sensitive actions."""
        # 1. Create trip to delete
        with app.app_context():
            t = Trip(origin='یزد', destination='تهران', total_freight=10_000_000, commission_fee=1_000_000)
            t.calculate_shares()
            db.session.add(t)
            p = AdvancePayment(payer='driver', amount=1_000_000, is_approved=False)
            db.session.add(p)
            db.session.commit()
            trip_id = t.id
            pay_id = p.id

        # Driver cannot delete trip
        res_del_trip = self.client.delete(f'/api/trips/{trip_id}', headers={'X-Role': 'driver'})
        self.assertEqual(res_del_trip.status_code, 403)

        # Driver cannot approve payment
        res_app_pay = self.client.post(f'/api/payments/{pay_id}/approve', headers={'X-Role': 'driver'})
        self.assertEqual(res_app_pay.status_code, 403)

        # Driver cannot create settlement
        res_create_settle = self.client.post('/api/settlements', json={}, headers={'X-Role': 'driver'})
        self.assertEqual(res_create_settle.status_code, 403)

        # Driver cannot update settings
        res_upd_settings = self.client.post('/api/settings', json={'driver_share_percent': 30.0}, headers={'X-Role': 'driver'})
        self.assertEqual(res_upd_settings.status_code, 403)

        # Driver cannot download backup
        res_bkp = self.client.get('/api/backup/download?role=driver')
        self.assertEqual(res_bkp.status_code, 403)

    # =========================================================================
    # 4. Edge Case: Unapproved Payment Impact on Balance
    # =========================================================================
    def test_unapproved_payment_does_not_credit_driver(self):
        """is_approved=False payments must NOT be credited to driver until approved."""
        with app.app_context():
            trip = Trip(
                origin='بندرعباس',
                destination='تهران',
                total_freight=50_000_000,
                commission_fee=5_000_000,
                driver_share_percent=20.0
            )
            trip.calculate_shares(basis='net')
            db.session.add(trip)
            db.session.commit()

        # Net freight = 45M, driver share = 9M.
        # Driver submits payment of 4,000,000 to owner
        res_pay = self.client.post('/api/payments', json={
            'payer': 'driver',
            'amount': 4_000_000,
            'tracking_code': 'TRK-PENDING-1',
            'payment_date': '1405/08/17'
        }, headers={'X-Role': 'driver'})
        self.assertEqual(res_pay.status_code, 200)
        pay_id = res_pay.get_json()['payment']['id']

        # Query summary
        res_sum = self.client.get('/api/summary?role=driver')
        sum_data = res_sum.get_json()

        self.assertEqual(sum_data['driver_transfers_to_owner'], 0, "Approved transfers must be 0")
        self.assertEqual(sum_data['pending_driver_transfers'], 4_000_000, "Pending transfers must be 4M")
        self.assertEqual(sum_data['pending_transfers_count'], 1)
        self.assertEqual(sum_data['driver_total_credit'], 9_000_000, "Total credit must NOT include unapproved 4M")
        self.assertEqual(sum_data['final_balance'], 9_000_000, "Final balance must NOT include unapproved 4M")

        # Settlement created by owner before approval
        res_settle = self.client.post('/api/settlements', json={
            'title': 'تسویه آزمایشی',
            'settlement_date': '1405/08/17'
        }, headers={'X-Role': 'owner'})
        self.assertEqual(res_settle.status_code, 200)
        settle_data = res_settle.get_json()['settlement']
        self.assertEqual(settle_data['driver_transfers_to_owner'], 0, "Settlement must NOT credit unapproved payment")
        self.assertEqual(settle_data['final_balance'], 9_000_000)

        # Check if the unapproved payment was marked is_settled
        with app.app_context():
            p = AdvancePayment.query.get(pay_id)
            self.assertFalse(p.is_settled, "Unapproved payment must NOT be marked settled!")
            self.assertIsNone(p.settlement_id, "Unapproved payment must not be bound to settlement!")

        # Now owner approves the payment
        res_appr = self.client.post(f'/api/payments/{pay_id}/approve', headers={'X-Role': 'owner'})
        self.assertEqual(res_appr.status_code, 200)

        # Now in summary, driver_transfers_to_owner should be 4M and total credit 4M (trips were already settled)
        res_sum2 = self.client.get('/api/summary?role=driver')
        sum_data2 = res_sum2.get_json()
        self.assertEqual(sum_data2['driver_transfers_to_owner'], 4_000_000)
        self.assertEqual(sum_data2['pending_driver_transfers'], 0)
        self.assertEqual(sum_data2['final_balance'], 4_000_000)

    # =========================================================================
    # 5. Full Simulation of Report Corridor 1 (Section 3.1)
    # =========================================================================
    def test_corridor_1_simulation_math(self):
        """Simulate the 3 trips, expenses, transfers, cash collected, and final settlement from report Section 3.1."""
        with app.app_context():
            # Total net freight from 3 trips = 154,000,000; Driver share 20% = 30,800,000; Cash collected = 28,000,000
            t1 = Trip(origin='بندرعباس', destination='تهران', total_freight=55_000_000, commission_fee=4_500_000, cash_received_by_driver=15_000_000)
            t1.calculate_shares() # net: 50,500,000; share: 10,100,000
            db.session.add(t1)

            t2 = Trip(origin='تهران', destination='بندرعباس', total_freight=54_000_000, commission_fee=4_000_000, cash_received_by_driver=7_000_000)
            t2.calculate_shares() # net: 50,000,000; share: 10,000,000
            db.session.add(t2)

            t3 = Trip(origin='بندرعباس', destination='تهران', total_freight=58_500_000, commission_fee=5_000_000, cash_received_by_driver=6_000_000)
            t3.calculate_shares() # net: 53,500,000; share: 10,700,000
            db.session.add(t3)

            # Driver road expenses from pocket: 12,400,000
            e1 = Expense(category='پنچری', amount=1_850_000, paid_by='driver')
            e2 = Expense(category='گازوئیل', amount=10_550_000, paid_by='driver')
            db.session.add_all([e1, e2])

            # Approved driver transfers to owner: 20,000,000
            p1 = AdvancePayment(payer='driver', amount=20_000_000, is_approved=True)
            # Owner advances to driver: 15,000,000
            p2 = AdvancePayment(payer='owner', amount=15_000_000, is_approved=True)
            db.session.add_all([p1, p2])

            db.session.commit()

        # Check pre-settlement summary
        res = self.client.get('/api/summary?role=owner')
        s = res.get_json()

        self.assertEqual(s['net_freight_unsettled'], 154_000_000)
        self.assertEqual(s['driver_share_unsettled'], 30_800_000)
        self.assertEqual(s['driver_paid_expenses'], 12_400_000)
        self.assertEqual(s['driver_transfers_to_owner'], 20_000_000)
        self.assertEqual(s['driver_total_credit'], 63_200_000)

        self.assertEqual(s['driver_cash_collected'], 28_000_000)
        self.assertEqual(s['advances_paid'], 15_000_000)
        self.assertEqual(s['driver_total_debit'], 43_000_000)

        # Pre-bonus balance
        self.assertEqual(s['final_balance'], 20_200_000)

        # Create settlement with +300,000 bonus
        res_settle = self.client.post('/api/settlements', json={
            'title': 'تسویه حساب ماهانه بهزاد عباسی',
            'settlement_date': '1405/08/30',
            'adjustment_type': 'bonus',
            'adjustment_amount': 300_000,
            'adjustment_desc': 'پاداش سلامت رانندگی'
        }, headers={'X-Role': 'owner'})
        self.assertEqual(res_settle.status_code, 200)
        settle = res_settle.get_json()['settlement']

        self.assertEqual(settle['total_driver_credit'], 63_500_000) # 63.2M + 300k bonus
        self.assertEqual(settle['total_driver_debit'], 43_000_000)
        self.assertEqual(settle['final_balance'], 20_500_000)
        self.assertIsNotNone(settle['itemized'])
        self.assertEqual(settle['itemized']['adjustment_amount'], 300_000)

    # =========================================================================
    # 6. Auto-Expense Bridge in Service Log
    # =========================================================================
    def test_auto_expense_bridge_when_driver_pays(self):
        """When driver pays service, an expense must be automatically created."""
        res = self.client.post('/api/services', json={
            'service_type': 'تعویض روغن موتور',
            'service_category': 'service',
            'current_km': 150_000,
            'next_km': 185_000,
            'oil_brand': 'بهران توربو دیزل',
            'cost': 12_000_000,
            'paid_by': 'driver'
        }, headers={'X-Role': 'driver'})
        self.assertEqual(res.status_code, 200)

        with app.app_context():
            # An expense should be created automatically
            exp = Expense.query.filter_by(category='روغن', paid_by='driver').first()
            self.assertIsNotNone(exp, "Auto-expense bridge failed to create Expense!")
            self.assertEqual(exp.amount, 12_000_000)
            self.assertIn('150,000', exp.description)

            # Check remaining km in service to_dict
            srv = ServiceLog.query.first()
            self.assertEqual(srv.to_dict()['remaining_km'], 35_000)

    # =========================================================================
    # 7. Demurrage (حق خواب / توقف تریلی) Verification
    # =========================================================================
    def test_trip_with_demurrage_net_basis(self):
        """Demurrage (days * daily_rate) should be added to net freight without commission deduction."""
        with app.app_context():
            trip = Trip(
                origin='بندرعباس',
                destination='تهران',
                total_freight=40_000_000,
                commission_fee=3_000_000,
                has_demurrage=True,
                demurrage_days=2.0,
                demurrage_daily_rate=2_500_000,
                driver_share_percent=20.0
            )
            trip.calculate_shares(basis='net')
            db.session.add(trip)
            db.session.commit()

            # Demurrage amount = 2.0 * 2,500,000 = 5,000,000
            self.assertEqual(trip.demurrage_amount, 5_000_000)
            # Net freight = (40M - 3M) + 5M = 42,000,000
            self.assertEqual(trip.net_freight, 42_000_000)
            # Driver share (20% of 42M) = 8,400,000
            self.assertEqual(trip.driver_share_amount, 8_400_000)
            # Owner share = 42M - 8.4M = 33,600,000
            self.assertEqual(trip.owner_share_amount, 33_600_000)

            # Dictionary representation
            d = trip.to_dict()
            self.assertTrue(d['has_demurrage'])
            self.assertEqual(d['demurrage_days'], 2.0)
            self.assertEqual(d['demurrage_daily_rate'], 2_500_000)
            self.assertEqual(d['demurrage_amount'], 5_000_000)

    def test_trip_with_demurrage_unchecked(self):
        """When has_demurrage is False, demurrage_amount must be 0 even if days or rate are entered."""
        with app.app_context():
            trip = Trip(
                origin='بندرعباس',
                destination='تهران',
                total_freight=40_000_000,
                commission_fee=3_000_000,
                has_demurrage=False,
                demurrage_days=3.0,
                demurrage_daily_rate=2_000_000,
                driver_share_percent=20.0
            )
            trip.calculate_shares(basis='net')
            self.assertEqual(trip.demurrage_amount, 0)
            self.assertEqual(trip.net_freight, 37_000_000)

    def test_api_add_trip_with_demurrage(self):
        """API POST /api/trips must persist demurrage fields and compute net freight accordingly."""
        res = self.client.post('/api/trips', json={
            'origin': 'بوشهر',
            'destination': 'تبریز',
            'bill_number': 'DM-9988',
            'total_freight': 50_000_000,
            'commission_fee': 4_000_000,
            'has_demurrage': True,
            'demurrage_days': 3,
            'demurrage_daily_rate': 2_000_000,
            'driver_share_percent': 20.0
        }, headers={'X-Role': 'owner'})
        self.assertEqual(res.status_code, 200)
        data = res.get_json()['trip']
        self.assertTrue(data['has_demurrage'])
        self.assertEqual(data['demurrage_days'], 3.0)
        self.assertEqual(data['demurrage_daily_rate'], 2_000_000)
        self.assertEqual(data['demurrage_amount'], 6_000_000)
        # Net freight = (50M - 4M) + 6M = 52_000_000
        self.assertEqual(data['net_freight'], 52_000_000)
        self.assertEqual(data['driver_share_amount'], 10_400_000)

if __name__ == '__main__':
    unittest.main()
