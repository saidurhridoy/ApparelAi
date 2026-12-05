# Tests

All automated tests are pytest files under `backend/tests/`:

```bash
pip install -r backend/requirements.txt
pytest backend/tests -v
```

* `test_calculators.py` — textile formulas and costing engine validated against
  hand-calculated values.
* `test_api.py` — API flows on an in-memory SQLite database: auth, products, measurements,
  BOM, calculators, documents, AI development mode, org isolation, plans, admin guard.

See `docs/test-plan.md` for the full case list and the manual QA checklist.
