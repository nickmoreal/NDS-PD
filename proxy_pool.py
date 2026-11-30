import asyncio
import csv
import io
import random
import logging
import urllib.request
from typing import List, Tuple

logger = logging.getLogger("CatalogProxyPool")

PROXY_SOURCES = [
    ("socks5", "https://raw.githubusercontent.com/fmw86/free-proxy-pool/main/socks5_residential_detail.csv"),
    ("http", "https://raw.githubusercontent.com/fmw86/free-proxy-pool/main/http_residential_detail.csv"),
]

ALLOWED_COUNTRIES = {"US", "UNITED STATES", "CA", "CANADA"}


async def _check_tcp(proxy_url: str, timeout: float = 2.5) -> bool:
    """Fast TCP reachability check so dead proxies are dropped before scraping."""
    try:
        addr = proxy_url.split("://", 1)[-1]
        host, port_str = addr.rsplit(":", 1)
        conn = asyncio.open_connection(host, int(port_str))
        _, writer = await asyncio.wait_for(conn, timeout=timeout)
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass
        return True
    except Exception:
        return False


async def _filter_alive(proxies: List[str]) -> List[str]:
    checks = await asyncio.gather(*(_check_tcp(px) for px in proxies))
    return [px for px, ok in zip(proxies, checks) if ok]


def fetch_residential_proxies(limit: int = 30) -> List[str]:
    """
    Fetches fresh, non-hosting US/CA residential proxies from public CSV feeds,
    then runs a fast parallel TCP health-check to keep only live proxies.
    """
    raw_proxies: List[str] = []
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
                        raw_proxies.append(proxy_url)
        except Exception as e:
            logger.warning(f"Could not fetch proxy source {url}: {e}")

    if not raw_proxies:
        return []

    # Pre-filter dead proxies in ~2.5s
    try:
        alive = asyncio.run(_filter_alive(raw_proxies))
    except Exception:
        alive = raw_proxies

    if not alive:
        alive = raw_proxies

    random.shuffle(alive)
    return alive[:limit]
