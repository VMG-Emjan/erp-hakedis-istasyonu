# Installation

[← Back to README](../README.md)

## Installation

```bash
python -m pip install -r requirements.txt
python -m uygulama.seed          # sets up the database and sample data
python -m uygulama.main          # http://127.0.0.1:8775
```

On Windows, `baslat.bat` performs the package check, first-time setup and startup in a single step.

Environment variables (optional): `HAKEDIS_DB` (database path), `HAKEDIS_PORT` (port), `HAKEDIS_CIKTI` (output folder).

Tests: `python -X utf8 testler/test_cekirdek.py`

[← Back to README](../README.md)
