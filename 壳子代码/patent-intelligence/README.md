# 专利情报工作台

面向专利情报检索、论文/NPL 元数据检索、交底书评估和 PDF 报告输出的 FastAPI 本地工作台。

本版本整合了三个来源的优点：

- `Luogoing/patent-intelligence`：轻量工作台、证据分级、数据源状态接口。
- `Luogoing/patsnap-patent-chat`：智慧芽/PatSnap 接口预留、脱敏和规范化思路。
- 原始壳子代码：交底书解析、TRIZ/三步法评估、PDF 报告生成。

## 启动

```powershell
Copy-Item .env.example .env.local
notepad .env.local
powershell -NoProfile -ExecutionPolicy Bypass -File .\start-local.ps1 -Port 8000 -HostAddress 127.0.0.1
```

打开：

- 工作台：http://127.0.0.1:8000/
- 健康检查：http://127.0.0.1:8000/api/health
- 数据源状态：http://127.0.0.1:8000/api/sources

工作台右上角有 `API 配置` 面板，可直接保存输入 API token、智慧芽/PatSnap、Lens、Semantic Scholar 和 Crossref 配置。保存值写入本地 `.env.local`，状态接口只返回是否已配置，不回显密钥。

## 数据源

专利：

- 智慧芽 / PatSnap：`PATSNAP_API_KEY`、`PATSNAP_ACCESS_TOKEN`、`ZHIHUIYA_API_KEY`、`ZHIHUIYA_ACCESS_TOKEN`
- Lens：`LENS_API_TOKEN` 或 `LENS_API_KEY`

论文/NPL：

- Semantic Scholar：公开元数据检索，`SEMANTIC_SCHOLAR_API_KEY` 可选。
- Crossref：公开 DOI 元数据检索，建议设置 `CROSSREF_MAILTO`。
- Google Scholar：仅提供人工复核链接，不做非官方抓取。

真实密钥只写入本机 `.env.local` 或运行环境变量，不要写进源码、README、提交历史或截图。

外部任务输入 API：

- `INPUT_API_TOKEN`：可选。配置后，`/api/input/*` 请求必须带 `Authorization: Bearer <token>`；未配置时本地 demo 可直接调用。

## 证据状态

每条专利或论文记录都会携带来源字段：

- `retrieval_status=fetched`：接口真实返回的元数据。
- `retrieval_status=generated`：无专利密钥或无结果时的演示/复核线索，不能引用为真实文献。
- `retrieval_status=review_link`：人工复核入口。
- `verification_status=verified`：来源元数据已命中，但权利要求、法律状态、同族信息仍需人工复核。
- `verification_status=demo/review_link`：仅用于定位下一轮检索入口。

## 主要接口

- `GET /api/health`：服务状态、专利源状态、论文源状态，不返回密钥。
- `GET /api/sources`：前端可展示的数据源状态。
- `GET /api/config/status`：前端配置面板使用，只返回配置状态。
- `POST /api/config/save`：保存本地 `.env.local` 配置；密钥不回显。
- `POST /api/input/analyze`：外部系统任务输入接口，同步返回 `trace_id`、`result`、`process_graph` 和 PDF 下载入口。
- `GET /api/input/runs/{trace_id}`：读取已持久化的任务结果。
- `GET /api/input/runs/{trace_id}/download`：下载该任务生成的 PDF。
- `POST /api/chat`：情报检索。可传 `include_patents` 和 `include_papers`。
- `POST /api/download`：下载情报 PDF。
- `POST /api/evaluate`：交底书文本评估。
- `POST /api/evaluate/upload`：上传 `.docx/.pdf/.txt` 交底书评估。
- `POST /api/evaluate/download`：下载受控 `reports/` 目录内的 PDF。

## 验证

当前交付已通过：

```powershell
.\.venv\Scripts\python.exe -m py_compile backend\app.py backend\patent_search.py backend\paper_search.py
.\.venv\Scripts\python.exe ..\..\03_checks\scorecard.py 5
```

`scorecard.py` 连续 5 轮检查健康状态、数据源状态、简化双模式 UI、专利/论文检索链路、PDF 下载和敏感信息扫描。当前输出在 `03_checks/scorecard_20260602.json`。

新版还会检查 `/api/input/analyze`、6 层 `process_graph`、任务持久化读取和按 `trace_id` 下载 PDF。
