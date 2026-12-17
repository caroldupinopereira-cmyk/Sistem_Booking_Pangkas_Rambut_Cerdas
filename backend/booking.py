from datetime import datetime, timedelta, timezone
import re, secrets
from .database import connect, settings
from .notifications import record_event

ACTIVE = ("scheduled", "arrived", "serving")
RESERVED = ("scheduled", "arrived", "serving", "completed")


class BookingError(ValueError):
    pass


def now():
    return datetime.now(timezone(timedelta(hours=7))).replace(
        tzinfo=None, microsecond=0
    )


def stamp(dt):
    return dt.isoformat(timespec="seconds")


def parse(value):
    try:
        dt = datetime.fromisoformat(str(value))
        if dt.tzinfo is not None:
            raise ValueError()
        return dt.replace(microsecond=0)
    except (ValueError, TypeError):
        raise BookingError("Tanggal atau jam tidak valid.")


def normalize_email(value, required=True):
    value = str(value or "").strip().lower()
    if not value and not required:
        return ""
    if len(value) > 120 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
        raise BookingError("Isi email yang valid, misalnya nama@gmail.com.")
    return value


def record(db, bid, action, actor, old=None, new=None):
    created = stamp(now())
    cursor = db.execute(
        "INSERT INTO history(booking_id,action,actor,old_start,new_start,created) VALUES (?,?,?,?,?,?)",
        (bid, action, actor, old, new, created),
    )
    record_event(db, cursor.lastrowid, bid, action, actor, created)


def validate_slot(db, barber_id, start, duration, exclude=None, at=None):
    at = at or now()
    end = start + timedelta(minutes=duration)
    if start < at:
        raise BookingError("Pilih waktu yang belum lewat.")
    if start > at + timedelta(days=60):
        raise BookingError("Booking tersedia maksimal 60 hari ke depan.")
    if start.second or start.minute % 15:
        raise BookingError("Pilih jam dari pilihan slot yang tersedia.")
    if not db.execute(
        "SELECT 1 FROM barbers WHERE id=? AND active=1", (barber_id,)
    ).fetchone():
        raise BookingError("Kapster tidak tersedia.")
    h = db.execute("SELECT * FROM hours WHERE weekday=?", (start.weekday(),)).fetchone()
    if not h or h["is_closed"]:
        raise BookingError("Tempat cukur tutup pada hari ini.")
    day = start.date().isoformat()
    opened = parse(day + "T" + h["opened"])
    closed = parse(day + "T" + h["closed"])
    if start < opened or end > closed:
        raise BookingError("Durasi layanan melewati jam kerja.")
    if (
        h["break_start"]
        and start < parse(day + "T" + h["break_end"])
        and end > parse(day + "T" + h["break_start"])
    ):
        raise BookingError("Waktu ini bertepatan dengan istirahat.")
    if db.execute(
        "SELECT 1 FROM blocks WHERE (barber_id=? OR barber_id IS NULL) AND start<? AND end>?",
        (barber_id, stamp(end), stamp(start)),
    ).fetchone():
        raise BookingError("Waktu ini sedang diblokir admin.")
    if db.execute(
        "SELECT 1 FROM bookings WHERE barber_id=? AND id!=? AND status IN ('scheduled','arrived','serving','completed') AND start<? AND end>?",
        (barber_id, exclude or -1, stamp(end), stamp(start)),
    ).fetchone():
        raise BookingError("Slot baru saja terambil. Silakan pilih jam lain.")
    return end


