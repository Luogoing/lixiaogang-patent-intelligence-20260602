"""
检索矩阵构建模块
功能：基于技术特征构建关键词扩展和IPC/CPC分类映射，生成检索式
"""

# 同义词扩展词典
SYNONYM_DB = {
    "传感器": ["传感器", "sensor", "detector", "探头", "感应器", "检测装置", "测量元件"],
    "算法": ["算法", "algorithm", "模型", "model", "计算方法", "处理逻辑", "神经网络"],
    "无线": ["无线", "wireless", "蓝牙", "bluetooth", "WiFi", "射频", "RF", "通信模块"],
    "温度": ["温度", "temperature", "thermal", "热", "热量", "温控", "散热"],
    "电池": ["电池", "battery", "电芯", "蓄能", "储能", "电化学"],
    "控制": ["控制", "control", "调节", "调控", "管理", "controller"],
    "管理": ["管理", "management", "管控", "调度", "优化", "monitoring"],
    "数据": ["数据", "data", "信息", "信号", "参数", "变量"],
    "处理": ["处理", "processing", "运算", "计算", "分析", "滤波"],
    "传输": ["传输", "transmission", "通信", "通讯", "发送", "接收"],
    "存储": ["存储", "storage", "存储介质", "存储器", "memory", "缓存"],
    "检测": ["检测", "detection", "监测", "识别", "诊断", "监控"],
    "图像": ["图像", "image", "影像", "视觉", "picture", "photo"],
    "识别": ["识别", "recognition", "identification", "辨识", "detect"],
    "学习": ["学习", "learning", "训练", "机器学习", "深度学习", "neural"],
    "优化": ["优化", "optimization", "改进", "提升", "efficient"],
    "系统": ["系统", "system", "平台", "架构", "framework"],
    "装置": ["装置", "device", "equipment", "机构", "设备", "apparatus"],
    "方法": ["方法", "method", "工艺", "流程", "方式", "approach"],
    "模块": ["模块", "module", "单元", "组件", "单元", "part"],
    "电路": ["电路", "circuit", "电路结构", "电子电路", "PCB"],
    "电源": ["电源", "power", "供电", "电压", "电源管理"],
    "驱动": ["驱动", "driver", "驱动器", "motor", "电机"],
    "软件": ["软件", "software", "程序", "代码", "application"],
    "硬件": ["硬件", "hardware", "芯片", "processor", "处理器"],
    "安全": ["安全", "security", "防护", "保护", "加密", "safety"],
    "网络": ["网络", "network", "互联网", "云端", "cloud", "server"],
    "智能体": ["智能体", "agent", "multi-agent", "autonomous agent", "agentic"],
    "大模型": ["大模型", "large language model", "LLM", "foundation model", "generative AI"],
    "检索": ["检索", "retrieval", "search", "retrieval augmented generation", "RAG"],
    "证据": ["证据", "evidence", "traceability", "provenance", "citation"],
    "专利": ["专利", "patent", "prior art", "claim", "patent analytics"],
    "论文": ["论文", "NPL", "non-patent literature", "scholarly literature", "paper"],
    "情报": ["情报", "intelligence", "analytics", "competitive intelligence"],
    "RAG": ["RAG", "retrieval augmented generation", "evidence retrieval"],
}

# IPC/CPC分类映射
IPC_MAP = {
    "传感器": ["G01D", "G01B", "G01C", "G01F", "G01L", "G01P", "G01K"],
    "算法": ["G06F", "G06N", "G06Q", "G06T", "G06K"],
    "无线": ["H04B", "H04W", "H04L", "H01Q"],
    "温度": ["G01K", "F25B", "H05B", "F28D"],
    "电池": ["H01M", "H02J", "B60L"],
    "控制": ["G05B", "G05D", "G06F"],
    "管理": ["G06Q", "H02J", "G06F"],
    "数据": ["G06F", "H04L", "G06T"],
    "处理": ["G06F", "G06T", "G01R"],
    "传输": ["H04B", "H04L", "H04W"],
    "存储": ["G06F", "G11C", "G06K"],
    "检测": ["G01N", "G01R", "G01D", "G06T"],
    "图像": ["G06T", "G03B", "H04N"],
    "识别": ["G06K", "G06N", "G06T", "G10L"],
    "学习": ["G06N", "G06F"],
    "优化": ["G06F", "G05B", "G06N"],
    "系统": ["G06F", "H04L", "H04W"],
    "装置": ["H05K", "G06F", "B60L"],
    "方法": ["G06F", "G05B", "H04L"],
    "模块": ["H05K", "G06F", "H02M"],
    "电路": ["H02M", "H03K", "H05K"],
    "电源": ["H02M", "H02J", "H01M"],
    "驱动": ["H02P", "H02M", "B60L"],
    "软件": ["G06F", "G06Q"],
    "硬件": ["H05K", "G06F", "H01L"],
    "安全": ["H04L", "G06F", "H04W"],
    "网络": ["H04L", "H04W", "G06F"],
    "智能体": ["G06F", "G06N", "G06Q"],
    "大模型": ["G06F", "G06N"],
    "检索": ["G06F", "G06Q"],
    "证据": ["G06F", "G06Q"],
    "专利": ["G06Q", "G06F"],
    "论文": ["G06F", "G06Q"],
    "情报": ["G06Q", "G06F"],
    "RAG": ["G06F", "G06N"],
}


