from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

from faker import Faker
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.lib import colors

ROOT = Path(__file__).resolve().parents[1] / "data"
INVOICE_DIR = ROOT / "invoices"
CONTRACT_DIR = ROOT / "contracts"

NUM_INVOICES = 80
NUM_CONTRACTS = 10
NUM_VENDORS = 12
NUM_DISPUTES = 20
SEED = 42
TODAY = date(2026, 1, 14)
PAYMENT_TERMS = ["Net-30", "Net-60", "Net-90"]

fake = Faker()
Faker.seed(SEED)
random.seed(SEED)

def vendor_pool() -> list[str]:
    return [fake.unique.company() for _ in range(NUM_VENDORS)]

def make_invoice_pdf(path: Path, inv: dict) -> None:
    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(str(path), pagesize=LETTER, title=inv["invoice_id"])
    flow = []
    flow.append(Paragraph(f"<b>INVOICE {inv['invoice_id']}</b>", styles["Title"]))
    flow.append(Spacer(1, 12))
    flow.append(Paragraph(f"<b>Vendor:</b> {inv['vendor']}", styles["Normal"]))
    flow.append(Paragraph(f"<b>Issue Date:</b> {inv['issue_date']}", styles["Normal"]))
    flow.append(Paragraph(f"<b>Due Date:</b> {inv['due_date']}", styles["Normal"]))
    flow.append(Paragraph(f"<b>Payment Terms:</b> {inv['payment_terms']}", styles["Normal"]))
    flow.append(Spacer(1, 12))
    rows = [["Description", "Qty", "Unit Price", "Line Total"]]
    for li in inv["line_items"]:
        rows.append([li["desc"], str(li["qty"]), f"${li['unit']:.2f}", f"${li['total']:.2f}"])
    rows.append(["", "", "TOTAL", f"${inv['total']:.2f}"])
    table = Table(rows, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (-2, -1), (-1, -1), "Helvetica-Bold"),
    ]))
    flow.append(table)
    flow.append(Spacer(1, 12))
    flow.append(Paragraph(
        f"Remit payment to {inv['vendor']} by {inv['due_date']} per the {inv['payment_terms']} terms in the master services agreement.",
        styles["Normal"],
    ))
    doc.build(flow)

def make_contract_pdf(path: Path, c: dict) -> None:
    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(str(path), pagesize=LETTER, title=c["contract_id"])
    flow = [
        Paragraph(f"<b>MASTER SERVICES AGREEMENT — {c['contract_id']}</b>", styles["Title"]),
        Spacer(1, 12),
        Paragraph(f"<b>Vendor:</b> {c['vendor']}", styles["Normal"]),
        Paragraph(f"<b>Effective Date:</b> {c['effective_date']}", styles["Normal"]),
        Spacer(1, 12),
        Paragraph("<b>1. Payment Terms</b>", styles["Heading2"]),
        Paragraph(
            f"Buyer shall pay all undisputed invoices within {c['terms']} days of invoice issue date "
            f"(\"{c['terms_label']}\"). Invoices not paid within this window are considered overdue.",
            styles["Normal"],
        ),
        Spacer(1, 8),
        Paragraph("<b>2. Late Payment</b>", styles["Heading2"]),
        Paragraph(
            f"A late fee of {c['late_fee_pct']}% per month, or the maximum permitted by law, "
            "shall accrue on any overdue undisputed amounts beginning the day after the due date.",
            styles["Normal"],
        ),
        Spacer(1, 8),
        Paragraph("<b>3. Dispute Resolution</b>", styles["Heading2"]),
        Paragraph(
            f"Buyer must notify {c['vendor']} in writing of any disputed invoice within "
            f"{c['dispute_window']} days of receipt. Disputed amounts are not subject to late fees pending resolution. "
            "The parties shall negotiate in good faith for thirty (30) days; unresolved disputes proceed to mediation.",
            styles["Normal"],
        ),
    ]
    doc.build(flow)

