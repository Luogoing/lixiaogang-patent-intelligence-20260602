"""
专利情报工具 - MVP v0.1
基于 FastAPI + 自然语言交互 + Google Patents 公开数据
"""
import json
import uuid
import time
import httpx
from datetime import datetime
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

app = FastAPI(title="专利情报工具 MVP", version="0.1")

ROOT = Path(__file__).resolve().parent.parent
app.mount("/static", StaticFiles(directory=str(ROOT / "frontend/static")), name="static")
templates = Jinja2Templates(directory=str(ROOT / "frontend/templates"))

DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)
SESSIONS_FILE = DATA_DIR / "sessions.json"

# ---- 数据模型 ----

class ChatMessage(BaseModel):
    role: str  # "user" | "assistant" | "system"
    content: str
    timestamp: float = 0

class PatentQuery(BaseModel):
    session_id: Optional[str] = None
    message: str

class PatentResult(BaseModel):
    publication_number: str
    title: str
    abstract: str
    assignee: str
    inventors: list[str]
    publication_date: str
    url: str
    relevance_score: float = 0.5
    similarity_notes: str = ""
    difference_notes: str = ""

class ServiceRecord(BaseModel):
    trace_id: str
    user_query: str
    patents: list[dict]
    timestamp: str
    feedback: str = ""

# ---- 辅助函数 ----

def load_sessions() -> dict:
    if SESSIONS_FILE.exists():
        return json.loads(SESSIONS_FILE.read_text())
    return {}

def save_sessions(sessions: dict):
    SESSIONS_FILE.write_text(json.dumps(sessions, ensure_ascii=False, indent=2))

def get_or_create_session(session_id: str | None) -> dict:
    sessions = load_sessions()
    if not session_id or session_id not in sessions:
        session_id = str(uuid.uuid4())[:8]
        sessions[session_id] = {
            "id": session_id,
            "messages": [],
            "created_at": datetime.now().isoformat(),
            "trace_id": str(uuid.uuid4())[:12],
            "state": "clarifying",  # clarifying -> searching -> results -> feedback
            "query_card": {},
            "search_results": [],
        }
        save_sessions(sessions)
    return sessions[session_id]

def update_session(session_id: str, updates: dict):
    sessions = load_sessions()
    if session_id in sessions:
        sessions[session_id].update(updates)
        save_sessions(sessions)

# ---- 专利数据API (Google Patents公开接口) ----

async def search_patents(query: str, max_results: int = 10) -> list[dict]:
    """通过 Google Patents 公开接口检索专利"""
    url = "https://patents.google.com/xhr/query"
    params = {
        "q": query,
        "num": max_results,
        "expr": "assignee+title+abstract",
        "lo": "en",
    }
    try:
        async with httpx.AsyncClient(timeout=15, headers={
            "User-Agent": "Mozilla/5.0 (compatible; PatentIntel/1.0)"
        }) as client:
            resp = await client.get(url, params=params)
            if resp.status_code == 200:
                data = resp.json()
                patents = []
                for item in data.get("patent", []):
                    pub_num = item.get("publicationNumber", "N/A")
                    title = item.get("title", {}).get("text", "N/A")
                    abstract = item.get("abstract", {}).get("text", "")
                    assignee = item.get("assignee", {}).get("name", "N/A") if isinstance(item.get("assignee"), dict) else "N/A"
                    pub_date = item.get("publicationDate", "N/A")
                    inventors = item.get("inventor", [])
                    if isinstance(inventors, list):
                        inventors = [i.get("name", "") for i in inventors if isinstance(i, dict)]
                    elif isinstance(inventors, str):
                        inventors = [inventors]
                    url_link = f"https://patents.google.com/patent/{pub_num}"
                    patents.append({
                        "publication_number": pub_num,
                        "title": title,
                        "abstract": abstract[:300],
                        "assignee": assignee,
                        "inventors": inventors,
                        "publication_date": pub_date,
                        "url": url_link,
                        "relevance_score": 0.5,
                        "similarity_notes": "基于关键词匹配度排序",
                        "difference_notes": "建议人工复核具体权利要求",
                    })
                return patents
    except Exception as e:
        print(f"[ERROR] Google Patents API: {e}")
    # 返回空结果
    return []

