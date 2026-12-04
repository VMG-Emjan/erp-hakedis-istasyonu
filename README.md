# Hakediş İstasyonu

> 🇹🇷 **Türkçe sürüm:** Bu projenin Türkçe belgeli hâli [Releases → Türkçe sürüm](https://github.com/VMG-Emjan/erp-hakedis-istasyonu/releases/tag/turkce) altında. *(A Turkish-language edition is available under Releases.)*

A local (single-computer) progress payment (hakediş) management application for construction contracting work. It brings the whole flow together in one place:
from the contract and item (poz) list to monthly quantity take-off (metraj), and from the progress payment calculation to invoicing and collection.

## What it does

- **Contract and item management:** client (employer) and subcontractor contracts, multi-currency unit prices (e.g. material in EUR + labor in TRY),
  proportional components, newly priced items and price escalation.
- **Quantity take-off and monthly flow:** measurement lines (similar × count × length × width × height, deduction lines), monthly production, progress payment quantity, overrun warnings.
- **Calculation core:** cumulative / previous / this-period tree; VAT, withholding tax (tevkifat), advance deduction, retention (teminat), stamp duty, social security (SGK) hold-back, late penalty,
  tax parameters with effective dates and layered rule sets (template → employer → contract → rate period).
- **Approval flow:** submission, employer feedback, revisions (R0, R1 …), initialing, approval; freezing of the approved calculation and version history.
- **Outputs:** HTML preview, PDF (Playwright) and Excel (template-mapped fill engine).
- **Tracking and reports:** invoices, collections (FIFO matching, aging), cash / margin report, accounting voucher CSV, project tracking dashboard.
- **Maintenance:** idempotent data migrations, backup and update package.

## Technologies

- Python 3.12, FastAPI, Uvicorn, Jinja2, SQLite (JSON document store)
- openpyxl (Excel), PyMuPDF and Playwright (PDF)
- Vue 3 (no build step, in the browser), SortableJS

## Installation

```bash
python -m pip install -r requirements.txt
python -m uygulama.seed          # sets up the database and sample data
python -m uygulama.main          # http://127.0.0.1:8775
```

On Windows, `baslat.bat` performs the package check, first-time setup and startup in a single step.

Environment variables (optional): `HAKEDIS_DB` (database path), `HAKEDIS_PORT` (port), `HAKEDIS_CIKTI` (output folder).

Tests: `python -X utf8 testler/test_cekirdek.py`

## Data

The application **runs with sample data**: all company, person and project names, codes, quantities and prices are fictitious; none are based on real records.
The Excel value templates (`sablon/excel/*.xlsx`) are not in the repository; empty sample templates are generated from the mapping files:

```bash
python -X utf8 araclar/ornek_sablon_uret.py
```

If a template is missing, the tests that depend on it are skipped. Employer-specific templates (`isveren_sablonlari/`) and the logo are not in the repository
(`varliklar/antet_logo.svg` is an unnamed placeholder).