def slots(db, service_id, barber_id, date, exclude=None, at=None, duration=None, schedule=None):
    try:
        day = datetime.strptime(date, "%Y-%m-%d")
    except (ValueError, TypeError):
        raise BookingError("Tanggal tidak valid.")
    service = schedule["service"] if schedule is not None else db.execute(
        "SELECT * FROM services WHERE id=? AND active=1", (service_id,)
    ).fetchone()
    if not service:
        raise BookingError("Layanan tidak tersedia.")
    duration = duration or service["duration"]
    at = at or now()
    latest = at + timedelta(days=60)
    if day.date() < at.date() or day.date() > latest.date():
        return []
    h = schedule["hours"].get(day.weekday()) if schedule is not None else db.execute("SELECT * FROM hours WHERE weekday=?", (day.weekday(),)).fetchone()
    if not h or h["is_closed"]:
        return []
    barber_active = barber_id in schedule["barbers"] if schedule is not None else db.execute("SELECT 1 FROM barbers WHERE id=? AND active=1", (barber_id,)).fetchone()
    if not barber_active:
        return []
    opened = parse(date + "T" + h["opened"])
    stop = parse(date + "T" + h["closed"])
    # Fetch occupied intervals once. Per-slot SQL round trips are prohibitively
    # slow against Turso. Saving still revalidates inside BEGIN IMMEDIATE.
    blocks = [row for row in schedule["blocks"] if row["barber_id"] in (None, barber_id)] if schedule is not None else db.execute(
        "SELECT start,end FROM blocks WHERE (barber_id=? OR barber_id IS NULL) AND start<? AND end>?",
        (barber_id, stamp(stop), stamp(opened)),
    ).fetchall()
    bookings = [row for row in schedule["bookings"] if row["barber_id"] == barber_id and row["id"] != (exclude or -1)] if schedule is not None else db.execute(
        "SELECT start,end FROM bookings WHERE barber_id=? AND id!=? "
        "AND status IN ('scheduled','arrived','serving','completed') AND start<? AND end>?",
        (barber_id, exclude or -1, stamp(stop), stamp(opened)),
    ).fetchall()
    occupied = [(parse(row["start"]), parse(row["end"])) for row in [*blocks, *bookings]]
    if h["break_start"]:
        occupied.append((parse(date + "T" + h["break_start"]), parse(date + "T" + h["break_end"])))
    t = opened.replace(minute=(opened.minute // 15) * 15, second=0)
    result = []
    while t < stop:
        end = t + timedelta(minutes=duration)
        if (at <= t <= latest and t >= opened and end <= stop
                and not any(t < busy_end and end > busy_start for busy_start, busy_end in occupied)):
            result.append({"value": stamp(t), "label": t.strftime("%H:%M"), "end": end.strftime("%H:%M")})
        t += timedelta(minutes=15)
    return result


def any_barber_slots(db, service_id, date, at=None):
    day = parse(str(date) + "T00:00:00")
    end = day + timedelta(days=1)
    service = db.execute("SELECT * FROM services WHERE id=? AND active=1", (service_id,)).fetchone()
    if not service:
        raise BookingError("Layanan tidak tersedia.")
    schedule = {
        "service": service,
        "hours": {row["weekday"]: row for row in db.execute("SELECT * FROM hours").fetchall()},
        "barbers": {row["id"] for row in db.execute("SELECT id FROM barbers WHERE active=1").fetchall()},
        "blocks": db.execute("SELECT barber_id,start,end FROM blocks WHERE start<? AND end>?", (stamp(end), stamp(day))).fetchall(),
        "bookings": db.execute("SELECT id,barber_id,start,end FROM bookings WHERE status IN ('scheduled','arrived','serving','completed') AND start<? AND end>?", (stamp(end), stamp(day))).fetchall(),
    }
    available = {}
    for barber_id in sorted(schedule["barbers"]):
        for slot in slots(db, service_id, barber_id, date, at=at, schedule=schedule):
            available[slot["value"]] = slot
    return [available[key] for key in sorted(available)]


def queue(db, bid, kind, at=None):
    at = at or now()
    b = db.execute("SELECT * FROM bookings WHERE id=?", (bid,)).fetchone()
    db.execute(
        "UPDATE messages SET status='obsolete' WHERE booking_id=? AND status='pending'",
        (bid,),
    )
    operational = b["source"] == "online" and kind in {"confirmation", "reschedule", "cancellation"}
    if not b["email"] or b["email"].endswith("@demo.invalid") or (not operational and not b["email_consent"]):
        return
    db.execute(
        "INSERT OR IGNORE INTO messages(booking_id,version,kind,due) VALUES (?,?,?,?)",
        (bid, b["version"], kind, stamp(at)),
    )
    if (
        kind != "cancellation"
        and b["email_consent"]
        and b["source"] == "online"
        and parse(b["start"]) - at >= timedelta(hours=2)
    ):
        db.execute(
            "INSERT OR IGNORE INTO messages(booking_id,version,kind,due) VALUES (?,?,?,?)",
            (
                bid,
                b["version"],
                "reminder",
                stamp(parse(b["start"]) - timedelta(hours=2)),
            ),
        )


def create_booking(path, data, source="online", actor="pelanggan", customer_id=None):
    at = now()
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        customer = None
        if customer_id is not None:
            customer = db.execute(
                "SELECT * FROM customers WHERE id=?", (int(customer_id),)
            ).fetchone()
            if not customer:
                raise BookingError("Akun pelanggan tidak ditemukan.")
            if customer["email"].endswith("@demo.invalid") and db.execute(
                "SELECT count(*) FROM bookings WHERE customer_id=?", (customer_id,)
            ).fetchone()[0] >= 10:
                raise BookingError("Batas 10 booking untuk akun demo ini telah tercapai.")
        if source == "online" and customer is not None:
            if not customer["email_verified"]:
                raise BookingError("Verifikasi email dulu untuk bisa booking.")
            name = str(customer["name"] or "").strip()
            email = normalize_email(customer["email"])
            consent = 1 if customer["email_consent"] else 0
        else:
            name = str(data.get("name", "")).strip()
            if not 2 <= len(name) <= 80:
                raise BookingError("Nama harus terdiri dari 2 sampai 80 karakter.")
            email = normalize_email(data.get("email"), required=source == "online")
            consent = 1 if data.get("email_consent") in ("on", "1", True) else 0
        try:
            service_id = int(data["service_id"])
            barber_id = int(data["barber_id"]) if data.get("barber_id") else None
        except (ValueError, KeyError, TypeError):
            raise BookingError("Pilih layanan dan kapster.")
        start = parse(data.get("start"))
        s = db.execute(
            "SELECT * FROM services WHERE id=? AND active=1", (service_id,)
        ).fetchone()
        if not s:
            raise BookingError("Layanan tidak tersedia.")
        if barber_id is None:
            candidates = db.execute(
                "SELECT k.id,count(b.id) AS workload FROM barbers k LEFT JOIN bookings b ON b.barber_id=k.id "
                "AND substr(b.start,1,10)=? AND b.status IN ('scheduled','arrived','serving','completed') "
                "WHERE k.active=1 GROUP BY k.id ORDER BY workload,k.id", (start.date().isoformat(),)
            ).fetchall()
            for candidate in candidates:
                try:
                    end = validate_slot(db, candidate["id"], start, s["duration"], at=at)
                    barber_id = candidate["id"]
                    break
                except BookingError:
                    continue
            if barber_id is None:
                raise BookingError("Tidak ada kapasitas layanan pada waktu ini. Pilih jam lain.")
        else:
            end = validate_slot(db, barber_id, start, s["duration"], at=at)
        token = secrets.token_urlsafe(32)
        code = "RP-" + secrets.token_hex(4).upper()
        cur = db.execute(
            "INSERT INTO bookings(token,code,name,email,service_id,barber_id,start,end,duration,price,source,created,email_consent,customer_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                token,
                code,
                name,
                email,
                service_id,
                barber_id,
                stamp(start),
                stamp(end),
                s["duration"],
                s["price"],
                source,
                stamp(at),
                consent,
                int(customer["id"]) if customer else None,
            ),
        )
        record(db, cur.lastrowid, "booking_dibuat", actor, new=stamp(start))
        queue(db, cur.lastrowid, "confirmation", at)
        return token


def get_booking(db, token):
    return db.execute(
        "SELECT b.*,s.name service_name,k.name barber_name FROM bookings b JOIN services s ON b.service_id=s.id JOIN barbers k ON b.barber_id=k.id WHERE b.token=?",
        (token,),
    ).fetchone()


def get_customer(db, customer_id):
    if not customer_id:
        return None
    return db.execute("SELECT * FROM customers WHERE id=?", (int(customer_id),)).fetchone()


def customer_bookings(db, customer_id):
    return db.execute(
        "SELECT b.*,s.name service_name,k.name barber_name FROM bookings b JOIN services s ON b.service_id=s.id JOIN barbers k ON b.barber_id=k.id WHERE b.customer_id=? ORDER BY b.start DESC",
        (int(customer_id),),
    ).fetchall()


def change_booking(path, token, action, start=None, actor="pelanggan"):
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        b = get_booking(db, token)
        if not b:
            raise BookingError("Booking tidak ditemukan.")
        if b["status"] != "scheduled":
            raise BookingError(
                "Hanya booking terjadwal yang dapat diubah atau dibatalkan."
            )
        at = now()
        if actor == "pelanggan" and parse(b["start"]) - at < timedelta(hours=1):
            raise BookingError(
                "Batas satu jam sudah lewat. Hubungi admin untuk bantuan."
            )
        if action == "reschedule":
            target = parse(start)
            if stamp(target) == b["start"]:
                raise BookingError("Pilih jadwal yang berbeda.")
            end = validate_slot(
                db, b["barber_id"], target, b["duration"], exclude=b["id"], at=at
            )
            db.execute(
                "UPDATE bookings SET start=?,end=?,version=version+1 WHERE id=?",
                (stamp(target), stamp(end), b["id"]),
            )
            record(db, b["id"], "jadwal_diubah", actor, b["start"], stamp(target))
            queue(db, b["id"], "reschedule", at)
        elif action == "cancel":
            db.execute(
                "UPDATE bookings SET status='cancelled',version=version+1 WHERE id=?",
                (b["id"],),
            )
            record(db, b["id"], "dibatalkan", actor, b["start"])
            queue(db, b["id"], "cancellation", at)
        else:
            raise BookingError("Tindakan tidak dikenal.")


def update_status(path, token, target, paid=None):
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        b = get_booking(db, token)
        if not b:
            raise BookingError("Booking tidak ditemukan.")
        at = now()
        valid = {
            "scheduled": ["arrived", "no_show"],
            "arrived": ["serving"],
            "serving": ["completed"],
        }
        if target not in valid.get(b["status"], []):
            raise BookingError("Perubahan status tidak sesuai urutan pelayanan.")
        if parse(b["start"]).date() > at.date():
            raise BookingError("Pelayanan belum tiba harinya.")
        if target == "no_show":
            tol = settings(db).get("tolerance", "")
            if not tol:
                raise BookingError("Atur toleransi keterlambatan terlebih dahulu.")
            if at < parse(b["start"]) + timedelta(minutes=int(tol)):
                raise BookingError("Belum melewati batas toleransi kedatangan.")
        if (
            target == "serving"
            and db.execute(
                "SELECT 1 FROM bookings WHERE barber_id=? AND status='serving' AND id!=?",
                (b["barber_id"], b["id"]),
            ).fetchone()
        ):
            raise BookingError("Kapster masih melayani pelanggan lain.")
        column = {
            "arrived": "arrived_at",
            "serving": "started_at",
            "completed": "completed_at",
        }.get(target)
        db.execute("UPDATE bookings SET status=? WHERE id=?", (target, b["id"]))
        if column:
            db.execute(
                f"UPDATE bookings SET {column}=? WHERE id=?", (stamp(at), b["id"])
            )
        if target == "completed":
            try:
                amount = int(paid)
            except (ValueError, TypeError):
                raise BookingError("Isi nilai pembayaran dalam rupiah.")
            if not 0 <= amount <= 10000000:
                raise BookingError("Nilai pembayaran tidak valid.")
            db.execute("UPDATE bookings SET paid=? WHERE id=?", (amount, b["id"]))
        db.execute(
            "UPDATE messages SET status='obsolete' WHERE booking_id=? AND kind='reminder' AND status='pending'",
            (b["id"],),
        )
        record(db, b["id"], target, "admin")
