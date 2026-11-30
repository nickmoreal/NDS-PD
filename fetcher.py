import time
import random
import logging
import asyncio
from typing import Optional, List, Tuple

logger = logging.getLogger("CatalogFetcher")

DEFAULT_USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
]

BOT_KEYWORDS = [
    "unusual activity",
    "access denied",
    "robot check",
    "attention required",
    "just a moment",
]

BLOCKED_RESOURCE_TYPES = {"image", "media", "font", "stylesheet"}
BLOCKED_DOMAINS = (
    "google-analytics", "doubleclick", "facebook", "criteo", "adroll",
    "branch.io", "wistia", "tealium", "demdex", "bing.com", "yottaa",
    "btttag", "omtrdc", "tiqcdn", "podscribe", "sierra"
)


class CatalogFetcher:
    """
    High-speed, stealth browser fetcher for e-commerce product pages.
    Supports direct mode, single proxy, or automatic rotating proxy pool.
    """

    def __init__(
        self,
        proxy: Optional[str] = None,
        proxy_list: Optional[List[str]] = None,
        use_browser: bool = True,
        timeout: int = 35,
    ):
        self.proxy = proxy
        self.proxy_list = proxy_list or []
        self.use_browser = use_browser
        self.timeout = timeout
        self._sync_playwright = None
        self._sync_browser = None
        self._sync_context = None

    def _init_sync_browser(self):
        if self._sync_browser is not None:
            return

        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise RuntimeError("Playwright is required. Install: pip install playwright && playwright install chromium")

        chosen_proxy = self.proxy or (self.proxy_list[0] if self.proxy_list else None)
        self._sync_playwright = sync_playwright().start()
        launch_args = [
            "--disable-blink-features=AutomationControlled",
            "--no-sandbox",
            "--disable-gpu",
            "--disable-dev-shm-usage",
            "--blink-settings=imagesEnabled=false",
            "--start-maximized",
        ]
        self._sync_browser = self._sync_playwright.chromium.launch(
            headless=True,
            args=launch_args,
            proxy={"server": chosen_proxy} if chosen_proxy else None
        )
        self._sync_context = self._sync_browser.new_context(
            user_agent=random.choice(DEFAULT_USER_AGENTS),
            viewport={"width": 1920, "height": 1080},
            locale="en-US",
            timezone_id="America/New_York",
        )
        self._sync_context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
            window.chrome = { runtime: {} };
        """)

        def route_handler(route):
            req = route.request
            if req.resource_type in BLOCKED_RESOURCE_TYPES:
                route.abort()
                return
            req_url = req.url.lower()
            if any(d in req_url for d in BLOCKED_DOMAINS):
                route.abort()
                return
            route.continue_()

        self._sync_context.route("**/*", route_handler)

    def close(self):
        if self._sync_context:
            try:
                self._sync_context.close()
            except Exception:
                pass
            self._sync_context = None
        if self._sync_browser:
            try:
                self._sync_browser.close()
            except Exception:
                pass
            self._sync_browser = None
        if self._sync_playwright:
            try:
                self._sync_playwright.stop()
            except Exception:
                pass
            self._sync_playwright = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def fetch(self, url: str, max_retries: int = 2) -> str:
        """Fetch single URL with retry logic on anti-bot detection."""
        self._init_sync_browser()

        for attempt in range(1, max_retries + 2):
            page = self._sync_context.new_page()
            try:
                page.goto(url, wait_until="commit", timeout=self.timeout * 1000)

                try:
                    page.wait_for_function("() => window.__INITIAL_CONFIG__ !== undefined", timeout=7000)
                except Exception:
                    page.wait_for_timeout(3000)

                title = (page.title() or "").lower()
                content = page.content()

                is_challenge = (
                    any(kw in title for kw in BOT_KEYWORDS)
                    or any(kw in content[:2000].lower() for kw in BOT_KEYWORDS)
                )
                if is_challenge:
                    logger.warning(f"Challenge detected on {url} (attempt {attempt}). Retrying...")
                    time.sleep(1.5 * attempt)
                    continue

                return content
            finally:
                page.close()

        raise RuntimeError(f"Could not bypass challenge for {url} after {max_retries + 1} attempts.")

    def fetch_batch_concurrent(
        self,
        urls: List[str],
        max_concurrency: int = 4,
        on_item_done: Optional[callable] = None
    ) -> List[Tuple[str, Optional[str]]]:
        """
        Extracts a batch of URLs with fast parallel concurrency and live callbacks.
        """
        return asyncio.run(self._fetch_batch_async(urls, max_concurrency, on_item_done))

    async def _fetch_batch_async(
        self,
        urls: List[str],
        max_concurrency: int = 4,
        on_item_done: Optional[callable] = None
    ) -> List[Tuple[str, Optional[str]]]:
        from playwright.async_api import async_playwright

        sem = asyncio.Semaphore(max_concurrency)
        use_pool = bool(self.proxy_list and not self.proxy)
        active_proxies = list(self.proxy_list) if use_pool else []
        proxy_contexts = {}
        ctx_lock = asyncio.Lock()
        max_attempts = 4 if use_pool else 3
        nav_timeout_ms = (22000 if use_pool else self.timeout * 1000)

        async with async_playwright() as p:
            launch_args = [
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-gpu",
                "--disable-dev-shm-usage",
                "--blink-settings=imagesEnabled=false",
            ]
            if use_pool:
                launch_proxy = {"server": "per-context"}
            elif self.proxy:
                launch_proxy = {"server": self.proxy}
            else:
                launch_proxy = None

            browser = await p.chromium.launch(
                headless=True,
                args=launch_args,
                proxy=launch_proxy
            )

            async def route_handler(route):
                req = route.request
                if req.resource_type in BLOCKED_RESOURCE_TYPES:
                    await route.abort()
                    return
                req_url = req.url.lower()
                if any(d in req_url for d in BLOCKED_DOMAINS):
                    await route.abort()
                    return
                await route.continue_()

            shared_context = None
            if not use_pool:
                shared_context = await browser.new_context(
                    user_agent=random.choice(DEFAULT_USER_AGENTS),
                    locale="en-US",
                    timezone_id="America/New_York",
                    viewport={"width": 1920, "height": 1080}
                )
                await shared_context.add_init_script("""
                    Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
                    window.chrome = { runtime: {} };
                """)
                await shared_context.route("**/*", route_handler)

            async def get_proxy_context(px: str):
                async with ctx_lock:
                    if px not in proxy_contexts:
                        c = await browser.new_context(
                            user_agent=random.choice(DEFAULT_USER_AGENTS),
                            locale="en-US",
                            timezone_id="America/New_York",
                            viewport={"width": 1920, "height": 1080},
                            proxy={"server": px}
                        )
                        await c.add_init_script("""
                            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
                            window.chrome = { runtime: {} };
                        """)
                        await c.route("**/*", route_handler)
                        proxy_contexts[px] = c
                    return proxy_contexts[px]

            async def worker(u: str, index: int):
                if index < max_concurrency:
                    await asyncio.sleep(index * 0.35)

                for attempt in range(1, max_attempts + 1):
                    async with sem:
                        await asyncio.sleep(random.uniform(0.1, 0.35))
                        ctx = shared_context
                        px = None
                        page = None
                        try:
                            if use_pool:
                                pool = active_proxies if active_proxies else self.proxy_list
                                px = pool[(index + (attempt - 1)) % len(pool)]
                                ctx = await get_proxy_context(px)

                            page = await ctx.new_page()
                            await page.goto(u, wait_until="commit", timeout=nav_timeout_ms)
                            try:
                                await page.wait_for_function(
                                    "() => window.__INITIAL_CONFIG__ !== undefined",
                                    timeout=12000 if use_pool else 8000
                                )
                            except Exception:
                                await page.wait_for_timeout(3000)

                            page_title = (await page.title() or "").lower()
                            content = await page.content()

                            is_challenge = (
                                any(kw in page_title for kw in BOT_KEYWORDS)
                                or any(kw in content[:2000].lower() for kw in BOT_KEYWORDS)
                                or "__INITIAL_CONFIG__" not in content
                            )

                            if is_challenge:
                                if use_pool and px in active_proxies and len(active_proxies) > 2:
                                    active_proxies.remove(px)
                                logger.warning(f"Challenge/incomplete on {u} (attempt {attempt}). Retrying...")
                                await asyncio.sleep(0.5 if use_pool else 1.5 * attempt)
                                continue

                            if on_item_done:
                                on_item_done(u, content, None)

                            return (u, content)
                        except Exception as e:
                            if use_pool and px in active_proxies and len(active_proxies) > 2:
                                active_proxies.remove(px)
                            logger.error(f"Error fetching {u} (attempt {attempt}): {e}")
                            await asyncio.sleep(0.4 if use_pool else 1.0)
                        finally:
                            if page:
                                try:
                                    await page.close()
                                except Exception:
                                    pass

                if on_item_done:
                    on_item_done(u, None, "Challenge or network timeout")
                return (u, None)

            tasks = [worker(url, idx) for idx, url in enumerate(urls)]
            results = await asyncio.gather(*tasks)

            for c in proxy_contexts.values():
                try:
                    await c.close()
                except Exception:
                    pass
            if shared_context:
                await shared_context.close()
            await browser.close()

        return results
