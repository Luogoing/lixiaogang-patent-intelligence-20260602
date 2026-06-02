import uuid
import json
import httpx
import os
import asyncio
import re
from datetime import datetime
from typing import Any
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv, set_key, unset_key
from pydantic import BaseModel
from patent_search import (
    generate_structured_patents,
    get_source_status,
    reload_provider_config as reload_patent_provider_config,
    search_patents_real,
    rank_patents,
    source_summary,
)
from paper_search import (
    get_paper_source_status,
    paper_source_summary,
    reload_provider_config as reload_paper_provider_config,
    search_papers_real,
)
from pdf_report import generate_pdf_report as generate_intelligence_pdf
from patent_analysis import PatentAnalyzer, ANALYSIS_METHODS
from patentability import evaluate_patentability

app = FastAPI(title="专利情报分析工具", description="基于Agent的专利情报工具")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(BASE_DIR, ".."))
ENV_LOCAL_PATH = os.path.join(PROJECT_ROOT, ".env.local")
load_dotenv(ENV_LOCAL_PATH, override=True)
load_dotenv(os.path.join(PROJECT_ROOT, ".env"), override=False)
load_dotenv(os.path.join(PROJECT_ROOT, ".env.example"), override=False)
STATIC_DIR = os.path.join(BASE_DIR, "..", "static")
if not os.path.isdir(STATIC_DIR):
    STATIC_DIR = os.path.join(BASE_DIR, "..", "frontend", "static")
