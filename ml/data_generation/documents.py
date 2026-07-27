"""Synthetic accounting-document generator.

Produces realistic, class-specific document text plus metadata and a sensitivity
label. Text is templated per document class with class-distinctive vocabulary so
that a TF-IDF + SVM/Random Forest classifier (Phase 5) has strong signal to learn
from. Content is localised to a Ghanaian small-accounting-firm context (GRA, SSNIT,
TIN, GH cedis) to match the project setting.

All randomness flows through the module-level Faker/`random` instances, which the
generator seeds — so a given seed yields byte-identical output.
"""
from __future__ import annotations

import datetime as dt
import random
from dataclasses import dataclass

from faker import Faker

from data_generation.config import REF_DATE

fake = Faker()


def _rand_date_obj() -> dt.date:
    return fake.date_between(start_date=dt.date(2018, 1, 1), end_date=REF_DATE)


def _rand_date() -> str:
    return _rand_date_obj().isoformat()


def _rand_future() -> dt.date:
    return fake.date_between(start_date=REF_DATE, end_date=REF_DATE + dt.timedelta(days=60))

# Document classes and their sensitivity are defined in a dependency-free module
# so inference code can import them without pulling in Faker.
from data_generation.labels import DOC_CLASSES, SENSITIVE_CLASSES  # noqa: E402,F401

_EXTENSIONS = {
    "payroll": [".xlsx", ".csv", ".pdf"],
    "tax": [".pdf", ".docx"],
    "invoice": [".pdf", ".docx"],
    "financial_statement": [".xlsx", ".pdf"],
    "bank_statement": [".pdf", ".csv"],
    "client_records": [".docx", ".pdf", ".csv"],
    "administrative": [".docx", ".txt"],
    "unknown": [".txt", ".docx", ".pdf"],
}


def _cedis(low: float, high: float) -> str:
    return f"GH\u20b5{random.uniform(low, high):,.2f}"


def _tin() -> str:
    return "P00" + "".join(random.choices("0123456789", k=9))


# --------------------------------------------------------------------------- #
# Per-class text templates
# --------------------------------------------------------------------------- #
def _payroll() -> str:
    period = _rand_date_obj().strftime("%B %Y")
    lines = [
        f"PAYROLL REGISTER - Pay Period {period}",
        f"Employer: {fake.company()} | Employer TIN: {_tin()}",
        "",
    ]
    for _ in range(random.randint(3, 6)):
        gross = random.uniform(1500, 12000)
        ssnit = gross * 0.055
        paye = gross * random.uniform(0.05, 0.25)
        net = gross - ssnit - paye
        lines.append(
            f"Employee: {fake.name()} | Staff ID: {random.randint(1000,9999)} | "
            f"Gross Salary: GH\u20b5{gross:,.2f} | SSNIT (5.5%): GH\u20b5{ssnit:,.2f} | "
            f"PAYE Income Tax: GH\u20b5{paye:,.2f} | Net Pay: GH\u20b5{net:,.2f}"
        )
    lines.append("")
    lines.append(
        "This payroll summary includes basic salary, allowances, SSNIT contributions "
        "and PAYE deductions remitted to the Ghana Revenue Authority."
    )
    return "\n".join(lines)


def _tax() -> str:
    year = random.randint(2020, 2025)
    taxable = random.uniform(50000, 900000)
    return "\n".join(
        [
            f"ANNUAL INCOME TAX RETURN - Year of Assessment {year}",
            f"Taxpayer: {fake.company()} | TIN: {_tin()}",
            f"Filed with the Ghana Revenue Authority (GRA).",
            f"Taxable Income: GH\u20b5{taxable:,.2f}",
            f"VAT Collected: {_cedis(1000, 40000)} | Withholding Tax: {_cedis(500, 20000)}",
            f"Corporate Income Tax Payable (25%): GH\u20b5{taxable*0.25:,.2f}",
            "Supporting schedules for PAYE, VAT and withholding tax are attached. "
            "This return is confidential and prepared for tax compliance purposes.",
        ]
    )


