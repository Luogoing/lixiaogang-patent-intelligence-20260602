"""
Patent search provider layer.

The module keeps real API credentials outside source code. It supports:
- Zhihuiya / PatSnap REST-compatible endpoints.
- Lens patent API.
- Transparent demo/review records when real providers are unavailable.

Every returned patent carries retrieval and verification metadata so UI/report
code can avoid presenting generated records as real prior art.
"""

from __future__ import annotations

import asyncio
import csv
import hashlib
import io
import os
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus, urlsplit, urlunsplit, parse_qsl, urlencode

import httpx
from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parent.parent

SECRET_QUERY_KEYS = {"apikey", "api_key", "key", "token", "access_token", "authorization"}
SECRET_RE = re.compile(r"\b(?:sk[-_][A-Za-z0-9._-]+|[A-Za-z0-9_-]{32,})\b")


def reload_provider_config() -> None:
    """Reload provider credentials from local environment files."""

    global LENS_API_TOKEN, LENS_BASE_URL
    global PATSNAP_API_KEY, PATSNAP_ACCESS_TOKEN, PATSNAP_BASE_URL
    global PATSNAP_SEARCH_PATH, PATSNAP_COUNT_PATH, PATSNAP_API_URL
    global PATSNAP_API_URLS, PATSNAP_AUTH_IN_QUERY

    load_dotenv(ROOT / ".env.local", override=True)
    load_dotenv(ROOT / ".env", override=False)
    load_dotenv(ROOT / ".env.example", override=False)

    LENS_API_TOKEN = os.getenv("LENS_API_TOKEN") or os.getenv("LENS_API_KEY") or ""
    LENS_BASE_URL = (os.getenv("LENS_BASE_URL") or "https://api.lens.org").rstrip("/")

    PATSNAP_API_KEY = os.getenv("PATSNAP_API_KEY") or os.getenv("ZHIHUIYA_API_KEY") or ""
    PATSNAP_ACCESS_TOKEN = os.getenv("PATSNAP_ACCESS_TOKEN") or os.getenv("ZHIHUIYA_ACCESS_TOKEN") or PATSNAP_API_KEY
    PATSNAP_BASE_URL = (os.getenv("PATSNAP_BASE_URL") or "https://connect.patsnap.com").rstrip("/")
    PATSNAP_SEARCH_PATH = os.getenv("PATSNAP_SEARCH_PATH") or "/search/patent/query-search-patent"
    PATSNAP_COUNT_PATH = os.getenv("PATSNAP_COUNT_PATH") or "/search/patent/query-search-count"
    PATSNAP_API_URL = os.getenv("PATSNAP_API_URL") or ""
    PATSNAP_API_URLS = os.getenv("PATSNAP_API_URLS") or ""
    PATSNAP_AUTH_IN_QUERY = os.getenv("PATSNAP_AUTH_IN_QUERY", "0") == "1"


reload_provider_config()
GOOGLE_PATENTS_CACHE: dict[str, list[dict[str, Any]]] = {}


def get_source_status() -> dict[str, Any]:
    """Return public, redacted provider configuration status."""

    patsnap_urls = _patsnap_candidate_urls()
    return {
        "providers": [
            {
                "id": "patsnap",
                "name": "Zhihuiya / PatSnap",
                "configured": bool(PATSNAP_ACCESS_TOKEN and patsnap_urls),
                "has_api_key": bool(PATSNAP_ACCESS_TOKEN),
                "endpoint_count": len(patsnap_urls),
                "verification_status": "verified_metadata",
                "note": "Uses local env only; returned metadata still needs manual claim/legal-status review.",
            },
            {
                "id": "lens",
                "name": "The Lens",
                "configured": bool(LENS_API_TOKEN),
                "has_api_key": bool(LENS_API_TOKEN),
                "endpoint_count": 1,
                "verification_status": "verified_metadata",
                "note": "Uses local env only; returned metadata still needs manual claim/legal-status review.",
            },
            {
                "id": "google_patents",
                "name": "Google Patents",
                "configured": True,
                "has_api_key": False,
                "endpoint_count": 1,
                "verification_status": "verified_metadata",
                "note": "Public patent metadata search; returned records still need manual claim/legal-status review.",
            },
        ],
        "redaction": "secrets are never returned by this endpoint",
    }