def expand_keywords(description: str) -> list:
    """根据描述扩展关键词（使用同义词库）"""
    keywords = set()
    desc_lower = description.lower()

    for term, synonyms in SYNONYM_DB.items():
        if term in description or term.lower() in desc_lower:
            keywords.update(synonyms)

    return list(keywords)


def map_to_ipc(description: str) -> list:
    """根据描述映射到IPC/CPC分类号"""
    ipcs = set()
    desc_lower = description.lower()

    for term, ipc_codes in IPC_MAP.items():
        if term in description or term.lower() in desc_lower:
            ipcs.update(ipc_codes)

    return list(ipcs)


def build_boolean_query(keywords: list, ipcs: list) -> str:
    """构建布尔检索式"""
    kw_part = " OR ".join(keywords[:8]) if keywords else ""
    ipc_part = " OR ".join(ipcs[:5]) if ipcs else ""

    parts = []
    if kw_part:
        parts.append(f"({kw_part})")
    if ipc_part:
        parts.append(f"({ipc_part})")

    if len(parts) == 2:
        return " AND ".join(parts)
    elif len(parts) == 1:
        return parts[0]
    return ""


def build_search_matrix(features: list, base_keywords: list = None) -> dict:
    """
    基于特征列表构建检索矩阵
    返回: {matrix, all_keywords, all_ipcs, queries}
    """
    matrix = {}
    all_keywords = _unique(base_keywords or [])
    all_ipcs = []
    queries = {}

    for feature in features:
        desc = feature.get("description", "")
        fid = feature.get("id", "?")

        # 扩展关键词
        kw = expand_keywords(desc)
        # 映射IPC
        ipcs = map_to_ipc(desc)

        # 添加原始描述中的技术术语
        raw_terms = _extract_technical_terms(desc)
        kw.extend(raw_terms)

        # Deduplicate
        kw = _unique(kw)
        ipcs = _unique(ipcs)

        matrix[fid] = {
            "description": desc,
            "keywords": kw,
            "classifications": ipcs,
            "query": build_boolean_query(kw, ipcs),
        }

        all_keywords = _unique(all_keywords + kw)
        all_ipcs = _unique(all_ipcs + ipcs)
        queries[fid] = build_boolean_query(kw, ipcs)

    # Also expand base keywords
    if base_keywords:
        for kw in base_keywords:
            synonyms = expand_keywords(kw)
            all_keywords = _unique(all_keywords + synonyms)

    return {
        "matrix": matrix,
        "all_keywords": all_keywords,
        "all_ipcs": all_ipcs,
        "queries": queries,
    }


def _unique(items: list) -> list:
    out = []
    seen = set()
    for item in items or []:
        value = str(item).strip()
        key = value.lower()
        if value and key not in seen:
            out.append(value)
            seen.add(key)
    return out


def _extract_technical_terms(text: str) -> list:
    """从描述中提取技术术语"""
    terms = []

    # Extract English technical terms
    en_pattern = r'[A-Za-z]{3,}'
    en_terms = re.findall(en_pattern, text)
    terms.extend(en_terms)

    # Extract Chinese compound terms (2-6 characters)
    cn_pattern = r'[\u4e00-\u9fff]{2,6}'
    cn_terms = re.findall(cn_pattern, text)
    terms.extend(cn_terms)

    # Filter out common non-technical words
    stop_terms = {"一种", "所述", "其中", "可以", "能够", "实现", "包括",
                  "通过", "采用", "设置", "用于", "具有", "进一步", "优选",
                  "具体", "上述", "以下", "方面", "涉及", "属于", "公开",
                  "本发明", "the", "and", "for", "with", "this", "that",
                  "from", "have", "been", "are", "was", "were", "being",
                  "will", "would", "could", "should", "shall", "can", "need"}

    return [t for t in terms if t not in stop_terms and len(t) >= 2]


import re  # Ensure re is imported for regex patterns