def _invoice() -> str:
    inv_no = f"INV-{random.randint(10000, 99999)}"
    lines = [
        f"INVOICE {inv_no}",
        f"From: {fake.company()} | TIN: {_tin()}",
        f"Bill To: {fake.company()} | Date: {_rand_date()}",
        f"Due Date: {_rand_future().isoformat()}",
        "",
        "Description                Qty     Unit Price      Amount",
    ]
    subtotal = 0.0
    for _ in range(random.randint(2, 5)):
        qty = random.randint(1, 20)
        unit = random.uniform(50, 3000)
        amount = qty * unit
        subtotal += amount
        lines.append(
            f"{fake.bs().title():<26}{qty:<8}GH\u20b5{unit:,.2f}     GH\u20b5{amount:,.2f}"
        )
    vat = subtotal * 0.15
    lines += [
        "",
        f"Subtotal: GH\u20b5{subtotal:,.2f} | VAT (15%): GH\u20b5{vat:,.2f} | "
        f"Total Due: GH\u20b5{subtotal+vat:,.2f}",
        "Payment terms: net 30 days. Please quote the invoice number on payment.",
    ]
    return "\n".join(lines)


def _financial_statement() -> str:
    year = random.randint(2020, 2025)
    revenue = random.uniform(200000, 5000000)
    expenses = revenue * random.uniform(0.5, 0.9)
    assets = random.uniform(500000, 8000000)
    liabilities = assets * random.uniform(0.2, 0.7)
    return "\n".join(
        [
            f"STATEMENT OF FINANCIAL POSITION AND INCOME STATEMENT - FY{year}",
            f"Entity: {fake.company()}",
            "INCOME STATEMENT",
            f"Revenue: GH\u20b5{revenue:,.2f} | Operating Expenses: GH\u20b5{expenses:,.2f} | "
            f"Net Profit: GH\u20b5{revenue-expenses:,.2f}",
            "BALANCE SHEET",
            f"Total Assets: GH\u20b5{assets:,.2f} | Total Liabilities: GH\u20b5{liabilities:,.2f} | "
            f"Shareholders Equity: GH\u20b5{assets-liabilities:,.2f}",
            "Prepared in accordance with IFRS. Figures are audited and confidential.",
        ]
    )


def _bank_statement() -> str:
    bank = random.choice(
        ["GCB Bank", "Ecobank Ghana", "Absa Bank Ghana", "Fidelity Bank", "Stanbic Bank"]
    )
    acct = "".join(random.choices("0123456789", k=13))
    opening = random.uniform(1000, 200000)
    lines = [
        f"BANK STATEMENT - {bank}",
        f"Account Holder: {fake.name()} | Account Number: {acct}",
        f"Statement Period: {_rand_date()} to {_rand_date()}",
        f"Opening Balance: GH\u20b5{opening:,.2f}",
        "Date        Description                 Debit        Credit",
    ]
    balance = opening
    for _ in range(random.randint(3, 7)):
        if random.random() < 0.5:
            amt = random.uniform(50, 15000)
            balance -= amt
            lines.append(f"{_rand_date():<12}{fake.bs()[:24]:<26}GH\u20b5{amt:,.2f}      -")
        else:
            amt = random.uniform(50, 15000)
            balance += amt
            lines.append(f"{_rand_date():<12}{fake.bs()[:24]:<26}-            GH\u20b5{amt:,.2f}")
    lines.append(f"Closing Balance: GH\u20b5{balance:,.2f}")
    return "\n".join(lines)


def _client_records() -> str:
    return "\n".join(
        [
            f"CONFIDENTIAL CLIENT RECORD",
            f"Client: {fake.name()} | Company: {fake.company()}",
            f"Contact: {fake.phone_number()} | Email: {fake.email()}",
            f"Ghana Card ID: GHA-{random.randint(100000000,999999999)}-{random.randint(0,9)}",
            f"Engagement: {random.choice(['Audit','Bookkeeping','Tax Advisory','Payroll Services'])}",
            f"Client TIN: {_tin()}",
            "Notes: "
            + fake.paragraph(nb_sentences=3),
            "This record contains personally identifiable and financial information "
            "and must not leave the firm without authorisation.",
        ]
    )


