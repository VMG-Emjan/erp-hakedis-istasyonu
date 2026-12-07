# Features

[← Back to README](../README.md)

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

[← Back to README](../README.md)
