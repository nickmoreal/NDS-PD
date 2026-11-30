import os
import logging
from datetime import datetime
from typing import List, Tuple, Optional


class SessionTracker:
    """
    Manages Unique Run ID, Error Logging, Failed URL Logging, and Output naming.
    """

    def __init__(self, base_dir: str = "."):
        self.base_dir = base_dir
        self.timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.run_id = f"RUN_{self.timestamp_str}"

        self.logs_dir = os.path.join(base_dir, "logs")
        self.outputs_dir = os.path.join(base_dir, "outputs")
        os.makedirs(self.logs_dir, exist_ok=True)
        os.makedirs(self.outputs_dir, exist_ok=True)

        self.unique_csv_path = os.path.join(self.outputs_dir, f"catalog_products_{self.run_id}.csv")
        self.unique_json_path = os.path.join(self.outputs_dir, f"catalog_products_{self.run_id}.json")
        self.latest_csv_path = os.path.join(base_dir, "output_products.csv")
        self.latest_json_path = os.path.join(base_dir, "output_products.json")

        self.session_log_path = os.path.join(self.logs_dir, f"session_{self.run_id}.log")
        self.failed_urls_session_path = os.path.join(self.logs_dir, f"failed_urls_{self.run_id}.txt")
        self.failed_urls_latest_path = os.path.join(base_dir, "failed_urls.txt")

        self.failed_urls: List[Tuple[str, str]] = []
        self.logger = self._setup_logger()

    def _setup_logger(self) -> logging.Logger:
        logger = logging.getLogger(f"CatalogPulse_{self.run_id}")
        logger.setLevel(logging.INFO)
        logger.handlers.clear()

        fh = logging.FileHandler(self.session_log_path, encoding="utf-8")
        fh.setLevel(logging.INFO)
        formatter = logging.Formatter("%(asctime)s [%(levelname)s] [%(name)s] %(message)s")
        fh.setFormatter(formatter)
        logger.addHandler(fh)

        global_err_path = os.path.join(self.logs_dir, "errors.log")
        global_fh = logging.FileHandler(global_err_path, encoding="utf-8")
        global_fh.setLevel(logging.ERROR)
        global_fh.setFormatter(formatter)
        logger.addHandler(global_fh)

        logger.info(f"=== Session Started: {self.run_id} ===")
        return logger

    def log_info(self, msg: str):
        self.logger.info(msg)

    def log_warning(self, msg: str):
        self.logger.warning(msg)

    def log_error(self, url: str, error_msg: str, exc_info: Optional[Exception] = None):
        self.logger.error(f"Failed URL: {url} | Reason: {error_msg}", exc_info=exc_info)
        self.failed_urls.append((url, error_msg))
        self._write_failed_url_live(url, error_msg)

    def _write_failed_url_live(self, url: str, error_msg: str):
        """Append to failed URLs file immediately upon failure."""
        for path in [self.failed_urls_session_path, self.failed_urls_latest_path]:
            file_exists = os.path.exists(path)
            with open(path, "a", encoding="utf-8") as f:
                if not file_exists:
                    f.write(f"# Failed URLs Log - Run ID: {self.run_id}\n")
                    f.write(f"# Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                    f.write("# Format: <URL> | Reason: <Error>\n\n")
                f.write(f"{url} | Reason: {error_msg}\n")

    def finalize(self, total_scraped: int, total_failed: int, elapsed_seconds: float):
        self.logger.info(
            f"=== Session Finished: {self.run_id} | "
            f"Scraped: {total_scraped}, Failed: {total_failed}, Time: {elapsed_seconds:.2f}s ==="
        )