def main() -> None:
    INVOICE_DIR.mkdir(parents=True, exist_ok=True)
    CONTRACT_DIR.mkdir(parents=True, exist_ok=True)
    ROOT.mkdir(parents=True, exist_ok=True)

    vendors = vendor_pool()

    contracts = []
    for i in range(NUM_CONTRACTS):
        vendor = vendors[i]
        terms = random.choice([30, 60, 90])
        c = {
            "contract_id": f"MSA-{2000 + i}",
            "vendor": vendor,
            "effective_date": (TODAY - timedelta(days=random.randint(180, 720))).isoformat(),
            "terms": terms,
            "terms_label": f"Net-{terms}",
            "late_fee_pct": random.choice([1.0, 1.5, 2.0]),
            "dispute_window": random.choice([15, 30]),
        }
        contracts.append(c)
        make_contract_pdf(CONTRACT_DIR / f"{c['contract_id']}.pdf", c)

    invoices = []
    for i in range(NUM_INVOICES):
        vendor = random.choice(vendors)
        terms_label = random.choice(PAYMENT_TERMS)
        terms_days = int(terms_label.split("-")[1])

        offset_from_today = random.randint(-90, 30)
        due = TODAY + timedelta(days=offset_from_today)
        issue = due - timedelta(days=terms_days)
        n_lines = random.randint(1, 4)
        line_items = []
        total = 0.0
        for _ in range(n_lines):
            qty = random.randint(1, 20)
            unit = round(random.uniform(50, 2500), 2)
            line_total = round(qty * unit, 2)
            total += line_total
            line_items.append({
                "desc": fake.bs().title(),
                "qty": qty,
                "unit": unit,
                "total": line_total,
            })
        inv = {
            "invoice_id": f"INV-{1000 + i}",
            "vendor": vendor,
            "issue_date": issue.isoformat(),
            "due_date": due.isoformat(),
            "payment_terms": terms_label,
            "line_items": line_items,
            "total": round(total, 2),
        }
        invoices.append(inv)
        make_invoice_pdf(INVOICE_DIR / f"{inv['invoice_id']}.pdf", inv)

    payments_path = ROOT / "payments.csv"
    with payments_path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["invoice_id", "paid_date"])
        for inv in invoices:
            if random.random() < 0.30:
                w.writerow([inv["invoice_id"], ""])
            else:

                issue_d = date.fromisoformat(inv["issue_date"])
                due_d = date.fromisoformat(inv["due_date"])

                latest = min(due_d + timedelta(days=15), TODAY)
                if latest <= issue_d:
                    paid = issue_d
                else:
                    paid = issue_d + timedelta(days=random.randint(0, (latest - issue_d).days))
                w.writerow([inv["invoice_id"], paid.isoformat()])

    dispute_reasons = [
        "Quantity received does not match invoice",
        "Pricing differs from contracted rate",
        "Duplicate invoice",
        "Services not rendered as described",
        "Missing purchase order reference",
    ]
    dispute_statuses = ["open", "under_review", "resolved", "rejected"]
    disputes_path = ROOT / "disputes.csv"
    sampled = random.sample(invoices, NUM_DISPUTES)
    with disputes_path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["invoice_id", "dispute_reason", "dispute_date", "status"])
        for inv in sampled:
            issue_d = date.fromisoformat(inv["issue_date"])
            ddate = issue_d + timedelta(days=random.randint(1, 20))
            if ddate > TODAY:
                ddate = TODAY
            w.writerow([
                inv["invoice_id"],
                random.choice(dispute_reasons),
                ddate.isoformat(),
                random.choice(dispute_statuses),
            ])

    print(f"Generated {len(invoices)} invoices in {INVOICE_DIR}")
    print(f"Generated {len(contracts)} contracts in {CONTRACT_DIR}")
    print(f"Wrote {payments_path}")
    print(f"Wrote {disputes_path}")

if __name__ == "__main__":
    main()
