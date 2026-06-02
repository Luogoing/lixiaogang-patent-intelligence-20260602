"""
专利情报 PDF 报告生成模块
使用 reportlab + 文泉驿中文字体
"""

import os
import io
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm, cm
from reportlab.lib.colors import HexColor, white, black
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    PageBreak, HRFlowable, KeepTogether
)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

# 字体配置
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FONT_CANDIDATES = [
    os.path.join(BASE_DIR, "fonts", "NotoSansSC-Regular.ttf"),
    os.path.join(BASE_DIR, "fonts", "NotoSansSC-Regular.otf"),
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simsun.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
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
pdfmetrics.registerFont(TTFont("WQYB", FONT_PATH, subfontIndex=0))  # 同一字体用作加粗

# 颜色方案
COLOR_PRIMARY = HexColor("#1a56db")
COLOR_DARK = HexColor("#1e40af")
COLOR_LIGHT = HexColor("#e8f0fe")
COLOR_GRAY = HexColor("#6b7280")
COLOR_GREEN = HexColor("#059669")
COLOR_RED = HexColor("#dc2626")
COLOR_BG = HexColor("#f5f7fa")
COLOR_BORDER = HexColor("#e5e7eb")


def _create_styles():
    """创建段落样式"""
    styles = {}
    
    styles["Title"] = ParagraphStyle(
        "CustomTitle",
        fontName="WQYB",
        fontSize=20,
        textColor=COLOR_PRIMARY,
        spaceAfter=6,
        alignment=1,  # 居中
    )
    
    styles["Subtitle"] = ParagraphStyle(
        "CustomSubtitle",
        fontName="WQY",
        fontSize=11,
        textColor=COLOR_GRAY,
        spaceAfter=20,
        alignment=1,
    )
    
    styles["SectionTitle"] = ParagraphStyle(
        "SectionTitle",
        fontName="WQYB",
        fontSize=14,
        textColor=COLOR_DARK,
        spaceBefore=16,
        spaceAfter=8,
        borderWidth=1,
        borderColor=COLOR_PRIMARY,
        borderPadding=4,
    )
    
    styles["BodyText"] = ParagraphStyle(
        "CustomBody",
        fontName="WQY",
        fontSize=10,
        textColor=black,
        spaceAfter=4,
        leading=16,
    )
    
    styles["SmallText"] = ParagraphStyle(
        "SmallText",
        fontName="WQY",
        fontSize=8,
        textColor=COLOR_GRAY,
        spaceAfter=2,
    )
    
    styles["PatentTitle"] = ParagraphStyle(
        "PatentTitle",
        fontName="WQYB",
        fontSize=11,
        textColor=COLOR_PRIMARY,
        spaceBefore=4,
        spaceAfter=2,
    )
    
    styles["MetaText"] = ParagraphStyle(
        "MetaText",
        fontName="WQY",
        fontSize=8,
        textColor=COLOR_GRAY,
        spaceAfter=2,
    )
    
    styles["AbstractText"] = ParagraphStyle(
        "AbstractText",
        fontName="WQY",
        fontSize=9,
        textColor=HexColor("#4b5563"),
        spaceAfter=4,
        leftIndent=12,
        rightIndent=12,
        leading=14,
    )
    
    return styles


def _divider():
    """创建分割线"""
    return HRFlowable(
        width="100%",
        thickness=0.5,
        color=COLOR_BORDER,
        spaceBefore=4,
        spaceAfter=4,
    )


def _patent_table(patents, styles):
    """创建专利列表表格"""
    if not patents:
        return Paragraph("未找到相关专利。", styles["BodyText"])
    
    data = []
    # 表头
    data.append([
        Paragraph("序号", styles["MetaText"]),
        Paragraph("专利标题", styles["MetaText"]),
        Paragraph("申请人", styles["MetaText"]),
        Paragraph("公开号", styles["MetaText"]),
        Paragraph("公开日", styles["MetaText"]),
        Paragraph("相关性", styles["MetaText"]),
    ])
    
    # 数据行
    for i, p in enumerate(patents, 1):
        score = p.get("relevance_score", 0)
        score_color = COLOR_GREEN if score > 0.7 else (HexColor("#d97706") if score > 0.5 else COLOR_RED)
        
        data.append([
            Paragraph(str(i), styles["BodyText"]),
            Paragraph(p.get("title", "N/A"), styles["BodyText"]),
            Paragraph(p.get("applicant", "N/A"), styles["BodyText"]),
            Paragraph(p.get("publication_number", "N/A"), styles["BodyText"]),
            Paragraph(p.get("publication_date", "N/A"), styles["BodyText"]),
            Paragraph(f"{score:.0%}", ParagraphStyle(
                "ScoreStyle",
                fontName="WQYB",
                fontSize=10,
                textColor=score_color,
                alignment=1,
            )),
        ])
    
    col_widths = [14*mm, 90*mm, 30*mm, 28*mm, 22*mm, 16*mm]
    
    table = Table(data, colWidths=col_widths, repeatRows=1)
    table.setStyle(TableStyle([
        # 表头样式
        ("BACKGROUND", (0, 0), (-1, 0), COLOR_PRIMARY),
        ("TEXTCOLOR", (0, 0), (-1, 0), white),
        ("FONTNAME", (0, 0), (-1, 0), "WQYB"),
        ("FONTSIZE", (0, 0), (-1, 0), 9),
        ("ALIGN", (0, 0), (-1, 0), "CENTER"),
        ("VALIGN", (0, 0), (-1, 0), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, 0), 6),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 6),
        
        # 数据行
        ("FONTNAME", (0, 1), (-1, -1), "WQY"),
        ("FONTSIZE", (0, 1), (-1, -1), 8),
        ("ALIGN", (0, 1), (0, -1), "CENTER"),
        ("ALIGN", (3, 1), (-1, -1), "CENTER"),
        ("VALIGN", (0, 1), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 1), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 1), (-1, -1), 4),
        
        # 交替行颜色
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [white, HexColor("#f9fafb")]),
        
        # 边框
        ("GRID", (0, 0), (-1, -1), 0.3, COLOR_BORDER),
        ("LINEBELOW", (0, 0), (-1, 0), 1, COLOR_DARK),
    ]))
    
    return table


