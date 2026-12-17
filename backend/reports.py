"""Operational Excel exports generated in memory, without public files."""
from datetime import date, timedelta
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment


def report_period(start, end):
    try:
        first, last = date.fromisoformat(start), date.fromisoformat(end)
        if first > last or last == date.max or (last - first).days > 365:
            raise ValueError()
    except (ValueError, TypeError):
        raise ValueError("Pilih rentang tanggal yang valid, maksimal 366 hari.") from None
    return first, last


def export_bookings(db, first, last, labels, shop_name, generated):
    rows = db.execute(
        "SELECT b.*,s.name AS service_name,k.name AS barber_name FROM bookings b "
        "JOIN services s ON s.id=b.service_id JOIN barbers k ON k.id=b.barber_id "
        "WHERE b.start>=? AND b.start<? ORDER BY b.start,b.id",
        (first.isoformat(), (last + timedelta(days=1)).isoformat()),
    ).fetchall()
    book = Workbook()
    summary = book.active
    summary.title = "Ringkasan"
    summary.append(["LAPORAN KUNJUNGAN", shop_name])
    summary.append(["Periode jadwal (WIB)", f"{first.isoformat()} s.d. {last.isoformat()}"])
    summary.append(["Dibuat (WIB)", generated])
    summary.append(["Total booking", len(rows)])
    for status, label in labels.items():
        summary.append([label, sum(row["status"] == status for row in rows)])
    summary.append(["Pembayaran layanan selesai (Rp)", sum((row["paid"] or 0) for row in rows if row["status"] == "completed")])
    summary.append(["Dasar laporan", "Tanggal jadwal, bukan tanggal pembayaran. Semua status disertakan."])
    details = book.create_sheet("Detail booking")
    details.append(["Kode booking", "Tanggal (WIB)", "Jam mulai", "Jam selesai", "Pelanggan", "Email", "Layanan", "Kapster bertugas", "Sumber", "Status", "Durasi (menit)", "Harga booking (Rp)", "Pembayaran tercatat (Rp)"])
    for row in rows:
        details.append([row["code"], row["start"][:10], row["start"][11:16], row["end"][11:16], row["name"], row["email"], row["service_name"], row["barber_name"], "Online" if row["source"] == "online" else "Walk-in", labels[row["status"]], row["duration"], row["price"], row["paid"]])
    details.freeze_panes = "A2"
    details.auto_filter.ref = details.dimensions
    for sheet, widths in [(summary, [38, 76]), (details, [19, 18, 14, 14, 25, 32, 26, 23, 14, 19, 20, 24, 29])]:
        for cells in sheet:
            for cell in cells:
                # Keep customer-controlled strings as literal Excel text, even
                # when they start with '='. No formulas or external links.
                if isinstance(cell.value, str):
                    cell.value = "".join(char for char in cell.value if ord(char) >= 32 or char in "\t\n\r")
                    cell.data_type = "s"
                cell.alignment = Alignment(vertical="top", wrap_text=True)
        for cell in sheet[1]:
            cell.fill = PatternFill("solid", fgColor="173B63")
            cell.font = Font(color="FFFFFF", bold=True)
        sheet.row_dimensions[1].height = 32
        for index, width in enumerate(widths, 1):
            sheet.column_dimensions[sheet.cell(1, index).column_letter].width = width
    for cells in details.iter_rows(min_row=2, min_col=12, max_col=13):
        for cell in cells:
            cell.number_format = '#,##0;[Red](#,##0);"—"'
    summary.cell(11, 2).number_format = '#,##0'
    output = BytesIO()
    book.save(output)
    output.seek(0)
    return output
