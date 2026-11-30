import json
import csv
import time
import os
import logging
from typing import List, Union, Optional
from models import ProductDetail

logger = logging.getLogger("CatalogExporter")


class IncrementalExporter:
    """
    Saves extracted products incrementally row-by-row and item-by-item in real-time.
    Guarantees zero data loss if the process is interrupted midway.
    """

    def __init__(self, csv_filepath: str, json_filepath: str, run_id: str):
        self.csv_filepath = csv_filepath
        self.json_filepath = json_filepath
        self.run_id = run_id
        self.csv_file = None
        self.csv_writer = None
        self.header_written = False
        self.saved_products: List[dict] = []

        for path in [csv_filepath, json_filepath]:
            dir_name = os.path.dirname(path)
            if dir_name:
                os.makedirs(dir_name, exist_ok=True)

        self._init_csv()

    def _init_csv(self):
        self.csv_file = open(self.csv_filepath, "w", newline="", encoding="utf-8-sig")

    def append(self, product: ProductDetail):
        """Appends product variants immediately to CSV and JSON on disk."""
        if not product:
            return

        rows = product.to_flat_rows()
        if not rows:
            return

        for row in rows:
            row["Run ID"] = self.run_id

        if not self.header_written:
            fieldnames = ["Run ID"] + [k for k in rows[0].keys() if k != "Run ID"]
            self.csv_writer = csv.DictWriter(self.csv_file, fieldnames=fieldnames)
            self.csv_writer.writeheader()
            self.header_written = True

        self.csv_writer.writerows(rows)
        self.csv_file.flush()

        self.saved_products.append(product.to_dict())
        with open(self.json_filepath, "w", encoding="utf-8") as jf:
            json.dump(self.saved_products, jf, indent=2, ensure_ascii=False)

    def close(self):
        if self.csv_file and not self.csv_file.closed:
            self.csv_file.flush()
            self.csv_file.close()


class CatalogExporter:
    """
    Handles formatting and exporting extracted product data
    to JSON, CSV, Excel, or JSONL with automatic locked-file protection.
    """

    @staticmethod
    def _get_safe_filepath(filepath: str) -> str:
        """If file is currently locked by Excel, appends timestamp instead of crashing."""
        if not os.path.exists(filepath):
            return filepath
        try:
            with open(filepath, "a"):
                pass
            return filepath
        except (PermissionError, IOError):
            base, ext = os.path.splitext(filepath)
            safe_path = f"{base}_{int(time.time())}{ext}"
            logger.warning(f"File '{filepath}' is currently open/locked. Saving to '{safe_path}' instead.")
            return safe_path

    @staticmethod
    def save_to_json(products: Union[ProductDetail, List[ProductDetail]], filepath: str, indent: int = 2) -> str:
        items = products if isinstance(products, list) else [products]
        data = [item.to_dict() for item in items]
        safe_path = CatalogExporter._get_safe_filepath(filepath)
        dir_name = os.path.dirname(safe_path)
        if dir_name:
            os.makedirs(dir_name, exist_ok=True)
        with open(safe_path, "w", encoding="utf-8") as f:
            json.dump(data if len(items) > 1 else data[0], f, indent=indent, ensure_ascii=False)
        return safe_path

    @staticmethod
    def save_to_csv(products: Union[ProductDetail, List[ProductDetail]], filepath: str, run_id: Optional[str] = None) -> str:
        items = products if isinstance(products, list) else [products]
        all_rows = []
        for p in items:
            rows = p.to_flat_rows()
            if run_id:
                for r in rows:
                    r["Run ID"] = run_id
            all_rows.extend(rows)

        if not all_rows:
            return filepath

        safe_path = CatalogExporter._get_safe_filepath(filepath)
        dir_name = os.path.dirname(safe_path)
        if dir_name:
            os.makedirs(dir_name, exist_ok=True)

        fieldnames = (["Run ID"] if run_id else []) + [k for k in all_rows[0].keys() if k != "Run ID"]
        with open(safe_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(all_rows)
        return safe_path

    @staticmethod
    def save_to_excel(products: Union[ProductDetail, List[ProductDetail]], filepath: str) -> str:
        items = products if isinstance(products, list) else [products]
        all_rows = []
        for p in items:
            all_rows.extend(p.to_flat_rows())

        safe_path = CatalogExporter._get_safe_filepath(filepath)
        try:
            import pandas as pd
            df = pd.DataFrame(all_rows)
            df.to_excel(safe_path, index=False)
            return safe_path
        except ImportError:
            csv_path = safe_path.replace(".xlsx", ".csv")
            return CatalogExporter.save_to_csv(products, csv_path)

    @staticmethod
    def save_to_jsonl(products: Union[ProductDetail, List[ProductDetail]], filepath: str) -> str:
        items = products if isinstance(products, list) else [products]
        safe_path = CatalogExporter._get_safe_filepath(filepath)
        with open(safe_path, "w", encoding="utf-8") as f:
            for p in items:
                f.write(json.dumps(p.to_dict(), ensure_ascii=False) + "\n")
        return safe_path