async def search_patents_real(keywords: list[str], limit: int = 10) -> list[dict[str, Any]]:
    """Search configured real patent providers and return normalized records."""

    cleaned = _clean_keywords(keywords)
    if not cleaned:
        return []

    provider_results: list[dict[str, Any]] = []

    google_attempted = False
    if _google_patents_query(cleaned):
        google_attempted = True
        try:
            provider_results.extend(await asyncio.wait_for(search_google_patents(cleaned, limit=limit), timeout=16))
        except Exception as exc:
            provider_results.append(_provider_error_record("google_patents", "Google Patents", cleaned, exc))

    if LENS_API_TOKEN:
        try:
            provider_results.extend(await asyncio.wait_for(search_lens(cleaned, limit=limit), timeout=10))
        except Exception as exc:
            provider_results.append(_provider_error_record("lens", "The Lens", cleaned, exc))

    if len(_evidence_items(provider_results)) < limit and not google_attempted:
        try:
            provider_results.extend(await asyncio.wait_for(search_google_patents(cleaned, limit=limit), timeout=12))
        except Exception as exc:
            provider_results.append(_provider_error_record("google_patents", "Google Patents", cleaned, exc))

    if not _evidence_items(provider_results) and PATSNAP_ACCESS_TOKEN:
        try:
            provider_results.extend(await asyncio.wait_for(search_patsnap(cleaned, limit=limit), timeout=7))
        except Exception as exc:
            provider_results.append(_provider_error_record("patsnap", "Zhihuiya / PatSnap", cleaned, exc))

    patents = [item for item in provider_results if item.get("retrieval_status") == "fetched"]
    patents = _dedupe_patents(patents)
    patents = rank_patents(patents, cleaned)
    return patents[:limit]


async def search_patsnap(keywords: list[str], limit: int = 10) -> list[dict[str, Any]]:
    query_text = _build_patsnap_query(keywords)
    payload = {
        "query_text": query_text,
        "limit": max(1, min(int(limit), 50)),
        "offset": 0,
        "stemming": True,
        "sort": [{"field": "SCORE", "order": "DESC"}],
    }

    results: list[dict[str, Any]] = []
    for url in _patsnap_candidate_urls():
        data = await _post_patsnap(url, payload)
        rows = _walk_lists(data.get("data", data))
        if rows:
            for row in rows[:limit]:
                results.append(_normalize_patsnap_row(row, query_text))
            break

    return results[:limit]


