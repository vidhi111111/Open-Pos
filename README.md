# Jeebly ODMS – Backend (Flask + PostgreSQL)

Multi-tenant Order Delivery Management System API built on the open-pos structure.
Frontend lives in a separate repo (Angular 16) and calls this API at `http://127.0.0.1:5000/api/v1`.

## Requirements
- Python 3.12
- PostgreSQL 13+ running on `localhost:5432`

## Setup
```powershell
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```
Edit `.env` and set your PostgreSQL password in `POSTGRE_CONNECTION_STRING`.

Create the database once:
```sql
CREATE DATABASE pos;
```

## Initialize schema and seed data
New database:
```powershell
flask create-db
```
Existing database (already has open-pos tables):
```powershell
flask db upgrade
flask seed-odms
```
Seeds the permission catalogue, system roles (`super_admin`, `company_admin`) and the Super Admin:

| Email | Password |
| :--- | :--- |
| superadmin@jeebly.com | Password@123 |

## Run
```powershell
python manager.py
```
API: `http://127.0.0.1:5000/api/v1`

## Tests
```powershell
python -m unittest tests.test_users -v
```

## Main endpoints
| Method | Endpoint | Access |
| :--- | :--- | :--- |
| POST | /api/v1/login | Public |
| GET | /api/v1/me | Authenticated |
| GET | /api/v1/dashboard/summary | Authenticated |
| GET / POST | /api/v1/companies | Super Admin |
| GET / PATCH | /api/v1/companies/<id> | Super Admin |
| PATCH | /api/v1/companies/<id>/status | Super Admin |
| GET / POST | /api/v1/outlets, /api/v1/riders, /api/v1/user, /api/v1/role | Company Admin |

Auth header: `Authorization: <authentication_token>` (raw token returned by `/login`).

`POST /api/v1/companies` creates the company and exactly one Company Admin in one transaction; any failure rolls back the company.
