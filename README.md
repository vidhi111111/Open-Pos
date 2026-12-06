# Jeebly ODMS – Backend (Flask + PostgreSQL)

Multi-tenant Order Delivery Management System API built on the modular `open-pos` architecture (`ModelResource` lifecycle hooks: `before_object_save`, `after_object_save`, `before_object_update`, `after_object_update`).
Frontend lives in a separate Angular repo (`ODMS-Frontend`) and calls this API at `http://127.0.0.1:5000/api/v1`.

## Requirements
- Python 3.12
- PostgreSQL 13+ running on `localhost:5432`

## Setup
```powershell
python -m venv venv312
.\venv312\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```
Edit `.env` and set your PostgreSQL credentials in `POSTGRE_CONNECTION_STRING` pointing to `odms_db`.

Create the database once:
```sql
CREATE DATABASE odms_db;
```

## Initialize Schema & Seed Data
```powershell
$env:FLASK_APP="manager.py"
flask db upgrade
flask seed-odms
```
Seeds the permission catalogue, system roles (`super_admin`, `company_admin`), and default Super Admin:

| Email | Password |
| :--- | :--- |
| `superadmin@jeebly.com` | `Password@123` |

## Run
```powershell
$env:FLASK_APP="manager.py"
.\venv312\Scripts\python.exe -m flask run --host=0.0.0.0 --port=5000
```
API Base URL: `http://127.0.0.1:5000/api/v1`

## Tests
```powershell
.\venv312\Scripts\python.exe -m unittest tests.test_users -v
```
Tests run against an isolated in-memory SQLite database so `odms_db` stays untouched.

## Main Endpoints
| Method | Endpoint | Access |
| :--- | :--- | :--- |
| POST | `/api/v1/login` | Public |
| GET | `/api/v1/me` | Authenticated |
| POST | `/api/v1/logout` | Authenticated |
| GET | `/api/v1/companies/stats` | Super Admin |
| GET / POST | `/api/v1/companies` | Super Admin |
| GET / PUT | `/api/v1/companies/<id>` | Super Admin (`is_active` boolean toggle & update) |
| GET / POST / PUT | `/api/v1/user` | Company Admin (tenant-scoped) |
| GET | `/api/v1/role`, `/api/v1/permission` | Authenticated (tenant-scoped) |
| GET | `/api/v1/logs` | Authenticated (tenant-scoped) |

## Multi-Tenant Isolation & Transactions
- Auth header: `Authorization: <authentication_token>` (raw token returned by `/login`).
- `POST /api/v1/companies` creates the company and exactly one initial Company Admin in a single database transaction; any failure rolls back the company.
- `company_id` is always derived from the authenticated user (`get_current_company_id()` / `scope_query_by_company()` in `src/utils/security.py`). Client-supplied `company_id` values are stripped, preventing cross-tenant reads or writes between companies.