def _patent_detail_section(patents, styles):
    """创建专利详情区块"""
    elements = []
    
    for i, p in enumerate(patents[:5], 1):  # 只显示前5篇详情
        elements.append(Paragraph(f"{i}. {p.get('title', 'N/A')}", styles["PatentTitle"]))
        
        meta = f"公开号: {p.get('publication_number', 'N/A')}  |  申请人: {p.get('applicant', 'N/A')}  |  发明人: {p.get('inventor', 'N/A')}  |  公开日: {p.get('publication_date', 'N/A')}"
        elements.append(Paragraph(meta, styles["MetaText"]))
        
        elements.append(Paragraph("摘要:", ParagraphStyle("Label", fontName="WQYB", fontSize=9, textColor=COLOR_DARK, spaceBefore=4)))
        elements.append(Paragraph(p.get("abstract", "N/A"), styles["AbstractText"]))
        
        # 相似点和差异点
        if p.get("similarity"):
            elements.append(Paragraph(f"相似点: {p['similarity']}", ParagraphStyle(
                "SimText", fontName="WQY", fontSize=8, textColor=COLOR_GREEN, spaceBefore=2
            )))
        if p.get("difference"):
            elements.append(Paragraph(f"差异点: {p['difference']}", ParagraphStyle(
                "DiffText", fontName="WQY", fontSize=8, textColor=COLOR_RED, spaceBefore=2
            )))
        
        elements.append(Spacer(1, 8))
    
    return elements


