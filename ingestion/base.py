"""Base ingestion utilities: SHA-256 hashing, robots.txt compliance, and raw file storage."""

from __future__ import annotations

import hashlib
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx
import yaml

from config.logging import configure_logging
from config.settings import get_settings, load_sources_registry

USER_AGENT = "NyayaMitraBot/0.1 (+https://github.com/nyayamitra; informational-legal-rag)"


def compute_sha256(data: bytes | str) -> str:
    """Compute hex SHA-256 digest for content-hash incremental indexing."""
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return hashlib.sha256(raw).hexdigest()


class PoliteHttpFetcher:
    """Rate-limited HTTP client that checks robots.txt and stores raw downloads idempotently."""

    def __init__(
        self,
        source_id: str,
        min_delay_seconds: float = 1.5,
        timeout_seconds: float = 30.0,
        raw_dir: Path | None = None,
    ) -> None:
        self.source_id = source_id
        self.min_delay_seconds = min_delay_seconds
        self.timeout_seconds = timeout_seconds
        settings = get_settings()
        self.raw_dir = (raw_dir or settings.data_dir / "raw") / source_id
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        self._robots_cache: dict[str, RobotFileParser] = {}
        self._last_request_ts: float = 0.0
        configure_logging(settings.log_level)

    def can_fetch(self, url: str) -> bool:
        """Check robots.txt permission for the target URL."""
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in self._robots_cache:
            rp = RobotFileParser()
            robots_url = f"{origin}/robots.txt"
            try:
                resp = httpx.get(
                    robots_url,
                    headers={"User-Agent": USER_AGENT},
                    timeout=10.0,
                    follow_redirects=True,
                )
                if resp.status_code == 200:
                    rp.parse(resp.text.splitlines())
                else:
                    rp.parse(["User-agent: *", "Allow: /"])
            except httpx.HTTPError:
                # Fail closed on explicit disallow only; if robots.txt unreachable, allow conservative crawl
                rp.parse(["User-agent: *", "Allow: /"])
            self._robots_cache[origin] = rp
        return self._robots_cache[origin].can_fetch(USER_AGENT, url)

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_request_ts
        if elapsed < self.min_delay_seconds:
            time.sleep(self.min_delay_seconds - elapsed)
        self._last_request_ts = time.monotonic()

    def fetch_bytes(self, url: str, filename: str, *, force: bool = False) -> Path:
        """Download URL to data/raw/<source_id>/<filename> respecting robots.txt and cache."""
        target = self.raw_dir / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and not force:
            return target

        if not self.can_fetch(url):
            raise PermissionError(f"robots.txt disallows fetching {url} for {USER_AGENT}")

        self._throttle()
        with httpx.Client(timeout=self.timeout_seconds, follow_redirects=True) as client:
            resp = client.get(url, headers={"User-Agent": USER_AGENT})
            resp.raise_for_status()
            target.write_bytes(resp.content)
        return target


def update_source_last_fetched(source_id: str, sources_path: Path | None = None) -> str:
    """Update last_fetched timestamp in sources.yaml and return ISO-8601 string."""
    path = sources_path or get_settings().sources_file
    load_sources_registry(path)  # validate before writing
    raw: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    now_iso = datetime.now(UTC).replace(microsecond=0).isoformat()
    for entry in raw.get("sources", []):
        if entry.get("id") == source_id:
            entry["last_fetched"] = now_iso
            break
    path.write_text(yaml.safe_dump(raw, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return now_iso
