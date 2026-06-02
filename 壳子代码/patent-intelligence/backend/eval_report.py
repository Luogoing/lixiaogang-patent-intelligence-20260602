"""
专利交底书评估 PDF 报告生成模块
"""
import os
import tempfile
import datetime
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm, cm
from reportlab.lib.colors import HexColor, black, white
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    PageBreak, KeepTogether, HRFlowable
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_JUSTIFY, TA_RIGHT
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

# ============ 字体注册 ============
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simsun.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    os.path.join(BASE_DIR, "fonts", "NotoSansSC-Regular.ttf"),
    os.path.join(BASE_DIR, "fonts", "NotoSansSC-Regular.otf"),
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
]
FONT_PATH = None
for candidate in FONT_CANDIDATES:
    if not os.path.exists(candidate):
        continue
    try:
        pdfmetrics.registerFont(TTFont("WQY", candidate, subfontIndex=0))
        FONT_PATH = candidate
        break
    except Exception:
        continue
if not FONT_PATH:
    raise RuntimeError("No usable Chinese font found for PDF report generation.")
pdfmetrics.registerFont(TTFont("WQYB", FONT_PATH, subfontIndex=0))  # 同字体用作加粗
pdfmetrics.registerFont(TTFont("WQYI", FONT_PATH, subfontIndex=0))  # 同字体用作斜体


