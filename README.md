# SmartRetail AI

**Your business data. Your insights. Smarter decisions.**

Multi-tenant Retail Intelligence SaaS platform where independent shopkeepers (grocery marts, clothing stores, electronics shops, pharmacies) upload their own sales/inventory files, monitor performance, forecast SKU demand, and receive actionable replenishment alerts and business insights.

## Architecture

- **Frontend:** Next.js (App Router) + React + Tailwind CSS + Recharts
- **Backend API:** FastAPI (Python 3.12) + SQLAlchemy 2.0 + Alembic
- **Database:** PostgreSQL 16 with **Row-Level Security (`FORCE ROW LEVEL SECURITY`)**, composite tenant foreign keys, and transaction-scoped `SET LOCAL app.current_business_id`
- **Object Storage:** MinIO / S3-compatible buckets (`smartretail-uploads`, `smartretail-models`)
- **Background Jobs:** Celery + Redis for bulk ingestion, LightGBM training, forecast generation, and report exports
- **ML & Forecasting (`ml_engine/`):**
  - Auto-column detection + PII column guardrails
  - Locale-aware date & currency validation
  - Zero-filled daily SKU calendar grid preprocessing
  - Data-sufficiency router: Moving Average (<14d) -> Seasonal Naive (14-59d) -> LightGBM Quantile P50/P90 (60+d)
  - WMAPE / MAE evaluation + Reorder Point & Safety Stock intelligence

## Quick Start (Docker Compose)

1. Copy environment variables:
   ```bash
   cp .env.example .env
   ```
2. Start the entire stack:
   ```bash
   docker compose up --build
   ```
3. Open the platform:
   - **Frontend:** http://localhost:3000
   - **Backend API & Swagger Docs:** http://localhost:8000/docs
   - **MinIO Console:** http://localhost:9001 (`minioadmin` / `minioadmin_dev`)

## Sample Datasets

Ready-to-upload sample CSV files are included in `data/sample/`:
- `grocery_mart_sales.csv` (90 days of daily SKU sales with `₹` prices & `DD-MM-YY` dates)
- `fashion_store_sales.csv` (order-level clothing store records with categories & sizes)
- `tech_store_inventory.csv` (electronics sales + current stock & lead time)

## Running Locally Without Docker (SQLite + Local Storage)

1. Backend (port 8000):
   ```bash
   cd backend
   uv venv --python 3.12
   uv pip install -e ../ml_engine -e ".[dev]"
   DATABASE_URL=sqlite:///./smartretail_local.db STORAGE_BACKEND=local uv run uvicorn app.main:app --port 8000
   ```
2. Frontend (port 3000):
   ```bash
   cd frontend
   npm install
   npm run dev
   ```

## Running Tests Locally (with `uv`)

```bash
cd backend
uv sync --extra dev
uv run pytest ../backend/tests -v
```
