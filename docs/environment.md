# Supported environment (review R1/M7)

| Component | Validated version | Notes |
|---|---|---|
| OS | Windows 11 (10.0.26200) | development and validation machine |
| Python | **3.14.6** (64-bit): the **only verified version** | Python 3.11, 3.12 and 3.13 have **not been tested and are not verified**. `requires-python = ">=3.11"` in `pyproject.toml` is only the declared packaging floor, not a compatibility claim. Treat any other version as unsupported until a full `oreta validate` has passed on it and is recorded here |
| Python packages | exactly as pinned in `requirements.lock` | `tests/test_environment.py` fails if installed versions drift from the lock |
| Node.js / npm | 24.18.0 / 11.16.0 | dashboard build only (`npm ci` uses `dashboard/package-lock.json`) |
| Browser | current Chromium-based (Edge) | dashboard checked with headless Edge |

**2026-12-02 (MVP redesign):** the development machine had only **Python 3.15.2** and Node 26.13.1 / npm 11.20.0. The full test suite ran on 3.15.2 with the pinned packages (see `docs/TESTING_AND_VALIDATION.md`), but `oreta validate` could not be completed because the reference export was absent. 3.15.2 is therefore *tested*, **not verified**. 3.14.6 remains the only verified version.

## Reproducible setup
```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.lock
.venv\Scripts\python -m pip install --no-deps -e .
cd dashboard && npm ci && npm run build && cd ..
.venv\Scripts\python -m oreta validate
```

`oreta validate` runs with `ORETA_REQUIRE_REFERENCE_DATA=1`, so a missing reference dataset (`data/test_tenant/`) makes the suite **fail** instead of silently skipping (L6).

## Determinism
- JSON and CSV outputs are byte-identical across runs on the same environment (hash-checked by `oreta validate` and the reference-dataset regression).
- DOCX and XLSX embed container timestamps and are excluded from hashes (D-021).
- Determinism across *different* package versions is not guaranteed. Upgrade a pin only together with a full `oreta validate` and a logged reference update if outputs change.