async def _post_patsnap(url: str, payload: dict[str, Any]) -> dict[str, Any]:
    target = _with_query_key(url, PATSNAP_ACCESS_TOKEN) if PATSNAP_AUTH_IN_QUERY else url
    headers = {
        "Authorization": f"Bearer {PATSNAP_ACCESS_TOKEN}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    async with httpx.AsyncClient(timeout=6) as client:
        response = await client.post(target, headers=headers, json=payload)
    if response.status_code >= 400:
        raise RuntimeError(f"PatSnap HTTP {response.status_code}: {redact_secret(response.text[:240])}")
    data = response.json()
    if isinstance(data, dict) and data.get("status") is False and data.get("error_code") not in (0, "0", None):
        raise RuntimeError(f"PatSnap error {data.get('error_code')}: {redact_secret(str(data.get('error_msg')))}")
    return data


async def search_lens(keywords: list[str], limit: int = 10) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for query_text in _lens_query_plan(keywords)[:3]:
        rows = await _lens_query(query_text, limit)
        if rows:
            results.extend(rows)
            break
    return results[:limit]


async def search_google_patents(keywords: list[str], limit: int = 10) -> list[dict[str, Any]]:
    query = _google_patents_query(keywords)
    if not query:
        return []
    cache_key = query.lower()
    if cache_key in GOOGLE_PATENTS_CACHE:
        return [dict(item) for item in GOOGLE_PATENTS_CACHE[cache_key][:limit]]
    params = quote_plus(f'q="{query}"')
    url = f"https://patents.google.com/xhr/query?url={params}&exp=&download=true"
    headers = {
        "Accept": "text/csv,text/plain,*/*",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/125 Safari/537.36",
    }
    async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
        response = await client.get(url, headers=headers)
        if response.status_code == 503:
            await asyncio.sleep(1.5)
            response = await client.get(url, headers=headers)
    if response.status_code >= 400:
        raise RuntimeError(f"Google Patents HTTP {response.status_code}: {redact_secret(response.text[:240])}")
    results = _parse_google_patents_csv(response.text, query, limit)
    GOOGLE_PATENTS_CACHE[cache_key] = [dict(item) for item in results]
    return results


def _google_patents_query(keywords: list[str]) -> str:
    priority = [
        "retrieval augmented generation",
        "rag",
        "patent intelligence",
        "evidence traceability",
        "multi-agent",
        "ai agent",
    ]
    cleaned = _clean_keywords(keywords)
    lowered = {item.lower(): item for item in cleaned}
    for item in priority:
        if item in lowered:
            return lowered[item]

    preferred = []
    for item in cleaned:
        lower = item.lower()
        if " " in item or "-" in item:
            preferred.append(item)
    if preferred:
        return preferred[0]
    cleaned = [item for item in _clean_keywords(keywords) if item.lower() not in {"agent", "multi", "analysis", "system", "method"}]
    return " ".join(cleaned[:3])


def _parse_google_patents_csv(text: str, query: str, limit: int) -> list[dict[str, Any]]:
    lines = [line for line in (text or "").splitlines() if line and not line.startswith("search URL:")]
    if not lines:
        return []
    reader = csv.DictReader(io.StringIO("\n".join(lines)))
    results = []
    for row in reader:
        number = row.get("id") or ""
        title = row.get("title") or ""
        link = row.get("result link") or google_patents_url(number or title or query)
        if not number and not title:
            continue
        results.append({
            "publication_number": number.replace("-", ""),
            "title": title or "Untitled Google Patents record",
            "applicant": row.get("assignee") or "",
            "inventor": row.get("inventor/author") or "",
            "publication_date": row.get("publication date") or "",
            "abstract": title,
            "url": link,
            "country": number[:2].replace("-", "") if number else "",
            "raw_provider": "google_patents",
            "retrieval_status": "fetched",
            "verification_status": "verified",
            "source_id": "google_patents",
            "source_name": "Google Patents",
            "source_url": link,
            "verification_note": "Google Patents metadata fetched from public result export; manually review claims/legal status before legal conclusions.",
        })
        if len(results) >= limit:
            break
    return results


async def _lens_query(query_text: str, limit: int) -> list[dict[str, Any]]:
    lens_query = {
        "query": {"query_string": {"query": query_text}},
        "size": min(max(1, limit * 2), 50),
        "sort": [{"date_published": "desc"}],
    }

    async with httpx.AsyncClient(timeout=6) as client:
        response = await client.post(
            f"{LENS_BASE_URL}/patent/search",
            json=lens_query,
            headers={
                "Authorization": f"Bearer {LENS_API_TOKEN}",
                "Content-Type": "application/json",
            },
        )
    if response.status_code >= 400:
        raise RuntimeError(f"Lens HTTP {response.status_code}: {redact_secret(response.text[:240])}")

    data = response.json()
    hits = data.get("data") or []
    results = [_normalize_lens_row(row, query_text) for row in hits if isinstance(row, dict)]
    return results


def generate_structured_patents(keywords: list[str], limit: int = 10) -> list[dict[str, Any]]:
    """Generate clearly-labeled manual review leads for UI continuity only."""

    cleaned = _clean_keywords(keywords)
    topic = " ".join(cleaned[:4]) if cleaned else "technology"
    patents: list[dict[str, Any]] = []
    for idx in range(max(1, limit)):
        seed = f"{topic}:{idx}"
        number = "DEMO-" + hashlib.sha1(seed.encode("utf-8")).hexdigest()[:10].upper()
        patents.append(
            {
                "publication_number": number,
                "title": f"人工复核线索：{topic}",
                "applicant": "Manual review required",
                "inventor": "Manual review required",
                "publication_date": "",
                "abstract": (
                    "This generated lead is only a review entry used when configured patent APIs "
                    "return no fetched records. It must not be cited as prior art."
                ),
                "url": google_patents_url(" ".join(cleaned)),
                "country": "",
                "relevance_score": 0.0,
                "similarity": "Manual review lead, not evidence.",
                "difference": "Open the review URL and replace with verified/candidate records.",
                "retrieval_status": "generated",
                "verification_status": "demo",
                "source_id": "demo_review_lead",
                "source_name": "人工复核线索",
                "source_url": google_patents_url(" ".join(cleaned)),
                "verification_note": "Generated lead only; not a patent record.",
            }
        )
    return patents


def rank_patents(patents: list[dict[str, Any]], keywords: list[str]) -> list[dict[str, Any]]:
    if not patents:
        return []

    cleaned = _clean_keywords(keywords)
    for patent in patents:
        score = 0.0
        title = str(patent.get("title") or "").lower()
        abstract = str(patent.get("abstract") or "").lower()
        number = str(patent.get("publication_number") or "")
        for kw in cleaned:
            kw_lower = kw.lower()
            if kw_lower in title:
                score += 0.35
            if kw_lower in abstract:
                score += 0.15
            if kw_lower in number.lower():
                score += 0.1
        if patent.get("retrieval_status") == "fetched":
            score += 0.25
        if patent.get("verification_status") == "verified":
            score += 0.15
        if patent.get("abstract"):
            score += 0.08
        if patent.get("publication_number"):
            score += 0.07
        patent["relevance_score"] = min(round(score, 3), 1.0)
    return sorted(patents, key=lambda item: item.get("relevance_score", 0), reverse=True)


def source_summary(patents: list[dict[str, Any]]) -> dict[str, Any]:
    counts = {
        "total": len(patents),
        "fetched": 0,
        "generated": 0,
        "verified": 0,
        "candidate": 0,
        "demo": 0,
        "review_link": 0,
    }
    providers: dict[str, int] = {}
    for patent in patents:
        retrieval = patent.get("retrieval_status") or "unknown"
        verification = patent.get("verification_status") or "candidate"
        if retrieval in counts:
            counts[retrieval] += 1
        if verification in counts:
            counts[verification] += 1
        source_id = patent.get("source_id") or "unknown"
        providers[source_id] = providers.get(source_id, 0) + 1
    counts["providers"] = providers
    return counts


def google_patents_url(query_text: str) -> str:
    return f"https://patents.google.com/?q={quote_plus(query_text)}"


def generate_analysis_for_patent(patent: dict[str, Any], query: str) -> dict[str, str]:
    title = patent.get("title") or ""
    verification = patent.get("verification_status") or "candidate"
    return {
        "technical_field": f"Related to {query}; title: {title[:80]}",
        "key_features": "Read claims manually before novelty or infringement conclusions.",
        "application_scenario": "Use as an initial screening lead only.",
        "risk_level": "Needs review" if verification != "verified" else "Metadata verified, claims still need review",
    }


def redact_secret(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: redact_secret(item) for key, item in value.items()}
    if isinstance(value, list):
        return [redact_secret(item) for item in value]
    if not isinstance(value, str):
        return value
    redacted = SECRET_RE.sub("[redacted]", value)
    for secret in (PATSNAP_API_KEY, PATSNAP_ACCESS_TOKEN, LENS_API_TOKEN):
        if secret:
            redacted = redacted.replace(secret, "[redacted]")
    return _redact_url_query(redacted)


def _redact_url_query(value: str) -> str:
    try:
        parts = urlsplit(value)
    except ValueError:
        return value
    if not parts.scheme or not parts.netloc:
        return value
    query = []
    for key, item in parse_qsl(parts.query, keep_blank_values=True):
        query.append((key, "[redacted]" if key.lower() in SECRET_QUERY_KEYS else item))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


def _clean_keywords(keywords: list[str]) -> list[str]:
    cleaned = []
    for keyword in keywords or []:
        item = re.sub(r"\s+", " ", str(keyword).strip())
        if 2 <= len(item) <= 80 and item not in cleaned:
            cleaned.append(item)
    return cleaned[:20]


def _patsnap_candidate_urls() -> list[str]:
    urls: list[str] = []
    if PATSNAP_API_URL:
        urls.append(PATSNAP_API_URL)
    for item in PATSNAP_API_URLS.split(","):
        item = item.strip()
        if item:
            urls.append(item)
    if not urls and PATSNAP_BASE_URL:
        urls.append(f"{PATSNAP_BASE_URL}/{PATSNAP_SEARCH_PATH.lstrip('/')}")
    return list(dict.fromkeys(urls))


def _with_query_key(url: str, api_key: str) -> str:
    parts = urlsplit(url)
    query = parse_qsl(parts.query, keep_blank_values=True)
    if not any(key.lower() in SECRET_QUERY_KEYS for key, _ in query):
        query.append(("apikey", api_key))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


def _build_patsnap_query(keywords: list[str]) -> str:
    core = _clean_keywords(keywords)[:8]
    if not core:
        return "TACD: patent"
    if len(core) == 1:
        return f'TACD: "{core[0]}"'
    strong_phrases = [item for item in core if " " in item or "-" in item or item.upper() == item][:4]
    if strong_phrases:
        return " OR ".join(f'TACD: "{item}"' for item in strong_phrases)
    return " OR ".join(f'TACD: "{item}"' for item in core[:5])


def _lens_query_plan(keywords: list[str]) -> list[str]:
    core = _clean_keywords(keywords)
    chinese = [item for item in core if not item.isascii()]
    english = [item for item in core if item.isascii()]
    plan: list[str] = []
    if chinese:
        plan.append(" AND ".join(f'"{item}"' for item in chinese[:3]))
        if len(chinese) > 1:
            plan.append(" OR ".join(f'"{item}"' for item in chinese[:5]))
    if chinese and english:
        plan.append(" AND ".join(f'"{item}"' for item in (chinese[:2] + english[:2])))
    if english:
        strong = [item for item in english if " " in item or "-" in item or item.upper() == item][:6]
        if strong:
            plan.append(" OR ".join(f'"{item}"' for item in strong[:6]))
        plan.append(" AND ".join(f'"{item}"' for item in english[:2]))
        plan.append(" ".join(english[:5]))
    if not plan and core:
        plan.append(" ".join(core[:5]))
    return list(dict.fromkeys(item for item in plan if item.strip()))


def _walk_lists(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    if isinstance(value, dict):
        for key in ("results", "patents", "items", "list", "docs", "records", "data"):
            found = _walk_lists(value.get(key))
            if found:
                return found
    return []


def _first_present(data: dict[str, Any], keys: tuple[str, ...]) -> Any:
    for key in keys:
        if key in data and data[key] not in (None, ""):
            return data[key]
    return ""


def _normalize_patsnap_row(row: dict[str, Any], query_text: str) -> dict[str, Any]:
    number = _first_present(row, ("publication_number", "patent_number", "PN", "pn", "publicationNo", "apno"))
    title = _first_present(row, ("title", "TTL", "ttl", "patent_title", "name", "inventionTitle"))
    abstract = _first_present(row, ("abstract", "ABST", "abst", "patent_abstract", "description"))
    patent_id = _first_present(row, ("patent_id", "PATENT_ID", "id", "pid", "doc_id"))
    url = _first_present(row, ("url", "patent_url", "link"))
    if not url:
        url = google_patents_url(str(number or title or query_text))
    return {
        "publication_number": str(number or patent_id or ""),
        "title": str(title or "Untitled PatSnap patent record"),
        "applicant": _stringify_party(_first_present(row, ("applicant", "applicants", "AN", "assignee", "assignees"))),
        "inventor": _stringify_party(_first_present(row, ("inventor", "inventors", "IN"))),
        "publication_date": str(_first_present(row, ("publication_date", "PBD", "date_published", "pub_date"))),
        "abstract": str(abstract or ""),
        "url": str(url),
        "country": str(_first_present(row, ("country", "jurisdiction", "authority"))),
        "raw_provider": "patsnap",
        "retrieval_status": "fetched",
        "verification_status": "verified",
        "source_id": "patsnap",
        "source_name": "Zhihuiya / PatSnap",
        "source_url": str(url),
        "verification_note": "Structured API metadata fetched; manually review claims/legal status before legal conclusions.",
    }


def _normalize_lens_row(row: dict[str, Any], query_text: str) -> dict[str, Any]:
    juris = row.get("jurisdiction", "")
    doc_num = row.get("doc_number", "")
    kind = row.get("kind", "")
    pub_number = f"{juris}{doc_num}{kind}" if juris or doc_num else row.get("lens_id", "")
    biblio = row.get("biblio") or {}
    title = _extract_localized_text(biblio.get("invention_title") or row.get("title") or [])
    abstract = _extract_localized_text(row.get("abstract") or [])
    parties = biblio.get("parties") or {}
    url_id = row.get("lens_id") or pub_number or quote_plus(query_text)
    return {
        "publication_number": pub_number,
        "title": title or "Untitled Lens patent record",
        "applicant": _extract_party(parties.get("applicants") or []),
        "inventor": _extract_party(parties.get("inventors") or []),
        "publication_date": str(row.get("date_published") or row.get("publication_date") or ""),
        "abstract": abstract,
        "url": f"https://www.lens.org/lens/patent/{url_id}",
        "country": str(juris or ""),
        "lens_id": str(row.get("lens_id") or ""),
        "legal_status": (row.get("legal_status") or {}).get("patent_status", ""),
        "raw_provider": "lens",
        "retrieval_status": "fetched",
        "verification_status": "verified",
        "source_id": "lens",
        "source_name": "The Lens",
        "source_url": f"https://www.lens.org/lens/patent/{url_id}",
        "verification_note": "Lens API metadata fetched; manually review claims/legal status before legal conclusions.",
    }


def _extract_localized_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if not isinstance(value, list):
        return ""
    fallback = ""
    for item in value:
        if isinstance(item, dict):
            text = str(item.get("text") or item.get("value") or "")
            if item.get("lang") == "en" and text:
                return text
            if text and not fallback:
                fallback = text
    return fallback


def _extract_party(value: Any) -> str:
    if not isinstance(value, list):
        return _stringify_party(value)
    names = []
    for item in value[:3]:
        if isinstance(item, dict):
            extracted = item.get("extracted_name") or item.get("name") or item.get("value") or ""
            names.append(_stringify_party(extracted))
        else:
            names.append(_stringify_party(item))
    return ", ".join(item for item in names if item)


def _stringify_party(value: Any) -> str:
    if isinstance(value, dict):
        return str(value.get("value") or value.get("name") or value.get("text") or "")
    if isinstance(value, list):
        return ", ".join(_stringify_party(item) for item in value[:3] if item)
    return str(value or "")


def _dedupe_patents(patents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    deduped: list[dict[str, Any]] = []
    for patent in patents:
        key = (
            patent.get("publication_number")
            or patent.get("lens_id")
            or f"{patent.get('source_id')}:{patent.get('title')}"
        )
        key = str(key).strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        deduped.append(patent)
    return deduped


def _evidence_items(patents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        item
        for item in patents
        if item.get("retrieval_status") == "fetched"
        and item.get("verification_status") in {"verified", "candidate"}
    ]


def _provider_error_record(source_id: str, source_name: str, keywords: list[str], exc: Exception) -> dict[str, Any]:
    return {
        "publication_number": "",
        "title": f"{source_name} search unavailable",
        "applicant": "",
        "inventor": "",
        "publication_date": "",
        "abstract": redact_secret(str(exc)),
        "url": google_patents_url(" ".join(keywords)),
        "country": "",
        "retrieval_status": "error",
        "verification_status": "review_link",
        "source_id": source_id,
        "source_name": source_name,
        "source_url": google_patents_url(" ".join(keywords)),
        "verification_note": "Provider failed; open review URL for manual search.",
    }
