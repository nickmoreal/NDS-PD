import logging
from typing import List, Optional, Union
from models import ProductDetail
from parser import CatalogParser
from fetcher import CatalogFetcher
from exporter import CatalogExporter

logger = logging.getLogger("CatalogPulse")


class CatalogExtractor:
    """
    Main API for CatalogPulse Product Extraction & Automation.
    High-performance extraction of Title, Price, Stock, UPC/GTIN,
    and all SKU variants with concurrent batch processing.
    """

    def __init__(
        self,
        proxy: Optional[str] = None,
        proxy_list: Optional[List[str]] = None,
        use_browser: bool = True,
        timeout: int = 35,
    ):
        self.fetcher = CatalogFetcher(proxy=proxy, proxy_list=proxy_list, use_browser=use_browser, timeout=timeout)
        self.parser = CatalogParser()
        self.exporter = CatalogExporter()

    def extract(self, url: str) -> Optional[ProductDetail]:
        """Extracts a single product URL."""
        html_content = self.fetcher.fetch(url)
        return self.parser.parse(html_content, url)

    def extract_batch(
        self,
        urls: List[str],
        max_concurrency: int = 4,
        on_progress: Optional[callable] = None
    ) -> List[ProductDetail]:
        """
        Extracts a batch of product URLs in parallel using concurrent workers
        with live progress reporting.
        """
        products = []

        def handle_item_done(url: str, html: Optional[str], err: Optional[str]):
            prod = None
            if html:
                try:
                    prod = self.parser.parse(html, url)
                except Exception as e:
                    err = str(e)
            if on_progress:
                on_progress(url, prod, err)

        batch_results = self.fetcher.fetch_batch_concurrent(
            urls,
            max_concurrency=max_concurrency,
            on_item_done=handle_item_done if on_progress else None
        )

        for url, html in batch_results:
            if html:
                try:
                    prod = self.parser.parse(html, url)
                    if prod and (prod.title or prod.product_id):
                        products.append(prod)
                except Exception as e:
                    logger.error(f"Parsing error for {url}: {e}")

        return products

    def export(self, products: Union[ProductDetail, List[ProductDetail]], filepath: str, format: str = "json"):
        fmt = format.lower()
        if fmt == "json":
            self.exporter.save_to_json(products, filepath)
        elif fmt == "csv":
            self.exporter.save_to_csv(products, filepath)
        elif fmt in ("xlsx", "excel"):
            self.exporter.save_to_excel(products, filepath)
        elif fmt == "jsonl":
            self.exporter.save_to_jsonl(products, filepath)
        else:
            raise ValueError(f"Unsupported export format: {format}")

    def close(self):
        self.fetcher.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
