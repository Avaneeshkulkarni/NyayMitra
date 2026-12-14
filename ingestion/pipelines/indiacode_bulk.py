"""Bulk India Code Central Acts catalog sync (resolves official PDF bitstreams -> parse -> index)."""

from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from urllib.parse import urljoin

import httpx
from sqlalchemy.orm import Session

from config.settings import get_settings
from db.session import get_session, init_db
from ingestion.base import USER_AGENT, PoliteHttpFetcher, update_source_last_fetched
from ingestion.indexer import IncrementalIndexer
from ingestion.pipelines.indiacode import ingest_statute_pdf


@dataclass(frozen=True, slots=True)
class CentralActSpec:
    """Official India Code handle entry for a major Central Act."""

    slug: str
    act: str
    act_short: str
    year: int
    handle_url: str


CENTRAL_ACTS_CATALOG: tuple[CentralActSpec, ...] = (
    CentralActSpec("constitution", "Constitution of India", "Constitution of India", 1950, "https://www.indiacode.nic.in/handle/123456789/15240"),
    CentralActSpec("bns", "Bharatiya Nyaya Sanhita, 2023", "BNS 2023", 2023, "https://www.indiacode.nic.in/handle/123456789/20062"),
    CentralActSpec("bnss", "Bharatiya Nagarik Suraksha Sanhita, 2023", "BNSS 2023", 2023, "https://www.indiacode.nic.in/handle/123456789/20063"),
    CentralActSpec("bsa", "Bharatiya Sakshya Adhiniyam, 2023", "BSA 2023", 2023, "https://www.indiacode.nic.in/handle/123456789/20064"),
    CentralActSpec("contract", "Indian Contract Act, 1872", "Contract Act 1872", 1872, "https://www.indiacode.nic.in/handle/123456789/2187"),
    CentralActSpec("dpdp", "Digital Personal Data Protection Act, 2023", "DPDP Act 2023", 2023, "https://www.indiacode.nic.in/handle/123456789/22037"),
    CentralActSpec("cpa", "Consumer Protection Act, 2019", "CPA 2019", 2019, "https://www.indiacode.nic.in/handle/123456789/15256"),
    CentralActSpec("it_act", "Information Technology Act, 2000", "IT Act 2000", 2000, "https://www.indiacode.nic.in/handle/123456789/1999"),
    CentralActSpec("rti", "Right to Information Act, 2005", "RTI Act 2005", 2005, "https://www.indiacode.nic.in/handle/123456789/2065"),
    CentralActSpec("limitation", "Limitation Act, 1963", "Limitation Act 1963", 1963, "https://www.indiacode.nic.in/handle/123456789/1565"),
    CentralActSpec("ni_act", "Negotiable Instruments Act, 1881", "NI Act 1881", 1881, "https://www.indiacode.nic.in/handle/123456789/2189"),
    CentralActSpec("arbitration", "Arbitration and Conciliation Act, 1996", "Arbitration Act 1996", 1996, "https://www.indiacode.nic.in/handle/123456789/1978"),
    CentralActSpec("posh", "Sexual Harassment of Women at Workplace (Prevention, Prohibition and Redressal) Act, 2013", "POSH Act 2013", 2013, "https://www.indiacode.nic.in/handle/123456789/2104"),
)

_BITSTREAM_PDF_RE = re.compile(r'href=["\']([^"\']*?/bitstream/[^"\']+?\.pdf[^"\']*)["\']', re.IGNORECASE)


def resolve_indiacode_pdf_url(handle_url: str, *, html_text: str | None = None) -> str | None:
    """Resolve the official PDF bitstream URL from an India Code handle landing page."""
    body = html_text
    if body is None:
        resp = httpx.get(
            handle_url,
            headers={"User-Agent": USER_AGENT},
            timeout=20.0,
            follow_redirects=True,
        )
        resp.raise_for_status()
        body = resp.text

    match = _BITSTREAM_PDF_RE.search(body)
    if not match:
        return None
    return str(urljoin(handle_url, str(match.group(1))))


def sync_indiacode_catalog(
    session: Session,
    *,
    act_slugs: list[str] | None = None,
    indexer: IncrementalIndexer | None = None,
    force: bool = False,
) -> dict[str, int]:
    """Fetch and incrementally index selected Central Acts from India Code."""
    active_indexer = indexer or IncrementalIndexer()
    active_indexer.sync_sources(session)
    fetcher = PoliteHttpFetcher(source_id="indiacode", min_delay_seconds=2.0)

    selected = (
        [spec for spec in CENTRAL_ACTS_CATALOG if spec.slug in set(act_slugs)]
        if act_slugs
        else list(CENTRAL_ACTS_CATALOG)
    )
    stats = {"attempted": 0, "inserted": 0, "updated": 0, "skipped": 0, "failed": 0}

    for spec in selected:
        stats["attempted"] += 1
        try:
            if not fetcher.can_fetch(spec.handle_url):
                stats["failed"] += 1
                continue
            pdf_url = resolve_indiacode_pdf_url(spec.handle_url)
            if not pdf_url:
                stats["failed"] += 1
                continue
            pdf_path = fetcher.fetch_bytes(pdf_url, f"{spec.slug}_{spec.year}.pdf", force=force)
            res = ingest_statute_pdf(
                session,
                pdf_path=pdf_path,
                external_id=f"indiacode-{spec.slug}-{spec.year}",
                act=spec.act,
                act_short=spec.act_short,
                year=spec.year,
                jurisdiction="Central",
                source_url=spec.handle_url,
                indexer=active_indexer,
                force=force,
            )
            if res.status in stats:
                stats[res.status] += 1
        except Exception:
            stats["failed"] += 1

    update_source_last_fetched("indiacode")
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description="Bulk sync major Central Acts from India Code.")
    parser.add_argument(
        "--acts",
        nargs="*",
        default=None,
        help="Optional list of Act slugs (e.g. bns bnss contract dpdp). Defaults to all catalog acts.",
    )
    parser.add_argument("--force", action="store_true", help="Force re-download and re-index")
    args = parser.parse_args()

    init_db(get_settings().database_url)
    with get_session() as session:
        summary = sync_indiacode_catalog(session, act_slugs=args.acts, force=args.force)
    print(f"India Code catalog sync complete: {summary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
