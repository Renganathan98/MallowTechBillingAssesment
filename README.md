# MallowTechBillingAssesment
MallowTechBillingAssesment is a robust and scalable billing module designed to manage end-to-end billing operations efficiently. The module provides functionality for creating, managing, and tracking invoices, handling customer billing information, calculating totals, and maintaining accurate financial records.
# BillFlow — Django Billing System

A production-ready Django billing system with product management, tax calculation, denomination-based change distribution, and asynchronous email invoicing.

---

## Architecture Overview

```
config/          ← Django project settings
├── settings.py            (PostgreSQL, SMTP, structured logging)
├── logging_formatters.py  (JSON log formatter)
└── urls.py

billing/                   ← Main application
├── models.py              (SystemConfig, Product, Transaction, TransactionLineItem)
├── admin.py               (Admin with singleton guard, read-only transactions)
├── forms.py               (ProductForm, BillingForm, PurchaseHistorySearchForm)
├── views.py               (Thin views — orchestrate only)
├── urls.py
├── services/
│   ├── billing_service.py      ← Core orchestrator (atomic transactions)
│   ├── denomination_service.py ← Greedy change algorithm
│   └── email_service.py        ← Async SMTP via threading
├── templates/billing/
├── templatetags/
├── management/commands/
│   └── seed_data.py
└── tests/
    ├── test_models.py
    └── test_services.py
```
---

## Prerequisites

- **Python 3.10+**
- **PostgreSQL 13+**
- **pip** (Python package manager)

---

## Setup Instructions

### 1. Clone and Virtual Environment

```bash
cd "Interview Project"
python -m venv venv
venv\Scripts\activate       # Windows
# source venv/bin/activate  # Linux/macOS
pip install -r requirements.txt
```

### 2. PostgreSQL Database

Create a database:

```sql
CREATE DATABASE billing_db;
```

### 3. Environment Variables

Copy the example and edit:

```bash
copy .env.example .env
```

Edit `.env` with your PostgreSQL credentials and email settings:

```env
DB_NAME=billing_db
DB_USER=postgres
DB_PASSWORD=your_password
DB_HOST=localhost
DB_PORT=5432

EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=your-email@gmail.com
EMAIL_HOST_PASSWORD=your-app-password
DEFAULT_FROM_EMAIL=billing@yourshop.com
```

### 4. Migrate and Seed

```bash
python manage.py migrate
python manage.py seed_data
```

This creates:
- **SystemConfig** with INR denominations (₹2000 down to ₹1)
- **8 sample products** across categories
- **Superuser**: `admin` / `admin123`

### 5. Run Server

```bash
python manage.py runserver
```

Open [http://localhost:8000](http://localhost:8000)

---

## Pages

| URL | Description |
|---|---|
| `/` | Dashboard |
| `/products/` | Product list (CRUD) |
| `/billing/` | **Billing Summary** — add products, generate bill |
| `/billing/<uuid>/summary/` | **Bill Summary** — full receipt with denomination breakdown |
| `/history/` | Purchase history search |
| `/history/<email>/` | All bills for a customer |
| `/admin/` | Django admin |

---


## Running Tests

```bash
python manage.py test billing
```

Tests cover:
- Model constraints (singleton, UUID PK, unique product_id)
- Denomination algorithm (greedy, edge cases, inventory update)
- Billing service (full flow, validation failures, stock updates)

---

## Denomination System

Denominations are **not hardcoded**. They live in `SystemConfig.denominations` as a JSON array:

```json
[
    {"value": "2000.00", "count": 20},
    {"value": "500.00",  "count": 50},
    ...
]
```

- Managed via Django Admin → System Configuration
- Updated automatically when change is given (counts decremented)
- The Billing Summary displays current counts and allows cashier verification
- The greedy algorithm uses only what's available

---

## Email

- **Backend**: SMTP (configurable via env vars)
- **Execution**: Asynchronous via `threading.Thread(daemon=True)`
- **Format**: HTML email with plain-text fallback
- **Failure handling**: Logged, never crashes the transaction
