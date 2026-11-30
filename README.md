# ⚡ CatalogPulse — High-Speed Product Data Extractor

A high-performance, parallel product data extraction and automation tool. Extracts product metadata, pricing, stock availability, UPC/GTIN barcodes, size/color variant matrices, and media galleries from product URLs.

---

## ⚡ Quick 3-Step Local Workflow

1. **Add URLs** into `input_urls.txt` (one URL per line).
2. **Run the extractor**:
   - **Windows (1-Click):** Double-click `run_catalog.bat`
   - **Terminal:** `python run.py`
3. **Collect outputs**:
   - `outputs/catalog_products_RUN_<timestamp>.csv` & `.json` (unique per run)
   - `output_products.csv` & `output_products.json` (latest run)
   - `logs/session_RUN_<timestamp>.log` (session logs)
   - `failed_urls.txt` (logged automatically if any URL fails)

---

## ☁️ Run on GitHub (GitHub Actions)

1. Push this folder to a **Private** or **Public** GitHub repository.
2. Open your repository on GitHub → click the **Actions** tab.
3. Select **Run CatalogPulse Extractor** → click **Run workflow**.
4. Optionally paste URLs directly into the input box (or use `input_urls.txt` from the repo) and set `concurrency` (default: `4`).
5. When finished, download the **`catalog-pulse-results-...`** ZIP from the **Artifacts** section.

---

## 🌟 Key Features

* **⚡ Parallel Worker Pool**: Runs multiple headless browser tabs concurrently with context-level asset/tracker blocking.
* **🆔 Unique Run ID**: Every run generates a timestamped `RUN_YYYYMMDD_HHMMSS` ID stamped into logs, filenames, and CSV rows.
* **💾 Incremental Real-Time Save**: Flushes every extracted product to CSV and JSON immediately so zero data is lost if interrupted.
* **⚠️ Failed URL & Error Logging**: Automatically records failed URLs with reasons in `failed_urls.txt` and `logs/errors.log`.
* **📊 Live Progress Bar**: Shows completed count, pending count, success/fail tallies, and ETA.

---

## 🛠️ Setup

```bash
pip install -r requirements.txt
playwright install chromium
```

### Optional Interfaces
- **CLI:** `python cli.py --file input_urls.txt --output results.csv --format csv --concurrency 4`
- **Web UI:** `streamlit run app.py`