def generate_pdf_report(
    disclosure: dict,
    comparison_result: dict,
    innovation_result: dict,
    search_matrix: dict,
    output_path: str = None,
) -> str:
    """
    生成专利交底书评估 PDF 报告
    """
    if not output_path:
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = os.path.join(tempfile.gettempdir(), f"patent_evaluation_report_{ts}.pdf")

    # Ensure the filename uses the registered font name
    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        topMargin=25 * mm,
        bottomMargin=20 * mm,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        title="专利交底书评估报告",
    )

    styles = _create_styles()
    story = []

    # === 封面 ===
    story.append(Spacer(1, 50 * mm))
    story.append(Paragraph("专利交底书评估报告", styles["ReportTitle"]))
    story.append(Spacer(1, 10 * mm))

    title = disclosure.get("title", "未命名技术方案")
    story.append(Paragraph(title, styles["ReportSubtitle"]))
    story.append(Spacer(1, 15 * mm))

    story.append(Paragraph(f"评估日期：{datetime.date.today().strftime('%Y年%m月%d日')}", styles["ReportBody"]))
    story.append(Paragraph(f"技术特征数：{len(disclosure.get('features', []))}", styles["ReportBody"]))
    story.append(Spacer(1, 5 * mm))
    story.append(HRFlowable(width="100%", thickness=1, color=HexColor("#CCCCCC")))
    story.append(Spacer(1, 10 * mm))
    story.append(Paragraph("本报告基于已配置的 PatSnap/Lens 专利检索接口生成；所有候选证据仍需人工核对权利要求、法律状态和原文。", styles["ReportSmall"]))
    story.append(Paragraph("本次分析使用了TRIZ发明问题解决理论进行技术矛盾识别与创新原理推荐，作为七大分析维度之一。", styles["ReportSmall"]))
    story.append(PageBreak())

    # === 目录 ===
    story.append(Paragraph("目  录", styles["ReportHeading1"]))
    story.append(Spacer(1, 5 * mm))
    sections = [
        "一、技术方案概述",
        "二、技术特征拆解",
        "三、检索策略与矩阵",
        "四、新颖性评估",
        "五、创造性判断（三步法）",
        "六、TRIZ矛盾分析",
        "七、对比专利详情",
        "八、创新挖掘与拓展方向",
        "九、综合结论与建议",
    ]
    for i, s in enumerate(sections):
        story.append(Paragraph(f"    {s}", styles["ReportBody"]))
    story.append(PageBreak())

    # === 一、技术方案概述 ===
    story.append(Paragraph("一、技术方案概述", styles["ReportHeading1"]))
    story.append(Spacer(1, 3 * mm))

    _add_field(story, "发明名称", disclosure.get("title", "—"), styles)
    _add_field(story, "技术领域", disclosure.get("technical_field", "—"), styles)
    _add_field(story, "技术问题", disclosure.get("technical_problem", "—"), styles)
    _add_field(story, "技术效果", disclosure.get("technical_effects", "—"), styles)

    sol = disclosure.get("technical_solution", "")
    if sol:
        story.append(Paragraph("技术方案：", styles["ReportHeading2"]))
        story.append(Paragraph(sol, styles["ReportBody"]))
    story.append(PageBreak())

    # === 二、技术特征拆解 ===
    story.append(Paragraph("二、技术特征拆解", styles["ReportHeading1"]))
    story.append(Spacer(1, 3 * mm))

    features = disclosure.get("features", [])
    if features:
        # 可用宽度 = A4(595pt) - 左右边距(2*57pt) - 余量 = 约471pt
        col_w = [30, 60, 381]
        data = [
            [Paragraph("序号", styles["ReportBody"]),
             Paragraph("类型", styles["ReportBody"]),
             Paragraph("技术特征描述", styles["ReportBody"])]
        ]
        type_names = {
            "component": "组件/装置", "method": "方法/算法",
            "parameter": "参数/条件", "material": "材料"
        }
        for f in features:
            data.append([
                Paragraph(f["id"], styles["ReportBody"]),
                Paragraph(type_names.get(f.get("type", "method"), f.get("type", "方法")), styles["ReportBody"]),
                Paragraph(f.get("description", "")[:150], styles["ReportBody"]),
            ])

        t = Table(data, colWidths=col_w)
        t.setStyle(_table_style())
        t.hAlign = "LEFT"
        story.append(t)
    else:
        story.append(Paragraph("未能提取到独立技术特征。", styles["ReportBody"]))
    story.append(PageBreak())

    # === 三、检索策略 ===
    story.append(Paragraph("三、检索策略与矩阵", styles["ReportHeading1"]))
    story.append(Spacer(1, 3 * mm))

    all_kw = search_matrix.get("all_keywords", [])
    all_ipcs = search_matrix.get("all_ipcs", [])

    _add_field(story, "数据源", "已配置的 PatSnap/Lens 专利接口；无可回源记录时不输出正式证据结论", styles)
    _add_field(story, "关键词", ", ".join(all_kw[:15]) if all_kw else "—", styles)
    _add_field(story, "IPC/CPC", ", ".join(all_ipcs[:10]) if all_ipcs else "—", styles)

    story.append(Paragraph("分特征检索矩阵：", styles["ReportHeading2"]))
    matrix = search_matrix.get("matrix", {})
    if matrix:
        # 可用宽度 = A4(595pt) - 左右边距(2*57pt) = 约481pt，留10pt余量
        col_w = [35, 40, 70, 326]
        mdata = [
            [Paragraph("特征", styles["ReportBody"]),
             Paragraph("关键词数", styles["ReportBody"]),
             Paragraph("分类号", styles["ReportBody"]),
             Paragraph("检索式", styles["ReportBody"])]
        ]
        for fid, info in matrix.items():
            query = info.get("query", "") or "—"
            if len(query) > 60:
                query = query[:57] + "..."
            mdata.append([
                Paragraph(fid, styles["ReportBody"]),
                Paragraph(str(len(info.get("keywords", []))), styles["ReportBody"]),
                Paragraph(", ".join(info.get("classifications", [])[:3]) or "—", styles["ReportBody"]),
                Paragraph(query, styles["ReportBody"]),
            ])
        mt = Table(mdata, colWidths=col_w)
        mt.setStyle(_table_style())
        mt.hAlign = "LEFT"
        story.append(mt)
    story.append(PageBreak())

    # === 四、新颖性评估 ===
    story.append(Paragraph("四、新颖性评估", styles["ReportHeading1"]))
    story.append(Spacer(1, 3 * mm))

    novelty = comparison_result.get("novelty_assessment", {})
    status = novelty.get("status", "unknown")
    status_labels = {
        "promising": ("前景良好", HexColor("#27AE60")),
        "medium_risk": ("中等风险", HexColor("#F39C12")),
        "high_risk": ("高风险", HexColor("#E74C3C")),
        "unknown": ("待评估", HexColor("#95A5A6")),
    }
    label, color = status_labels.get(status, ("待评估", HexColor("#95A5A6")))

    story.append(Paragraph(f"新颖性结论：{label}", styles["ReportHeading2"]))
    story.append(Paragraph(novelty.get("summary", "—"), styles["ReportBody"]))

    diffs = novelty.get("differences", [])
    if diffs:
        story.append(Paragraph("未被现有技术覆盖的区别特征：", styles["ReportHeading2"]))
        for d in diffs:
            story.append(Paragraph(f"• {d}", styles["ReportBody"]))
    story.append(PageBreak())

    # === 五、创造性判断 ===
    story.append(Paragraph("五、创造性判断（三步法）", styles["ReportHeading1"]))
    story.append(Spacer(1, 3 * mm))

    creativity = comparison_result.get("creativity_assessment", {})
    step1 = creativity.get("step1", {})
    step2 = creativity.get("step2", {})
    step3 = creativity.get("step3", {})

    story.append(Paragraph("Step 1 — 最接近的现有技术：", styles["ReportHeading2"]))
    story.append(Paragraph(f"文献：{step1.get('closest', '无')}", styles["ReportBody"]))

    story.append(Paragraph("Step 2 — 区别特征与技术问题：", styles["ReportHeading2"]))
    for df in step2.get("distinguishing_features", []):
        story.append(Paragraph(f"• {df}", styles["ReportBody"]))
    story.append(Paragraph(step2.get("technical_problem", ""), styles["ReportBody"]))

    story.append(Paragraph("Step 3 — 非显而易见性判断：", styles["ReportHeading2"]))
    obviousness_map = {
        "non_obvious": "具备创造性（非显而易见）",
        "partially_obvious": "创造性部分成立（需补充论证）",
        "likely_obvious": "创造性风险较高",
        "unknown": "无法判断",
    }
    story.append(Paragraph(obviousness_map.get(step3.get("obviousness", "unknown"), "—"), styles["ReportHeading2"]))
    story.append(Paragraph(step3.get("reasoning", ""), styles["ReportBody"]))
    story.append(PageBreak())

    # === 六、TRIZ矛盾分析 ===
    story.append(Paragraph("六、TRIZ矛盾分析", styles["ReportHeading1"]))
    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph("本次分析使用了TRIZ发明问题解决理论，作为七大分析维度之一。", styles["ReportSmall"]))

    triz = comparison_result.get("triz_analysis", {})
    if triz.get("triz_enabled") and triz.get("contradictions"):
        for c in triz["contradictions"]:
            story.append(Paragraph(f"技术矛盾：{c['conflict']}", styles["ReportHeading2"]))
            story.append(Paragraph(f"推荐发明原理：{c['recommended_principles']}", styles["ReportBody"]))
            if c.get("features_involved"):
                story.append(Paragraph(f"涉及特征：{', '.join(str(f) for f in c['features_involved'])}", styles["ReportBody"]))
    else:
        story.append(Paragraph("未检测到显著的技术矛盾，或特征数量不足以构建矛盾模型。", styles["ReportBody"]))
    story.append(PageBreak())

    # === 七、对比专利详情 ===
    story.append(Paragraph("七、对比专利详情", styles["ReportHeading1"]))
    story.append(Spacer(1, 3 * mm))

    comp_matrix = comparison_result.get("comparison_matrix", [])
    if comp_matrix:
        for i, pm in enumerate(comp_matrix[:6]):
            story.append(Paragraph(f"对比文献 {i + 1}：", styles["ReportHeading2"]))
            _add_field(story, "专利号", pm.get("publication_number", "—"), styles)
            _add_field(story, "名称", pm.get("title", "—"), styles)
            _add_field(story, "申请人", pm.get("applicant", "—"), styles)
            _add_field(story, "公开日", pm.get("publication_date", "—"), styles)
            _add_field(story, "来源", pm.get("source_name", "—"), styles)
            _add_field(story, "检索状态", pm.get("retrieval_status", "—"), styles)
            _add_field(story, "证据等级", pm.get("verification_status", "—"), styles)
            _add_field(story, "来源链接", pm.get("source_url") or pm.get("url", "—"), styles)
            _add_field(story, "匹配度", f"{pm.get('match_ratio', 0):.0%}（{pm.get('match_count', 0)}个特征匹配）", styles)
            story.append(Spacer(1, 3 * mm))
    else:
        story.append(Paragraph("未找到相关对比专利。", styles["ReportBody"]))
    story.append(PageBreak())

    # === 八、创新挖掘 ===
    story.append(Paragraph("八、创新挖掘与拓展方向", styles["ReportHeading1"]))
    story.append(Spacer(1, 3 * mm))

    # Technical gaps
    gaps = innovation_result.get("technical_gaps", [])
    if gaps:
        story.append(Paragraph("技术空白：", styles["ReportHeading2"]))
        for g in gaps:
            desc = g.get("description", str(g)) if isinstance(g, dict) else str(g)
            story.append(Paragraph(f"• {desc}", styles["ReportBody"]))
            if isinstance(g, dict) and g.get("opportunity"):
                story.append(Paragraph(f"  机会：{g['opportunity']}", styles["ReportBody"]))

    # Innovation directions
    directions = innovation_result.get("innovation_directions", [])
    if directions:
        story.append(Paragraph("创新方向推荐：", styles["ReportHeading2"]))
        for d in directions:
            story.append(Paragraph(f"【{d.get('direction', '')}】优先级：{d.get('priority', '')}", styles["ReportHeading2"]))
            story.append(Paragraph(d.get("description", ""), styles["ReportBody"]))
            for ex in d.get("examples", [])[:3]:
                story.append(Paragraph(f"  - {ex}", styles["ReportBody"]))

    # Expansion
    expansion = innovation_result.get("expansion_potential", {})
    story.append(Paragraph("拓展潜力评估：", styles["ReportHeading2"]))
    story.append(Paragraph(f"综合评分：{expansion.get('overall_score', '—')}  等级：{expansion.get('level', '—')}", styles["ReportBody"]))
    story.append(Paragraph(expansion.get("recommendation", ""), styles["ReportBody"]))
    story.append(PageBreak())

    # === 九、综合结论 ===
    story.append(Paragraph("九、综合结论与建议", styles["ReportHeading1"]))
    story.append(Spacer(1, 3 * mm))

    overall = expansion.get("overall_score", 50)
    if overall >= 75:
        conclusion = "该技术方案创新性较强，新颖性前景良好，创造性判断结果积极。建议尽快提交发明专利申请，并围绕核心技术构建专利组合。"
    elif overall >= 50:
        conclusion = "该技术方案具有一定创新性，但存在中等风险。建议完善技术方案的细节描述，补充实验数据支持创造性主张后提交申请。"
    else:
        conclusion = "该技术方案创新性不足，现有技术覆盖度较高。建议重新审视技术创新点，寻找新的技术突破口，或考虑以技术秘密方式保护。"

    story.append(Paragraph(conclusion, styles["ReportBody"]))
    story.append(Spacer(1, 5 * mm))

    strategy = expansion.get("patent_strategy", "")
    if strategy:
        story.append(Paragraph("专利策略建议：", styles["ReportHeading2"]))
        story.append(Paragraph(strategy, styles["ReportBody"]))

    story.append(Spacer(1, 10 * mm))
    story.append(HRFlowable(width="100%", thickness=1, color=HexColor("#CCCCCC")))
    story.append(Spacer(1, 5 * mm))
    story.append(Paragraph("免责声明：本报告由AI辅助生成，基于已配置检索接口返回的元数据和候选证据。报告内容仅供参考，不构成正式法律意见。高责任判断（侵权分析、授权前景评估等）需专利代理人或审查专家复核。", styles["ReportDisclaimer"]))

    # Build PDF
    doc.build(story)
    return output_path


