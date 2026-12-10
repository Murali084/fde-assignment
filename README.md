# FastAPI CSV Assignment
Python 3.10+; run from the repository root on Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m uvicorn activity_1.main:app --reload --port 8000
```
In another activated terminal: `python -m uvicorn activity_2.main:app --reload --port 8001`.
Swagger: http://127.0.0.1:8000/docs and http://127.0.0.1:8001/docs.

## Endpoints
Enrollment: GET/POST /enrollments; GET/PUT/PATCH/DELETE /enrollments/{enrollment_id}. List filters: course, status, search (AND).
Inventory: GET/POST /products; GET/PUT/PATCH/DELETE /products/{product_id}; POST /products/{product_id}/sell and /restock. List filters: category, low_stock.
GET/PUT/PATCH/sell/restock: 200; create: 201; delete: 204; missing: 404; conflict: 409; invalid input: 422.

## CSV design
Each app is standalone. Startup creates missing CSV with exact headers. DictReader converts numeric fields to int or Decimal; IDs remain strings. DictWriter writes one header and all rows into a temporary file, flushes and replaces the original. POST adds a row through the same atomic rewrite. Validation precedes writing. UUIDs avoid numeric ID reuse with negligible collision risk. Sample IDs remain strings. Prices are calculated using Decimal and returned as JSON numbers. Email uniqueness covers all existing rows. A process-local RLock protects the entire read/validate/write transaction. Multiple workers or external writers are not protected; production would need cross-process file locking or a transactional database. Run one worker per application.

## Test evidence
Run `python -m pytest -v` from the root. Tests use temporary copies of the sample CSVs, so they do not modify the original files. TestClient restart checks close and reopen the application lifespan; manually stop and restart Uvicorn for actual server restart evidence. See test_results.txt for the recorded automated run.

## Manual Swagger evidence
Enrollment: GET all; POST Divya (student_name Divya, email divya@example.com, course FastAPI, fee_paid 5000); save generated ID. GET with course FastAPI and status Active; repeat POST (409); POST with a different email and fee_paid 10001 (422); PATCH status Completed (422); PUT all fields (e.g. Divya R, divya@example.com, FastAPI, 6000, Active); PATCH fee_paid 10000 (200, other fields unchanged); PATCH status Cancelled then Active (409); DELETE (204) then GET (404).

Inventory: GET all; GET low_stock=true; POST Webcam (product_name Webcam, category Accessories, unit_price 2200, quantity 10, reorder_level 3); save ID. Repeat POST (409); POST negative quantity (422); sell quantity 3 (7 remain); sell quantity 8 (409, unchanged); restock quantity 10 (17 remain); PUT all fields (HD Webcam, Accessories, 2500, 15, 4); PATCH unit_price 2400; DELETE (409); sell remaining 15; DELETE (204).

Both: GET unknown ID (404); POST empty JSON (422); create a record, stop Uvicorn with Ctrl+C, restart and GET the same ID. Verify CSV after successful and failed changes. Capture Swagger response and CSV screenshots in screenshots/; no screenshots are fabricated or supplied.