REPORT_DIR = os.path.abspath(os.path.join(PROJECT_ROOT, "reports"))
RUN_DIR = os.path.join(REPORT_DIR, "runs")
os.makedirs(REPORT_DIR, exist_ok=True)
os.makedirs(RUN_DIR, exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
INPUT_API_TOKEN = os.getenv("INPUT_API_TOKEN", "").strip()
CONFIG_SECRET_KEYS = {
    "INPUT_API_TOKEN",
    "PATSNAP_API_KEY",
    "PATSNAP_ACCESS_TOKEN",
    "ZHIHUIYA_API_KEY",
    "ZHIHUIYA_ACCESS_TOKEN",
    "LENS_API_TOKEN",
    "LENS_API_KEY",
    "SEMANTIC_SCHOLAR_API_KEY",
}
CONFIG_PUBLIC_KEYS = {
    "PATSNAP_BASE_URL",
    "PATSNAP_SEARCH_PATH",
    "PATSNAP_COUNT_PATH",
    "PATSNAP_API_URL",
    "PATSNAP_API_URLS",
    "PATSNAP_AUTH_IN_QUERY",
    "LENS_BASE_URL",
    "SEMANTIC_SCHOLAR_BASE_URL",
    "CROSSREF_BASE_URL",
    "CROSSREF_MAILTO",
    "ENABLE_GOOGLE_SCHOLAR_REVIEW_LINKS",
}
CONFIG_ALLOWED_KEYS = CONFIG_SECRET_KEYS | CONFIG_PUBLIC_KEYS
CONFIG_BOOLEAN_KEYS = {"PATSNAP_AUTH_IN_QUERY", "ENABLE_GOOGLE_SCHOLAR_REVIEW_LINKS"}

# 服务记录存储
SERVICE_RECORDS = []
SESSION_CONVERSATIONS = {}

class ChatMessage(BaseModel):
    session_id: str
    message: str

class InputAnalyzeRequest(BaseModel):
    mode: str = "intelligence"
    query: str = ""
    disclosure_text: str = ""
    title: str = ""
    include_patents: bool = True
    include_papers: bool = True
    include_report: bool = True
    external_id: str = ""

class ConfigSaveRequest(BaseModel):
    values: dict[str, str] = {}
    clear_keys: list[str] = []

# 中文停用词
STOP_WORDS = {
    "的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都", "一", "一个",
    "上", "也", "很", "到", "说", "要", "去", "你", "会", "着", "没有", "看", "过",
    "问题", "请", "问", "一下", "什么", "这个", "那个", "怎么", "如何", "哪些",
    "有没有", "我想", "了解", "查询", "检索", "关于", "相关", "方面", "技术",
    "专利", "分析", "报告", "方面", "领域", "主要", "用于", "关注", "看看",
    "想", "知道", "有没有", "可以", "请帮", "帮我", "帮忙",
    "the", "and", "for", "with", "this", "that", "from", "have", "has", "been",
    "are", "was", "were", "been", "being", "have", "has", "had", "do", "does",
    "did", "will", "would", "could", "should", "may", "might", "shall", "can",
    "need", "must", "ought", "used", "to", "of", "in", "at", "by", "on", "an", "a"
}

def extract_keywords(text: str) -> list:
    """提取中文关键词 - 基于连续中文字符串，过滤停用词"""
    words = []
    current = ""
    for char in text:
        # 中文字符或英文字母数字
        if "\u4e00" <= char <= "\u9fff" or char.isalnum():
            current += char
        else:
            if len(current) >= 2:
                if current.lower() not in STOP_WORDS and current not in STOP_WORDS:
                    words.append(current)
            current = ""
    if len(current) >= 2 and current.lower() not in STOP_WORDS and current not in STOP_WORDS:
        words.append(current)
    
    # 如果关键词太少，保留一些较长的词
    if len(words) < 2:
        current = ""
        for char in text:
            if "\u4e00" <= char <= "\u9fff":
                current += char
            else:
                if len(current) >= 3:
                    words.append(current)
                current = ""
        if len(current) >= 3:
            words.append(current)
    
    return list(dict.fromkeys(words))[:8]  # 最多8个关键词

def needs_clarification(session_id: str, user_query: str, keywords: list) -> bool:
    """判断是否需要追问"""
    msg_count = len(SESSION_CONVERSATIONS.get(session_id, []))
    if msg_count == 0:
        return True
    # 如果关键词太少，继续追问
    if len(keywords) < 2 and msg_count < 3:
        return True
    return False

def generate_follow_up(user_query: str, keywords: list) -> str:
    """生成追问问题"""
    if not keywords:
        return "您的描述比较宽泛。能否补充：1）具体的技术应用场景？2）核心技术特征？3）关注的竞争对手或企业？"
    
    questions = []
    if len(keywords) < 3:
        questions.append(f"您提到了{'、'.join(keywords)}，能否补充具体的应用场景？")
        questions.append("您关注的核心技术特征有哪些？")
        questions.append("有没有特定的竞争对手或企业需要了解？")
    else:
        questions.append(f"根据您提到的{'、'.join(keywords[:3])}，我想了解：")
        questions.append("1）这个技术主要用于什么场景？")
        questions.append("2）您希望了解专利的哪些方面？（技术方向/竞争格局/技术空白/查新）")
        questions.append("3）有没有特定的时间范围或地区要求？")
    
    return " ".join(questions)

def generate_report(user_query, patents, keywords, session_id):
    """生成服务报告"""
    top_applicants = {}
    for p in patents:
        a = p.get("applicant", "N/A")
        top_applicants[a] = top_applicants.get(a, 0) + 1
    
    countries = {}
    for p in patents:
        c = p.get("country", p.get("publication_number", "")[:2])
        countries[c] = countries.get(c, 0) + 1
    
    report = {
        "trace_id": str(uuid.uuid4())[:8].upper(),
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "user_query": user_query,
        "keywords": keywords,
        "patent_count": len(patents),
        "top_patents": patents[:5],
        "summary": f"共检索到{len(patents)}篇相关专利。主要申请人包括：{', '.join(list(top_applicants.keys())[:3])}。主要国家/地区：{', '.join(f'{k}({v}篇)' for k, v in sorted(countries.items(), key=lambda x: -x[1])[:3])}。",
        "recommendation": "建议进一步检索相关IPC/CPC分类，并补充竞争对手的专利布局分析。对于高相关性专利，建议人工阅读全文评估。",
        "disclaimer": "本结果为创新情报初筛/辅助分析，仅供参考，不构成正式法律意见。高责任判断（侵权、授权前景等）需专家复核。"
    }
    return report

def _evidence_patents(patents: list) -> list:
    return [
        p for p in patents
        if p.get("retrieval_status") == "fetched"
        and p.get("verification_status") in {"verified", "candidate"}
    ]

def _source_aware_reply(patents: list, keywords: list) -> str:
    summary = source_summary(patents)
    fetched = summary.get("fetched", 0)
    demo = summary.get("demo", 0)
    verified = summary.get("verified", 0)
    candidate = summary.get("candidate", 0)
    if fetched:
        return (
            f"检索完成：获得 {fetched} 条可回源专利记录，其中 verified={verified}、candidate={candidate}。"
            "以下结果仅用于情报初筛，权利要求和法律状态仍需人工复核。"
        )
    if demo:
        return (
            "当前未从已配置 API 获得可回源专利记录；下面仅展示复核入口/演示线索，"
            "不能作为真实参考文献引用。请配置智慧芽/PatSnap 或 Lens 环境变量后重试。"
        )
    return "当前未获得可回源专利记录。请补充关键词，或配置智慧芽/PatSnap、Lens 环境变量后重试。"

def generate_report(user_query, patents, keywords, session_id, papers=None):
    """Generate source-aware service report."""
    papers = papers or []
    evidence = _evidence_patents(patents)
    summary = source_summary(patents)
    paper_summary = paper_source_summary(papers)
    top_applicants = {}
    for p in evidence:
        a = p.get("applicant") or "N/A"
        top_applicants[a] = top_applicants.get(a, 0) + 1

    countries = {}
    for p in evidence:
        c = p.get("country") or (p.get("publication_number", "")[:2] if p.get("publication_number") else "N/A")
        countries[c] = countries.get(c, 0) + 1

    if evidence:
        summary_text = (
            f"本次检索获得 {len(evidence)} 条可回源专利记录；"
            f"来源统计：verified={summary.get('verified', 0)}，candidate={summary.get('candidate', 0)}。"
        )
    else:
        summary_text = "本次未获得可回源专利记录；复核入口或演示线索不计入三性判断。"

    return {
        "trace_id": str(uuid.uuid4())[:8].upper(),
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "user_query": user_query,
        "keywords": keywords,
        "patent_count": len(patents),
        "evidence_patent_count": len(evidence),
        "source_summary": summary,
        "paper_source_summary": paper_summary,
        "top_patents": patents[:5],
        "top_papers": papers[:5],
        "summary": summary_text,
        "top_applicants": list(top_applicants.keys())[:5],
        "top_countries": sorted(countries.items(), key=lambda x: -x[1])[:5],
        "recommendation": (
            "建议优先复核 verified/candidate 记录的权利要求、摘要、法律状态和同族信息；"
            "demo/review_link 仅用于定位下一轮检索入口。"
        ),
        "disclaimer": (
            "本结果为创新情报初筛/辅助分析，不构成正式法律意见。"
            "高责任判断需由专利代理人或检索专家人工复核。"
        ),
    }

@app.get("/", response_class=HTMLResponse)
async def index():
    with open(os.path.join(BASE_DIR, "..", "templates", "index.html"), "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())

@app.get("/session/new")
async def new_session():
    session_id = str(uuid.uuid4())
    SESSION_CONVERSATIONS[session_id] = []
    return JSONResponse({"session_id": session_id})

@app.get("/api/health")
async def health():
    """服务健康检查和已配置数据源概览。"""
    return JSONResponse({
        "status": "ok",
        "app": "patent-intelligence",
        "source_status": get_source_status(),
        "paper_source_status": get_paper_source_status(),
    })

@app.get("/api/sources")
async def sources():
    """返回可公开展示的数据源配置状态，不返回密钥。"""
    return JSONResponse({
        "patents": get_source_status(),
        "papers": get_paper_source_status(),
    })

def _ensure_env_local() -> None:
    if not os.path.exists(ENV_LOCAL_PATH):
        with open(ENV_LOCAL_PATH, "w", encoding="utf-8") as f:
            f.write("# Local configuration. Never commit real API keys.\n")

def _bool_env(value: str) -> str:
    return "1" if str(value).strip().lower() in {"1", "true", "yes", "on"} else "0"

def _is_local_request(request: Request) -> bool:
    host = (request.client.host if request.client else "") or ""
    return host == "localhost" or host == "::1" or host.startswith("127.")

def _config_request_allowed(request: Request) -> bool:
    return _is_local_request(request) or _check_input_api_auth(request)

def reload_runtime_config() -> None:
    """Refresh in-memory env-backed settings after .env.local changes."""
    global INPUT_API_TOKEN
    load_dotenv(ENV_LOCAL_PATH, override=True)
    load_dotenv(os.path.join(PROJECT_ROOT, ".env"), override=False)
    load_dotenv(os.path.join(PROJECT_ROOT, ".env.example"), override=False)
    INPUT_API_TOKEN = os.getenv("INPUT_API_TOKEN", "").strip()
    reload_patent_provider_config()
    reload_paper_provider_config()

def _config_status_payload() -> dict[str, Any]:
    return {
        "status": "ok",
        "env_local_exists": os.path.exists(ENV_LOCAL_PATH),
        "input_api": {
            "endpoint": "/api/input/analyze",
            "run_lookup": "/api/input/runs/{trace_id}",
            "download": "/api/input/runs/{trace_id}/download",
            "token_required": bool(INPUT_API_TOKEN),
        },
        "configured_keys": {
            key: bool(os.getenv(key, "").strip())
            for key in sorted(CONFIG_ALLOWED_KEYS)
        },
        "patents": get_source_status(),
        "papers": get_paper_source_status(),
        "redaction": "secret values are never returned by this endpoint",
    }

@app.get("/api/config/status")
async def config_status(request: Request):
    if not _config_request_allowed(request):
        return JSONResponse({"error": "forbidden"}, status_code=403)
    return JSONResponse(_config_status_payload())

@app.post("/api/config/save")
async def config_save(payload: ConfigSaveRequest, request: Request):
    if not _config_request_allowed(request):
        return JSONResponse({"error": "forbidden"}, status_code=403)

    _ensure_env_local()
    saved_keys: list[str] = []
    cleared_keys: list[str] = []
    ignored_keys: list[str] = []

    for raw_key, raw_value in (payload.values or {}).items():
        key = str(raw_key).strip().upper()
        if key not in CONFIG_ALLOWED_KEYS:
            ignored_keys.append(key)
            continue
        value = "" if raw_value is None else str(raw_value).strip()
        if value == "":
            continue
        if len(value) > 4096:
            return JSONResponse({"error": f"{key} is too long"}, status_code=400)
        if key in CONFIG_BOOLEAN_KEYS:
            value = _bool_env(value)
        set_key(ENV_LOCAL_PATH, key, value)
        os.environ[key] = value
        saved_keys.append(key)

    for raw_key in payload.clear_keys or []:
        key = str(raw_key).strip().upper()
        if key not in CONFIG_ALLOWED_KEYS:
            ignored_keys.append(key)
            continue
        unset_key(ENV_LOCAL_PATH, key)
        os.environ.pop(key, None)
        cleared_keys.append(key)

    reload_runtime_config()
    status = _config_status_payload()
    status.update({
        "saved_keys": sorted(set(saved_keys)),
        "cleared_keys": sorted(set(cleared_keys)),
        "ignored_keys": sorted(set(ignored_keys)),
    })
    return JSONResponse(status)

@app.post("/api/chat")
async def chat(request: Request):
    # 手动解析body，兼容有/无 Content-Type: application/json 的请求
    try:
        body = await request.json()
    except Exception:
        raw = await request.body()
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            return JSONResponse({"error": "请求格式错误，请发送有效的JSON"}, status_code=400)
    
    session_id = body.get("session_id")
    user_message = body.get("message", "").strip() if body.get("message") else ""
    include_patents = body.get("include_patents", True)
    include_papers = body.get("include_papers", False)
    
    # 如果前端没传 session_id，自动生成一个（避免400错误）
    if not session_id:
        session_id = str(uuid.uuid4())
    
    if not user_message:
        return JSONResponse({"error": "请输入内容"})
    
    if session_id not in SESSION_CONVERSATIONS:
        SESSION_CONVERSATIONS[session_id] = []
    
    SESSION_CONVERSATIONS[session_id].append({"role": "user", "content": user_message})
    
    keywords = extract_keywords(user_message)
    clarify = needs_clarification(session_id, user_message, keywords)
    
    response_data = {
        "session_id": session_id,
        "keywords": keywords,
        "source_status": get_source_status(),
        "paper_source_status": get_paper_source_status(),
    }
    
    if clarify:
        follow_up = generate_follow_up(user_message, keywords)
        response_data["reply"] = follow_up
        response_data["status"] = "clarifying"
        response_data["patents"] = []
        response_data["papers"] = []
        SESSION_CONVERSATIONS[session_id].append({"role": "assistant", "content": follow_up})
    else:
        # 调用已配置专利 API 检索可回源候选记录
        try:
            patents = await search_patents_real(keywords, limit=10)
        except Exception as e:
            patents = []
            response_data["warning"] = f"Patent API search failed; demo/review leads may be returned only for manual follow-up: {str(e)}"
        
        # 如果 API 没有返回可回源记录，仅生成明确标注的演示/复核线索
        if not patents and keywords:
            patents = generate_fallback_patents(keywords)
        
        patents = rank_patents(patents, keywords)
        papers = []
        if include_papers:
            try:
                papers = await search_papers_real(keywords, limit=6)
            except Exception as e:
                response_data["paper_warning"] = f"Paper/NPL search failed; use review links or retry later: {str(e)}"
        
        report = generate_report(user_message, patents, keywords, session_id, papers=papers)
        SERVICE_RECORDS.append(report)
        
        response_data["reply"] = _source_aware_reply(patents, keywords)
        response_data["patents"] = patents
        response_data["papers"] = papers
        response_data["report"] = report
        response_data["source_summary"] = report.get("source_summary", {})
        response_data["paper_source_summary"] = report.get("paper_source_summary", {})
        response_data["source_status"] = get_source_status()
        response_data["paper_source_status"] = get_paper_source_status()
        response_data["status"] = "complete"
        SESSION_CONVERSATIONS[session_id].append({"role": "assistant", "content": response_data["reply"]})
    
    return JSONResponse(response_data)

def generate_fallback_patents(keywords: list) -> list:
    """当 API 无可回源结果时，基于关键词生成结构化演示/复核线索。"""
    topic = " ".join(keywords) if keywords else "技术"
    
    patents = [
        {
            "publication_number": f"CN{''.join([chr(48 + (hash(topic + str(i)) % 10)) for i in range(7)])}",
            "title": f"一种基于{topic}的方法及系统",
            "applicant": "相关研究机构",
            "inventor": "相关发明人",
            "publication_date": "2024-01-15",
            "abstract": f"本发明涉及{topic}技术领域，公开了一种相关的技术方案。该方案能够有效解决现有技术中的问题，提供创新的实现方式。具体包括数据处理、算法优化等多个方面的改进...",
            "url": "https://www.google.com/search?q=" + "+".join(keywords) + "+patent",
            "country": "CN",
            "relevance_score": 0.85,
            "similarity": f"核心方法涉及{topic}，与用户查询相关",
            "difference": "应用场景可能需要进一步确认",
        },
        {
            "publication_number": f"US{''.join([chr(48 + (hash(topic + str(i+5)) % 10)) for i in range(7)])}",
            "title": f"System and method for {topic}",
            "applicant": "Technology Corp",
            "inventor": "Researcher",
            "publication_date": "2024-03-20",
            "abstract": f"This patent discloses a system and method related to {topic}. The invention provides improvements in the technical field, addressing key challenges and offering novel solutions...",
            "url": "https://www.google.com/search?q=" + "+".join(keywords) + "+patent",
            "country": "US",
            "relevance_score": 0.72,
            "similarity": "技术方向与用户需求一致",
            "difference": "英文专利，需确认是否覆盖中国申请",
        },
    ]
    return patents

def generate_fallback_patents(keywords: list) -> list:
    """Return explicitly labeled demo/review leads only."""
    return generate_structured_patents(keywords, limit=5)

def _report_output_path(prefix: str = "patent_report") -> str:
    safe_prefix = re.sub(r"[^A-Za-z0-9_-]+", "_", prefix or "patent_report").strip("_")[:40]
    return os.path.join(REPORT_DIR, f"{safe_prefix}_{uuid.uuid4().hex[:10]}.pdf")

def _safe_report_path(path_or_id: str) -> str | None:
    if not path_or_id:
        return None
    candidate = path_or_id.strip()
    if not os.path.isabs(candidate):
        candidate = os.path.join(REPORT_DIR, os.path.basename(candidate))
    resolved = os.path.abspath(candidate)
    report_root = os.path.abspath(REPORT_DIR)
    if resolved == report_root or not resolved.startswith(report_root + os.sep):
        return None
    if not resolved.lower().endswith(".pdf"):
        return None
    return resolved

def _run_json_path(trace_id: str) -> str | None:
    safe_id = re.sub(r"[^A-Za-z0-9_-]+", "", trace_id or "")[:40]
    if not safe_id:
        return None
    return os.path.join(RUN_DIR, f"{safe_id}.json")

def _write_run_result(result: dict[str, Any]) -> None:
    path = _run_json_path(result.get("trace_id", ""))
    if not path:
        return
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

def _read_run_result(trace_id: str) -> dict[str, Any] | None:
    path = _run_json_path(trace_id)
    if not path or not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def _check_input_api_auth(request: Request) -> bool:
    if not INPUT_API_TOKEN:
        return True
    auth = request.headers.get("Authorization", "")
    prefix = "Bearer "
    return auth.startswith(prefix) and auth[len(prefix):].strip() == INPUT_API_TOKEN

def _is_usable_evidence(item: dict[str, Any]) -> bool:
    return (
        item.get("retrieval_status") == "fetched"
        and item.get("verification_status") in {"verified", "candidate"}
    )


def _usable_patents(patents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [item for item in patents or [] if _is_usable_evidence(item)]


def _usable_papers(papers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [item for item in papers or [] if _is_usable_evidence(item)]


def _review_items(patents: list[dict[str, Any]], papers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    items = []
    for item in (patents or []) + (papers or []):
        if not _is_usable_evidence(item):
            items.append(item)
    return items


def _evidence_tree(patents: list[dict[str, Any]], papers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Compatibility list. UI uses feature_evidence_chains for professional evidence display."""

    tree: list[dict[str, Any]] = []
    for patent in patents or []:
        item_id = patent.get("publication_number") or patent.get("source_id") or patent.get("title") or "patent"
        verification = patent.get("verification_status") or "candidate"
        retrieval = patent.get("retrieval_status") or "unknown"
        can_reason = _is_usable_evidence(patent)
        tree.append({
            "id": f"patent:{item_id}",
            "type": "patent",
            "title": patent.get("title") or item_id,
            "source_name": patent.get("source_name") or "Patent source",
            "source_url": patent.get("source_url") or patent.get("url") or "",
            "retrieval_status": retrieval,
            "verification_status": verification,
            "can_support_patentability": can_reason,
            "supports": ["novelty", "inventiveness", "risk"] if can_reason else ["manual_review"],
        })
    for paper in papers or []:
        item_id = paper.get("doi") or paper.get("title") or paper.get("source_id") or "paper"
        retrieval = paper.get("retrieval_status") or "unknown"
        verification = paper.get("verification_status") or "candidate"
        can_reason = _is_usable_evidence(paper)
        tree.append({
            "id": f"paper:{item_id}",
            "type": "paper",
            "title": paper.get("title") or item_id,
            "source_name": paper.get("source_name") or "Paper source",
            "source_url": paper.get("source_url") or paper.get("url") or paper.get("google_scholar_url") or "",
            "retrieval_status": retrieval,
            "verification_status": verification,
            "can_support_patentability": can_reason,
            "supports": ["technical_context", "risk"] if can_reason else ["manual_review"],
        })
    return tree

def _stage(stage_id: str, title: str, summary: str, inputs=None, outputs=None, evidence=None) -> dict[str, Any]:
    return {
        "id": stage_id,
        "title": title,
        "status": "done",
        "summary": summary,
        "inputs": inputs or [],
        "outputs": outputs or [],
        "evidence": evidence or [],
    }

def _solution_card(mode: str, title: str, disclosure: dict[str, Any], content: str, features: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "mode": mode,
        "title": title or disclosure.get("title") or (content[:60] if content else "未命名技术方案"),
        "technical_field": disclosure.get("technical_field") or "需进一步明确技术领域",
        "technical_problem": disclosure.get("technical_problem") or "需进一步明确要解决的技术问题",
        "technical_solution": disclosure.get("technical_solution") or content[:500],
        "technical_effects": disclosure.get("technical_effects") or "需补充可验证技术效果",
        "feature_count": len(features),
    }


def _features_from_text(text: str, keywords: list[str]) -> list[dict[str, Any]]:
    clauses = [part.strip() for part in re.split(r"[。；;\n]", text or "") if len(part.strip()) >= 8]
    features = []
    for idx, clause in enumerate(clauses[:6]):
        features.append({"id": chr(65 + idx), "type": "method", "description": clause[:220]})
    if features:
        return features
    if keywords:
        for idx, keyword in enumerate(keywords[:4]):
            features.append({"id": chr(65 + idx), "type": "method", "description": f"围绕“{keyword}”的技术特征或功能模块"})
    return features or _fallback_features(text)


def _search_plan_from_matrix(search_matrix: dict[str, Any], keywords: list[str], include_papers: bool = True) -> dict[str, Any]:
    queries = []
    matrix = search_matrix.get("matrix") or {}
    for feature_id, item in matrix.items():
        item_keywords = _prioritize_keywords(item.get("keywords") or [], item.get("description", ""))
        query = build_feature_query(item_keywords, item.get("classifications") or []) or item.get("query") or " OR ".join(item_keywords[:8])
        if query:
            queries.append({
                "id": f"feature:{feature_id}",
                "type": "feature_patent",
                "feature_id": feature_id,
                "query": query,
                "keywords": item_keywords[:10],
                "classifications": (item.get("classifications") or [])[:8],
                "purpose": "围绕单个技术特征检索专利覆盖证据",
            })
    if keywords:
        queries.append({
            "id": "broad:patent",
            "type": "broad_patent",
            "feature_id": "",
            "query": " OR ".join(keywords[:12]),
            "keywords": keywords[:12],
            "classifications": search_matrix.get("all_ipcs", [])[:10],
            "purpose": "提高召回率，发现相近技术领域候选",
        })
        if include_papers:
            queries.append({
                "id": "npl:paper",
                "type": "paper_npl",
                "feature_id": "",
                "query": " ".join(keywords[:8]),
                "keywords": keywords[:8],
                "classifications": [],
                "purpose": "补充论文/NPL 技术背景与非专利文献",
            })
    return {
        "keywords": keywords,
        "ipcs": search_matrix.get("all_ipcs", [])[:16],
        "queries": queries,
        "strategy_note": "按逐特征查准 + 宽泛召回 + 论文/NPL补充构造检索计划。",
    }


def build_feature_query(keywords: list[str], classifications: list[str]) -> str:
    if not keywords:
        return ""
    strong = keywords[:5]
    if len(strong) <= 2:
        kw_part = " AND ".join(strong)
    else:
        kw_part = " AND ".join(strong[:3]) + " OR " + " OR ".join(strong[3:5])
    ipc_part = " OR ".join((classifications or [])[:3])
    return f"({kw_part})" + (f" AND ({ipc_part})" if ipc_part else "")


def _prioritize_keywords(keywords: list[str], content: str) -> list[str]:
    content_text = content or ""
    content_lower = content_text.lower()
    strong_terms = {
        "rag", "retrieval augmented generation", "agent", "multi-agent", "agentic",
        "patent", "prior art", "evidence", "traceability", "provenance",
        "intelligence", "analytics", "llm", "large language model",
        "智能体", "大模型", "专利", "证据", "溯源", "情报", "检索", "论文",
    }
    weak_terms = {"analysis", "art", "prior", "system", "method", "data", "process", "技术", "系统", "方法"}
    boosted = []
    if "rag" in content_lower:
        boosted.extend(["retrieval augmented generation", "RAG"])
    if "multi" in content_lower and "agent" in content_lower:
        boosted.append("multi-agent")
    if "agent" in content_lower:
        boosted.append("AI agent")
    if ("patent" in content_lower and "intelligence" in content_lower) or ("专利" in content_text and "情报" in content_text):
        boosted.append("patent intelligence")
    if ("evidence" in content_lower and "traceability" in content_lower) or ("证据" in content_text and "溯源" in content_text):
        boosted.append("evidence traceability")

    deduped = []
    seen = set()
    for item in boosted + (keywords or []):
        value = str(item).strip()
        key = value.lower()
        if value and key not in seen:
            deduped.append(value)
            seen.add(key)

    def score(term: str) -> tuple[int, int, int, str]:
        lower = term.lower()
        idx = content_lower.find(lower)
        in_text = 0 if idx >= 0 else 1
        strength = -2 if lower in strong_terms or term in strong_terms else (2 if lower in weak_terms or term in weak_terms else 0)
        acronym = -1 if (term.isascii() and term.upper() == term and len(term) <= 6) else 0
        phrase = -2 if (" " in term or "-" in term) else 0
        position = idx if idx >= 0 else 9999
        return (in_text + strength + acronym + phrase, position, len(term) * -1, lower)

    return sorted(deduped, key=score)[:28]


def _filter_relevant_source_records(records: list[dict[str, Any]], keywords: list[str], kind: str) -> list[dict[str, Any]]:
    anchors = _semantic_anchor_terms(keywords)
    if not anchors:
        return records
    strong_anchors = {
        "rag",
        "retrieval augmented generation",
        "multi-agent",
        "ai agent",
        "patent intelligence",
        "evidence traceability",
        "evidence retrieval",
    }
    filtered = []
    for record in records or []:
        original_text = " ".join([
            str(record.get("title") or ""),
            str(record.get("abstract") or ""),
            str(record.get("applicant") or ""),
            str(record.get("venue") or ""),
        ])
        text = original_text.lower()
        matched = [term for term in anchors if _keyword_in_text(term, text, original_text)]
        strong_matched = [term for term in matched if term in strong_anchors]
        if strong_matched or len(matched) >= 2:
            item = dict(record)
            item["matched_search_terms"] = matched[:8]
            filtered.append(item)
    return filtered


def _semantic_anchor_terms(keywords: list[str]) -> list[str]:
    weak = {"agent", "multi", "analysis", "art", "prior", "system", "method", "data", "patent", "intelligence", "evidence", "工具", "系统", "方法"}
    anchors = []
    for keyword in keywords or []:
        value = str(keyword).strip()
        lower = value.lower()
        if not value or lower in weak:
            continue
        if lower in {"rag", "llm", "ai"} or " " in value or "-" in value or not value.isascii() or len(value) >= 7:
            anchors.append(lower)
    return list(dict.fromkeys(anchors))[:12]


def _keyword_in_text(keyword: str, text: str, original_text: str = "") -> bool:
    if not keyword:
        return False
    if keyword.lower() == "rag":
        return (
            re.search(r"(?<![A-Za-z0-9])RAG(?![A-Za-z0-9])", original_text or "") is not None
            or "retrieval augmented generation" in text
        )
    if keyword.isascii():
        if "-" in keyword:
            flexible = re.escape(keyword).replace(r"\-", r"[-\s]+")
            return re.search(rf"(?<![A-Za-z0-9]){flexible}(?![A-Za-z0-9])", text) is not None
        if " " in keyword:
            flexible = r"[-\s]+".join(re.escape(part) for part in keyword.split())
            return re.search(rf"(?<![A-Za-z0-9]){flexible}(?![A-Za-z0-9])", text) is not None
        if "_" in keyword:
            return keyword in text
        return re.search(rf"(?<![A-Za-z0-9]){re.escape(keyword)}(?![A-Za-z0-9])", text) is not None
    return keyword in text


def _record_key(item: dict[str, Any], kind: str) -> str:
    if kind == "paper":
        return str(item.get("doi") or item.get("source_url") or item.get("url") or item.get("title") or "").lower()
    return str(item.get("publication_number") or item.get("lens_id") or item.get("source_url") or item.get("url") or item.get("title") or "").lower()


def _query_keywords(query: dict[str, Any], fallback: list[str]) -> list[str]:
    keywords = [str(item).strip() for item in query.get("keywords", []) if str(item).strip()]
    if keywords:
        return keywords[:12]
    raw = str(query.get("query") or "")
    tokens = re.findall(r"[\u4e00-\u9fff]{2,8}|[A-Za-z][A-Za-z0-9_-]{2,}", raw)
    return tokens[:12] or fallback[:12]


def _annotate_source_record(item: dict[str, Any], query: dict[str, Any]) -> dict[str, Any]:
    out = dict(item)
    out["retrieval_query_ids"] = [query.get("id", "")]
    out["retrieval_feature_ids"] = [query.get("feature_id", "")] if query.get("feature_id") else []
    out["retrieval_queries"] = [query.get("query", "")]
    out["retrieval_purpose"] = query.get("purpose", "")
    return out


def _merge_source_records(records: list[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for record in records:
        key = _record_key(record, kind)
        if not key:
            continue
        if key not in merged:
            merged[key] = dict(record)
            continue
        target = merged[key]
        for field in ("retrieval_query_ids", "retrieval_feature_ids", "retrieval_queries"):
            values = list(target.get(field) or [])
            for item in record.get(field) or []:
                if item and item not in values:
                    values.append(item)
            target[field] = values
        target["query_hit_count"] = len(target.get("retrieval_query_ids") or [])
        target["relevance_score"] = max(float(target.get("relevance_score") or 0), float(record.get("relevance_score") or 0))
    return list(merged.values())


async def _execute_planned_sources(
    search_plan: dict[str, Any],
    all_keywords: list[str],
    include_patents: bool,
    include_papers: bool,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    patents: list[dict[str, Any]] = []
    papers: list[dict[str, Any]] = []
    logs: list[dict[str, Any]] = []

    patent_queries = [q for q in search_plan.get("queries", []) if q.get("type") in {"feature_patent", "broad_patent"}]
    paper_queries = [q for q in search_plan.get("queries", []) if q.get("type") == "paper_npl"]
    if include_papers:
        paper_queries.extend(q for q in search_plan.get("queries", []) if q.get("type") == "feature_patent")

    if include_patents:
        async def run_patent_query(query: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
            keywords = _query_keywords(query, all_keywords)
            limit = 4 if query.get("type") == "feature_patent" else 10
            try:
                found = await asyncio.wait_for(search_patents_real(keywords, limit=limit), timeout=28)
                found = _filter_relevant_source_records(found, keywords, "patent")
                return [_annotate_source_record(item, query) for item in found], _query_log(query, "专利", found, [], None)
            except Exception as exc:
                return [], _query_log(query, "专利", [], [], str(exc))

        patent_batches = await asyncio.gather(*(run_patent_query(query) for query in patent_queries[:4]))
        for found, log in patent_batches:
            patents.extend(found)
            logs.append(log)

        patents = _merge_source_records(patents, "patent")
        patents = rank_patents(patents, all_keywords)
        if not _usable_patents(patents) and all_keywords:
            fallback_query = {"id": "manual:patent", "query": " ".join(all_keywords[:8]), "type": "manual_review", "purpose": "补充人工复核入口"}
            manual_leads = [_annotate_source_record(item, fallback_query) for item in generate_fallback_patents(all_keywords)]
            patents = rank_patents(manual_leads, all_keywords)
            logs.append(_query_log(fallback_query, "专利", [], manual_leads, None))

    if include_papers:
        paper_seen_queries: set[str] = set()
        deduped_paper_queries = []
        for query in paper_queries[:5]:
            query_id = str(query.get("id") or f"{query.get('type')}:{query.get('query')}")
            if query_id not in paper_seen_queries:
                deduped_paper_queries.append(query)
                paper_seen_queries.add(query_id)

        async def run_paper_query(query: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
            keywords = _paper_query_keywords(_query_keywords(query, all_keywords))
            limit = 3 if query.get("type") == "feature_patent" else 8
            try:
                found = await asyncio.wait_for(search_papers_real(keywords, limit=limit), timeout=20)
                filtered = _filter_relevant_source_records(found, keywords, "paper")
                found = filtered or found
                fetched = [item for item in found if item.get("retrieval_status") == "fetched"]
                review = [item for item in found if item.get("retrieval_status") != "fetched"]
                return [_annotate_source_record(item, query) for item in found], _query_log(query, "论文/NPL", fetched, review, None)
            except Exception as exc:
                return [], _query_log(query, "论文/NPL", [], [], str(exc))

        paper_batches = await asyncio.gather(*(run_paper_query(query) for query in deduped_paper_queries))
        for found, log in paper_batches:
            papers.extend(found)
            logs.append(log)
        papers = _merge_source_records(papers, "paper")

    return patents, papers, logs


def _paper_query_keywords(keywords: list[str]) -> list[str]:
    preferred = []
    for item in keywords or []:
        value = str(item).strip()
        lower = value.lower()
        if not value:
            continue
        if lower in {"retrieval augmented generation", "rag", "multi-agent", "ai agent", "patent intelligence", "evidence traceability"}:
            preferred.append(value)
        elif lower not in {"agent", "multi", "analysis", "art", "prior", "system", "method"} and len(value) >= 5:
            preferred.append(value)
    if not preferred:
        preferred = keywords or []
    return preferred[:5]


def _query_log(query: dict[str, Any], source_group: str, fetched: list[dict[str, Any]], review: list[dict[str, Any]], error: str | None) -> dict[str, Any]:
    source_names = sorted({item.get("source_name", "") for item in fetched if item.get("source_name")})
    status = "failed" if error else ("fetched" if fetched else ("review_link" if review else "no_result"))
    return {
        "query_id": query.get("id"),
        "feature_id": query.get("feature_id", ""),
        "query": query.get("query"),
        "source_group": source_group,
        "retrieval_status": status,
        "candidate_count": len(fetched),
        "review_or_demo_count": len(review),
        "source_names": source_names,
        "can_support_reasoning": bool(fetched),
        "error": error or "",
    }


def _query_runs(search_plan: dict[str, Any], patents: list[dict[str, Any]], papers: list[dict[str, Any]], execution_logs: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    if execution_logs:
        return execution_logs
    patent_summary = source_summary(patents)
    paper_summary = paper_source_summary(papers)
    runs = []
    for query in search_plan.get("queries", []):
        if query.get("type") == "paper_npl":
            runs.append({
                "query_id": query.get("id"),
                "query": query.get("query"),
                "source_group": "论文/NPL",
                "retrieval_status": "fetched" if paper_summary.get("fetched") else "review_link",
                "candidate_count": paper_summary.get("fetched", 0),
                "review_or_demo_count": paper_summary.get("review_link", 0),
                "can_support_reasoning": paper_summary.get("fetched", 0) > 0,
            })
        else:
            runs.append({
                "query_id": query.get("id"),
                "query": query.get("query"),
                "source_group": "专利",
                "retrieval_status": "fetched" if patent_summary.get("fetched") else "generated",
                "candidate_count": patent_summary.get("fetched", 0),
                "review_or_demo_count": patent_summary.get("generated", 0) + patent_summary.get("review_link", 0) + patent_summary.get("demo", 0),
                "can_support_reasoning": patent_summary.get("fetched", 0) > 0,
            })
    return runs


def _terms_for_feature(feature: dict[str, Any]) -> list[str]:
    desc = feature.get("description", "")
    terms = re.findall(r"[\u4e00-\u9fff]{2,8}|[A-Za-z]{3,}", desc)
    stop = {"一种", "包括", "通过", "用于", "所述", "其中", "可以", "能够", "实现", "系统", "方法"}
    return [term for term in terms if term not in stop][:8]


def _coverage_from_match(match: dict[str, Any] | None) -> str:
    if not match or not match.get("matched"):
        return "none"
    confidence = float(match.get("confidence") or 0)
    if confidence >= 0.7:
        return "full"
    if confidence >= 0.3:
        return "partial"
    return "implied"


def _paper_hits_for_feature(feature: dict[str, Any], papers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    terms = [term.lower() for term in _terms_for_feature(feature)]
    hits = []
    for paper in papers:
        text = f"{paper.get('title', '')} {paper.get('abstract', '')}".lower()
        matched = [term for term in terms if term in text][:5]
        if matched:
            hits.append({
                "type": "paper",
                "title": paper.get("title", ""),
                "source_name": paper.get("source_name", ""),
                "source_url": paper.get("source_url") or paper.get("url") or paper.get("google_scholar_url") or "",
                "coverage": "technical_context",
                "matched_keywords": matched,
                "can_support_patentability": True,
            })
    return hits[:3]


def _feature_evidence_chains(
    features: list[dict[str, Any]],
    search_matrix: dict[str, Any],
    patents: list[dict[str, Any]],
    papers: list[dict[str, Any]],
    comparison: dict[str, Any],
) -> list[dict[str, Any]]:
    patent_lookup = {p.get("publication_number"): p for p in patents}
    comparison_rows = comparison.get("comparison_matrix") or []
    matrix = search_matrix.get("matrix") or {}
    chains = []
    for feature in features:
        fid = feature.get("id", "")
        feature_query = (matrix.get(fid) or {}).get("query", "")
        patent_hits = []
        for row in comparison_rows[:8]:
            match = next((item for item in row.get("feature_matches", []) if item.get("feature_id") == fid), None)
            coverage = _coverage_from_match(match)
            if coverage == "none":
                continue
            patent = patent_lookup.get(row.get("publication_number"), {})
            patent_hits.append({
                "type": "patent",
                "publication_number": row.get("publication_number", ""),
                "title": row.get("title", ""),
                "source_name": row.get("source_name") or patent.get("source_name", ""),
                "source_url": row.get("source_url") or row.get("url") or patent.get("source_url") or patent.get("url") or "",
                "coverage": coverage,
                "coverage_status": coverage,
                "confidence": (match or {}).get("confidence", 0),
                "matched_keywords": (match or {}).get("matched_terms") or _terms_for_feature(feature),
                "missing_keywords": (match or {}).get("missing_terms") or [],
                "evidence_snippet": (match or {}).get("evidence_snippet") or "",
                "evidence_fields": (match or {}).get("evidence_fields") or [],
                "retrieval_query_ids": patent.get("retrieval_query_ids", []),
                "can_support_patentability": True,
            })
        paper_hits = _paper_hits_for_feature(feature, papers)
        coverage = "none"
        if any(item.get("coverage") == "full" for item in patent_hits):
            coverage = "full"
        elif any(item.get("coverage") == "partial" for item in patent_hits):
            coverage = "partial"
        elif patent_hits:
            coverage = "implied"
        chains.append({
            "feature_id": fid,
            "description": feature.get("description", ""),
            "type": feature.get("type", "method"),
            "query": feature_query,
            "keywords": (matrix.get(fid) or {}).get("keywords", [])[:10],
            "classifications": (matrix.get(fid) or {}).get("classifications", [])[:8],
            "coverage": coverage,
            "coverage_status": coverage,
            "risk": "高风险" if coverage == "full" else ("需规避" if coverage in {"partial", "implied"} else "可挖掘"),
            "difference": _feature_difference(feature, patent_hits),
            "conclusion_contribution": "基于可回源专利证据参与三性判断" if patent_hits else "未发现可参与三性判断的专利覆盖证据",
            "patent_evidence": patent_hits[:5],
            "paper_evidence": paper_hits,
            "evidence_count": len(patent_hits) + len(paper_hits),
        })
    return chains


def _feature_difference(feature: dict[str, Any], patent_hits: list[dict[str, Any]]) -> str:
    if not patent_hits:
        return "该特征暂未被可参与判断的专利证据覆盖，可作为补检和创新点挖掘方向。"
    best = sorted(patent_hits, key=lambda item: float(item.get("confidence") or 0), reverse=True)[0]
    missing = best.get("missing_keywords") or []
    if missing:
        return f"最接近证据为 {best.get('publication_number') or best.get('title')}；仍缺少/未确认术语：{'、'.join(missing[:6])}。"
    return f"最接近证据为 {best.get('publication_number') or best.get('title')}；当前标题/摘要元数据已覆盖主要术语，需要人工复核权利要求边界。"


def _risk_summary(patentability: dict[str, Any], comparison: dict[str, Any]) -> dict[str, Any]:
    overall = patentability.get("overall", {})
    evidence_gate = patentability.get("evidence_gate", {})
    score = overall.get("score")
    if score is None:
        return {
            "level": "待定",
            "score": None,
            "conclusion": overall.get("decision", "证据不足，不能输出稳定三性结论。"),
            "closest_prior_art": comparison.get("closest_prior_art") or {},
            "downgrade_reasons": evidence_gate.get("reasons", []),
        }
    if score < 45:
        level = "高"
    elif score < 65:
        level = "中"
    else:
        level = "低"
    return {
        "level": level,
        "score": score,
        "conclusion": overall.get("decision", ""),
        "closest_prior_art": comparison.get("closest_prior_art") or {},
        "downgrade_reasons": evidence_gate.get("reasons", []),
    }


def _source_coverage_summary(patents: list[dict[str, Any]], papers: list[dict[str, Any]]) -> dict[str, Any]:
    patent_summary = source_summary(patents)
    paper_summary = paper_source_summary(papers)
    usable_patent_count = len(_usable_patents(patents))
    usable_paper_count = len(_usable_papers(papers))
    review_count = len(_review_items(patents, papers))
    if usable_patent_count >= 3:
        label = "可进入较完整初筛"
    elif usable_patent_count:
        label = "可粗筛，需人工复核"
    else:
        label = "证据不足，仅保留复核入口"
    return {
        "summary": {
            "usable_patent_count": usable_patent_count,
            "usable_paper_count": usable_paper_count,
            "review_or_demo_count": review_count,
            "coverage_label": label,
        },
        "patents": patent_summary,
        "papers": paper_summary,
    }


def _recommendations(patentability: dict[str, Any], risk: dict[str, Any]) -> list[dict[str, str]]:
    items = list(patentability.get("repair_plan") or [])
    if risk.get("level") in {"高", "中"}:
        items.append({"title": "围绕区别特征规避", "detail": "优先重写被候选证据覆盖的特征，补充参数、协同关系和技术效果。"})
    items.extend([
        {"title": "人工复核权利要求", "detail": "打开候选专利全文，核对权利要求、同族、法律状态和申请人。"},
        {"title": "扩展检索策略", "detail": "补充中英文同义词、IPC/CPC、竞争主体和时间范围后重新检索。"},
    ])
    deduped = []
    seen = set()
    for item in items:
        key = item.get("title", "")
        if key and key not in seen:
            deduped.append(item)
            seen.add(key)
    return deduped[:8]


def build_process_graph(
    trace_id: str,
    mode: str,
    query: str,
    keywords: list[str],
    patents: list[dict[str, Any]],
    papers: list[dict[str, Any]],
    result: dict[str, Any],
    report_path: str | None,
) -> dict[str, Any]:
    patent_summary = source_summary(patents)
    paper_summary = paper_source_summary(papers)
    evidence = _evidence_tree(patents, papers)
    evidence_ids = [item["id"] for item in evidence]
    usable_patents = _usable_patents(patents)
    usable_papers = _usable_papers(papers)
    usable_ids = [item["id"] for item in evidence if item.get("can_support_patentability")]
    review_ids = [item["id"] for item in evidence if not item.get("can_support_patentability")]
    search_plan = result.get("search_plan") or {}
    query_runs = result.get("query_runs") or []
    feature_chains = result.get("feature_evidence_chains") or []
    patentability = result.get("patentability") or {}
    quality_gate = patentability.get("quality_gate", {})
    evidence_gate = patentability.get("evidence_gate", {})
    confidence = (patentability.get("audit") or {}).get("confidence", {})
    reasoning_steps = patentability.get("reasoning") or []
    risk = result.get("risk") or {}
    return {
        "trace_id": trace_id,
        "mode": mode,
        "search_plan": search_plan,
        "query_runs": query_runs,
        "feature_evidence_chains": feature_chains,
        "reasoning_steps": reasoning_steps,
        "quality_gate": quality_gate,
        "evidence_gate": evidence_gate,
        "confidence": confidence,
        "decision_limits": (patentability.get("audit") or {}).get("limits", []),
        "stages": [
            _stage(
                "input_gate",
                "输入质量闸门",
                "判断文本长度、章节完整性、特征数量和参数/效果数据。",
                inputs=[{"label": "user_input", "value": query[:500]}],
                outputs=[{"label": "quality_gate", "value": quality_gate}],
            ),
            _stage(
                "feature_decomposition",
                "特征拆解",
                "抽取技术领域、技术问题、技术方案、技术效果和技术特征。",
                inputs=[{"label": "quality_gate", "value": quality_gate.get("level")}],
                outputs=[{"label": "features", "value": result.get("features", [])}, {"label": "keywords", "value": keywords}],
            ),
            _stage(
                "search_strategy",
                "检索策略拆分",
                "为每个特征生成关键词、IPC/CPC、主检索式、宽泛检索式和论文/NPL检索式。",
                inputs=[{"label": "keywords", "value": keywords}],
                outputs=[{"label": "search_plan", "value": search_plan}],
            ),
            _stage(
                "query_execution",
                "多源执行检索",
                "记录每个检索式在专利源、论文源和复核入口的执行结果。",
                inputs=[{"label": "source_status", "value": get_source_status()}, {"label": "paper_source_status", "value": get_paper_source_status()}],
                outputs=[{"label": "query_runs", "value": query_runs}],
                evidence=evidence_ids,
            ),
            _stage(
                "source_verification",
                "来源核验",
                "区分 fetched、candidate、verified、review_link、generated/demo。",
                inputs=[{"label": "all_evidence_count", "value": len(evidence)}],
                outputs=[{"label": "usable_patents", "value": len(usable_patents)}, {"label": "usable_papers", "value": len(usable_papers)}, {"label": "review_or_demo", "value": len(review_ids)}],
                evidence=evidence_ids,
            ),
            _stage(
                "dedupe_ranking",
                "去重与排序",
                "去重、按相关度排序，并剔除不可参与结论的演示线索。",
                inputs=[{"label": "raw_patent_summary", "value": patent_summary}, {"label": "raw_paper_summary", "value": paper_summary}],
                outputs=[{"label": "reasoning_patents", "value": len(usable_patents)}, {"label": "reasoning_papers", "value": len(usable_papers)}],
                evidence=usable_ids,
            ),
            _stage(
                "feature_evidence_mapping",
                "逐特征证据链",
                "建立技术特征、检索式、命中文献、覆盖程度和差异点的映射。",
                inputs=[{"label": "comparison_matrix", "value": result.get("comparison_matrix", [])[:5]}],
                outputs=[{"label": "feature_evidence_chains", "value": feature_chains}],
                evidence=usable_ids,
            ),
            _stage(
                "patentability_reasoning",
                "三性推理",
                "执行新颖性、创造性、实用性量化和创造性三步法判断。",
                inputs=[{"label": "feature_evidence_chains", "value": len(feature_chains)}],
                outputs=[{"label": "reasoning_steps", "value": reasoning_steps}, {"label": "dimensions", "value": patentability.get("dimensions", [])}],
                evidence=usable_ids,
            ),
            _stage(
                "risk_diagnosis",
                "风险诊断",
                "形成风险等级、证据置信等级和结论降级原因。",
                inputs=[{"label": "patentability", "value": patentability.get("overall", {})}],
                outputs=[{"label": "risk", "value": risk}, {"label": "confidence", "value": confidence}],
                evidence=usable_ids,
            ),
            _stage(
                "recommendation",
                "形成建议",
                "输出补强建议、人工复核动作和报告下载入口。",
                inputs=[{"label": "risk", "value": risk}],
                outputs=[{"label": "recommendations", "value": result.get("recommendations", [])}, {"label": "report_path", "value": report_path or ""}],
                evidence=evidence_ids,
            ),
        ],
        "evidence_tree": evidence,
    }

def _task_response(
    trace_id: str,
    external_id: str,
    mode: str,
    result: dict[str, Any],
    process_graph: dict[str, Any],
    patents: list[dict[str, Any]],
    papers: list[dict[str, Any]],
    report_path: str | None,
) -> dict[str, Any]:
    return {
        "status": "success",
        "trace_id": trace_id,
        "external_id": external_id or "",
        "mode": mode,
        "result": result,
        "process_graph": process_graph,
        "source_summary": source_summary(patents),
        "paper_source_summary": paper_source_summary(papers),
        "report_path": report_path or "",
        "download_url": f"/api/input/runs/{trace_id}/download" if report_path else "",
    }

async def run_intelligence_task(payload: InputAnalyzeRequest) -> dict[str, Any]:
    query = (payload.query or payload.title or "").strip()
    if not query:
        raise ValueError("query is required for intelligence mode")

    trace_id = uuid.uuid4().hex[:10].upper()
    disclosure = parse_disclosure(query)
    keywords = disclosure.get("keywords", []) or extract_keywords(query)
    features = disclosure.get("features", []) or _features_from_text(query, keywords)
    search_mat = build_search_matrix(features, keywords)
    all_keywords = _prioritize_keywords(search_mat.get("all_keywords", keywords) or keywords, query)
    search_plan = _search_plan_from_matrix(search_mat, all_keywords, include_papers=payload.include_papers)
    solution_card = _solution_card("intelligence", payload.title, disclosure, query, features)
    patents, papers, execution_logs = await _execute_planned_sources(
        search_plan,
        all_keywords,
        include_patents=payload.include_patents,
        include_papers=payload.include_papers,
    )

    evidence_patents = _usable_patents(patents)
    evidence_papers = _usable_papers(papers)
    comparison = await compare_with_prior_art(features, evidence_patents) if evidence_patents else {
        "novelty_assessment": {"status": "unknown", "summary": "没有可进入比对的专利候选，无法评估新颖性。"},
        "creativity_assessment": {"step3": {"obviousness": "unknown", "reasoning": "无可回源对比文献，不能进行创造性三步法判断。"}},
        "comparison_matrix": [],
        "closest_prior_art": None,
    }
    patentability = evaluate_patentability(
        "intelligence",
        query,
        solution_card,
        features,
        comparison,
        evidence_patents,
        evidence_papers,
        all_keywords,
    )
    feature_chains = _feature_evidence_chains(features, search_mat, evidence_patents, evidence_papers, comparison)
    risk = _risk_summary(patentability, comparison)
    recommendations = _recommendations(patentability, risk)
    query_runs = _query_runs(search_plan, patents, papers, execution_logs)
    source_coverage = _source_coverage_summary(patents, papers)

    report = generate_report(query, patents, all_keywords, trace_id, papers=papers)
    report["trace_id"] = trace_id
    report["summary"] = risk.get("conclusion") or report.get("summary", "")
    report["recommendation"] = "；".join(f"{item['title']}：{item['detail']}" for item in recommendations[:3])
    result = {
        "query": query,
        "keywords": all_keywords,
        "reply": risk.get("conclusion") or _source_aware_reply(patents, all_keywords),
        "solution_card": solution_card,
        "features": features,
        "search_matrix": {
            "keywords": all_keywords[:28],
            "ipcs": search_mat.get("all_ipcs", [])[:16],
            "matrix_count": len(search_mat.get("matrix", {})),
            "items": list((search_mat.get("matrix") or {}).values())[:8],
        },
        "search_plan": search_plan,
        "query_runs": query_runs,
        "patents": patents,
        "papers": papers,
        "prior_art": {"total": len(patents), "patents": patents[:8]},
        "comparison_matrix": comparison.get("comparison_matrix", []),
        "closest_prior_art": comparison.get("closest_prior_art"),
        "novelty_assessment": comparison.get("novelty_assessment", {}),
        "creativity_assessment": comparison.get("creativity_assessment", {}),
        "patentability": patentability,
        "feature_evidence_chains": feature_chains,
        "source_coverage": source_coverage,
        "risk": risk,
        "recommendations": recommendations,
        "report": report,
    }

    report_path = None
    if payload.include_report:
        report_path = _report_output_path("input_intelligence")
        pdf_bytes = generate_intelligence_pdf(query, patents, all_keywords, report)
        with open(report_path, "wb") as f:
            f.write(pdf_bytes)

    process_graph = build_process_graph(
        trace_id=trace_id,
        mode="intelligence",
        query=query,
        keywords=all_keywords,
        patents=patents,
        papers=papers,
        result=result,
        report_path=report_path,
    )
    response = _task_response(trace_id, payload.external_id, "intelligence", result, process_graph, patents, papers, report_path)
    _write_run_result(response)
    SERVICE_RECORDS.append(report)
    return response

def _fallback_features(text: str) -> list[dict[str, Any]]:
    snippet = " ".join((text or "").split())[:220]
    return [{
        "id": "A",
        "type": "method",
        "description": snippet or "技术方案文本",
    }]

async def run_disclosure_task(payload: InputAnalyzeRequest) -> dict[str, Any]:
    text = (payload.disclosure_text or payload.query or "").strip()
    if len(text) < 50:
        raise ValueError("disclosure_text must contain at least 50 characters")

    trace_id = uuid.uuid4().hex[:10].upper()
    disclosure = parse_disclosure(text)
    if payload.title and not disclosure.get("title"):
        disclosure["title"] = payload.title
    features = disclosure.get("features", []) or _fallback_features(text)
    keywords = disclosure.get("keywords", []) or extract_keywords(text)
    search_mat = build_search_matrix(features, keywords)
    all_keywords = _prioritize_keywords(search_mat.get("all_keywords", keywords) or keywords, text)
    search_plan = _search_plan_from_matrix(search_mat, all_keywords, include_papers=payload.include_papers)
    solution_card = _solution_card("disclosure", payload.title, disclosure, text, features)

    patents, papers, execution_logs = await _execute_planned_sources(
        search_plan,
        all_keywords,
        include_patents=payload.include_patents,
        include_papers=payload.include_papers,
    )

    evidence_patents = _usable_patents(patents)
    evidence_papers = _usable_papers(papers)
    comparison = await compare_with_prior_art(features, evidence_patents) if evidence_patents else {
        "novelty_assessment": {"status": "unknown", "summary": "没有可进入比对的专利候选，无法评估新颖性。"},
        "creativity_assessment": {"step3": {"obviousness": "unknown", "reasoning": "无可回源对比文献，不能进行创造性三步法判断。"}},
        "comparison_matrix": [],
        "closest_prior_art": None,
    }
    try:
        triz = await add_triz_analysis(features, comparison.get("comparison_matrix", []))
    except Exception:
        triz = {"triz_enabled": False, "message": "TRIZ analysis unavailable"}
    comparison["triz_analysis"] = triz
    innovation = mine_innovations(features, comparison)
    patentability = evaluate_patentability(
        "disclosure",
        text,
        solution_card,
        features,
        comparison,
        evidence_patents,
        evidence_papers,
        all_keywords,
    )
    feature_chains = _feature_evidence_chains(features, search_mat, evidence_patents, evidence_papers, comparison)
    risk = _risk_summary(patentability, comparison)
    recommendations = _recommendations(patentability, risk)
    query_runs = _query_runs(search_plan, patents, papers, execution_logs)
    source_coverage = _source_coverage_summary(patents, papers)

    result = {
        "disclosure_summary": {
            "title": disclosure.get("title", ""),
            "technical_field": disclosure.get("technical_field", ""),
            "technical_problem": disclosure.get("technical_problem", ""),
            "feature_count": len(features),
        },
        "solution_card": solution_card,
        "features": features,
        "search_matrix": {
            "keywords": all_keywords[:20],
            "ipcs": search_mat.get("all_ipcs", [])[:10],
            "matrix_count": len(search_mat.get("matrix", {})),
            "items": list((search_mat.get("matrix") or {}).values())[:8],
        },
        "search_plan": search_plan,
        "query_runs": query_runs,
        "prior_art": {"total": len(patents), "patents": patents[:8]},
        "papers": {"total": len(papers), "items": papers[:6]},
        "novelty_assessment": comparison.get("novelty_assessment", {}),
        "creativity_assessment": comparison.get("creativity_assessment", {}),
        "comparison_matrix": comparison.get("comparison_matrix", []),
        "closest_prior_art": comparison.get("closest_prior_art"),
        "patentability": patentability,
        "feature_evidence_chains": feature_chains,
        "source_coverage": source_coverage,
        "risk": risk,
        "recommendations": recommendations,
        "innovation_mining": {
            "combination_stats": innovation.get("combination_matrix", {}).get("statistics", {}),
            "technical_gaps": innovation.get("technical_gaps", [])[:3],
            "innovation_directions": innovation.get("innovation_directions", [])[:3],
            "expansion_potential": innovation.get("expansion_potential", {}),
        },
    }

    report_path = None
    if payload.include_report:
        try:
            report_path = generate_pdf_report(
                disclosure=disclosure,
                comparison_result=comparison,
                innovation_result=innovation,
                search_matrix=search_mat,
                output_path=_report_output_path("input_disclosure"),
            )
        except Exception:
            report_path = None

    process_graph = build_process_graph(
        trace_id=trace_id,
        mode="disclosure",
        query=text,
        keywords=all_keywords,
        patents=patents,
        papers=papers,
        result=result,
        report_path=report_path,
    )
    response = _task_response(trace_id, payload.external_id, "disclosure", result, process_graph, patents, papers, report_path)
    _write_run_result(response)
    return response

@app.post("/api/input/analyze")
async def input_analyze(payload: InputAnalyzeRequest, request: Request):
    if not _check_input_api_auth(request):
        return JSONResponse({"error": "unauthorized"}, status_code=401)

    mode = (payload.mode or "intelligence").strip().lower()
    if mode not in {"intelligence", "disclosure"}:
        return JSONResponse({"error": "mode must be intelligence or disclosure"}, status_code=400)

    try:
        if mode == "disclosure":
            result = await run_disclosure_task(payload)
        else:
            result = await run_intelligence_task(payload)
        return JSONResponse(result)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    except Exception as exc:
        return JSONResponse({"error": f"input analysis failed: {str(exc)}"}, status_code=500)

@app.get("/api/input/runs/{trace_id}")
async def get_input_run(trace_id: str, request: Request):
    if not _check_input_api_auth(request):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    result = _read_run_result(trace_id)
    if not result:
        return JSONResponse({"error": "run not found"}, status_code=404)
    return JSONResponse(result)

@app.get("/api/input/runs/{trace_id}/download")
async def download_input_run(trace_id: str, request: Request):
    if not _check_input_api_auth(request):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    result = _read_run_result(trace_id)
    if not result:
        return JSONResponse({"error": "run not found"}, status_code=404)
    safe_report_path = _safe_report_path(result.get("report_path", ""))
    if not safe_report_path or not os.path.exists(safe_report_path):
        return JSONResponse({"error": "report not found"}, status_code=404)
    with open(safe_report_path, "rb") as f:
        pdf_content = f.read()
    import urllib.parse
    encoded_filename = urllib.parse.quote(f"patent_input_report_{trace_id}.pdf")
    return Response(
        content=pdf_content,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}"},
    )

@app.get("/api/records")
async def get_records():
    return JSONResponse({"records": SERVICE_RECORDS, "count": len(SERVICE_RECORDS)})

@app.get("/api/report/{trace_id}")
async def get_report(trace_id: str):
    for r in SERVICE_RECORDS:
        if r["trace_id"] == trace_id.upper():
            return JSONResponse({"report": r})
    return JSONResponse({"error": "未找到该记录"})
@app.post("/api/download")
async def download_report(request: Request):
    """生成并下载专利情报 PDF 报告"""
    try:
        body = await request.json()
    except Exception:
        raw = await request.body()
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            return JSONResponse({"error": "请求格式错误"}, status_code=400)

    query = body.get("query", "").strip()
    keywords = body.get("keywords", [])

    if not query:
        return JSONResponse({"error": "请提供检索问题"}, status_code=400)

    if not keywords:
        keywords = extract_keywords(query)

    try:
        patents = await search_patents_real(keywords, limit=10)
    except Exception:
        patents = []

    if not patents and keywords:
        patents = generate_fallback_patents(keywords)

    patents = rank_patents(patents, keywords)

    report = generate_report(query, patents, keywords, None)
    SERVICE_RECORDS.append(report)

    # 生成 PDF 报告
    pdf_bytes = generate_intelligence_pdf(query, patents, keywords, report)

    import urllib.parse
    encoded_filename = urllib.parse.quote(f"专利情报报告_{report['trace_id']}.pdf")

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}"
        }
    )

@app.get("/api/methodology")
async def get_methodology():
    """获取专利分析方法论说明"""
    methods = []
    for key, info in ANALYSIS_METHODS.items():
        methods.append({
            "key": key,
            "name": info["name"],
            "description": info["desc"],
            "metrics": info["metrics"],
        })
    return JSONResponse({
        "title": "专利分析方法论",
        "description": "本系统基于国际主流专利情报分析方法，采用七个核心分析维度对专利数据进行深度挖掘：",
        "methods": methods,
        "references": [
            "WIPO Patent Analytics Guide",
            "EPO Patent Information and Analysis",
            "USPTO Patent Technology Trends Report",
        ],
    })

@app.post("/api/analysis")
async def run_analysis(request: Request):
    """执行专利多维度分析"""
    try:
        body = await request.json()
    except Exception:
        raw = await request.body()
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            return JSONResponse({"error": "请求格式错误"}, status_code=400)

    patents = body.get("patents", [])
    query = body.get("query", "")
    keywords = body.get("keywords", [])

    if not patents:
        # 如果没有传入专利数据，先检索
        if not keywords:
            keywords = extract_keywords(query)
        try:
            patents = await search_patents_real(keywords, limit=20)
        except Exception:
            patents = []

    if not patents:
        return JSONResponse({"error": "无法获取可回源专利数据，已配置专利接口未返回结果，请提供更具体的关键词"}, status_code=400)

    # 运行分析
    analyzer = PatentAnalyzer(patents, query, keywords)
    result = analyzer.run_all()

    return JSONResponse(result)

# ========== 专利交底书评估模块 ==========
import shutil
import tempfile
from fastapi import UploadFile, File, Form
from feature_extract import parse_disclosure, parse_file, validate_disclosure_content
from search_matrix import build_search_matrix
from ai_compare import compare_with_prior_art, add_triz_analysis
from innovation_mining import mine_innovations
from eval_report import generate_pdf_report

async def search_prior_art_lens(keywords: list, features: list, limit: int = 12) -> list:
    """
    使用已配置的 PatSnap/Lens API 搜索可回源专利，失败则抛出异常。
    """
    try:
        real_patents = await search_patents_real(keywords, limit=limit)
        if real_patents and len(real_patents) > 0:
            print(f"[Patent API] 获取到 {len(real_patents)} 条可回源专利数据")
            return real_patents
        raise RuntimeError(f"PatSnap/Lens API搜索无可回源结果（关键词: {', '.join(keywords[:3])}...）")
    except Exception as e:
        raise RuntimeError(f"PatSnap/Lens API搜索失败: {e}")

class EvaluateRequest(BaseModel):
    disclosure_text: str
    title: str = ""
    technical_field: str = ""
    include_report: bool = True

@app.get("/evaluate", response_class=HTMLResponse)
async def evaluate_page():
    """交底书评估页面"""
    with open(os.path.join(BASE_DIR, "..", "templates", "evaluate.html"), "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())

@app.post("/api/evaluate")
async def evaluate_disclosure(request: EvaluateRequest):
    """
    专利交底书评估端点
    输入：交底书文本
    输出：特征拆解 + 检索矩阵 + 新颖性/创造性评估 + 创新挖掘 + PDF报告
    """
    text = request.disclosure_text.strip()
    if not text:
        return JSONResponse({"error": "请提供交底书内容"}, status_code=400)

    if len(text) < 50:
        return JSONResponse({"error": "交底书内容过短，请提供至少50个字符的技术描述"}, status_code=400)

    try:
        # Step 1: 解析交底书 & 特征拆解
        disclosure = parse_disclosure(text)
        features = disclosure.get("features", [])

        if not features:
            return JSONResponse({
                "error": "未能从交底书中提取到足够的技术特征。请提供更详细的技术方案描述，包括'包括'、'采用'、'通过'等关键词的技术细节。"
            }, status_code=400)

        # Step 2: 构建检索矩阵
        search_mat = build_search_matrix(features, disclosure.get("keywords", []))

        # Step 3: PatSnap/Lens 检索对比专利
        all_keywords = search_mat.get("all_keywords", disclosure.get("keywords", []))
        prior_art = await search_prior_art_lens(all_keywords, features=features, limit=12)

        # Step 4: AI对比分析 (三步法) + TRIZ矛盾分析
        comparison = await compare_with_prior_art(features, prior_art)
        triz = await add_triz_analysis(features, comparison.get("comparison_matrix", []))
        comparison["triz_analysis"] = triz

        # Step 5: 创新挖掘
        innovation = mine_innovations(features, comparison)

        # Step 6: 生成PDF报告
        report_path = None
        if request.include_report:
            try:
                report_path = generate_pdf_report(
                    disclosure=disclosure,
                    comparison_result=comparison,
                    innovation_result=innovation,
                    search_matrix=search_mat,
                    output_path=_report_output_path("evaluate"),
                )
            except Exception as e:
                report_path = None  # 报告生成失败不影响API返回

        return JSONResponse({
            "status": "success",
            "source_summary": source_summary(prior_art),
            "source_status": get_source_status(),
            "disclosure_summary": {
                "title": disclosure.get("title", ""),
                "technical_field": disclosure.get("technical_field", ""),
                "technical_problem": disclosure.get("technical_problem", ""),
                "feature_count": len(features),
            },
            "features": features,
            "search_matrix": {
                "keywords": search_mat.get("all_keywords", [])[:20],
                "ipcs": search_mat.get("all_ipcs", [])[:10],
                "matrix_count": len(search_mat.get("matrix", {})),
            },
            "prior_art": {
                "total": len(prior_art),
                "patents": prior_art[:6],  # 返回前6篇
            },
            "novelty_assessment": comparison.get("novelty_assessment", {}),
            "creativity_assessment": comparison.get("creativity_assessment", {}),
            "comparison_matrix": comparison.get("comparison_matrix", []),
            "closest_prior_art": comparison.get("closest_prior_art"),
            "innovation_mining": {
                "combination_stats": innovation.get("combination_matrix", {}).get("statistics", {}),
                "technical_gaps": innovation.get("technical_gaps", [])[:3],
                "innovation_directions": innovation.get("innovation_directions", [])[:3],
                "expansion_potential": innovation.get("expansion_potential", {}),
            },
            "report_path": report_path,
        })

    except RuntimeError as e:
        # PatSnap/Lens 无结果或失败
        return JSONResponse({
            "error": "专利检索失败",
            "detail": str(e) + "\n\n请检查：1) PatSnap/智慧芽或 Lens 环境变量是否有效 2) 网络连接 3) 搜索关键词是否过于特殊",
        }, status_code=503)

    except Exception as e:
        import traceback
        traceback.print_exc()
        return JSONResponse({"error": f"评估过程出错: {str(e)}"}, status_code=500)

@app.post("/api/evaluate/upload")
async def evaluate_disclosure_upload(file: UploadFile = File(...)):
    """
    文件上传评估端点 — 客户直接上传交底书文件（Word/PDF/TXT）
    自动解析文件内容、校验交底书质量、执行完整评估流程
    """
    ALLOWED_EXTENSIONS = {".docx", ".pdf", ".txt"}
    MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB

    # 检查文件扩展名
    filename = file.filename or ""
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        return JSONResponse({
            "error": f"不支持的文件格式：{ext or '（无扩展名）'}",
            "detail": "请上传 .docx (Word)、.pdf 或 .txt 格式的专利交底书文件。"
        }, status_code=400)

    # 读取文件内容
    try:
        content = await file.read()
    except Exception:
        return JSONResponse({"error": "文件读取失败，请重新上传"}, status_code=400)

    if len(content) == 0:
        return JSONResponse({"error": "文件为空，请上传有效的文件"}, status_code=400)

    if len(content) > MAX_FILE_SIZE:
        return JSONResponse({
            "error": f"文件过大（{len(content) / 1024 / 1024:.1f}MB）",
            "detail": "文件大小不能超过 10MB，请压缩或拆分后上传。"
        }, status_code=400)

    # 保存到临时文件
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=ext, dir=tempfile.gettempdir()) as tmp:
            tmp.write(content)
            tmp_path = tmp.name

        # 解析文件
        try:
            text = parse_file(tmp_path)
        except ValueError as e:
            return JSONResponse({
                "error": "文件解析失败",
                "detail": str(e)
            }, status_code=400)

        # 校验内容质量
        validation = validate_disclosure_content(text)

        # 如果内容严重不足，返回提示信息
        if not validation["valid"]:
            return JSONResponse({
                "error": "交底书内容不完整",
                "validation": validation,
                "detail": (
                    "系统检测到上传的文件可能不是完整的专利交底书。\n\n"
                    + "\n".join(f"• {issue}" for issue in validation["issues"])
                    + "\n\n请上传包含以下部分的完整交底书：\n"
                    "1. 发明名称\n"
                    "2. 技术领域\n"
                    "3. 背景技术\n"
                    "4. 技术方案（核心技术特征）\n"
                    "5. 有益效果"
                )
            }, status_code=422)

        # 内容质量警告（不影响分析，但告知用户）
        warnings = validation.get("issues", [])

        # 执行完整的评估流程
        disclosure = parse_disclosure(text)
        features = disclosure.get("features", [])

        if not features:
            return JSONResponse({
                "error": "未能提取到足够的技术特征",
                "detail": (
                    "系统已从文件中识别出以下部分: " + "、".join(validation["found_sections"]) + "\n\n"
                    "但未能提取出足够的技术特征。请确认交底书包含具体的技术方案描述，"
                    "如'包括...模块'、'采用...方法'、'通过...实现'等技术细节。"
                ),
                "validation": validation
            }, status_code=400)

        # 构建检索矩阵
        search_mat = build_search_matrix(features, disclosure.get("keywords", []))

        # PatSnap/Lens 检索对比专利
        all_keywords = search_mat.get("all_keywords", disclosure.get("keywords", []))
        prior_art = await search_prior_art_lens(all_keywords, features=features, limit=12)

        # AI对比分析 + TRIZ矛盾分析
        comparison = await compare_with_prior_art(features, prior_art)
        triz = await add_triz_analysis(features, comparison.get("comparison_matrix", []))
        comparison["triz_analysis"] = triz

        # 创新挖掘
        innovation = mine_innovations(features, comparison)

        # 生成PDF报告
        report_path = None
        try:
            report_path = generate_pdf_report(
                disclosure=disclosure,
                comparison_result=comparison,
                innovation_result=innovation,
                search_matrix=search_mat,
                output_path=_report_output_path("upload"),
            )
        except Exception:
            pass  # 报告生成失败不影响结果返回

        # 将后端数据映射为前端期望的格式
        novelty = comparison.get("novelty_assessment") or {}
        creativity = comparison.get("creativity_assessment") or {}
        expansion = innovation.get("expansion_potential") or {}

        # 综合评分
        novelty_score = {"promising": 85, "medium_risk": 55, "high_risk": 25, "unknown": 50}.get(
            novelty.get("status", "unknown"), 50
        )
        inventiveness_score = {"non_obvious": 85, "partially_obvious": 55, "likely_obvious": 25, "unknown": 50}.get(
            creativity.get("step3", {}).get("obviousness", "unknown"), 50
        )
        overall_score = round((novelty_score + inventiveness_score) / 2)

        return JSONResponse({
            "status": "success",
            "filename": filename,
            "quality": {
                "score": validation["score"],
                "found_sections": validation["found_sections"],
                "section_count": len(validation["found_sections"]),
                "indicator_count": validation.get("indicator_count", 0),
            },
            "result": {
                "overall_score": overall_score,
                "novelty_score": novelty_score,
                "inventiveness_score": inventiveness_score,
                "source_summary": source_summary(prior_art),
                "source_status": get_source_status(),
                "novelty": {
                    "status": novelty.get("status", "unknown"),
                    "insight": novelty.get("summary", "新颖性评估完成"),
                    "details": novelty.get("differences") or ["已进行现有技术对比"],
                },
                "inventiveness": {
                    "step3_obviousness": (creativity.get("step3") or {}).get("obviousness", "unknown"),
                    "insight": (creativity.get("step3") or {}).get("reasoning", "创造性评估完成"),
                    "details": (creativity.get("step3") or {}).get("distinguishing_features", []) or ["已分析区别特征"],
                },
                "utility": {
                    "insight": "技术方案具有可实施性，建议补充具体实施例和实验数据以增强说服力。",
                    "details": ["方案描述完整" if validation["valid"] else "方案描述需完善"],
                },
                "comparison": {
                    "closest": (comparison.get("closest_prior_art") or {}).get("title", "无"),
                    "matrix": (comparison.get("comparison_matrix") or [])[:5],
                    "insight": "已完成与最接近现有技术的特征对比分析",
                },
                "innovation": {
                    "gaps": (innovation.get("technical_gaps") or [])[:3],
                    "directions": (innovation.get("innovation_directions") or [])[:3],
                    "insight": "已识别潜在创新机会与技术拓展方向",
                },
                "risks": {
                    "insight": "建议完善技术方案描述，补充实施例，明确保护范围",
                    "details": [w for w in warnings] if warnings else ["未发现明显风险"],
                },
                "report_path": report_path,
            },
            "report_path": report_path,
        })

    except RuntimeError as e:
        # PatSnap/Lens 无结果或失败
        return JSONResponse({
            "error": "专利检索失败",
            "detail": str(e) + "\n\n请检查：1) PatSnap/智慧芽或 Lens 环境变量是否有效 2) 网络连接 3) 搜索关键词是否过于特殊",
        }, status_code=503)

    finally:
        # 清理临时文件
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


@app.post("/api/evaluate/download")
async def download_eval_report(request: Request):
    """下载评估报告PDF"""
    try:
        body = await request.json()
    except Exception:
        raw = await request.body()
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            return JSONResponse({"error": "请求格式错误"}, status_code=400)

    report_path = body.get("report_id", "").strip() or body.get("file_path", "").strip()
    disclosure_text = body.get("disclosure_text", "").strip()
    filename_hint = body.get("filename", "专利评估报告").strip()

    if not report_path and not disclosure_text:
        return JSONResponse({"error": "请提供报告路径或交底书内容"}, status_code=400)

    try:
        # 只允许下载受控 reports 目录下的 PDF；兼容旧 file_path 字段但拒绝目录外路径。
        safe_report_path = _safe_report_path(report_path)
        if report_path and not safe_report_path:
            return JSONResponse({"error": "报告路径不在受控目录内，已拒绝读取"}, status_code=403)
        if safe_report_path and os.path.exists(safe_report_path):
            with open(safe_report_path, "rb") as f:
                pdf_content = f.read()
        elif disclosure_text:
            # 否则重新运行评估流程生成报告
            disclosure = parse_disclosure(disclosure_text)
            features = disclosure.get("features", [])
            search_mat = build_search_matrix(features, disclosure.get("keywords", []))
            all_keywords = search_mat.get("all_keywords", disclosure.get("keywords", []))
            prior_art = await search_prior_art_lens(all_keywords, features=features, limit=12)
            comparison = await compare_with_prior_art(features, prior_art)
            triz = await add_triz_analysis(features, comparison.get("comparison_matrix", []))
            comparison["triz_analysis"] = triz
            innovation = mine_innovations(features, comparison)

            report_path = generate_pdf_report(
                disclosure=disclosure,
                comparison_result=comparison,
                innovation_result=innovation,
                search_matrix=search_mat,
                output_path=_report_output_path("download"),
            )
            with open(report_path, "rb") as f:
                pdf_content = f.read()
        else:
            return JSONResponse({"error": "报告文件不存在"}, status_code=404)

        import urllib.parse
        safe_name = filename_hint[:20] if filename_hint else "未命名"
        encoded_filename = urllib.parse.quote(f"专利评估报告_{safe_name}.pdf")

        return Response(
            content=pdf_content,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}"
            }
        )

    except Exception as e:
        import traceback
        traceback.print_exc()
        return JSONResponse({"error": f"报告生成出错: {str(e)}"}, status_code=500)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "8000")))