# ---- 需求澄清 Agent 逻辑 ----

def analyze_and_clarify(user_msg: str, state: str, query_card: dict) -> dict:
    """
    简单的规则型Agent：解析用户输入，生成任务卡，进行追问
    """
    response = {"reply": "", "state": state, "query_card": query_card}

    if state == "clarifying":
        # 尝试从输入中提取信息
        lower = user_msg.lower()
        keywords = []
        tech_area = ""
        applicants = []

        # 简单关键词提取（实际项目中用LLM会更好）
        tech_keywords = [
            "储氢", "气瓶", "氢能", "电池", "太阳能", "AI", "人工智能",
            "半导体", "芯片", "新能源", "碳纤维", "复合材料", "传感器",
            "无人机", "机器人", "区块链", "物联网", "5G", "量子",
        ]
        for kw in tech_keywords:
            if kw in lower or kw in user_msg:
                keywords.append(kw)

        if keywords:
            query_card["keywords"] = keywords
            query_card["tech_area"] = keywords[0]
            tech_area = keywords[0]

        # 状态推进
        if len(query_card) >= 2:
            query_string = " ".join(keywords)
            response["state"] = "searching"
            response["query_card"] = query_card
            response["reply"] = (
                f"已收到您的需求。我理解了以下信息：\n\n"
                f"- 技术领域：{tech_area}\n"
                f"- 关键词：{', '.join(keywords)}\n\n"
                f"现在开始为您检索相关专利情报...\n"
                f"[任务卡ID: {query_card.get('tech_area', 'tech')}]"
            )
        else:
            response["query_card"] = query_card
            response["reply"] = (
                "为了更好地帮您检索专利情报，请补充以下信息：\n\n"
                "1. 您关注的技术是什么？（例如：储氢气瓶、AI芯片、新能源电池）\n"
                "2. 您想了解什么？（例如：技术方向、竞争格局、是否有技术空白）\n"
                "3. 有没有特别关注的公司或申请人？\n\n"
                "您可以一次性回答，也可以先告诉我技术领域。"
            )

    elif state == "feedback":
        response["state"] = "clarifying"
        response["query_card"] = {}
        response["reply"] = "感谢您的反馈！您可以提出新的专利情报需求，我将为您重新检索。"

    return response

# ---- 页面路由 ----

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@app.get("/session/new")
async def new_session():
    session_id = str(uuid.uuid4())[:8]
    sessions = load_sessions()
    sessions[session_id] = {
        "id": session_id,
        "messages": [],
        "created_at": datetime.now().isoformat(),
        "trace_id": str(uuid.uuid4())[:12],
        "state": "clarifying",
        "query_card": {},
        "search_results": [],
    }
    save_sessions(sessions)
    return JSONResponse({"session_id": session_id})

# ---- API 接口 ----

