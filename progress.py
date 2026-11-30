import sys
import time
from typing import Optional


class ScraperProgressBar:
    """
    Real-time interactive terminal progress bar.
    Displays visual bar, completed/pending counts, success/fail counts, and ETA.
    """

    def __init__(self, total: int, bar_length: int = 25):
        self.total = max(1, total)
        self.bar_length = bar_length
        self.completed = 0
        self.success = 0
        self.failed = 0
        self.start_time = time.time()
        self._rendered_any = False

    def on_item_completed(self, url: str, product_title: Optional[str] = None, is_success: bool = True, details: str = ""):
        self.completed += 1
        if is_success:
            self.success += 1
        else:
            self.failed += 1

        sys.stdout.write("\r" + " " * 100 + "\r")
        sys.stdout.flush()

        status_icon = "✅" if is_success else "❌"
        short_title = product_title if product_title else url.split("/")[-1].split("?")[0][:35]
        if details:
            print(f"  {status_icon} [{self.completed}/{self.total}] {short_title} | {details}")
        else:
            print(f"  {status_icon} [{self.completed}/{self.total}] {short_title}")

        self.render()

    def render(self):
        self._rendered_any = True
        fraction = min(1.0, self.completed / self.total)
        filled = int(self.bar_length * fraction)
        bar = "█" * filled + "░" * (self.bar_length - filled)
        percent = int(fraction * 100)
        pending = max(0, self.total - self.completed)

        elapsed = time.time() - self.start_time
        eta_str = ""
        if self.completed > 0 and pending > 0:
            avg_per_item = elapsed / self.completed
            eta_sec = int(avg_per_item * pending)
            eta_str = f" | ⏱️ ETA: {eta_sec}s"

        line = (
            f"\r  [{bar}] {percent}% | {self.completed}/{self.total} Done "
            f"| ⏳ Pending: {pending} | ✅ {self.success} | ❌ {self.failed}{eta_str}"
        )
        sys.stdout.write(line)
        sys.stdout.flush()

    def finish(self):
        if self._rendered_any:
            sys.stdout.write("\r" + " " * 100 + "\r")
            sys.stdout.flush()
