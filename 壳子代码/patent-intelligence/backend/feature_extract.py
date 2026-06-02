"""
专利交底书解析与特征提取模块
功能：解析docx/pdf/txt文件，提取结构化交底书信息，拆解技术特征
"""
import re
import os
from typing import Optional


def parse_file(file_path: str) -> str:
    """根据文件扩展名选择解析方式，返回纯文本"""
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".docx":
        return parse_docx(file_path)
    elif ext == ".pdf":
        return parse_pdf(file_path)
    elif ext == ".txt":
        return parse_txt(file_path)
    else:
        raise ValueError(f"不支持的文件格式: {ext}")


def parse_docx(file_path: str) -> str:
    """解析Word文档"""
    try:
        from docx import Document
        doc = Document(file_path)
        paragraphs = []
        for p in doc.paragraphs:
            text = p.text.strip()
            if text:
                paragraphs.append(text)
        return "\n".join(paragraphs)
    except ImportError:
        raise ValueError("缺少python-docx库，请运行: pip install python-docx")
    except Exception as e:
        raise ValueError(f"Word文件解析失败: {e}")


def parse_pdf(file_path: str) -> str:
    """解析PDF文档"""
    try:
        from PyPDF2 import PdfReader
        reader = PdfReader(file_path)
        texts = []
        for page in reader.pages:
            t = page.extract_text()
            if t and t.strip():
                texts.append(t.strip())
        return "\n".join(texts)
    except ImportError:
        raise ValueError("缺少PyPDF2库，请运行: pip install PyPDF2")
    except Exception as e:
        raise ValueError(f"PDF文件解析失败: {e}")


def parse_txt(file_path: str) -> str:
    """解析TXT文档"""
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            return f.read()
    except UnicodeDecodeError:
        with open(file_path, "r", encoding="gbk") as f:
            return f.read()
    except Exception as e:
        raise ValueError(f"文本文件解析失败: {e}")


def extract_section(text: str, markers: list) -> str:
    """根据标题标记提取章节内容"""
    lines = text.split("\n")
    result = []
    in_section = False
    for line in lines:
        line_stripped = line.strip()
        if not in_section:
            for marker in markers:
                if marker in line_stripped:
                    in_section = True
                    result.append(line_stripped.replace(marker, "").strip())
                    break
        else:
            # Check if this line starts a new section
            is_new_section = False
            for marker in ["技术领域", "背景技术", "发明内容", "技术方案", "有益效果",
                           "具体实施方式", "附图说明", "权利要求", "摘要", "发明名称"]:
                if marker in line_stripped and len(line_stripped) < 30:
                    is_new_section = True
                    break
            if is_new_section:
                break
            result.append(line_stripped)
    return "\n".join(r for r in result if r)


def extract_title(text: str) -> str:
    """提取发明名称"""
    # Try section markers
    title = extract_section(text, ["发明名称", "专利名称", "名称"])
    if title and len(title) < 100:
        return title.strip()

    # Try first heading
    lines = text.split("\n")
    for line in lines:
        stripped = line.strip()
        if len(stripped) > 5 and len(stripped) < 100:
            if not stripped.startswith("技术") and not stripped.startswith("背景") and not stripped.startswith("发明"):
                return stripped
    return ""


def extract_field(text: str) -> str:
    """提取技术领域"""
    return extract_section(text, ["技术领域"])


def extract_problem(text: str) -> str:
    """提取技术问题（背景技术部分）"""
    bg = extract_section(text, ["背景技术", "现有技术", "技术背景"])
    if bg:
        # Extract the problem statement
        for marker in ["存在的问题", "不足之处", "然而", "但是", "缺陷", "缺点"]:
            idx = bg.find(marker)
            if idx != -1:
                return bg[idx:].strip()
        return bg.strip()

    # Try to find in invention content
    inv = extract_section(text, ["发明内容", "发明目的"])
    if inv:
        for marker in ["解决", "克服", "针对"]:
            idx = inv.find(marker)
            if idx != -1:
                end = inv.find("。", idx)
                if end != -1:
                    return inv[idx:end + 1].strip()
    return ""


def extract_solution(text: str) -> str:
    """提取技术方案"""
    # Try 技术方案 section first
    sol = extract_section(text, ["技术方案", "本发明提供", "本发明采用"])
    if sol and len(sol) > 20:
        return sol.strip()

    # Try 发明内容 section
    inv = extract_section(text, ["发明内容"])
    if inv:
        # Look for key phrases
        for marker in ["其特征在于", "包括", "采用", "通过", "提供一种", "设置有"]:
            idx = inv.find(marker)
            if idx != -1:
                return inv[idx:].strip()
        return inv.strip()

    # Search in full text
    for marker in ["其特征在于", "本发明包括", "本发明提供了一种"]:
        idx = text.find(marker)
        if idx != -1:
            end = idx + 500
            return text[idx:min(end, len(text))].strip()

    return ""


def extract_effects(text: str) -> str:
    """提取有益效果"""
    return extract_section(text, ["有益效果", "技术效果", "优点", "效果"])


def extract_invention_points(text: str) -> list:
    """提取核心发明点"""
    points = []
    # Look for "其特征在于" pattern
    pattern = r"其特征在于[，,：:\s]*([^\n。]{10,200})"
    matches = re.findall(pattern, text)
    if matches:
        points = [m.strip() for m in matches if len(m.strip()) > 10]

    if not points:
        # Look for numbered innovation points
        pattern2 = r"(?:创新点|发明点|特点|优势)[一二三四五六七八九十\d]*[：:]\s*([^\n。]{10,200})"
        matches2 = re.findall(pattern2, text)
        points = [m.strip() for m in matches2 if len(m.strip()) > 10]

    return points