@app.post("/api/chat")
async def chat(query: PatentQuery):
    """核心对话接口：接收用户消息，返回Agent回复"""
    session = get_or_create_session(query.session_id)
    session_id = session["id"]
    state = session.get("state", "clarifying")
    query_card = session.get("query_card", {})

    # 保存用户消息
    user_msg = ChatMessage(role="user", content=query.message, timestamp=time.time())
    session["messages"].append(user_msg.model_dump())

    # 分析并生成回复
    if state == "searching":
        # 执行专利检索
        search_query = " ".join(query_card.get("keywords", []))
        if not search_query:
            search_query = query.message

        patents = await search_patents(search_query)

        if patents:
            # 保存结果
            update_session(session_id, {
                "state": "results",
                "search_results": patents,
            })

            result_list = f"共找到 {len(patents)} 项相关专利\n\n"
            for i, p in enumerate(patents[:5], 1):
                result_list += (
                    f"--- {i}. {p['title']} ---\n"
                    f"公开号: {p['publication_number']}\n"
                    f"申请人: {p['assignee']}\n"
                    f"日期: {p['publication_date']}\n"
                    f"摘要: {p['abstract'][:100]}...\n"
                    f"相似度: {p['relevance_score']:.0%}\n"
                    f"详情: {p['url']}\n\n"
                )

            reply = (
                f"检索完成！{result_list}\n\n"
                "您希望我针对哪几项专利深入分析？或者您有什么其他问题？"
            )
        else:
            reply = "抱歉，未检索到相关专利。可能是关键词不够具体，或者Google Patents接口暂时不可用。\n\n您可以尝试更换关键词。"

    elif state == "clarifying":
        agent_resp = analyze_and_clarify(query.message, state, query_card)
        reply = agent_resp["reply"]
        update_session(session_id, {
            "state": agent_resp["state"],
            "query_card": agent_resp["query_card"],
        })

        if agent_resp["state"] == "searching":
            # 自动触发检索
            search_query = " ".join(agent_resp["query_card"].get("keywords", []))
            patents = await search_patents(search_query)
            if patents:
                update_session(session_id, {
                    "state": "results",
                    "search_results": patents,
                })
                result_list = f"共找到 {len(patents)} 项相关专利\n\n"
                for i, p in enumerate(patents[:5], 1):
                    result_list += (
                        f"--- {i}. {p['title']} ---\n"
                        f"公开号: {p['publication_number']}\n"
                        f"申请人: {p['assignee']}\n"
                        f"日期: {p['publication_date']}\n"
                        f"摘要: {p['abstract'][:100]}...\n"
                        f"详情: {p['url']}\n\n"
                    )
                reply += "\n\n" + result_list
                reply += "您希望我针对哪几项专利深入分析？或者您有什么其他问题？"

    elif state == "results":
        reply = (
            "以上是基于您当前需求的专利检索结果。\n\n"
            "您可以：\n"
            "1. 告诉我具体关注哪些专利，我会深入分析\n"
            "2. 调整检索条件重新搜索\n"
            "3. 提出新的问题\n"
            "4. 保存本次服务记录"
        )

    else:
        # 默认回到澄清状态
        reply = "请描述您的专利情报需求。"
        update_session(session_id, {"state": "clarifying", "query_card": {}})

    # 保存助手回复
    assistant_msg = ChatMessage(role="assistant", content=reply, timestamp=time.time())
    session["messages"].append(assistant_msg.model_dump())

    return JSONResponse({
        "session_id": session_id,
        "reply": reply,
        "state": session.get("state", "clarifying"),
    })

@app.get("/api/session/{session_id}")
async def get_session(session_id: str):
    sessions = load_sessions()
    if session_id in sessions:
        return JSONResponse(sessions[session_id])
    return JSONResponse({"error": "Session not found"}, status_code=404)

@app.get("/api/sessions")
async def list_sessions():
    sessions = load_sessions()
    result = []
    for sid, data in sessions.items():
        result.append({
            "id": sid,
            "trace_id": data.get("trace_id", ""),
            "created_at": data.get("created_at", ""),
            "message_count": len(data.get("messages", [])),
            "state": data.get("state", ""),
        })
    return JSONResponse({"sessions": result})

@app.post("/api/session/{session_id}/feedback")
async def submit_feedback(session_id: str, request: Request):
    body = await request.json()
    feedback = body.get("feedback", "")
    sessions = load_sessions()
    if session_id in sessions:
        sessions[session_id]["feedback"] = feedback
        sessions[session_id]["state"] = "feedback"
        save_sessions(sessions)

        # 生成服务记录
        record = ServiceRecord(
            trace_id=sessions[session_id].get("trace_id", "unknown"),
            user_query=sessions[session_id].get("messages", [{}])[0].get("content", "") if sessions[session_id].get("messages") else "",
            patents=[{"title": p.get("title", ""), "number": p.get("publication_number", "")} for p in sessions[session_id].get("search_results", [])],
            timestamp=datetime.now().isoformat(),
            feedback=feedback,
        )

        records_file = DATA_DIR / "service_records.json"
        records = json.loads(records_file.read_text()) if records_file.exists() else []
        records.append(record.model_dump())
        records_file.write_text(json.dumps(records, ensure_ascii=False, indent=2))

        return JSONResponse({"status": "ok", "trace_id": record.trace_id})
    return JSONResponse({"error": "Session not found"}, status_code=404)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
