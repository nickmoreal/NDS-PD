import os
import sys
import time
import csv
import shutil
from typing import List, Optional

from api import CatalogExtractor
from exporter import IncrementalExporter
from progress import ScraperProgressBar
from session_tracker import SessionTracker
from proxy_pool import fetch_residential_proxies
from models import ProductDetail

# Ensure UTF-8 output on Windows consoles
if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if sys.stderr and hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


def read_urls_from_file(input_file_path: str) -> List[str]:
    """
    Reads product URLs from a .txt or .csv file.
    Supports comments (lines starting with #) and auto-detects URL columns in CSVs.
    """
    if not os.path.exists(input_file_path):
        raise FileNotFoundError(f"Input file '{input_file_path}' was not found.")

    urls = []
    _, ext = os.path.splitext(input_file_path)

    if ext.lower() == ".csv":
        with open(input_file_path, mode="r", encoding="utf-8-sig") as f:
            reader = csv.reader(f)
            for row in reader:
                if not row:
                    continue
                for cell in row:
                    cell_clean = cell.strip()
                    if cell_clean.startswith("http://") or cell_clean.startswith("https://"):
                        urls.append(cell_clean)
                        break
    else:
        with open(input_file_path, mode="r", encoding="utf-8") as f:
            for line in f:
                line_clean = line.strip()
                if line_clean and not line_clean.startswith("#"):
                    if line_clean.startswith("http://") or line_clean.startswith("https://"):
                        urls.append(line_clean)

    # Remove duplicates while preserving original order
    seen = set()
    unique_urls = []
    for u in urls:
        if u not in seen:
            seen.add(u)
            unique_urls.append(u)

    return unique_urls


def main():
    tracker = SessionTracker()
    run_id = tracker.run_id

    print("=" * 72)
    print("⚡ CATALOGPULSE - HIGH-SPEED PRODUCT DATA EXTRACTOR")
    print(f"🆔 RUN ID: {run_id}")
    print("=" * 72)

    input_file = os.getenv("INPUT_FILE", "input_urls.txt")
    max_concurrency = int(os.getenv("CONCURRENCY", "4"))
    proxy = os.getenv("PROXY", None) or None
    auto_proxy = os.getenv("AUTO_PROXY", "false").lower() in ("true", "1", "yes")
    proxy_list = []
    if auto_proxy and not proxy:
        print("🌐 Fetching fresh residential proxy pool...")
        proxy_list = fetch_residential_proxies(limit=30)
        print(f"🌐 Loaded {len(proxy_list)} non-hosting US/CA proxies.")

    if not os.path.exists(input_file):
        print(f"⚠️  Input file '{input_file}' not found. Creating a template for you...")
        with open(input_file, "w", encoding="utf-8") as f:
            f.write("# Paste your product URLs below (one per line):\n")
            f.write("# https://example.com/s/sample-product/1234567\n")
        print(f"📄 Created template '{input_file}'. Please add your URLs to it and re-run.\n")
        return

    urls = read_urls_from_file(input_file)
    if not urls:
        print(f"❌ No valid URLs found in '{input_file}'.")
        print(f"   Please add product URLs into '{input_file}' (one URL per line).")
        return

    total_count = len(urls)
    print(f"📋 Total URLs to process: {total_count}")
    print(f"⚡ Concurrency:           {min(max_concurrency, total_count)} parallel workers")
    print(f"💾 Incremental Output:    {tracker.unique_csv_path}")
    print(f"📝 Session Log:           {tracker.session_log_path}")
    print("-" * 72)
    print("🚀 Extraction in progress...\n")

    tracker.log_info(f"Loaded {total_count} URLs from {input_file} with concurrency {max_concurrency}")

    incremental_saver = IncrementalExporter(
        csv_filepath=tracker.unique_csv_path,
        json_filepath=tracker.unique_json_path,
        run_id=run_id
    )

    pbar = ScraperProgressBar(total=total_count, bar_length=25)
    pbar.render()

    scraped_products: List[ProductDetail] = []
    start_time = time.time()

    def on_item_progress(url: str, prod: Optional[ProductDetail], error: Optional[str]):
        if prod and prod.title:
            scraped_products.append(prod)
            incremental_saver.append(prod)

            price_str = f"${prod.current_price:.2f}" if prod.current_price is not None else ""
            stock_str = "In Stock" if prod.in_stock else "Out of Stock"
            details = f"{price_str} | {stock_str} | {len(prod.variants)} variants".strip(" |")
            pbar.on_item_completed(url, product_title=prod.title, is_success=True, details=details)
            tracker.log_info(f"SUCCESS: {url} -> '{prod.title}' ({len(prod.variants)} variants)")
        else:
            err_msg = error or "Empty product data or challenge"
            pbar.on_item_completed(url, product_title=None, is_success=False, details=f"Failed ({err_msg})")
            tracker.log_error(url, err_msg)

    extractor = CatalogExtractor(proxy=proxy, proxy_list=proxy_list, use_browser=True)

    try:
        extractor.extract_batch(
            urls,
            max_concurrency=max_concurrency,
            on_progress=on_item_progress
        )
    except KeyboardInterrupt:
        print("\n\n⚠️ Interrupted by user! All extracted products up to this point have been safely saved.")
        tracker.log_warning("Run interrupted by user (KeyboardInterrupt).")
    finally:
        pbar.finish()
        incremental_saver.close()
        extractor.close()

    elapsed = time.time() - start_time
    total_scraped = len(scraped_products)
    total_failed = len(tracker.failed_urls)

    tracker.finalize(total_scraped, total_failed, elapsed)

    try:
        if os.path.exists(tracker.unique_csv_path):
            shutil.copy2(tracker.unique_csv_path, tracker.latest_csv_path)
        if os.path.exists(tracker.unique_json_path):
            shutil.copy2(tracker.unique_json_path, tracker.latest_json_path)
    except Exception as e:
        tracker.log_warning(f"Could not copy latest output file: {e}")

    print("\n" + "=" * 72)
    print("📊 EXTRACTION COMPLETE - SUMMARY REPORT")
    print("=" * 72)
    print(f"🆔 Run ID:               {run_id}")
    print(f"• Total URLs:           {total_count}")
    print(f"• Successfully Scraped: {total_scraped} (✅)")
    print(f"• Failed / Skipped:     {total_failed} (❌)")
    print(f"• Total Time Elapsed:   {elapsed:.2f} seconds ({elapsed/max(1, total_count):.2f}s per product)")

    total_variants = sum(len(p.variants) for p in scraped_products)
    print(f"• Total Variants (SKUs):{total_variants}")

    print("\n📁 OUTPUT & LOG FILES CREATED:")
    print(f"  💾 Unique CSV:        {os.path.abspath(tracker.unique_csv_path)}")
    print(f"  💾 Unique JSON:       {os.path.abspath(tracker.unique_json_path)}")
    print(f"  📄 Quick CSV (Root):  {os.path.abspath(tracker.latest_csv_path)}")
    print(f"  📝 Detailed Log:      {os.path.abspath(tracker.session_log_path)}")

    if total_failed > 0:
        print(f"  ⚠️ Failed URLs Log:   {os.path.abspath(tracker.failed_urls_latest_path)}")

    print("\n✨ All data safely saved! You can open your output files.")
    print("=" * 72 + "\n")


if __name__ == "__main__":
    main()
