import unittest, tempfile, threading, smtplib, socket
from pathlib import Path
from datetime import datetime
from unittest.mock import patch, MagicMock
from concurrent.futures import ThreadPoolExecutor
from backend.database import connect, init_db
from backend.booking import (
    create_booking,
    change_booking,
    get_booking,
    slots,
    update_status,
    BookingError,
    normalize_email,
    stamp,
)
from backend.messaging import process_messages
from backend.analytics import insights
from backend.web import create_app

BASE = datetime(2026, 10, 9, 8, 0)


class BookingTests(unittest.TestCase):
    def setUp(self):
        self.test_root = Path(__file__).resolve().parents[1] / "work" / "tests"
        self.test_root.mkdir(parents=True,exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=self.test_root)
        self.path = Path(self.tmp.name) / "test.sqlite3"
        init_db(self.path)
        self.clock = BASE
        self.patches = [
            patch(m + ".now", side_effect=lambda: self.clock)
            for m in ["backend.booking", "backend.messaging", "backend.analytics", "backend.web"]
        ]
        for p in self.patches:
            p.start()
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE": str(self.path),
                "SECRET_KEY": "test-secret",
                "MAIL_MODE": "demo",
            }
        )
        self.client = self.app.test_client()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.assertTrue(
            Path(self.tmp.name).resolve().is_relative_to(self.test_root.resolve())
        )
        self.tmp.cleanup()

    def make(
        self,
        start="2026-10-10T10:00:00",
        barber=1,
        consent="1",
        source="online",
        email="pelanggan@example.com",
    ):
        return create_booking(
            self.path,
            dict(
                name="Pelanggan Uji",
                email=email,
                service_id=1,
                barber_id=barber,
                start=start,
                email_consent=consent,
            ),
            source=source,
        )

    def row(self, token):
        with connect(self.path) as db:
            return dict(get_booking(db, token))

    def post(self, url, data):
        with self.client.session_transaction() as s:
            s["csrf"] = "test-csrf"
        return self.client.post(url, data={**data, "csrf": "test-csrf"})

    def login(self):
        import hashlib
        from werkzeug.security import generate_password_hash
        with connect(self.path) as db:
            admin = db.execute("SELECT * FROM admins").fetchone()
            if not admin:
                db.execute("INSERT INTO admins(email,password) VALUES (?,?)", ("admin@example.com", generate_password_hash("test-password-admin")))
                admin = db.execute("SELECT * FROM admins").fetchone()
        with self.client.session_transaction() as s:
            s["admin"] = admin["email"]
            s["admin_credential"] = hashlib.sha256(admin["password"].encode()).hexdigest()

    def test_demo_login_is_opt_in_and_csrf_protected(self):
        self.assertEqual(self.post('/demo/masuk', {}).status_code, 404)
        self.app.config['DEMO_MODE'] = True
        self.assertEqual(self.client.post('/demo/masuk').status_code, 400)
        self.login()
        self.assertIn('/admin', self.post('/demo/masuk', {}).location)
        with self.client.session_transaction() as s:
            self.assertNotIn('customer', s)

    def test_demo_visitors_are_isolated_and_cannot_edit_profiles(self):
        self.app.config['DEMO_MODE'] = True
        self.assertIn('Coba akun demo', self.client.get('/masuk').get_data(as_text=True))
        self.assertIn('/dasbor', self.post('/demo/masuk', {}).location)
        with self.client.session_transaction() as s:
            first_id, identity = s['customer'], s['demo_identity']
        self.post('/demo/masuk', {})
        other = self.app.test_client()
        other.get('/masuk')
        with other.session_transaction() as s:
            csrf_token = s['csrf']
        other.post('/demo/masuk', data={'csrf': csrf_token})
        with other.session_transaction() as s:
            self.assertNotEqual(first_id, s['customer'])
        self.post('/dasbor/profil', {'name': 'Changed', 'email_consent': '1'})
        with connect(self.path) as db:
            first = db.execute('SELECT * FROM customers WHERE id=?', (first_id,)).fetchone()
            self.assertEqual(first['name'], 'Pengunjung Demo')
            self.assertIsNone(first['password_hash'])
            self.assertEqual(first['email'], identity)
            self.assertEqual(first['email_consent'], 0)
            self.assertEqual(db.execute('SELECT count(*) FROM customers').fetchone()[0], 2)
        self.assertEqual(self.client.get('/dasbor').status_code, 200)
        self.assertNotIn(identity, self.client.get('/dasbor').get_data(as_text=True))
        # A stale customer ID alone must not grant access to a recycled demo account.
        with other.session_transaction() as s:
            s['customer'] = first_id
        self.assertIn('/masuk', other.get('/dasbor').location)

    def test_demo_booking_never_queues_external_delivery(self):
        from backend.notifications import process_admin_notifications
        self.app.config.update(DEMO_MODE=True, MAIL_MODE='smtp')
        self.post('/demo/masuk', {})
        response = self.post('/dasbor/booking', {'service_id': '1', 'barber_id': '1', 'start': '2026-10-10T10:00:00'})
        self.assertIn('/booking/', response.location)
        token = response.location.rsplit('/', 1)[-1]
        other = self.app.test_client()
        other.get('/masuk')
        with other.session_transaction() as s:
            csrf_token = s['csrf']
        other.post('/demo/masuk', data={'csrf': csrf_token})
        self.assertNotIn(self.row(token)['code'], other.get('/dasbor').get_data(as_text=True))
        self.post('/booking/' + token + '/change', {'action': 'cancel'})
        with connect(self.path) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM messages').fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT count(*) FROM push_deliveries').fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT count(*) FROM admin_notifications WHERE email_status!='simulated'").fetchone()[0], 0)
        with patch('backend.messaging._send_smtp', side_effect=AssertionError('No SMTP')), patch('backend.notifications._send_push', side_effect=AssertionError('No push')):
            self.assertEqual(process_messages(self.path, self.app.config), 0)
            self.assertEqual(process_admin_notifications(self.path, self.app.config), 0)
        self.assertEqual(self.row(token)['status'], 'cancelled')

    def test_demo_disables_personal_auth_and_can_be_turned_off(self):
        self.app.config['DEMO_MODE'] = True
        for path in ['/daftar', '/verifikasi', '/auth/google', '/auth/google/callback']:
            self.assertIn('/masuk', self.client.get(path).location)
        self.assertIn('/masuk', self.post('/masuk', {'email': 'a@example.com', 'password': 'password'}).location)
        with connect(self.path) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM verification_codes').fetchone()[0], 0)
        self.post('/demo/masuk', {})
        self.app.config['DEMO_MODE'] = False
        self.assertIn('/masuk', self.client.get('/dasbor').location)
        self.assertIn('customer-login-email', self.client.get('/masuk').get_data(as_text=True))

    def test_demo_booking_limit_and_persisted_switch(self):
        with connect(self.path) as db:
            db.execute("INSERT INTO settings(key,value) VALUES ('demo_mode','1')")
        demo_app = create_app({'TESTING': True, 'DATABASE': str(self.path), 'SECRET_KEY': 'test-secret'})
        self.assertTrue(demo_app.config['DEMO_MODE'])
        self.app.config['DEMO_MODE'] = True
        self.post('/demo/masuk', {})
        with self.client.session_transaction() as s:
            customer_id = s['customer']
        for day in range(10, 20):
            create_booking(self.path, {'service_id': 1, 'barber_id': 1, 'start': f'2026-10-{day}T10:00:00'}, customer_id=customer_id)
        with self.assertRaisesRegex(BookingError, 'Batas 10 booking'):
            create_booking(self.path, {'service_id': 1, 'barber_id': 1, 'start': '2026-10-20T10:00:00'}, customer_id=customer_id)
        disabled = create_app({'TESTING': True, 'DATABASE': str(self.path), 'SECRET_KEY': 'test-secret', 'DEMO_MODE': False})
        self.assertFalse(disabled.config['DEMO_MODE'])

    def test_automatic_assignment_uses_capacity_without_duplicate_slots(self):
        data = dict(name="Pelanggan otomatis", email="auto@example.com", service_id=1, start="2026-10-10T10:00:00")
        first = create_booking(self.path, data)
        self.assertEqual(self.row(first)["barber_id"], 1)
        available = self.client.get("/api/slots?service=1&date=2026-10-10").get_json()["slots"]
        self.assertIn(data["start"], [slot["value"] for slot in available])
        self.assertEqual(len(available), len({slot["value"] for slot in available}))
        second = create_booking(self.path, data)
        self.assertNotEqual(self.row(first)["barber_id"], self.row(second)["barber_id"])
        with self.assertRaises(BookingError):
            create_booking(self.path, data)
        available = self.client.get("/api/slots?service=1&date=2026-10-10").get_json()["slots"]
        self.assertNotIn(data["start"], [slot["value"] for slot in available])

    def test_automatic_assignment_is_atomic_under_concurrency(self):
        data = dict(name="Pelanggan bersamaan", email="parallel@example.com", service_id=1, start="2026-10-10T10:00:00")
        def attempt(_):
            try:
                return create_booking(self.path, data)
            except BookingError:
                return None
        with ThreadPoolExecutor(max_workers=3) as workers:
            tokens = [token for token in workers.map(attempt, range(3)) if token]
        self.assertEqual(len(tokens), 2)
        self.assertEqual(len({self.row(token)["barber_id"] for token in tokens}), 2)

    def test_booking_qr_is_local_and_scan_needs_admin_confirmation(self):
        import qrcode
        import xml.etree.ElementTree as ET
        token = self.make()
        with patch("qrcode.make", wraps=qrcode.make) as rendered:
            response = self.client.get(f"/booking/{token}/qr.svg")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.mimetype, "image/svg+xml")
            self.assertTrue(ET.fromstring(response.data).tag.endswith("svg"))
            self.assertTrue(rendered.call_args.args[0].endswith(f"/booking/{token}/scan"))
            response.close()
            self.client.get("/qr/booking.svg").close()
            self.assertTrue(rendered.call_args.args[0].endswith("/book"))
        self.assertEqual(self.client.get("/booking/missing/qr.svg").status_code, 404)
        self.login()
        self.post("/logout", {})
        self.assertEqual(self.client.get(f"/booking/{token}/scan").location, "/login")
        login = self.post("/login", {"email": "admin@example.com", "password": "test-password-admin"})
        self.assertEqual(login.location, f"/booking/{token}")
        self.assertEqual(self.client.get(f"/booking/{token}/scan").location, f"/booking/{token}")
        self.assertEqual(self.row(token)["status"], "scheduled")

    def test_payment_demo_qr_requires_admin_and_never_marks_booking_paid(self):
        import qrcode
        token = self.make()
        before = self.row(token)
        self.assertEqual(self.client.get("/admin/payments").location, "/login")
        self.assertEqual(self.client.get("/admin/payments/qr.svg").location, "/login")
        self.login()
        page = self.client.get("/admin/payments").get_data(as_text=True)
        self.assertIn("TIDAK UNTUK PEMBAYARAN NYATA", page)
        self.assertIn("bukan QRIS", page)
        with patch("qrcode.make", wraps=qrcode.make) as rendered:
            response = self.client.get("/admin/payments/qr.svg")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.mimetype, "image/svg+xml")
            self.assertTrue(rendered.call_args.args[0].endswith("/pembayaran-demo"))
            self.assertIn("no-store", response.headers["Cache-Control"])
            response.close()
        guest = self.app.test_client()
        result = guest.get("/pembayaran-demo")
        self.assertEqual(result.status_code, 200)
        self.assertIn("Ini hanya simulasi", result.get_data(as_text=True))
        self.assertEqual(self.row(token)["paid"], before["paid"])
        self.assertEqual(self.row(token)["status"], before["status"])
        with guest.session_transaction() as guest_session:
            self.assertNotIn("admin", guest_session)

    def test_excel_report_is_private_filtered_and_preserves_literal_text(self):
        from io import BytesIO
        from openpyxl import load_workbook
        target = "/admin/reports/export.xlsx?start=2026-10-10&end=2026-10-10"
        self.assertEqual(self.client.get(target).status_code, 302)
        token = self.make()
        self.make(start="2026-10-11T10:00:00")
        with connect(self.path) as db:
            db.execute("UPDATE bookings SET name='=1+1',status='completed',paid=35000 WHERE token=?", (token,))
        self.login()
        response = self.client.get(target)
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertIn("attachment", response.headers["Content-Disposition"])
        book = load_workbook(BytesIO(response.data))
        self.assertEqual(book.sheetnames, ["Ringkasan", "Detail booking"])
        self.assertEqual(book["Ringkasan"]["B4"].value, 1)
        self.assertEqual(book["Ringkasan"]["B11"].value, 35000)
        self.assertEqual(book["Detail booking"].max_row, 2)
        self.assertEqual(book["Detail booking"]["E2"].value, "=1+1")
        self.assertEqual(book["Detail booking"]["E2"].data_type, "s")
        self.assertEqual(book["Detail booking"]["M2"].value, 35000)
        book.close()
        response.close()
        self.assertEqual(self.client.get("/admin/reports/export.xlsx?start=2026-10-11&end=2026-10-10").status_code, 400)
        self.assertEqual(self.client.get("/admin/reports/export.xlsx?start=2020-01-01&end=2026-10-10").status_code, 400)

    def test_duplicate_and_overlapping_slots(self):
        self.make()
        for date in ["2026-10-10T10:00:00", "2026-10-10T10:15:00"]:
            with self.assertRaises(BookingError):
                self.make(date)
        self.make("2026-10-10T10:30:00")
        self.make(barber=2)

    def test_concurrent_booking_only_one_succeeds(self):
        barrier = threading.Barrier(2)

        def run(_):
            barrier.wait()
            try:
                self.make()
                return True
            except BookingError:
                return False

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(pool.map(run, range(2))), 1)

    def test_break_closing_and_past(self):
        for start in [
            "2026-10-10T11:45:00",
            "2026-10-10T19:45:00",
            "2026-10-08T10:00:00",
        ]:
            with self.assertRaises(BookingError):
                self.make(start)

    def test_invalid_time_grid(self):
        with self.assertRaises(BookingError):
            self.make("2026-10-10T10:07:00")

    def test_blocks_and_off_day(self):
        with connect(self.path) as db:
            db.execute(
                "INSERT INTO blocks(barber_id,start,end,reason) VALUES (1,?,?,?)",
                ("2026-10-10T09:00:00", "2026-10-10T11:00:00", "Libur"),
            )
        with self.assertRaises(BookingError):
            self.make()
        self.make(barber=2)

    def test_failed_reschedule_keeps_original(self):
        a = self.make()
        self.make("2026-10-10T11:00:00")
        with self.assertRaises(BookingError):
            change_booking(self.path, a, "reschedule", "2026-10-10T11:00:00")
        self.assertEqual(self.row(a)["start"], "2026-10-10T10:00:00")
        self.assertEqual(self.row(a)["version"], 1)

    def test_reschedule_and_old_reminder_invalidated(self):
        a = self.make()
        change_booking(self.path, a, "reschedule", "2026-10-10T14:00:00")
        self.make("2026-10-10T10:00:00")
        with connect(self.path) as db:
            old = db.execute(
                "SELECT status FROM messages WHERE booking_id=? AND version=1",
                (self.row(a)["id"],),
            ).fetchall()
        self.assertTrue(all(r["status"] == "obsolete" for r in old))
        self.assertEqual(self.row(a)["version"], 2)

    def test_one_hour_boundary(self):
        a = self.make("2026-10-09T10:00:00")
        self.clock = datetime(2026, 10, 9, 9, 0)
        change_booking(self.path, a, "reschedule", "2026-10-09T11:00:00")
        self.clock = datetime(2026, 10, 9, 10, 0, 1)
        with self.assertRaises(BookingError):
            change_booking(self.path, a, "cancel")

    def test_admin_override_boundary(self):
        a = self.make("2026-10-09T10:00:00")
        self.clock = datetime(2026, 10, 9, 9, 30)
        change_booking(self.path, a, "cancel", actor="admin")
        self.assertEqual(self.row(a)["status"], "cancelled")

    def test_cancel_releases_slot_and_preserves_history(self):
        a = self.make()
        change_booking(self.path, a, "cancel")
        self.make()
        with connect(self.path) as db:
            self.assertEqual(
                db.execute(
                    "SELECT count(*) FROM history WHERE booking_id=?",
                    (self.row(a)["id"],),
                ).fetchone()[0],
                2,
            )

    def test_no_reminder_under_two_hours(self):
        a = self.make("2026-10-09T09:00:00")
        with connect(self.path) as db:
            self.assertEqual(
                db.execute(
                    "SELECT count(*) FROM messages WHERE booking_id=?",
                    (self.row(a)["id"],),
                ).fetchone()[0],
                1,
            )

    def test_demo_messages_idempotent(self):
        self.make()
        self.assertEqual(process_messages(self.path, {"MAIL_MODE": "demo"}), 1)
        self.assertEqual(process_messages(self.path, {"MAIL_MODE": "demo"}), 0)
        with connect(self.path) as db:
            self.assertEqual(
                db.execute(
                    "SELECT count(*) FROM messages WHERE status='simulated'"
                ).fetchone()[0],
                1,
            )

    def test_cancel_stops_reminder(self):
        a = self.make()
        change_booking(self.path, a, "cancel")
        self.clock = datetime(2026, 10, 10, 8, 0)
        process_messages(self.path, {"MAIL_MODE": "demo"})
        with connect(self.path) as db:
            self.assertEqual(
                db.execute(
                    "SELECT status FROM messages WHERE kind='reminder'"
                ).fetchone()[0],
                "obsolete",
            )

    def test_consent_and_walkin(self):
        self.make(consent="")
        create_booking(
            self.path,
            dict(
                name="Walk In",
                email="",
                service_id=1,
                barber_id=2,
                start="2026-10-10T10:00:00",
            ),
            source="walkin",
        )
        with connect(self.path) as db:
            self.assertEqual(
                db.execute("SELECT count(*) FROM messages").fetchone()[0], 1
            )

    def test_status_sequence_and_payment_rollback(self):
        a = self.make("2026-10-09T10:00:00")
        self.clock = datetime(2026, 10, 9, 10, 0)
        with self.assertRaises(BookingError):
            update_status(self.path, a, "completed", 35000)
        update_status(self.path, a, "arrived")
        update_status(self.path, a, "serving")
        with self.assertRaises(BookingError):
            update_status(self.path, a, "completed", "bad")
        self.assertEqual(self.row(a)["status"], "serving")
        update_status(self.path, a, "completed", "35000")
        self.assertEqual(self.row(a)["paid"], 35000)

    def test_no_show_needs_tolerance_and_time(self):
        a = self.make("2026-10-09T10:00:00")
        self.clock = datetime(2026, 10, 9, 10, 1)
        with self.assertRaises(BookingError):
            update_status(self.path, a, "no_show")
        with connect(self.path) as db:
            db.execute("UPDATE settings SET value='15' WHERE key='tolerance'")
        with self.assertRaises(BookingError):
            update_status(self.path, a, "no_show")
        self.clock = datetime(2026, 10, 9, 10, 16)
        update_status(self.path, a, "no_show")

    def test_empty_analytics_is_not_fake(self):
        with connect(self.path) as db:
            d = insights(db)
        self.assertFalse(d["ready"])
        self.assertFalse(d["risk_ready"])
        self.assertEqual(d["total_attended"], 0)
        self.assertTrue(all(f["value"] is None for f in d["forecast"]))

    def test_csrf_and_admin_access(self):
        self.assertEqual(self.client.post("/book", data={}).status_code, 400)
        self.assertEqual(self.client.get("/admin").status_code, 302)

    def test_all_pages_render(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/setup").status_code, 200)
        a = self.make()
        self.assertEqual(self.client.get("/booking/" + a).status_code, 200)
        self.login()
        for url in [
            "/admin",
            "/admin/settings",
            "/admin/walkin",
            "/admin/messages",
            "/admin/analytics",
            "/admin/reports",
            "/admin/payments",
            "/booking/" + a,
        ]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_admin_get_reuses_one_connection_and_rechecks_credentials(self):
        from backend import web
        self.login()
        original_connect = web.connect
        with patch("backend.web.connect", wraps=original_connect) as opened:
            self.assertEqual(self.client.get("/admin/settings").status_code, 200)
            self.assertEqual(opened.call_count, 1)
        with connect(self.path) as db:
            db.execute("UPDATE admins SET password='rotated-password'")
        self.assertEqual(self.client.get("/admin/settings").status_code, 302)

    def test_customer_dashboard_reuses_connection_and_identity_read(self):
        from backend import web
        with connect(self.path) as db:
            customer_id = db.execute(
                "INSERT INTO customers(email,name,email_verified,created) VALUES (?,?,1,?)",
                ("mobile@example.com", "Pelanggan mobile", stamp(BASE)),
            ).lastrowid
        with self.client.session_transaction() as customer_session:
            customer_session["customer"] = customer_id
        original_connect, original_customer = web.connect, web.get_customer
        with patch("backend.web.connect", wraps=original_connect) as opened, patch("backend.web.get_customer", wraps=original_customer) as fetched:
            response = self.client.get("/dasbor")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(opened.call_count, 1)
            self.assertEqual(fetched.call_count, 1)
            self.assertIn("loading.js", response.get_data(as_text=True))

    def test_ready_analytics_queries_do_not_grow_with_barbers_and_days(self):
        with connect(self.path) as db:
            db.execute("UPDATE settings SET value='2026-09-01T00:00:00' WHERE key='tracking_started'")
            for index in range(6):
                db.execute("INSERT INTO barbers(name) VALUES (?)", (f"Kapster tambahan {index}",))
            class CountQueries:
                def __init__(self, connection):
                    self.connection = connection
                    self.count = 0
                def execute(self, *args):
                    self.count += 1
                    return self.connection.execute(*args)
            counted = CountQueries(db)
            result = insights(counted)
            self.assertTrue(result["ready"])
            self.assertTrue(result["promos"])
            self.assertLessEqual(counted.count, 9)

    def test_analytics_calendar_snapshot_matches_live_slots(self):
        self.make()
        with connect(self.path) as db:
            db.execute("INSERT INTO blocks(barber_id,start,end,reason) VALUES (NULL,?,?,?)", ("2026-10-10T14:00:00", "2026-10-10T15:00:00", "Istirahat tambahan"))
            schedule = {
                "service": db.execute("SELECT * FROM services WHERE id=1").fetchone(),
                "hours": {row["weekday"]: row for row in db.execute("SELECT * FROM hours").fetchall()},
                "barbers": {row["id"] for row in db.execute("SELECT id FROM barbers WHERE active=1").fetchall()},
                "blocks": db.execute("SELECT * FROM blocks").fetchall(),
                "bookings": db.execute("SELECT * FROM bookings WHERE status IN ('scheduled','arrived','serving','completed')").fetchall(),
            }
            for date in ("2026-10-10", "2026-10-11"):
                for barber in schedule["barbers"]:
                    self.assertEqual(slots(db, 1, barber, date), slots(db, 1, barber, date, schedule=schedule))

    def test_setup_password_and_login(self):
        self.post(
            "/setup",
            dict(email="PEMILIK@example.com", password="contoh-password-ku"),
        )
        self.post("/logout", {})
        self.assertEqual(
            self.post(
                "/login", dict(email="pemilik@example.com", password="salah")
            ).status_code,
            200,
        )
        self.assertEqual(
            self.post(
                "/login",
                dict(email="pemilik@example.com", password="contoh-password-ku"),
            ).status_code,
            302,
        )

    def test_api_slots_and_unknown_booking(self):
        data = self.client.get(
            "/api/slots?service=1&barber=1&date=2026-10-10"
        ).get_json()
        self.assertTrue(data["slots"])
        self.assertEqual(
            self.client.get("/api/slots?service=1&barber=1&date=bad").status_code, 400
        )
        self.assertEqual(self.client.get("/booking/not-a-token").status_code, 404)

    def test_customer_name_is_escaped(self):
        a = create_booking(
            self.path,
            dict(
                name="<script>alert(1)</script>",
                email="aman@example.com",
                service_id=1,
                barber_id=1,
                start="2026-10-10T10:00:00",
            ),
        )
        body = self.client.get("/booking/" + a).get_data(as_text=True)
        self.assertNotIn("<script>alert(1)</script>", body)
        self.assertIn("&lt;script&gt;", body)

    def test_email_validation_and_normalization(self):
        self.assertEqual(normalize_email("  Nama@Gmail.COM  "), "nama@gmail.com")
        for bad in ["", "nama", "nama@", "@gmail.com", "nama gmail.com", "a@b", " "]:
            with self.assertRaises(BookingError):
                normalize_email(bad)
        self.assertEqual(normalize_email("", required=False), "")
        self.assertEqual(normalize_email("A@B.C").count("@"), 1)

    def test_online_without_email_rejected_walkin_without_email_accepted(self):
        with self.assertRaises(BookingError):
            create_booking(
                self.path,
                dict(
                    name="Pelanggan Uji",
                    email="",
                    service_id=1,
                    barber_id=1,
                    start="2026-10-10T10:00:00",
                    email_consent="1",
                ),
                source="online",
            )
        token = create_booking(
            self.path,
            dict(
                name="Walk In",
                email="",
                service_id=1,
                barber_id=1,
                start="2026-10-10T10:00:00",
            ),
            source="walkin",
        )
        self.assertEqual(self.row(token)["email"], "")

    def test_operational_email_without_optional_reminder_consent(self):
        self.make(consent="0")
        with connect(self.path) as db:
            kinds=[row[0] for row in db.execute("SELECT kind FROM messages")]
            self.assertEqual(kinds,["confirmation"])

    def test_demo_mode_does_not_open_smtp(self):
        self.make()
        with patch("backend.messaging.smtplib.SMTP") as smtp:
            n = process_messages(self.path, {"MAIL_MODE": "demo"})
            self.assertEqual(n, 1)
            smtp.assert_not_called()

    def _smtp_config(self):
        return {
            "MAIL_MODE": "smtp",
            "SMTP_HOST": "smtp.gmail.com",
            "SMTP_PORT": "587",
            "SMTP_USER": "pengirim@example.com",
            "SMTP_PASSWORD": "app-password-rahasia",
            "MAIL_FROM": "pengirim@example.com",
            "PUBLIC_BASE_URL": "http://127.0.0.1:5000",
        }

    def test_smtp_mode_uses_smtplib_once(self):
        self.make()
        with patch("backend.messaging.smtplib.SMTP") as smtp:
            server = MagicMock()
            smtp.return_value.__enter__.return_value = server
            n = process_messages(self.path, self._smtp_config())
            self.assertEqual(n, 1)
            smtp.assert_called_once_with("smtp.gmail.com", 587, timeout=10)
            server.starttls.assert_called_once()
            server.login.assert_called_once_with(
                "pengirim@example.com", "app-password-rahasia"
            )
            server.send_message.assert_called_once()
        with connect(self.path) as db:
            row = db.execute("SELECT status,error FROM messages").fetchone()
            self.assertEqual(row["status"], "accepted")
            self.assertEqual(row["error"], "")

    def test_smtp_error_no_retry_and_no_password_leak(self):
        cases = [
            (smtplib.SMTPAuthenticationError(535, b"auth"), "failed"),
            (smtplib.SMTPRecipientsRefused({"x": (550, b"bad")}), "failed"),
            (socket.timeout("timeout"), "unknown"),
        ]
        for exc, expected in cases:
            with self.subTest(error=type(exc).__name__):
                self.tearDown()
                self.setUp()
                self.make()
                with patch("backend.messaging.smtplib.SMTP") as smtp:
                    server = MagicMock()
                    smtp.return_value.__enter__.return_value = server
                    server.send_message.side_effect = exc
                    n1 = process_messages(self.path, self._smtp_config())
                    self.assertEqual(n1, 1)
                    self.assertEqual(server.send_message.call_count, 1)
                    n2 = process_messages(self.path, self._smtp_config())
                    self.assertEqual(n2, 0)
                    self.assertEqual(server.send_message.call_count, 1)
                with connect(self.path) as db:
                    row = db.execute("SELECT status,error FROM messages").fetchone()
                    self.assertEqual(row["status"], expected)
                    self.assertNotIn("app-password-rahasia", row["error"] or "")


    def test_hosting_environment_and_https_cookie(self):
        with patch.dict("os.environ", {
            "SECRET_KEY": "hosting-test-secret",
            "DATABASE": str(self.path),
            "PUBLIC_BASE_URL": "https://booking.example.com",
            "VERCEL": "0",
            "TURSO_DATABASE_URL": "",
        }):
            hosted = create_app({"TESTING": True, "MAIL_MODE": "demo"})
        self.assertEqual(hosted.config["SECRET_KEY"], "hosting-test-secret")
        self.assertEqual(hosted.config["DATABASE"], str(self.path))
        self.assertTrue(hosted.config["SESSION_COOKIE_SECURE"])
        self.assertFalse(self.app.config["SESSION_COOKIE_SECURE"])

    def test_vercel_rejects_local_database_before_initialization(self):
        with patch.dict("os.environ", {"VERCEL": "1", "SECRET_KEY": "hosting-test-secret"}):
            with patch("backend.web.init_db") as initialize:
                with self.assertRaisesRegex(RuntimeError, "SQLite lokal"):
                    create_app({"TESTING": True, "DATABASE": str(self.path)})
                initialize.assert_not_called()


    def test_admin_singleton_and_setup_closed(self):
        import sqlite3
        self.login()
        with self.assertRaises(sqlite3.IntegrityError):
            with connect(self.path) as db:
                db.execute("INSERT INTO admins(email,password) VALUES (?,?)", ("second@example.com", "hash"))
        self.assertEqual(self.post("/setup", {"email": "second@example.com", "password": "another-password"}).status_code, 302)
        with connect(self.path) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM admins").fetchone()[0], 1)

    def test_admin_replacement_requires_code_and_invalidates_sessions(self):
        from scripts.admin_account import replace_admin
        from werkzeug.security import check_password_hash
        self.login()
        code = "test-special-code-" + "x" * 32
        with self.assertRaisesRegex(ValueError, "tidak cocok"):
            replace_admin(self.path, code, "wrong", "new@example.com", "new-password-admin")
        self.assertEqual(self.client.get("/admin").status_code, 200)
        replace_admin(self.path, code, code, "admin@example.com", "new-password-admin")
        self.assertEqual(self.client.get("/admin").status_code, 302)
        with connect(self.path) as db:
            account = db.execute("SELECT * FROM admins").fetchone()
            self.assertEqual(db.execute("SELECT COUNT(*) FROM admins").fetchone()[0], 1)
            self.assertTrue(check_password_hash(account["password"], "new-password-admin"))
        self.assertEqual(self.post("/login", {"email": "admin@example.com", "password": "new-password-admin"}).status_code, 302)
        self.assertEqual(self.client.get("/admin").status_code, 200)
        replace_admin(self.path, code, code, "new@example.com", "final-password-admin")
        self.assertEqual(self.client.get("/admin").status_code, 302)
        self.assertEqual(self.post("/login", {"email": "new@example.com", "password": "final-password-admin"}).status_code, 302)
        self.assertEqual(self.client.get("/admin").status_code, 200)


    def test_email_claim_does_not_hold_database_lock_during_smtp(self):
        self.make()
        def send_without_lock(*args):
            with connect(self.path) as db:
                db.execute("BEGIN IMMEDIATE")
                self.assertEqual(db.execute("SELECT status FROM messages WHERE kind='confirmation'").fetchone()[0], "dispatching")
        with patch("backend.messaging._send_smtp", side_effect=send_without_lock) as sender:
            self.assertEqual(process_messages(self.path, self._smtp_config()), 1)
            self.assertEqual(sender.call_count, 1)

    def test_interrupted_email_claim_is_not_retried(self):
        self.make()
        with patch("backend.messaging._send_smtp", side_effect=SystemExit("simulated interruption")):
            with self.assertRaises(SystemExit):
                process_messages(self.path, self._smtp_config())
        with patch("backend.messaging._send_smtp", return_value=None) as sender:
            self.assertEqual(process_messages(self.path, self._smtp_config()), 0)
            sender.assert_not_called()
        with connect(self.path) as db:
            self.assertEqual(db.execute("SELECT status FROM messages WHERE kind='confirmation'").fetchone()[0], "dispatching")

    def test_cron_requires_secret_and_limits_processing(self):
        self.app.config["CRON_SECRET"] = "x" * 40
        with patch("backend.web.process_messages", return_value=1) as processor:
            self.assertEqual(self.client.get("/api/cron/messages").status_code, 401)
            self.assertEqual(self.client.get("/api/cron/messages", headers={"Authorization": "Bearer wrong"}).status_code, 401)
            processor.assert_not_called()
            response = self.client.get("/api/cron/messages", headers={"Authorization": "Bearer " + "x" * 40})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json, {"processed": 1})
            processor.assert_called_once_with(self.app.config["DATABASE"], self.app.config, limit=1)

    def test_vercel_change_dispatches_transaction_email(self):
        token = self.make()
        self.login()
        with patch.dict("os.environ", {"VERCEL": "1"}):
            with patch("backend.web.process_messages", return_value=1) as processor:
                response = self.post("/booking/" + token + "/change", {"action": "cancel"})
                self.assertEqual(response.status_code, 302)
                processor.assert_called_once_with(self.app.config["DATABASE"], self.app.config, limit=1, include_reminders=False, booking_token=token)


    def test_concurrent_email_dispatch_sends_only_once(self):
        self.make()
        barrier = threading.Barrier(2)
        def run(_):
            barrier.wait()
            return process_messages(self.path, self._smtp_config())
        with patch("backend.messaging._send_smtp", return_value=None) as sender:
            with ThreadPoolExecutor(max_workers=2) as pool:
                self.assertEqual(sum(pool.map(run, range(2))), 1)
            self.assertEqual(sender.call_count, 1)


    def test_slot_listing_uses_five_queries(self):
        from types import SimpleNamespace
        with connect(self.path) as db:
            execute = MagicMock(wraps=db.execute)
            result = slots(SimpleNamespace(execute=execute), 1, 1, "2026-10-10", at=BASE)
            self.assertGreater(len(result), 20)
            self.assertEqual(execute.call_count, 5)

    def test_bulk_slots_match_authoritative_validation(self):
        from backend.booking import validate_slot, parse
        from datetime import timedelta
        token = self.make()
        with connect(self.path) as db:
            db.execute("INSERT INTO blocks(barber_id,start,end,reason) VALUES (NULL,?,?,?)", ("2026-10-10T14:10:00", "2026-10-10T14:40:00", "Blokir bersama"))
            db.execute("UPDATE hours SET opened='09:07' WHERE weekday=5")
        with connect(self.path) as db:
            booking_id = get_booking(db, token)["id"]
            for barber, exclude, duration in [(1,None,45),(2,None,45),(1,booking_id,30)]:
                with self.subTest(barber=barber, exclude=exclude):
                    expected = []
                    candidate = parse("2026-10-10T09:00:00")
                    while candidate < parse("2026-10-10T20:00:00"):
                        try:
                            validate_slot(db,barber,candidate,duration,exclude=exclude,at=BASE)
                            expected.append(stamp(candidate))
                        except BookingError:
                            pass
                        candidate += timedelta(minutes=15)
                    actual = slots(db,1,barber,"2026-10-10",exclude=exclude,at=BASE,duration=duration)
                    self.assertEqual([slot["value"] for slot in actual],expected)


    def test_vercel_boot_does_not_reinitialize_remote_schema(self):
        from backend.database import TursoDatabase
        with patch.dict("os.environ", {"VERCEL": "1", "SECRET_KEY": "test-hosting-secret"}):
            with patch("backend.web.init_db") as initialize:
                with patch("backend.web.connect", side_effect=lambda target: connect(self.path)):
                    hosted = create_app({"TESTING": True, "DATABASE": TursoDatabase("libsql://example.turso.io", "test-token")})
        initialize.assert_not_called()
        self.assertTrue(hosted.config["TESTING"])


    def push_subscription(self, suffix="1"):
        import base64
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives import serialization
        public = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        return {"endpoint": "https://fcm.googleapis.com/fcm/send/test-"+suffix, "keys": {"p256dh": base64.urlsafe_b64encode(public).decode().rstrip("="), "auth": base64.urlsafe_b64encode(b"x"*16).decode().rstrip("=")}}

    def test_admin_inbox_events_and_failed_booking_rollback(self):
        self.login()
        token = self.make()
        change_booking(self.path, token, "reschedule", "2026-10-10T14:00:00")
        change_booking(self.path, token, "cancel")
        self.make("2026-10-10T15:00:00", source="walkin")
        response = self.client.get("/admin/notifications")
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json["unread"],3)
        self.assertEqual(response.json["items"][0]["title"],"Booking dibatalkan")
        self.assertNotIn("_push_private_key",response.get_data(as_text=True))
        with patch("backend.booking.queue",side_effect=RuntimeError("queue failed")):
            with self.assertRaises(RuntimeError):
                self.make("2026-10-10T16:00:00")
        self.assertEqual(self.client.get("/admin/notifications").json["unread"],3)

    def test_admin_notification_read_is_bounded_and_protected(self):
        self.assertEqual(self.client.get("/admin/notifications").status_code,302)
        self.assertEqual(self.client.post("/admin/notifications/read").status_code,400)
        self.login()
        self.make()
        seen=self.client.get("/admin/notifications").json["latest_id"]
        self.make("2026-10-11T10:00:00")
        self.assertEqual(self.post("/admin/notifications/read",{"through_id":seen}).status_code,200)
        self.assertEqual(self.client.get("/admin/notifications").json["unread"],1)

    def test_admin_email_sent_once_independent_of_customer_consent(self):
        from backend.notifications import process_admin_notifications
        self.login()
        self.make(consent="0")
        with patch("backend.messaging._send_smtp", return_value=None) as sender:
            self.assertEqual(process_admin_notifications(self.path,self._smtp_config()),1)
            self.assertEqual(process_admin_notifications(self.path,self._smtp_config()),0)
            sender.assert_called_once()
            self.assertEqual(sender.call_args.args[1],"admin@example.com")
        with connect(self.path) as db:
            self.assertEqual(db.execute("SELECT email_status FROM admin_notifications").fetchone()[0],"accepted")

    def test_push_keys_subscribe_and_private_key_not_exposed(self):
        import json
        self.login()
        result=self.post("/admin/notifications/push-key",{})
        self.assertEqual(result.status_code,200)
        key=result.json["public_key"]
        self.assertEqual(self.post("/admin/notifications/push-key",{}).json["public_key"],key)
        self.assertEqual(set(result.json),{"public_key"})
        subscription=self.push_subscription()
        self.assertEqual(self.post("/admin/notifications/subscribe",{"subscription":json.dumps(subscription)}).status_code,200)
        self.assertEqual(self.post("/admin/notifications/subscribe",{"subscription":json.dumps(subscription)}).status_code,200)
        with connect(self.path) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM push_subscriptions").fetchone()[0],1)
        self.assertEqual(self.post("/admin/notifications/unsubscribe",{"endpoint":subscription["endpoint"]}).status_code,200)
        with connect(self.path) as db:
            self.assertEqual(db.execute("SELECT active FROM push_subscriptions").fetchone()[0],0)

    def test_push_rejects_internal_endpoint_and_limits_devices(self):
        import json
        self.login()
        invalid=self.push_subscription()
        invalid["endpoint"]="https://127.0.0.1/private"
        self.assertEqual(self.post("/admin/notifications/subscribe",{"subscription":json.dumps(invalid)}).status_code,400)
        for index in range(3):
            self.assertEqual(self.post("/admin/notifications/subscribe",{"subscription":json.dumps(self.push_subscription(str(index)))}).status_code,200)
        self.assertEqual(self.post("/admin/notifications/subscribe",{"subscription":json.dumps(self.push_subscription("4"))}).status_code,400)

    def test_push_delivery_and_admin_rotation(self):
        import json
        from backend.notifications import process_admin_notifications
        from scripts.admin_account import replace_admin
        self.login()
        self.post("/admin/notifications/push-key",{})
        self.post("/admin/notifications/subscribe",{"subscription":json.dumps(self.push_subscription())})
        self.make()
        with patch("backend.notifications._send_push") as push, patch("backend.messaging._send_smtp", return_value=None):
            process_admin_notifications(self.path,self._smtp_config())
            process_admin_notifications(self.path,self._smtp_config())
            push.assert_called_once()
        self.make("2026-10-11T10:00:00")
        replace_admin(self.path,"x"*32,"x"*32,"new@example.com","new-password-admin")
        with patch("backend.notifications._send_push") as push, patch("backend.messaging._send_smtp",return_value=None) as sender:
            process_admin_notifications(self.path,self._smtp_config())
            push.assert_not_called()
            self.assertEqual(sender.call_args.args[1],"new@example.com")

    def test_admin_delivery_interruption_is_not_retried(self):
        from backend.notifications import process_admin_notifications
        self.login()
        self.make()
        with patch("backend.messaging._send_smtp",side_effect=SystemExit()):
            with self.assertRaises(SystemExit):
                process_admin_notifications(self.path,self._smtp_config())
        with patch("backend.messaging._send_smtp") as sender:
            self.assertEqual(process_admin_notifications(self.path,self._smtp_config()),0)
            sender.assert_not_called()

    def test_push_payload_is_private_and_real_key_can_sign(self):
        import json
        from backend.notifications import ensure_push_keys,_send_push
        self.login()
        with connect(self.path) as db:
            ensure_push_keys(db)
            private=db.execute("SELECT value FROM settings WHERE key='_push_private_key'").fetchone()[0]
        with patch("pywebpush.webpush") as sender:
            _send_push(json.dumps(self.push_subscription()),private,"admin@example.com","Booking baru",1)
            payload=json.loads(sender.call_args.kwargs["data"])
            self.assertEqual(payload["url"],"/admin#notifikasi")
            self.assertNotIn("pelanggan@example.com",payload["body"])

    def test_service_worker_and_manifest(self):
        response=self.client.get("/sw.js")
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.headers["Service-Worker-Allowed"],"/")
        self.assertIn("showNotification",response.get_data(as_text=True))
        response.close()
        self.assertEqual(self.client.get("/manifest.webmanifest").json["start_url"],"/admin")


    def test_admin_email_concurrent_processing_is_not_duplicated(self):
        from backend.notifications import process_admin_notifications
        self.login()
        self.make()
        barrier=threading.Barrier(2)
        def process(_):
            barrier.wait()
            process_admin_notifications(self.path,self._smtp_config())
        with patch("backend.messaging._send_smtp",return_value=None) as sender:
            with ThreadPoolExecutor(max_workers=2) as pool:
                list(pool.map(process,range(2)))
            self.assertEqual(sender.call_count,1)

    def test_expired_push_disables_subscription(self):
        import json
        from types import SimpleNamespace
        from backend.notifications import process_admin_notifications
        self.login()
        self.post("/admin/notifications/push-key",{})
        self.post("/admin/notifications/subscribe",{"subscription":json.dumps(self.push_subscription())})
        self.make()
        failure=RuntimeError("expired")
        failure.response=SimpleNamespace(status_code=410)
        with patch("backend.messaging._send_smtp",return_value=None), patch("backend.notifications._send_push",side_effect=failure):
            process_admin_notifications(self.path,self._smtp_config())
        with connect(self.path) as db:
            self.assertEqual(db.execute("SELECT active FROM push_subscriptions").fetchone()[0],0)
            self.assertEqual(db.execute("SELECT status FROM push_deliveries").fetchone()[0],"expired")


    def test_push_delivery_does_not_require_email_smtp_mode(self):
        import json
        from backend.notifications import process_admin_notifications
        self.login()
        self.post("/admin/notifications/push-key",{})
        self.post("/admin/notifications/subscribe",{"subscription":json.dumps(self.push_subscription())})
        self.make()
        with patch("backend.notifications._send_push") as sender, patch("backend.messaging._send_smtp") as email:
            process_admin_notifications(self.path,{"MAIL_MODE":"demo"})
            sender.assert_called_once()
            email.assert_not_called()


    def test_smtp_diagnostics_are_private_and_validate_values(self):
        from backend.messaging import smtp_health
        config=self._smtp_config()
        health=smtp_health(config)
        self.assertTrue(health["ready"])
        self.assertNotIn(config["SMTP_PASSWORD"],str(health))
        config["SMTP_PASSWORD"]=None
        self.assertIn("SMTP_PASSWORD",smtp_health(config)["missing"])
        config["SMTP_PASSWORD"]="SMTP_PASSWORD=wrong"
        self.assertIn("SMTP_PASSWORD",smtp_health(config)["invalid"])
        self.login()
        self.app.config.update(self._smtp_config())
        response=self.client.get("/admin/messages")
        self.assertIn("Konfigurasi email",response.get_data(as_text=True))
        self.assertNotIn("app-password-rahasia",response.get_data(as_text=True))

    def test_smtp_ssl_and_gmail_password_spaces(self):
        from backend.messaging import _send_smtp
        config=self._smtp_config() | {"SMTP_PORT":"465","SMTP_PASSWORD":"abcd efgh ijkl mnop"}
        with patch("backend.messaging.smtplib.SMTP_SSL") as secure, patch("backend.messaging.smtplib.SMTP") as regular:
            server=secure.return_value.__enter__.return_value
            _send_smtp(config,"recipient@example.com","subject","body")
            regular.assert_not_called()
            server.starttls.assert_not_called()
            server.login.assert_called_once_with("pengirim@example.com","abcdefghijklmnop")
            self.assertIn("context",secure.call_args.kwargs)

    def test_customer_retry_targets_failed_message_only(self):
        self.login()
        self.app.config.update(self._smtp_config())
        self.make()
        self.make("2026-10-10T11:00:00")
        with connect(self.path) as db:
            message_id=db.execute("SELECT MIN(id) FROM messages WHERE kind='confirmation'").fetchone()[0]
            db.execute("UPDATE messages SET status='failed' WHERE id=?",(message_id,))
        with patch("backend.messaging._send_smtp",return_value=None) as sender:
            self.assertEqual(self.post(f"/admin/messages/customer/{message_id}/retry",{}).status_code,302)
            sender.assert_called_once()
            self.post(f"/admin/messages/customer/{message_id}/retry",{})
            self.assertEqual(sender.call_count,1)
        with connect(self.path) as db:
            self.assertEqual(db.execute("SELECT status FROM messages WHERE id=?",(message_id,)).fetchone()[0],"accepted")
            db.execute("UPDATE messages SET status='unknown' WHERE id=?",(message_id,))
        with patch("backend.messaging._send_smtp") as sender:
            self.post(f"/admin/messages/customer/{message_id}/retry",{})
            sender.assert_not_called()

    def test_admin_email_missing_config_is_retryable_failure(self):
        from backend.notifications import process_admin_notifications
        self.login()
        self.make()
        process_admin_notifications(self.path,{"MAIL_MODE":"smtp"})
        with connect(self.path) as db:
            row=db.execute("SELECT * FROM admin_notifications").fetchone()
            self.assertEqual(row["email_status"],"failed")
            notification_id=row["id"]
        self.app.config.update(self._smtp_config())
        with patch("backend.messaging._send_smtp",return_value=None) as sender:
            self.post(f"/admin/messages/admin/{notification_id}/retry",{})
            sender.assert_called_once()
        with connect(self.path) as db:
            self.assertEqual(db.execute("SELECT email_status FROM admin_notifications WHERE id=?",(notification_id,)).fetchone()[0],"accepted")

    def test_customer_dispatch_error_does_not_block_admin_email(self):
        self.login()
        token=self.make()
        with patch.dict("os.environ",{"VERCEL":"1"}), patch("backend.web.process_messages",side_effect=RuntimeError()), patch("backend.web.process_admin_notifications",return_value=1) as admin, patch.object(self.app.logger,"error"):
            self.post("/booking/"+token+"/change",{"action":"cancel"})
            admin.assert_called_once()


    def test_admin_changes_queue_operational_email_without_reminder_optin(self):
        token=self.make(consent="0")
        change_booking(self.path,token,"reschedule","2026-10-10T14:00:00",actor="admin")
        change_booking(self.path,token,"cancel",actor="admin")
        with connect(self.path) as db:
            rows=db.execute("SELECT kind,status FROM messages ORDER BY id").fetchall()
            self.assertEqual([row["kind"] for row in rows],["confirmation","reschedule","cancellation"])
            self.assertEqual([row["kind"] for row in rows if row["status"]=='pending'],["cancellation"])
        with patch("backend.messaging._send_smtp",return_value=None) as sender:
            process_messages(self.path,self._smtp_config(),booking_token=token)
            sender.assert_called_once()
            self.assertTrue(sender.call_args.args[2].startswith("Pembatalan booking"))

    def test_booking_dispatch_targets_current_booking_not_backlog(self):
        first=self.make()
        second=self.make("2026-10-10T11:00:00",consent="0")
        change_booking(self.path,second,"reschedule","2026-10-10T14:00:00",actor="admin")
        with patch("backend.messaging._send_smtp",return_value=None) as sender:
            process_messages(self.path,self._smtp_config(),limit=1,include_reminders=False,booking_token=second)
            self.assertIn(second,sender.call_args.args[3])
        with connect(self.path) as db:
            first_id=get_booking(db,first)["id"]
            self.assertEqual(db.execute("SELECT status FROM messages WHERE booking_id=? AND kind='confirmation'",(first_id,)).fetchone()[0],"pending")

    def test_customer_admin_notifications_are_private_and_immediate(self):
        with connect(self.path) as db:
            cursor=db.execute("INSERT INTO customers(email,name,email_verified,created) VALUES (?,?,1,?)",("owner@example.com","Owner",stamp(BASE)))
            customer_id=cursor.lastrowid
        token=create_booking(self.path,{"service_id":1,"barber_id":1,"start":"2026-10-10T10:00:00"},customer_id=customer_id)
        change_booking(self.path,token,"reschedule","2026-10-10T14:00:00",actor="admin")
        change_booking(self.path,token,"cancel",actor="admin")
        self.assertEqual(self.client.get("/dasbor/notifications").status_code,302)
        with self.client.session_transaction() as session:session["customer"]=customer_id
        response=self.client.get("/dasbor/notifications")
        self.assertEqual(len(response.json["items"]),2)
        self.assertEqual(response.json["items"][0]["title"],"Admin membatalkan booking")
        self.assertIn("Admin membatalkan booking",self.client.get("/dasbor").get_data(as_text=True))
        with self.client.session_transaction() as session:session["customer"]=customer_id+1
        self.assertEqual(self.client.get("/dasbor/notifications").json["items"],[])

    def test_admin_endpoint_dispatches_change_email_for_google_customer_optout(self):
        self.login()
        self.app.config.update(self._smtp_config())
        token=self.make(consent="0")
        with patch.dict("os.environ",{"VERCEL":"1"}), patch("backend.messaging._send_smtp",return_value=None) as sender, patch("backend.web.process_admin_notifications",return_value=0):
            response=self.post("/admin/booking/"+token,{"action":"cancel"})
            self.assertEqual(response.status_code,302)
            sender.assert_called_once()
        with connect(self.path) as db:
            self.assertEqual(db.execute("SELECT status FROM messages WHERE kind='cancellation'").fetchone()[0],"accepted")


    def test_blank_env_secret_keeps_local_persisted_session_key(self):
        root=Path(self.tmp.name)/"config-check"
        (root/"instance").mkdir(parents=True)
        (root/".env").write_text("SECRET_KEY=\n",encoding="utf-8")
        (root/"instance"/"secret.key").write_text("persisted-local-secret-for-test",encoding="utf-8")
        with patch("backend.web.ROOT",root), patch.dict("os.environ",{"SECRET_KEY":"","VERCEL":"0"}):
            application=create_app({"TESTING":True,"DATABASE":str(self.path)})
        self.assertEqual(application.config["SECRET_KEY"],"persisted-local-secret-for-test")
        with application.test_request_context():
            from flask import session
            session["check"]="works"

    def test_google_rejects_malformed_identity_and_accepts_verified_subject(self):
        self.app.config.update(GOOGLE_CLIENT_ID="test-client",GOOGLE_CLIENT_SECRET="test-secret")
        cases=[({"access_token":"token"},{"email":"test@example.com","email_verified":True,"sub":""}),({"access_token":"token"},{"email":"test@example.com","email_verified":"false","sub":"subject"}),({"access_token":""},None)]
        for token,identity in cases:
            with self.client.session_transaction() as session:session["oauth_state"]="expected"
            with patch("backend.web._http_json",side_effect=[token,identity]):
                response=self.client.get("/auth/google/callback?state=expected&code=test")
            self.assertTrue(response.location.endswith("/masuk"))
            with self.client.session_transaction() as session:self.assertNotIn("customer",session)
        with self.client.session_transaction() as session:session["oauth_state"]="expected"
        with patch("backend.web._http_json",side_effect=[{"access_token":"token"},{"email":"test@example.com","email_verified":True,"sub":"subject","name":"Test"}]):
            response=self.client.get("/auth/google/callback?state=expected&code=test")
        self.assertTrue(response.location.endswith("/dasbor"))

    def test_vercel_manual_email_processing_is_bounded(self):
        self.login()
        with patch.dict("os.environ",{"VERCEL":"1"}), patch("backend.web.process_messages",return_value=0) as customer, patch("backend.web.process_admin_notifications",return_value=0) as admin:
            self.post("/admin/messages",{})
        customer.assert_called_once_with(self.app.config["DATABASE"],self.app.config,limit=1)
        admin.assert_called_once_with(self.app.config["DATABASE"],self.app.config,limit=1)

    def test_google_button_appears_on_customer_login_and_register(self):
        self.app.config.update(GOOGLE_CLIENT_ID="test-client", GOOGLE_CLIENT_SECRET="test-secret")
        for url in ("/masuk", "/daftar"):
            with self.subTest(url=url):
                self.assertIn("Masuk dengan Google", self.client.get(url).get_data(as_text=True))

    def test_admin_login_points_to_customer_google_login(self):
        self.post("/setup", dict(email="owner@example.com", password="contoh-password-ku"))
        self.post("/logout", {})
        page = self.client.get("/login").get_data(as_text=True)
        self.assertIn("Pelanggan masuk dengan Google", page)
        self.assertIn('href="/masuk"', page)

    def test_home_has_haircut_references_with_local_images(self):
        page = self.client.get("/").get_data(as_text=True)
        self.assertIn('id="model-rambut"', page)
        self.assertEqual(page.count('class="hair-card"'), 4)
        self.assertIn('data-hair-dialog', page)
        self.assertIn('data-hair-filter="natural"', page)
        for slug in ("classic-fade", "slick-back", "curly-texture", "short-fade"):
            response = self.client.get("/static/hairstyles/" + slug + ".jpg")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.mimetype, "image/jpeg")
            response.close()
        self.assertIn("Foto sebagai referensi gaya", page)
        self.assertIn('id="booking"', page)

    def test_home_public_cache_reuses_reads_without_sharing_sessions(self):
        # Enable hosted display caching after app creation; all reads still use
        # this test's temporary database, never production credentials.
        self.app.config["TESTING"] = False
        self.app.config["DEMO_MODE"] = True
        second = self.app.test_client()
        with self.client.session_transaction() as first_session:
            first_session["csrf"] = "first-visitor-csrf"
        with second.session_transaction() as second_session:
            second_session["csrf"] = "second-visitor-csrf"
        with patch.dict("os.environ", {"VERCEL": "1"}), patch("backend.web.connect", wraps=connect) as opened:
            first_page = self.client.get("/")
            self.assertEqual(first_page.status_code, 200)
            self.assertEqual(opened.call_count, 1)
            opened.reset_mock()
            self.assertEqual(second.get("/").status_code, 200)
            self.assertEqual(opened.call_count, 0)
            with self.client.session_transaction() as first_session:
                first_csrf = first_session["csrf"]
            with second.session_transaction() as second_session:
                self.assertNotEqual(first_csrf, second_session["csrf"])
            with patch("backend.web.time.monotonic", return_value=float("inf")):
                self.assertEqual(second.get("/").status_code, 200)
            self.assertEqual(opened.call_count, 1)

    def test_home_shows_stream_hero_and_keeps_services(self):
        page = self.client.get("/").get_data(as_text=True)
        self.assertIn('id="hero-root"', page)
        self.assertIn("hero/hero.js", page)
        self.assertIn("Booking Sekarang", page)
        self.assertIn('id="booking"', page)
        self.assertIn("Tiga langkah.", page)
        self.assertNotIn("Harga & kapster", page)
        self.assertNotIn('class="catalogue-price"', page)
        self.assertNotIn("Waktu kamu,", page)
        self.assertIn('data-booking="/book"', page)
        self.assertIn('data-services="/#booking"', page)
        self.assertEqual(self.client.get("/book").location, "/masuk")
        self.assertIn('id="hero-root"', self.client.get("/hero").get_data(as_text=True))

    def test_service_prices_are_in_customer_booking_dashboard(self):
        with connect(self.path) as db:
            customer_id = db.execute(
                "INSERT INTO customers(email,name,email_verified,created) VALUES (?,?,1,?)",
                ("prices@example.com", "Customer", stamp(BASE)),
            ).lastrowid
            price = db.execute("SELECT price FROM services WHERE active=1 LIMIT 1").fetchone()[0]
        formatted_price = "Rp " + f"{price:,}".replace(",", ".")
        guest_page = self.client.get("/").get_data(as_text=True)
        self.assertNotIn(formatted_price, guest_page)
        self.assertEqual(self.client.get("/dasbor").status_code, 302)
        with self.client.session_transaction() as session:
            session["customer"] = customer_id
        page = self.client.get("/dasbor").get_data(as_text=True)
        self.assertIn(formatted_price, page)
        self.assertIn('name="service_id"', page)
        self.assertNotIn('name="barber_id"', page)
        self.assertIn('name="date"', page)
        self.assertIn("Layanan, harga & jadwal", page)
        self.assertNotIn(formatted_price, self.client.get("/").get_data(as_text=True))

    def test_customer_hair_gallery_stays_inside_dashboard(self):
        with connect(self.path) as db:
            customer_id = db.execute(
                "INSERT INTO customers(email,name,email_verified,created) VALUES (?,?,1,?)",
                ("styles@example.com", "Pelanggan gaya", stamp(BASE)),
            ).lastrowid
        with self.client.session_transaction() as customer_session:
            customer_session["customer"] = customer_id
        page = self.client.get("/dasbor").get_data(as_text=True)
        self.assertIn('id="model-rambut"', page)
        self.assertIn('class="cd-inspiration" href="#model-rambut"', page)
        self.assertNotIn('href="/#model-rambut"', page)
        self.assertIn('data-squeeze-gallery', page)
        self.assertEqual(page.count('data-sq-slide data-title='), 4)
        self.assertIn('customer-gallery.js', page)
        self.assertIn('href="#buat-booking" data-sq-book', page)
        for slug in ("classic-fade", "slick-back", "curly-texture", "short-fade"):
            self.assertIn(f"hairstyles/{slug}.jpg", page)

    def test_project_root_resolves_from_nested_package(self):
        from backend.paths import find_root
        base = Path(self.tmp.name) / "project" / "src"
        package = base / "backend"
        package.mkdir(parents=True)
        (base / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
        self.assertEqual(find_root(package / "paths.py"), base)

    def test_project_root_falls_back_to_parent_without_marker(self):
        from backend.paths import find_root
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "loose" / "backend"
            package.mkdir(parents=True)
            self.assertEqual(find_root(package), package.parent)


if __name__ == "__main__":
    unittest.main()
