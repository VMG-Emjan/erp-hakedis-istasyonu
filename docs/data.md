# Sample data

[← Back to README](../README.md)

## Data

The application **runs with sample data**: all company, person and project names, codes, quantities and prices are fictitious; none are based on real records.
The Excel value templates (`sablon/excel/*.xlsx`) are not in the repository; empty sample templates are generated from the mapping files:

```bash
python -X utf8 araclar/ornek_sablon_uret.py
```

If a template is missing, the tests that depend on it are skipped. Employer-specific templates (`isveren_sablonlari/`) and the logo are not in the repository
(`varliklar/antet_logo.svg` is an unnamed placeholder).

[← Back to README](../README.md)
