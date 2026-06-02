"""Real NPL/paper source layer for patent intelligence.

The implementation uses public metadata APIs and keeps credentials optional:
- Semantic Scholar Academic Graph paper search.
- Crossref works search.
- Google Scholar is exposed only as a manual review link because it has no
  official public search API suitable for direct backend calls here.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

import httpx
from dotenv import load_dotenv

from patent_search import redact_secret


ROOT = Path(__file__).resolve().parent.parent


def reload_provider_config() -> None:
    """Reload paper/NPL provider settings from local environment files."""

    global SEMANTIC_SCHOLAR_API_KEY, SEMANTIC_SCHOLAR_BASE_URL
    global CROSSREF_BASE_URL, CROSSREF_MAILTO, ENABLE_GOOGLE_SCHOLAR_REVIEW_LINKS

    load_dotenv(ROOT / ".env.local", override=True)
    load_dotenv(ROOT / ".env", override=False)
    load_dotenv(ROOT / ".env.example", override=False)

    SEMANTIC_SCHOLAR_API_KEY = os.getenv("SEMANTIC_SCHOLAR_API_KEY", "")
    SEMANTIC_SCHOLAR_BASE_URL = (os.getenv("SEMANTIC_SCHOLAR_BASE_URL") or "https://api.semanticscholar.org").rstrip("/")
    CROSSREF_BASE_URL = (os.getenv("CROSSREF_BASE_URL") or "https://api.crossref.org").rstrip("/")
    CROSSREF_MAILTO = os.getenv("CROSSREF_MAILTO", "")
    ENABLE_GOOGLE_SCHOLAR_REVIEW_LINKS = os.getenv("ENABLE_GOOGLE_SCHOLAR_REVIEW_LINKS", "1") == "1"


reload_provider_config()


def get_paper_source_status() -> dict[str, Any]:
    return {
        "providers": [
            {
                "id": "semantic_scholar",
                "name": "Semantic Scholar",
                "configured": True,
                "has_api_key": bool(SEMANTIC_SCHOLAR_API_KEY),
                "verification_status": "verified_metadata",
                "note": "Public paper metadata search; API key is optional but improves rate limits.",
            },
            {
                "id": "crossref",
                "name": "Crossref",
                "configured": True,
                "has_api_key": False,
                "verification_status": "verified_metadata",
                "note": "Public DOI metadata search. Set CROSSREF_MAILTO for polite pool requests.",
            },
            {
                "id": "google_scholar_review",
                "name": "Google Scholar review link",
                "configured": ENABLE_GOOGLE_SCHOLAR_REVIEW_LINKS,
                "has_api_key": False,
                "verification_status": "review_link",
                "note": "Manual review link only; no unofficial scraping is performed.",
            },
        ],
        "redaction": "secrets are never returned by this endpoint",
    }


async def search_papers_real(keywords: list[str], limit: int = 6) -> list[dict[str, Any]]:
    cleaned = _clean_keywords(keywords)
    if not cleaned:
        return []

    query = " ".join(cleaned[:8])
    results: list[dict[str, Any]] = []

    try:
        results.extend(await _search_semantic_scholar(query, limit))
    except Exception as exc:
        results.append(_paper_error_record("semantic_scholar", "Semantic Scholar", query, exc))

    fetched_count = len([item for item in results if item.get("retrieval_status") == "fetched"])
    if fetched_count < limit:
        try:
            results.extend(await _search_crossref(query, limit - fetched_count))
        except Exception as exc:
            results.append(_paper_error_record("crossref", "Crossref", query, exc))

    papers = [item for item in results if item.get("retrieval_status") == "fetched"]
    papers = _dedupe_papers(papers)
    papers = _rank_papers(papers, cleaned)
    if papers:
        return papers[:limit]

    return _google_scholar_review_links(query) if ENABLE_GOOGLE_SCHOLAR_REVIEW_LINKS else []


async def _search_semantic_scholar(query: str, limit: int) -> list[dict[str, Any]]:
    headers: dict[str, str] = {"Accept": "application/json"}
    if SEMANTIC_SCHOLAR_API_KEY:
        headers["x-api-key"] = SEMANTIC_SCHOLAR_API_KEY
    params = {
        "query": query,
        "limit": max(1, min(int(limit), 20)),
        "fields": "title,authors,year,venue,url,abstract,citationCount,externalIds",
    }
    async with httpx.AsyncClient(timeout=12) as client:
        response = await client.get(
            f"{SEMANTIC_SCHOLAR_BASE_URL}/graph/v1/paper/search",
            params=params,
            headers=headers,
        )
    if response.status_code >= 400:
        raise RuntimeError(f"Semantic Scholar HTTP {response.status_code}: {redact_secret(response.text[:240])}")
    data = response.json()
    rows = data.get("data") or []
    return [_normalize_semantic_scholar(row) for row in rows if isinstance(row, dict)]


async def _search_crossref(query: str, limit: int) -> list[dict[str, Any]]:
    params = {
        "query.bibliographic": query,
        "rows": max(1, min(int(limit), 20)),
        "select": "DOI,title,author,published-print,published-online,issued,container-title,abstract,URL,is-referenced-by-count",
    }
    headers = {"Accept": "application/json"}
    if CROSSREF_MAILTO:
        headers["User-Agent"] = f"patent-intelligence-demo (mailto:{CROSSREF_MAILTO})"
    async with httpx.AsyncClient(timeout=12) as client:
        response = await client.get(f"{CROSSREF_BASE_URL}/v1/works", params=params, headers=headers)
    if response.status_code >= 400:
        raise RuntimeError(f"Crossref HTTP {response.status_code}: {redact_secret(response.text[:240])}")
    data = response.json()
    rows = ((data.get("message") or {}).get("items") or [])
    return [_normalize_crossref(row) for row in rows if isinstance(row, dict)]


def _normalize_semantic_scholar(row: dict[str, Any]) -> dict[str, Any]:
    external = row.get("externalIds") or {}
    doi = external.get("DOI") or ""
    title = row.get("title") or "Untitled paper"
    url = row.get("url") or (f"https://doi.org/{doi}" if doi else google_scholar_url(title))
    return {
        "title": title,
        "authors": [item.get("name", "") for item in row.get("authors", []) if isinstance(item, dict)],
        "year": row.get("year") or "",
        "venue": row.get("venue") or "",
        "doi": doi,
        "url": url,
        "abstract": row.get("abstract") or "",
        "citation_count": row.get("citationCount") or 0,
        "retrieval_status": "fetched",
        "verification_status": "verified",
        "source_id": "semantic_scholar",
        "source_name": "Semantic Scholar",
        "source_url": url,
        "google_scholar_url": google_scholar_url(title),
        "verification_note": "Paper metadata fetched from Semantic Scholar; read the paper before technical or legal conclusions.",
    }


def _normalize_crossref(row: dict[str, Any]) -> dict[str, Any]:
    title = _first(row.get("title")) or "Untitled paper"
    doi = row.get("DOI") or ""
    year = _issued_year(row)
    authors = []
    for author in row.get("author") or []:
        if not isinstance(author, dict):
            continue
        name = " ".join(part for part in [author.get("given"), author.get("family")] if part)
        if name:
            authors.append(name)
    url = row.get("URL") or (f"https://doi.org/{doi}" if doi else google_scholar_url(title))
    return {
        "title": title,
        "authors": authors,
        "year": year,
        "venue": _first(row.get("container-title")) or "",
        "doi": doi,
        "url": url,
        "abstract": _strip_tags(row.get("abstract") or ""),
        "citation_count": row.get("is-referenced-by-count") or 0,
        "retrieval_status": "fetched",
        "verification_status": "verified",
        "source_id": "crossref",
        "source_name": "Crossref",
        "source_url": url,
        "google_scholar_url": google_scholar_url(title),
        "verification_note": "DOI metadata fetched from Crossref; read the paper before technical or legal conclusions.",
    }


def _paper_error_record(source_id: str, source_name: str, query: str, exc: Exception) -> dict[str, Any]:
    return {
        "title": f"{source_name} search error",
        "authors": [],
        "year": "",
        "venue": "",
        "doi": "",
        "url": google_scholar_url(query),
        "abstract": "",
        "citation_count": 0,
        "retrieval_status": "failed",
        "verification_status": "review_link",
        "source_id": source_id,
        "source_name": source_name,
        "source_url": google_scholar_url(query),
        "google_scholar_url": google_scholar_url(query),
        "verification_note": redact_secret(str(exc)),
    }


def _google_scholar_review_links(query: str) -> list[dict[str, Any]]:
    url = google_scholar_url(query)
    return [
        {
            "title": f"Google Scholar manual review: {query}",
            "authors": [],
            "year": "",
            "venue": "",
            "doi": "",
            "url": url,
            "abstract": "Manual review link only. This is not a fetched paper record.",
            "citation_count": 0,
            "retrieval_status": "review_link",
            "verification_status": "review_link",
            "source_id": "google_scholar_review",
            "source_name": "Google Scholar review link",
            "source_url": url,
            "google_scholar_url": url,
            "verification_note": "Open and verify manually; no Google Scholar scraping was performed.",
        }
    ]


def paper_source_summary(papers: list[dict[str, Any]]) -> dict[str, Any]:
    counts: dict[str, Any] = {
        "total": len(papers),
        "fetched": 0,
        "failed": 0,
        "verified": 0,
        "review_link": 0,
        "providers": {},
    }
    for paper in papers:
        retrieval = paper.get("retrieval_status") or "unknown"
        verification = paper.get("verification_status") or "candidate"
        if retrieval in counts:
            counts[retrieval] += 1
        if verification in counts:
            counts[verification] += 1
        source_id = paper.get("source_id") or "unknown"
        counts["providers"][source_id] = counts["providers"].get(source_id, 0) + 1
    return counts


def google_scholar_url(query: str) -> str:
    return f"https://scholar.google.com/scholar?q={quote_plus(query)}"


def _clean_keywords(keywords: list[str]) -> list[str]:
    cleaned = []
    for keyword in keywords or []:
        value = str(keyword).strip()
        if value and value not in cleaned:
            cleaned.append(value)
    return cleaned[:12]


def _dedupe_papers(papers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen = set()
    out = []
    for paper in papers:
        key = (paper.get("doi") or paper.get("title") or "").lower()
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(paper)
    return out


def _rank_papers(papers: list[dict[str, Any]], keywords: list[str]) -> list[dict[str, Any]]:
    for paper in papers:
        haystack = f"{paper.get('title', '')} {paper.get('abstract', '')}".lower()
        score = 0.0
        for keyword in keywords:
            if keyword.lower() in haystack:
                score += 0.18
        score += min(float(paper.get("citation_count") or 0) / 1000.0, 0.25)
        if paper.get("doi"):
            score += 0.1
        paper["relevance_score"] = round(min(score, 1.0), 3)
    return sorted(papers, key=lambda item: item.get("relevance_score", 0), reverse=True)


def _first(value: Any) -> str:
    if isinstance(value, list) and value:
        return str(value[0])
    if isinstance(value, str):
        return value
    return ""


def _issued_year(row: dict[str, Any]) -> str:
    for key in ("published-print", "published-online", "issued"):
        date_parts = ((row.get(key) or {}).get("date-parts") or [])
        if date_parts and date_parts[0]:
            return str(date_parts[0][0])
    return ""


def _strip_tags(value: str) -> str:
    out = []
    in_tag = False
    for char in value:
        if char == "<":
            in_tag = True
            continue
        if char == ">":
            in_tag = False
            continue
        if not in_tag:
            out.append(char)
    return " ".join("".join(out).split())