# ============ 辅助函数 ============

def _create_styles():
    """创建报告样式"""
    styles = getSampleStyleSheet()

    font = "WQY"

    styles.add(ParagraphStyle(
        "ReportTitle",
        fontName="WQYB",
        fontSize=24,
        leading=32,
        textColor=HexColor("#1A237E"),
        spaceAfter=6,
        alignment=TA_CENTER,
    ))

    styles.add(ParagraphStyle(
        "ReportSubtitle",
        fontName=font,
        fontSize=14,
        leading=20,
        textColor=HexColor("#424242"),
        alignment=TA_CENTER,
    ))

    styles.add(ParagraphStyle(
        "ReportHeading1",
        fontName=font,
        fontSize=16,
        leading=22,
        textColor=HexColor("#1A237E"),
        spaceBefore=12,
        spaceAfter=6,
    ))

    styles.add(ParagraphStyle(
        "ReportHeading2",
        fontName=font,
        fontSize=12,
        leading=18,
        textColor=HexColor("#283593"),
        spaceBefore=8,
        spaceAfter=4,
    ))

    styles.add(ParagraphStyle(
        "ReportBody",
        fontName=font,
        fontSize=10,
        leading=14,
        spaceAfter=3,
        alignment=TA_JUSTIFY,
    ))

    styles.add(ParagraphStyle(
        "ReportSmall",
        fontName=font,
        fontSize=8,
        leading=11,
        textColor=HexColor("#757575"),
        alignment=TA_CENTER,
    ))

    styles.add(ParagraphStyle(
        "ReportFieldLabel",
        fontName=font,
        fontSize=10,
        textColor=HexColor("#424242"),
    ))

    styles.add(ParagraphStyle(
        "ReportFieldValue",
        fontName=font,
        fontSize=10,
        textColor=HexColor("#212121"),
    ))

    styles.add(ParagraphStyle(
        "ReportDisclaimer",
        fontName=font,
        fontSize=7,
        leading=10,
        textColor=HexColor("#9E9E9E"),
        alignment=TA_LEFT,
    ))

    return styles