def decompose_features(solution_text: str) -> list:
    """
    将技术方案拆解为独立技术特征 A, B, C...
    基于连接词和标点符号分割
    """
    if not solution_text:
        return []

    # Split by common technical connectors
    connectors = [
        "；", ";", "。", "\n",
        "，其特征在于", ",其特征在于",
        "，包括", ",包括",
        "，采用", ",采用",
        "，通过", ",通过",
        "，所述", ",所述",
        "；所述", ";所述",
    ]

    # Replace connectors with a unique delimiter
    split_text = solution_text
    for c in connectors:
        split_text = split_text.replace(c, "\x00")

    parts = [p.strip() for p in split_text.split("\x00") if p.strip()]

    features = []
    for i, part in enumerate(parts):
        if len(part) > 8:  # Filter trivial fragments
            features.append({
                "id": chr(65 + i),  # A, B, C, D...
                "description": part,
                "type": _classify_feature_type(part),
            })

    # Limit to reasonable number
    return features[:12]


def _classify_feature_type(text: str) -> str:
    """判断特征类型"""
    type_keywords = {
        "component": ["模块", "单元", "装置", "组件", "机构", "结构", "传感器", "处理器",
                       "电路板", "接口", "壳体", "支架", "底座"],
        "method": ["方法", "算法", "流程", "步骤", "计算", "处理", "分析", "识别",
                   "检测", "判断", "优化"],
        "parameter": ["温度", "压力", "电压", "电流", "频率", "速度", "浓度", "阈值",
                      "参数", "范围", "比例"],
        "material": ["材料", "涂层", "合金", "化合物", "聚合物", "陶瓷", "复合材料"],
    }

    for ftype, keywords in type_keywords.items():
        for kw in keywords:
            if kw in text:
                return ftype
    return "method"  # Default


def extract_keywords(text: str) -> list:
    """从交底书中提取检索关键词"""
    STOP_WORDS = {
        "的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都", "一", "一个",
        "上", "也", "很", "到", "说", "要", "去", "你", "会", "着", "没有", "看", "过",
        "问题", "请", "问", "一下", "什么", "这个", "那个", "怎么", "如何", "哪些",
        "本发明", "公开", "涉及", "属于", "领域", "技术", "提供", "包括", "采用",
        "通过", "所述", "其中", "可以", "能够", "实现", "具有", "设置", "用于",
        "一种", "进一步", "优选", "实施例", "方面", "上述", "以下", "具体",
        "随着", "特别是", "尤其", "然而", "但是", "因此", "从而",
        "本发明提供", "其特征在于",
    }

    # Extract compound Chinese terms (2-8 chars) that are likely technical terms
    import re
    raw_terms = re.findall(r'[\u4e00-\u9fff]{2,8}', text)
    
    # Filter stop words and short terms
    words = [w for w in raw_terms if w not in STOP_WORDS and len(w) >= 2]
    
    # Extract English technical terms
    en_terms = re.findall(r'[A-Za-z]{3,}', text)
    words.extend(en_terms)
    
    # Extract numbers+units (e.g., 5°C, 40%, 30分钟)
    num_terms = re.findall(r'\d+[%℃°msμA]', text)
    words.extend(num_terms)

    # Filter duplicates, keep order
    seen = set()
    unique_words = []
    for w in words:
        if w not in seen:
            seen.add(w)
            unique_words.append(w)

    return unique_words[:20]


def validate_disclosure_content(text: str) -> dict:
    """
    校验交底书内容质量
    返回: {valid: bool, score: int, found_sections: list, issues: list}
    """
    required_sections = [
        ("技术领域", ["技术领域", "本领域"]),
        ("背景技术", ["背景技术", "现有技术", "技术背景"]),
        ("技术方案", ["技术方案", "发明内容", "其特征在于", "本发明提供"]),
        ("有益效果", ["有益效果", "技术效果", "优点"]),
    ]

    found = []
    missing = []

    for section_name, markers in required_sections:
        found_section = False
        for marker in markers:
            if marker in text:
                found.append(section_name)
                found_section = True
                break
        if not found_section:
            missing.append(section_name)

    # Count quality indicators
    indicators = 0
    indicators += len(re.findall(r"包括|采用|通过|设置|连接|配置", text))  # Technical verbs
    indicators += len(re.findall(r"\d+\.?\d*[%℃°mmsμ]", text))  # Numbers with units
    indicators += len(re.findall(r"图\d|如图", text))  # Figure references

    score = 0
    score += len(found) * 20  # Max 80 from sections
    score += min(indicators * 2, 20)  # Max 20 from indicators

    issues = []
    if len(missing) > 0:
        issues.append(f"缺少必要章节：{', '.join(missing)}")
    if len(text) < 200:
        issues.append("交底书内容过短（少于200字符），建议提供更详细的技术方案")
    if indicators < 5:
        issues.append("技术细节不足，建议补充具体的技术特征、参数或实施方式")

    return {
        "valid": len(found) >= 2 and len(text) >= 200,
        "score": score,
        "found_sections": found,
        "missing_sections": missing,
        "indicator_count": indicators,
        "issues": issues,
    }


def parse_disclosure(text: str) -> dict:
    """
    解析专利交底书文本，返回结构化数据
    """
    title = extract_title(text)
    tech_field = extract_field(text)
    tech_problem = extract_problem(text)
    tech_solution = extract_solution(text)
    tech_effects = extract_effects(text)
    invention_points = extract_invention_points(text)
    features = decompose_features(tech_solution)
    keywords = extract_keywords(text)

    return {
        "raw_text": text,
        "title": title,
        "technical_field": tech_field,
        "technical_problem": tech_problem,
        "technical_solution": tech_solution,
        "technical_effects": tech_effects,
        "core_invention_points": invention_points,
        "features": features,
        "keywords": keywords,
    }
