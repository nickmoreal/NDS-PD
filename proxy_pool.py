import csv
import io
import random
import logging
import urllib.request
from typing import List

logger = logging.getLogger("CatalogProxyPool")

PROXY_SOURCES = [
    ("socks5", "https://raw.githubusercontent.com/fmw86/free-proxy-pool/main/socks5_residential_detail.csv"),
    ("http", "https://raw.githubusercontent.com/fmw86/free-proxy-pool/main/http_residential_detail.csv"),
]

ALLOWED_COUNTRIES = {"US", "UNITED STATES", "CA", "CANADA"}


def fetch_residential_proxies(limit: int = 30) -> List[str]:
    """
    Fetches fresh, non-hosting US/CA residential proxies from public CSV feeds.
    Returns a shuffled list of proxy URLs (e.g. socks5://ip:port, http://ip:port).
    """
    proxies: List[str] = []
    seen = set()

    for proto, url in PROXY_SOURCES:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=12) as resp:
                txt = resp.read().decode("utf-8", errors="ignore")

            for row in csv.DictReader(io.StringIO(txt)):
                country = (row.get("country") or "").strip().upper()
                hosting = (row.get("hosting") or "").strip().lower()
                known_proxy = (row.get("known_proxy") or "").strip().lower()
                host = (row.get("proxy") or "").strip()

                if country in ALLOWED_COUNTRIES and hosting == "false" and known_proxy == "false" and ":" in host:
                    proxy_url = host if "://" in host else f"{proto}://{host}"
                    if proxy_url not in seen:
                        seen.add(proxy_url)
                        proxies.append(proxy_url)
        except Exception as e:
            logger.warning(f"Could not fetch proxy source {url}: {e}")

    random.shuffle(proxies)
    return proxies[:limit]