def generate_pdf_report(query, patents, keywords, report):
    """
    生成专利情报 PDF 报告
    返回 PDF 字节数据
    """
    buffer = io.BytesIO()
    styles = _create_styles()
    
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        topMargin=20*mm,
        bottomMargin=20*mm,
        leftMargin=20*mm,
        rightMargin=20*mm,
        title="专利情报分析报告",
        author="专利情报分析工具",
    )
    
    elements = []
    
    # === 标题区域 ===
    elements.append(Paragraph("专利情报分析报告", styles["Title"]))
    elements.append(Paragraph(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", styles["Subtitle"]))
    elements.append(_divider())
    
    # === 检索概况 ===
    elements.append(Paragraph("一、检索概况", styles["SectionTitle"]))
    
    elements.append(Paragraph(f"<b>检索问题：</b>{query}", styles["BodyText"]))
    elements.append(Paragraph(f"<b>关键词：</b>{'、'.join(keywords)}", styles["BodyText"]))
    elements.append(Paragraph(f"<b>检索结果：</b>共找到 <b>{len(patents)}</b> 篇相关专利", styles["BodyText"]))
    
    if report:
        elements.append(Paragraph(f"<b>摘要：</b>{report.get('summary', '')}", styles["BodyText"]))
    
    elements.append(Spacer(1, 8))
    
    # === 专利列表 ===
    elements.append(Paragraph("二、专利列表", styles["SectionTitle"]))
    elements.append(_patent_table(patents, styles))
    elements.append(Spacer(1, 12))
    
    # === 专利详情 ===
    if patents:
        elements.append(Paragraph("三、专利详情", styles["SectionTitle"]))
        elements.extend(_patent_detail_section(patents, styles))
    
    # === 申请人统计 ===
    if patents:
        elements.append(Paragraph("四、申请人分析", styles["SectionTitle"]))
        
        top_applicants = {}
        for p in patents:
            a = p.get("applicant", "N/A")
            top_applicants[a] = top_applicants.get(a, 0) + 1
        
        sorted_applicants = sorted(top_applicants.items(), key=lambda x: -x[1])
        
        app_data = []
        app_data.append([
            Paragraph("排名", styles["MetaText"]),
            Paragraph("申请人", styles["MetaText"]),
            Paragraph("专利数量", styles["MetaText"]),
        ])
        
        for i, (name, count) in enumerate(sorted_applicants[:10], 1):
            app_data.append([
                Paragraph(str(i), styles["BodyText"]),
                Paragraph(name, styles["BodyText"]),
                Paragraph(str(count), ParagraphStyle(
                    "CountStyle", fontName="WQYB", fontSize=10, textColor=COLOR_PRIMARY, alignment=1
                )),
            ])
        
        app_table = Table(app_data, colWidths=[16*mm, 130*mm, 30*mm])
        app_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), COLOR_PRIMARY),
            ("TEXTCOLOR", (0, 0), (-1, 0), white),
            ("FONTNAME", (0, 0), (-1, 0), "WQYB"),
            ("FONTSIZE", (0, 0), (-1, 0), 9),
            ("ALIGN", (0, 0), (-1, 0), "CENTER"),
            ("FONTNAME", (0, 1), (-1, -1), "WQY"),
            ("FONTSIZE", (0, 1), (-1, -1), 9),
            ("ALIGN", (0, 1), (0, -1), "CENTER"),
            ("ALIGN", (2, 1), (2, -1), "CENTER"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [white, HexColor("#f9fafb")]),
            ("GRID", (0, 0), (-1, -1), 0.3, COLOR_BORDER),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        elements.append(app_table)
    
    # === 建议与免责声明 ===
    elements.append(Spacer(1, 12))
    elements.append(Paragraph("五、建议与声明", styles["SectionTitle"]))
    
    if report:
        elements.append(Paragraph(f"<b>建议：</b>{report.get('recommendation', '')}", styles["BodyText"]))
    
    elements.append(Spacer(1, 8))
    elements.append(Paragraph(
        "免责声明：本报告为创新情报初筛/辅助分析，仅供参考，不构成正式法律意见。"
        "高责任判断（侵权分析、授权前景评估等）需专业专利代理人复核。"
        "专利数据来源可能包含模拟数据，正式使用前请核实。",
        ParagraphStyle("Disclaimer", fontName="WQY", fontSize=7, textColor=COLOR_GRAY, leading=12)
    ))
    
    # 页脚
    elements.append(Spacer(1, 12))
    elements.append(_divider())
    elements.append(Paragraph(
        "专利情报分析工具 | 基于 Agent 的开源创新协作专利情报系统",
        ParagraphStyle("Footer", fontName="WQY", fontSize=7, textColor=COLOR_GRAY, alignment=1)
    ))
    
    doc.build(elements)
    buffer.seek(0)
    return buffer.getvalue()