def _add_field(story, label: str, value: str, styles):
    """添加字段行"""
    data = [[
        Paragraph(label, styles["ReportFieldLabel"]),
        Paragraph(value if value else "—", styles["ReportFieldValue"]),
    ]]
    t = Table(data, colWidths=[28 * mm, None])
    t.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('TOPPADDING', (0, 0), (-1, -1), 2),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(t)


def _table_style():
    """表格样式"""
    return TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), HexColor("#1A237E")),
        ('TEXTCOLOR', (0, 0), (-1, 0), white),
        ('FONTNAME', (0, 0), (-1, 0), "WQYB"),
        ('FONTSIZE', (0, 0), (-1, 0), 9),
        ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
        # 数据行字体
        ('FONTNAME', (0, 1), (-1, -1), "WQY"),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('BACKGROUND', (0, 1), (-1, -1), HexColor("#F5F5F5")),
        ('TEXTCOLOR', (0, 1), (-1, -1), black),
        ('FONTSIZE', (0, 1), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 0.5, HexColor("#CCCCCC")),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('LEFTPADDING', (0, 0), (-1, -1), 4),
        ('RIGHTPADDING', (0, 0), (-1, -1), 4),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [HexColor("#FFFFFF"), HexColor("#F5F5F5")]),
    ])
