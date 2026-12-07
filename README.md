<div align="center">

<img src="docs/assets/logo.svg" alt="Hakediş İstasyonu logo" width="120">

# Hakediş İstasyonu

**Progress payments for construction contracts, from the first measurement to the last collection.**

Contracts, item lists, monthly quantity take-off, the progress payment (hakediş) calculation, invoicing and collection in one local app.<br />
It runs on a single computer with a SQLite file, and handles EUR material and TL labor prices in the same contract.

[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776ab?style=flat-square&logo=python&logoColor=white)](requirements.txt)
[![FastAPI 0.141](https://img.shields.io/badge/FastAPI-0.141-009688?style=flat-square&logo=fastapi&logoColor=white)](requirements.txt)
[![Vue 3.5](https://img.shields.io/badge/Vue-3.5%20(no%20build)-42b883?style=flat-square&logo=vuedotjs&logoColor=white)](arayuz/vendor)
[![SQLite](https://img.shields.io/badge/SQLite-local%20file-003b57?style=flat-square&logo=sqlite&logoColor=white)](uygulama/db.py)
[![Tests](https://img.shields.io/badge/tests-44%20passing-2ea44f?style=flat-square)](testler/test_cekirdek.py)
[![Sample data](https://img.shields.io/badge/data-fictitious%20samples-f4c430?style=flat-square)](docs/data.md)

<sub>**English** · [Türkçe sürüm (Releases)](https://github.com/VMG-Emjan/erp-hakedis-istasyonu/releases/tag/turkce)</sub>

<a href="#get-started"><img alt="Get started" src="https://img.shields.io/badge/Get%20started-4493F8?style=for-the-badge" height="40"></a> <a href="docs/features.md"><img alt="Features" src="https://img.shields.io/badge/Features-24292f?style=for-the-badge" height="40"></a> <a href="docs/data.md"><img alt="Sample data" src="https://img.shields.io/badge/Sample%20data-24292f?style=for-the-badge" height="40"></a>

<br />

<img src="docs/assets/hero.svg" alt="The flow in Hakediş İstasyonu: contract and items, monthly take-off, calculation core (VAT, withholding, advance, retention, stamp duty), approval and outputs (HTML, PDF, Excel). Around it: invoices and collections, cash and margin report, project tracking dashboard." width="1000" />

<sub>One flow from contract to collection, with every step stored in one local database.</sub>

</div>

## What Hakediş İstasyonu does

A local (single-computer) progress payment (hakediş) management application for construction contracting work. It brings the whole flow together in one place:
from the contract and item (poz) list to monthly quantity take-off (metraj), and from the progress payment calculation to invoicing and collection.

| Area | What it covers |
|---|---|
| Contracts and items | Client (employer) and subcontractor contracts, multi-currency unit prices, proportional components, newly priced items, price escalation |
| Quantity take-off | Measurement lines (similar × count × length × width × height), deduction lines, monthly production, overrun warnings |
| Calculation core | Cumulative / previous / this-period tree; VAT, withholding (tevkifat), advance, retention (teminat), stamp duty, SGK hold-back, late penalty |
| Rules | Tax parameters with effective dates; layered rule sets (template → employer → contract → rate period) |
| Approval | Submission, employer feedback, revisions (R0, R1 …), initialing, approval; the approved calculation is frozen with version history |
| Outputs | HTML preview, PDF (Playwright), Excel (template-mapped fill engine) |
| Tracking | Invoices, collections (FIFO matching, aging), cash / margin report, accounting voucher CSV, project tracking dashboard |
| Maintenance | Idempotent data migrations, backup and update package |

Full list: [features](docs/features.md).

## Get started

You need Python 3.12. Install the pinned packages, create the database with the sample project, and start the server:

```bash
git clone https://github.com/VMG-Emjan/erp-hakedis-istasyonu.git
cd erp-hakedis-istasyonu
python -m pip install -r requirements.txt
python -m uygulama.seed          # sets up the database and sample data
python -m uygulama.main          # http://127.0.0.1:8775
```

On Windows, `baslat.bat` does the package check, first-time setup and startup in one step.
Environment variables, Excel sample templates and the test command are in the [installation guide](docs/installation.md).

## Showcases

All figures below come from the app's own calculation on the bundled sample project **DEMO-07** (a fictitious logistics
warehouse roof and facade job: one client contract and two subcontractors, May to September 2026). Run
`python -m uygulama.seed` and open the project to see the same numbers.

### A monthly progress payment in two currencies

<img src="docs/assets/readme/may.svg" alt="May take-off for the C-01 roof panel: 48 × 12.5 = 600 m² minus 4 skylight openings of 6 × 1.5 = 36 m², giving 564 m². Progress payment no. 1: work done EUR 16,017.60 and TL 275,130.00; net payable EUR 11,648.80 and TL 202,276.34." width="800" />

<img src="docs/assets/readme/screen-may.jpg" alt="The progress payment screen of the app showing the May 2026 payment of the DEMO-07 sample project, EUR and TL side by side." width="800" />

<sub>Real screen: the May payment of the bundled DEMO-07 sample project (fictitious data).</sub>

The roof panel item is priced as EUR 28.40 material plus TL 420 labor per m². In May the take-off has one
measurement line and one deduction line for skylight openings, giving 564 m². The calculation core keeps each
currency separate and applies VAT 20%, withholding, a 25% advance deduction, 5% retention and the stamp duty share
to both columns.

### Mid-contract changes, applied from the right month

<img src="docs/assets/readme/changes.svg" alt="Retention drops from 5% to 3% from August 2026: July retention EUR 1,818.18 and TL 27,716.80, August EUR 857.94 and TL 12,842.64. The C-02 facade panel is split into C-02 (1,082.275 m² at EUR 24.10 + TL 380) and a new-priced item C-02/F (517.725 m² at EUR 26.00 + TL 410)." width="800" />

In August a letter of guarantee replaces part of the cash retention, so the rate period changes from 5% to 3%.
The same month a price protocol moves the remaining facade panel quantity to a new-priced item. Earlier progress
payments keep their rate and price; only August onward uses the new ones.

### Project tracking: overruns and unbilled work

<img src="docs/assets/readme/tracking.svg" alt="Item status at the end of September 2026: C-01 billed 2,440.9 m² against a 2,400 m² contract quantity, a 40.9 m² overrun. Produced but not yet billed: 4 windows (E-01) and 35.65 m² of facade panel (C-02/F). Work done to date: EUR 126,045.99 and TL 1,963,298.50 excluding VAT." width="800" />

<img src="docs/assets/readme/screen-tracking.jpg" alt="The project tracking dashboard for September 2026 with summaries for the employer and subcontractor contracts." width="800" />

<sub>Real screen: project tracking for September 2026, DEMO-07 sample project.</sub>

The project tracking dashboard compares contract quantity, billed quantity and measured production per item.
At the end of September it flags the roof panel overrun and the work that was measured on site but not yet put
into a progress payment.

## How it works

```
Browser (Vue 3, no build step) ──HTTP──► FastAPI + Uvicorn (127.0.0.1:8775)
                                              │
              ┌───────────────────────────────┼───────────────────────────────┐
              ▼                               ▼                               ▼
   SQLite JSON document store       Calculation core                  Outputs
   audit log, data migrations,      rule sets, tax parameters,        HTML (Jinja2), PDF (Playwright),
   backup and update package        multi-currency deduction tree     Excel (openpyxl template mapping)
```

Everything runs on one machine: the browser UI is served by the same FastAPI process on `127.0.0.1`, and all records
live in one SQLite file (`veri/hakedis.db`, or the path in `HAKEDIS_DB`). A backup is taken automatically when the app
closes. Technologies and versions: [technologies](docs/technologies.md).

## Quality

- **44 tests** in [`testler/test_cekirdek.py`](testler/test_cekirdek.py), run with `python -X utf8 testler/test_cekirdek.py`. They cover rounding, rule-set layers, tax parameter effective dates, the monthly flow, revisions, migrations, backup round trips and outputs.
- Test parts that need an Excel value template are skipped when the template is missing; generate the empty samples first to run them (see [sample data](docs/data.md)).
- Data migrations are tested to be idempotent, and append-only tables (audit, approvals, versions) are tested to stay unchanged.
- **No real project data** in the repository: all company, person and project names, quantities and prices are fictitious.

## Known limitations

- Single computer only: the server listens on `127.0.0.1`, there are no user accounts, and data lives in a local SQLite file.
- The Excel value templates (`sablon/excel/*.xlsx`), employer-specific templates and the company logo are not in the repository.
- PDF output needs a local Chrome or Edge, or Playwright's own Chromium.
- The `baslat.bat` launcher and the pinned package versions target Windows 64-bit; on other systems use the manual commands above.

## Documentation

| Page | Contents |
|---|---|
| [Features](docs/features.md) | Everything the app does, area by area |
| [Installation](docs/installation.md) | Install, start, environment variables, tests |
| [Technologies](docs/technologies.md) | Python, FastAPI, SQLite, Vue and the libraries used |
| [Sample data](docs/data.md) | The fictitious sample data and how to generate the Excel sample templates |