def _administrative() -> str:
    kind = random.choice(["INTERNAL MEMO", "MEETING MINUTES", "OFFICE NOTICE", "STAFF CIRCULAR"])
    return "\n".join(
        [
            f"{kind}",
            f"To: All Staff | From: {fake.name()} | Date: {_rand_date()}",
            f"Subject: {fake.catch_phrase()}",
            fake.paragraph(nb_sentences=4),
            "Kindly take note of the above. This is a general administrative communication.",
        ]
    )


def _unknown() -> str:
    # Miscellaneous content that does not fit a defined accounting class.
    return "\n".join(
        [
            fake.catch_phrase(),
            fake.paragraph(nb_sentences=random.randint(3, 6)),
            fake.text(max_nb_chars=200),
        ]
    )


_GENERATORS = {
    "payroll": _payroll,
    "tax": _tax,
    "invoice": _invoice,
    "financial_statement": _financial_statement,
    "bank_statement": _bank_statement,
    "client_records": _client_records,
    "administrative": _administrative,
    "unknown": _unknown,
}



# --------------------------------------------------------------------------- #
# Realism: shared boilerplate + controlled cross-class overlap so the classes
# are not trivially separable (real documents share letterheads, footers and
# vocabulary). This yields meaningful confusion between related classes rather
# than a perfect diagonal.
# --------------------------------------------------------------------------- #
_FIRMS = [
    "Mensah & Associates Chartered Accountants",
    "Adjei Boateng Consulting",
    "Golden Ledger Accounting Services",
    "Accra Fiduciary Partners",
    "Sankofa Audit & Tax",
]


def _letterhead() -> str:
    return (
        f"{random.choice(_FIRMS)} | Ref: {fake.bothify('??-#####')} | "
        f"Prepared by {fake.name()} | Page 1 of {random.randint(1,5)}"
    )


def _footer() -> str:
    return random.choice(
        [
            "This document is confidential and intended solely for authorised recipients.",
            "Property of the firm. Do not distribute without written approval.",
            "For internal use. Retain in accordance with the records retention policy.",
        ]
    )


def _mix_fragment(exclude: str) -> str:
    other = random.choice([c for c in DOC_CLASSES if c != exclude])
    frag = _GENERATORS[other]()
    return " ".join(frag.split()[:45])  # a short slice of another class's content


@dataclass
class Document:
    id: int
    doc_class: str
    sensitivity: str
    file_name: str
    extension: str
    size_bytes: int
    text: str


def make_document(doc_id: int, doc_class: str) -> Document:
    body = _GENERATORS[doc_class]()
    lines = body.split("\n")

    # ~45% of the time drop the distinctive title line so the model must rely on
    # body vocabulary (which overlaps across related classes).
    if len(lines) > 1 and random.random() < 0.55:
        lines = lines[1:]

    parts = []
    if random.random() < 0.5:
        parts.append(_letterhead())
    parts.extend(lines)
    # ~18% of documents include a fragment of another class -> genuine overlap.
    if random.random() < 0.32:
        parts.append(_mix_fragment(doc_class))
    if random.random() < 0.4:
        parts.append(_footer())
    text = "\n".join(parts)

    ext = random.choice(_EXTENSIONS[doc_class])
    stem = fake.slug()
    # Size loosely proportional to text length plus format overhead.
    size = len(text.encode("utf-8")) + random.randint(2_000, 60_000)
    return Document(
        id=doc_id,
        doc_class=doc_class,
        sensitivity="sensitive" if doc_class in SENSITIVE_CLASSES else "non_sensitive",
        file_name=f"{stem}{ext}",
        extension=ext,
        size_bytes=size,
        text=text.replace("\n", " ").strip(),
    )


def generate_documents(n: int) -> list[Document]:
    """Generate `n` documents spread as evenly as possible across all classes."""
    docs: list[Document] = []
    for i in range(n):
        doc_class = DOC_CLASSES[i % len(DOC_CLASSES)]
        docs.append(make_document(i + 1, doc_class))
    random.shuffle(docs)
    return docs
