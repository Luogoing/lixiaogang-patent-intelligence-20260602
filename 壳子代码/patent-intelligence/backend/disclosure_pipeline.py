"""
专利交底书自动化分析管道
完整流程: 交底书文本 → 特征拆解 → 构建检索式 → Lens搜索 → AI对比 → 生成报告

基于四阶九步方法论 + 三步法创造性判断
"""
import json
import re
import uuid
from datetime import datetime
from typing import Optional
from patent_search import search_lens

# ============================================================
# 同义词库 (用于检索扩展)
# ============================================================
SYNONYM_DB = {
    "电池": ["电池", "battery", "电芯", "cell", "蓄电池", "储能电池", "动力电池"],
    "热管理": ["热管理", "thermal management", "散热", "冷却", "cooling", "温度控制", "temperature control", "温控"],
    "传感器": ["传感器", "sensor", "detector", "探头", "感应器", "测量装置", "transducer"],
    "算法": ["算法", "algorithm", "模型", "model", "计算方法", "处理逻辑", "优化方法"],
    "无线": ["无线", "wireless", "蓝牙", "bluetooth", "WiFi", "射频", "RF"],
    "通信": ["通信", "communication", "传输", "transmission", "数据交互"],
    "控制": ["控制", "control", "调节", "调控", "管理", "调控系统"],
    "检测": ["检测", "detection", "监测", "monitoring", "识别", "recognition"],
    "材料": ["材料", "material", "复合材料", "composite", "涂层", "coating"],
    "结构": ["结构", "structure", "装置", "device", "组件", "component"],
}

# IPC 分类映射 (简化版，覆盖常见技术领域)
IPC_MAP = {
    "电池": ["H01M", "H01M10", "H01M50", "B60L50"],
    "热管理": ["H01M10/6", "F28D", "F25B", "H05K7/20"],
    "传感器": ["G01D", "G01B", "G01C", "G01F", "G01L", "G01K"],
    "算法": ["G06F", "G06N", "G06Q", "G06T", "G06K"],
    "无线": ["H04B", "H04W", "H04L"],
    "通信": ["H04L", "H04W", "H04B"],
    "控制": ["G05B", "G05D", "G06F"],
    "检测": ["G01D", "G01N", "G01R"],
    "材料": ["C08", "C09", "C22C", "B32B"],
    "结构": ["B60K", "B60R", "F16", "H05K"],
}


# ============================================================
# 阶段一: 交底书解析与特征拆解
# ============================================================

def parse_disclosure(text: str) -> dict:
    """解析交底书文本，提取结构化信息"""
    # 清理文本
    text = text.strip()
    if not text:
        raise ValueError("交底书内容为空")

    result = {
        "raw_text": text,
        "title": _extract_section(text, ["发明名称", "名称", "标题", "title"], fallback=_first_line(text)),
        "technical_field": _extract_section(text, ["技术领域", "field", "所属领域"], default="未明确说明"),
        "background": _extract_section(text, ["背景技术", "background", "现有技术", "现有状况"], default=""),
        "technical_problem": _extract_problem(text),
        "technical_solution": _extract_section(text, ["发明内容", "技术方案", "solution", "实施方式", "具体实施方式"], default=""),
        "technical_effects": _extract_section(text, ["有益效果", "技术效果", "效果", "有益之处", "advantage"], default=""),
        "core_invention_points": _extract_invention_points(text),
    }

    # 特征拆解
    result["features"] = decompose_features(result["technical_solution"])

    return result


def _extract_section(text: str, keywords: list, fallback: str = None, default: str = "") -> str:
    """根据关键词提取对应段落"""
    for kw in keywords:
        # 匹配中文和英文关键词
        patterns = [
            rf"【?{re.escape(kw)}】?[:：\n](.*?)(?=【|【?[\u4e00-\u9fa5]{{2,8}}】?[:：]|$)",
            rf"(?:^|\n)\s*{re.escape(kw)}\s*[:：\n](.*?)(?=\n\s*[\u4e00-\u9fa5]{{2,8}}\s*[:：]|\Z)",
        ]
        for pattern in patterns:
            m = re.search(pattern, text, re.DOTALL | re.IGNORECASE)
            if m:
                return m.group(1).strip()
    return fallback if fallback else default


def _first_line(text: str) -> str:
    """提取第一行作为标题"""
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    return lines[0] if lines else "未命名交底书"


def _extract_problem(text: str) -> str:
    """提取技术问题"""
    # 优先从背景技术中提取问题描述
    bg = _extract_section(text, ["背景技术", "background", "现有技术"])
    if bg:
        # 找包含"问题"、"缺陷"、"不足"的句子
        problem_patterns = [
            r"[存在问题|存在的|主要|技术|上述][^\n]{5,100}(?:问题|缺陷|不足|弊端|局限)",
            r"(?:然而|但是|但|可是|不过)[^\n]{5,100}(?:问题|缺陷|不足|弊端)",
            r"[^\n]{10,100}(?:问题|缺陷|不足|弊端|局限|难以|无法|不能)[^\n]{0,50}",
        ]
        for pattern in problem_patterns:
            m = re.search(pattern, bg)
            if m:
                return m.group(0).strip()
    
    # 从发明内容中找
    solution = _extract_section(text, ["发明内容", "技术方案"])
    if solution:
        m = re.search(r"(?:为解决|为解决上述|旨在解决|目的在于)[^\n]{5,100}", solution)
        if m:
            return m.group(0).strip()
    
    return "未明确描述技术问题"


def _extract_invention_points(text: str) -> list:
    """提取核心发明点"""
    points = []
    # 搜索发明点描述
    patterns = [
        r"(?:发明点|创新点|核心|关键在于|区别于|特点在于|其特征在于)[:：\n]([^\n]{10,200})",
        r"(?:本发明的|本实用新型的|本申请的)(?:目的|核心|关键|创新)[^\n]{10,200}",
    ]
    for pattern in patterns:
        for m in re.finditer(pattern, text):
            point = m.group(1) if m.lastindex else m.group(0)
            point = point.strip()
            if len(point) > 10 and point not in points:
                points.append(point)
    
    if not points:
        # 如果没找到明确的发明点，从技术方案中提取
        solution = _extract_section(text, ["发明内容", "技术方案", "具体实施方式"])
        if solution:
            sentences = re.split(r'[；;。]', solution)
            for s in sentences:
                s = s.strip()
                if 15 < len(s) < 200:
                    points.append(s)
                    if len(points) >= 3:
                        break
    
    return points[:5]


def decompose_features(solution_text: str) -> list:
    """将技术方案拆解为独立的技术特征 A, B, C, D..."""
    if not solution_text or len(solution_text) < 10:
        return [{"id": "A", "description": solution_text or "无技术方案", "type": "unknown", "is_novel": True}]

    features = []
    
    # 策略1: 按序号/编号拆分 (1) (2) (3) 或 ① ② ③ 或 步骤1 步骤2
    numbered = re.findall(r'[(（]\d+[)）]\s*([^\n;；。]{10,200})', solution_text)
    if len(numbered) >= 2:
        for i, desc in enumerate(numbered):
            features.append({
                "id": chr(65 + i),
                "description": desc.strip(),
                "type": _classify_feature(desc),
                "is_novel": True,
            })
        return features

    # 策略2: 按分号/句号拆分，过滤太短或太长的片段
    sentences = re.split(r'[；;。]', solution_text)
    for i, sent in enumerate(sentences):
        sent = sent.strip()
        # 清理序号前缀
        sent = re.sub(r'^[(（]\d+[)）]\s*', '', sent)
        sent = re.sub(r'^[①②③④⑤⑥⑦⑧⑨⑩]\s*', '', sent)
        if 10 < len(sent) < 500:
            features.append({
                "id": chr(65 + len(features)),
                "description": sent,
                "type": _classify_feature(sent),
                "is_novel": True,
            })
            if len(features) >= 8:  # 最多8个特征
                break

    # 策略3: 如果拆分后太少，回退到整段
    if len(features) < 2:
        features = [{
            "id": "A",
            "description": solution_text[:300],
            "type": _classify_feature(solution_text),
            "is_novel": True,
        }]

    return features


def _classify_feature(text: str) -> str:
    """判断特征类型"""
    text_lower = text.lower()
    if any(w in text for w in ["传感器", "sensor", "检测", "测量", "采集"]):
        return "sensor"
    elif any(w in text for w in ["算法", "algorithm", "模型", "计算", "处理"]):
        return "algorithm"
    elif any(w in text for w in ["无线", "wireless", "通信", "传输", "蓝牙"]):
        return "communication"
    elif any(w in text for w in ["控制", "control", "调节", "管理"]):
        return "control"
    elif any(w in text for w in ["结构", "装置", "device", "组件", "部件"]):
        return "structure"
    elif any(w in text for w in ["材料", "material", "涂层", "复合"]):
        return "material"
    return "method"


# ============================================================
# 阶段二: 检索策略构建
# ============================================================

def build_search_strategy(features: list, disclosure: dict) -> dict:
    """
    构建检索策略: 关键词扩展 + 检索式构建
    
    返回:
    {
        "queries": [主检索式, 补充检索式...],
        "keywords": [扩展后的关键词列表],
        "strategy_description": "策略说明"
    }
    """
    all_keywords = set()
    feature_queries = []

    for feature in features:
        desc = feature["description"]
        # 从同义词库扩展
        feature_kws = set()
        for term, synonyms in SYNONYM_DB.items():
            if term in desc:
                feature_kws.update(synonyms)
        
        # 提取原始技术术语
        raw_terms = _extract_technical_terms(desc)
        feature_kws.update(raw_terms)
        
        all_keywords.update(feature_kws)
        
        # 为每个特征构建子检索式
        if feature_kws:
            kw_part = " OR ".join(list(feature_kws)[:8])
            feature_queries.append(kw_part)

    # 主检索式: 所有特征关键词的 AND 组合（精确匹配）
    if feature_queries:
        main_query = " AND ".join(f"({q})" for q in feature_queries[:4])
    else:
        main_query = " ".join(list(all_keywords)[:10])

    # 补充检索式1: 宽泛匹配（OR 组合，提高召回率）
    broad_query = " OR ".join(list(all_keywords)[:15])

    # 补充检索式2: 标题+摘要加权检索 (multi_match 风格)
    core_terms = list(all_keywords)[:8]
    
    # 补充检索式3: 从交底书标题和技术领域提取
    title_terms = _extract_technical_terms(disclosure.get("title", ""))
    field_terms = _extract_technical_terms(disclosure.get("technical_field", ""))
    domain_query = " AND ".join(
        f"({t})" for t in list(set(title_terms + field_terms))[:5]
    ) if (title_terms or field_terms) else None

    strategy = {
        "queries": [main_query],
        "keywords": list(all_keywords),
        "broad_query": broad_query,
        "domain_query": domain_query,
        "feature_queries": feature_queries,
        "strategy_description": _describe_strategy(features, disclosure),
    }

    if domain_query:
        strategy["queries"].append(domain_query)
    strategy["queries"].append(broad_query)

    return strategy


def _extract_technical_terms(text: str) -> list:
    """从文本中提取技术术语"""
    if not text or len(text) < 3:
        return []
    
    terms = []
    # 中文技术术语 (2-6个汉字)
    cn_terms = re.findall(r'[\u4e00-\u9fa5]{2,6}', text)
    # 过滤常见停用词
    stop_words = {"一种", "包括", "所述", "其中", "该", "本", "通过", "用于", "具有",
                  "设置", "连接", "设有", "包括", "上述", "以下", "进一步", "优选",
                  "的", "和", "与", "或", "及", "其", "所"}
    for t in cn_terms:
        if t not in stop_words and len(t) >= 2:
            terms.append(t)
    
    # 英文术语
    en_terms = re.findall(r'[A-Za-z]{3,20}', text)
    for t in en_terms:
        if t.lower() not in {"the", "and", "for", "with", "from", "this", "that", "which"}:
            terms.append(t)
    
    return list(set(terms))[:20]


def _describe_strategy(features: list, disclosure: dict) -> str:
    """生成检索策略说明"""
    feature_ids = [f["id"] for f in features]
    return (
        f"基于{len(features)}个技术特征 ({', '.join(feature_ids)}) 构建检索矩阵，"
        f"采用同义词扩展 + 多检索式组合策略。"
        f"主检索式确保查准率，补充检索式提高查全率。"
    )


# ============================================================
# 阶段三: 执行 Lens 搜索
# ============================================================

async def execute_search(strategy: dict, limit: int = 15) -> dict:
    """
    执行多轮 Lens 搜索，合并去重结果
    
    返回:
    {
        "patents": [去重后的专利列表],
        "total_found": 各检索式命中数,
        "search_info": "搜索信息"
    }
    """
    all_patents = {}  # key = publication_number, value = patent
    total_counts = []

    for i, query in enumerate(strategy["queries"]):
        if not query or len(query) < 2:
            continue
        
        # 提取查询中的关键词用于搜索
        keywords = strategy["keywords"][:8] if strategy["keywords"] else [query[:50]]
        
        try:
            results = await search_lens(keywords, limit=limit)
            
            # 记录总命中数 (需要额外查询一次)
            total_counts.append(f"检索式{i+1}: {query[:60]}...")
            
            for p in results:
                pn = p.get("publication_number", "")
                if pn and pn not in all_patents:
                    p["search_query_index"] = i
                    all_patents[pn] = p
                    
        except Exception as e:
            print(f"[搜索管道] 检索式{i+1}失败: {e}")

    patents = list(all_patents.values())
    # 按相关性排序 (有英文摘要的优先，日期新的优先)
    patents.sort(key=lambda x: (
        1 if x.get("abstract", "N/A") != "N/A" else 0,
        x.get("publication_date", "0"),
    ), reverse=True)

    return {
        "patents": patents[:limit],
        "total_found": len(all_patents),
        "search_info": f"执行{len(strategy['queries'])}个检索式，去重后获取{len(all_patents)}条唯一结果",
        "queries_executed": total_counts,
    }


# ============================================================
# 阶段四: AI 对比分析 (特征覆盖矩阵 + 三步法)
# ============================================================

def compare_with_prior_art(features: list, patents: list) -> dict:
    """
    特征对比分析 - 模拟专利审查员的判断流程
    
    返回完整的对比分析结果
    """
    feature_coverage = []
    patent_scores = {}

    # 对每个特征，检查在所有对比专利中的覆盖情况
    for feature in features:
        fc = {
            "feature_id": feature["id"],
            "description": feature["description"][:150],
            "type": feature["type"],
            "patents": [],
        }

        for patent in patents[:8]:  # 最多对比8篇
            match = _evaluate_feature_match(feature["description"], patent)
            fc["patents"].append({
                "patent_number": patent["publication_number"],
                "title": patent.get("title", "")[:80],
                "coverage": match["coverage"],  # full/partial/none
                "matched_keywords": match["matched_keywords"],
                "confidence": match["confidence"],
            })

            # 累计专利得分
            pn = patent["publication_number"]
            score = {"full": 3, "partial": 1, "none": 0}.get(match["coverage"], 0)
            patent_scores[pn] = patent_scores.get(pn, 0) + score

        # 确定该特征的整体覆盖情况
        max_cov = "none"
        for p in fc["patents"]:
            if p["coverage"] == "full":
                max_cov = "full"
                break
            elif p["coverage"] == "partial" and max_cov != "full":
                max_cov = "partial"
        fc["overall_coverage"] = max_cov
        feature_coverage.append(fc)

    # 识别最接近的现有技术 (CPA)
    cpa = _identify_cpa(patent_scores, patents)

    # 新颖性判断
    novelty = _assess_novelty(feature_coverage, features)

    # 创造性判断 (三步法)
    creativity = _assess_creativity(feature_coverage, cpa, features, patents)

    return {
        "feature_coverage": feature_coverage,
        "closest_prior_art": cpa,
        "novelty_assessment": novelty,
        "creativity_assessment": creativity,
        "patent_ranking": sorted(patent_scores.items(), key=lambda x: x[1], reverse=True)[:5],
    }


def _evaluate_feature_match(feature_text: str, patent: dict) -> dict:
    """评估单个特征在专利中的覆盖情况"""
    # 构建搜索文本
    patent_text = (
        (patent.get("title", "") or "") + " " +
        (patent.get("abstract", "N/A") or "N/A")
    ).lower()
    
    feature_lower = feature_text.lower()
    
    # 提取特征中的关键词
    feature_terms = _extract_technical_terms(feature_text)
    if not feature_terms:
        feature_terms = re.findall(r'[\u4e00-\u9fa5]{2,8}', feature_text)
    
    if not feature_terms:
        return {"coverage": "none", "matched_keywords": [], "confidence": 0}
    
    matched = []
    for term in feature_terms:
        if term.lower() in patent_text:
            matched.append(term)
    
    ratio = len(matched) / max(len(feature_terms), 1)
    
    # 额外的语义匹配: 检查同义词
    synonym_bonus = 0
    for term in feature_terms:
        for syn_term, synonyms in SYNONYM_DB.items():
            if term == syn_term or term in synonyms:
                for syn in synonyms:
                    if syn.lower() in patent_text and syn.lower() not in [t.lower() for t in matched]:
                        synonym_bonus += 0.1
    
    ratio = min(ratio + synonym_bonus, 1.0)
    
    if ratio >= 0.7:
        coverage = "full"
    elif ratio >= 0.3:
        coverage = "partial"
    else:
        coverage = "none"
    
    return {
        "coverage": coverage,
        "matched_keywords": matched,
        "confidence": round(ratio, 2),
    }


def _identify_cpa(patent_scores: dict, patents: list) -> dict:
    """识别最接近的现有技术"""
    if not patent_scores:
        return None
    
    cpa_number = max(patent_scores, key=patent_scores.get)
    cpa_patent = next((p for p in patents if p["publication_number"] == cpa_number), None)
    
    if not cpa_patent:
        return None
    
    return {
        "patent_number": cpa_number,
        "title": cpa_patent.get("title", ""),
        "publication_date": cpa_patent.get("publication_date", ""),
        "applicant": cpa_patent.get("applicant", ""),
        "abstract": cpa_patent.get("abstract", "")[:200],
        "country": cpa_patent.get("country", ""),
        "url": cpa_patent.get("url", ""),
        "coverage_score": patent_scores[cpa_number],
    }


def _assess_novelty(feature_coverage: list, features: list) -> dict:
    """
    新颖性判断: 单篇全文覆盖原则
    如果任何单篇专利覆盖了全部特征 -> 新颖性被破坏
    """
    total_features = len(feature_coverage)
    if total_features == 0:
        return {"status": "unknown", "label": "无法判断", "reason": "未提取到技术特征"}
    
    # 统计每篇专利的全覆盖特征数
    patent_full_counts = {}
    for fc in feature_coverage:
        for p in fc["patents"]:
            if p["coverage"] == "full":
                pn = p["patent_number"]
                patent_full_counts[pn] = patent_full_counts.get(pn, 0) + 1
    
    max_full = max(patent_full_counts.values()) if patent_full_counts else 0
    
    if max_full == total_features:
        destroying = max(patent_full_counts, key=patent_full_counts.get)
        return {
            "status": "high_risk",
            "label": "❌ 新颖性存在高风险",
            "reason": f"存在单篇专利 (#{destroying}) 公开了全部{total_features}个技术特征",
            "destroying_patent": destroying,
            "score": 15,
        }
    elif max_full >= total_features * 0.75:
        return {
            "status": "medium_risk",
            "label": "⚠️ 新颖性存疑",
            "reason": f"最接近专利覆盖了{max_full}/{total_features}个核心特征，需仔细界定区别",
            "score": 45,
        }
    else:
        distinguishing = [fc["feature_id"] for fc in feature_coverage
                         if fc["overall_coverage"] != "full"]
        return {
            "status": "promising",
            "label": "✅ 具有新颖性潜力",
            "reason": f"存在{len(distinguishing)}个区别特征未被现有专利全文公开 ({', '.join(distinguishing)})",
            "distinguishing_features": distinguishing,
            "score": 80,
        }


def _assess_creativity(feature_coverage: list, cpa: dict, features: list, patents: list) -> dict:
    """
    创造性判断 - 三步法
    1. 确定最接近现有技术
    2. 找出区别特征和实际解决的技术问题
    3. 判断是否显而易见
    """
    if not cpa:
        return {
            "step1": "未找到足够接近的现有技术",
            "step2": "全部特征均可能构成区别",
            "step3": "创造性可能成立（缺少对比文件）",
            "conclusion": "✅ 创造性初步判断可能成立",
            "score": 75,
        }
    
    # Step 2: 区别特征 (CPA未覆盖的特征)
    cpa_number = cpa["patent_number"]
    distinguishing = []
    cpa_covered = []
    
    for fc in feature_coverage:
        cpa_match = next((p for p in fc["patents"] if p["patent_number"] == cpa_number), None)
        if cpa_match and cpa_match["coverage"] in ["full", "partial"]:
            cpa_covered.append(fc["feature_id"])
        else:
            distinguishing.append(fc["feature_id"])
    
    # Step 3: 检查区别特征是否被其他专利启示
    other_coverage = {}
    for fc in feature_coverage:
        if fc["feature_id"] in distinguishing:
            for p in fc["patents"]:
                if p["patent_number"] != cpa_number and p["coverage"] in ["full", "partial"]:
                    other_coverage[fc["feature_id"]] = p["patent_number"]
    
    if len(distinguishing) == 0:
        conclusion = "❌ 创造性可能不成立 — CPA覆盖了全部特征"
        score = 15
    elif other_coverage:
        conclusion = f"⚠️ 创造性存疑 — {len(other_coverage)}个区别特征可被其他文献启示 ({', '.join(other_coverage.keys())})"
        score = 40
    elif len(distinguishing) >= 2:
        conclusion = f"✅ 创造性可能成立 — {len(distinguishing)}个区别特征组合未被现有技术启示 ({', '.join(distinguishing)})"
        score = 80
    else:
        conclusion = f"⚠️ 创造性需进一步论证 — 仅1个区别特征 ({', '.join(distinguishing)})，需证明非显而易见"
        score = 55
    
    return {
        "step1_cpa": f"最接近专利: {cpa['title'][:60]} ({cpa_number})",
        "step1_covered": cpa_covered,
        "step2_distinguishing": distinguishing,
        "step2_technical_problem": f"基于区别特征({', '.join(distinguishing)})重新界定实际解决的技术问题",
        "step3_other_coverage": other_coverage,
        "step3_obviousness": "likely_obvious" if other_coverage else "non_obvious" if distinguishing else "fully_covered",
        "conclusion": conclusion,
        "score": score,
    }


# ============================================================
# 阶段五: 创新挖掘 (空白点分析)
# ============================================================

def mine_innovations(features: list, comparison: dict) -> dict:
    """
    基于特征组合矩阵挖掘创新空白点
    """
    from itertools import combinations
    
    feature_ids = [f["id"] for f in features]
    feature_map = {f["id"]: f for f in features}
    
    # 构建组合矩阵
    matrix = {}
    blanks = []
    
    for combo in combinations(feature_ids, 2):
        key = f"{combo[0]}+{combo[1]}"
        # 检查是否有专利同时覆盖这两个特征
        combo_covered = False
        covering_patent = None
        
        for fc in comparison["feature_coverage"]:
            if fc["feature_id"] in combo:
                for p in fc["patents"]:
                    if p["coverage"] in ["full", "partial"]:
                        # 检查另一特征是否也被同一专利覆盖
                        other_id = combo[1] if fc["feature_id"] == combo[0] else combo[0]
                        other_fc = next((f for f in comparison["feature_coverage"] if f["feature_id"] == other_id), None)
                        if other_fc:
                            other_match = next((pp for pp in other_fc["patents"] if pp["patent_number"] == p["patent_number"]), None)
                            if other_match and other_match["coverage"] in ["full", "partial"]:
                                combo_covered = True
                                covering_patent = p["patent_number"]
                                break
                if combo_covered:
                    break
        
        status = "covered" if combo_covered else "blank"
        matrix[key] = {
            "features": combo,
            "status": status,
            "covering_patent": covering_patent,
        }
        
        if not combo_covered:
            blanks.append(key)
    
    # 生成创新建议
    opportunities = []
    for blank_key in blanks:
        feat_a = feature_map.get(blank_key.split("+")[0])
        feat_b = feature_map.get(blank_key.split("+")[1])
        if feat_a and feat_b:
            opportunities.append({
                "combination": blank_key,
                "description": f"特征{feat_a['id']}({feat_a['type']}) + 特征{feat_b['id']}({feat_b['type']})",
                "rationale": "现有专利中未见此特征组合，构成潜在创新空白",
                "feasibility": _assess_feasibility(feat_a, feat_b),
                "next_steps": ["技术可行性验证", "现有二次确认检索", "补充实验设计"],
            })
    
    return {
        "matrix": matrix,
        "blank_count": len(blanks),
        "opportunities": opportunities[:5],
        "summary": f"在{len(matrix)}个特征组合中发现{len(blanks)}个潜在创新空白",
    }


def _assess_feasibility(feat_a: dict, feat_b: dict) -> str:
    """评估组合的技术可行性"""
    compatible_pairs = {
        ("sensor", "algorithm"), ("algorithm", "control"),
        ("sensor", "communication"), ("communication", "control"),
        ("structure", "material"), ("sensor", "structure"),
    }
    pair = (feat_a["type"], feat_b["type"])
    if pair in compatible_pairs or (pair[1], pair[0]) in compatible_pairs:
        return "高 - 技术类型兼容，容易结合"
    elif feat_a["type"] == feat_b["type"]:
        return "中 - 同类特征组合，需要创新思路"
    else:
        return "待评估 - 跨领域组合，需进一步验证"


# ============================================================
# 阶段六: 报告生成
# ============================================================

def generate_evaluation_report(disclosure: dict, search_results: dict, 
                                comparison: dict, innovations: dict) -> dict:
    """生成完整的交底书评估报告"""
    
    novelty = comparison.get("novelty_assessment", {})
    creativity = comparison.get("creativity_assessment", {})
    
    # 综合评分
    novelty_score = novelty.get("score", 50)
    creativity_score = creativity.get("score", 50)
    quality_score = _assess_disclosure_quality(disclosure)
    overall_score = round(novelty_score * 0.35 + creativity_score * 0.4 + quality_score * 0.25)
    
    report = {
        "trace_id": str(uuid.uuid4())[:8].upper(),
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "data_source": "PatSnap/Lens 可回源专利候选",
        
        # 基本信息
        "disclosure": {
            "title": disclosure.get("title", ""),
            "technical_field": disclosure.get("technical_field", ""),
            "technical_problem": disclosure.get("technical_problem", ""),
            "feature_count": len(disclosure.get("features", [])),
            "features": disclosure.get("features", []),
            "invention_points": disclosure.get("core_invention_points", []),
            "quality_score": quality_score,
        },
        
        # 检索信息
        "search": {
            "total_found": search_results.get("total_found", 0),
            "patents_analyzed": len(search_results.get("patents", [])),
            "search_info": search_results.get("search_info", ""),
            "queries_executed": search_results.get("queries_executed", []),
        },
        
        # 评分
        "scores": {
            "overall": overall_score,
            "novelty": novelty_score,
            "creativity": creativity_score,
            "quality": quality_score,
        },
        
        # 新颖性判断
        "novelty": novelty,
        
        # 创造性判断
        "creativity": creativity,
        
        # 特征对比矩阵
        "feature_coverage": comparison.get("feature_coverage", []),
        
        # 最接近现有技术
        "closest_prior_art": comparison.get("closest_prior_art"),
        
        # 相关专利列表
        "related_patents": search_results.get("patents", [])[:8],
        
        # 创新挖掘
        "innovation": innovations,
        
        # 风险评估
        "risks": _generate_risks(novelty, creativity, disclosure),
        
        # 最终建议
        "recommendation": _generate_recommendation(novelty, creativity, overall_score),
        
        # 免责声明
        "disclaimer": "本评估仅供参考，不构成正式查新报告或法律依据。建议咨询专业专利代理师进行最终评估。",
    }
    
    return report


def _assess_disclosure_quality(disclosure: dict) -> int:
    """评估交底书本身的质量"""
    score = 50  # 基础分
    
    # 有明确的技术问题 +20
    tp = disclosure.get("technical_problem", "")
    if tp and "未明确" not in tp and len(tp) > 10:
        score += 20
    
    # 有技术方案 +15
    ts = disclosure.get("technical_solution", "")
    if ts and len(ts) > 30:
        score += 15
    
    # 有益效果 +10
    te = disclosure.get("technical_effects", "")
    if te and len(te) > 10:
        score += 10
    
    # 有明确的发明点 +5
    ip = disclosure.get("core_invention_points", [])
    if len(ip) >= 2:
        score += 5
    
    # 特征数量合理 (2-6个) +加分
    fc = len(disclosure.get("features", []))
    if 2 <= fc <= 6:
        score += 5
    elif fc > 6:
        score += 2  # 太多特征可能过于细碎
    
    return min(score, 100)


def _generate_risks(novelty: dict, creativity: dict, disclosure: dict) -> list:
    """生成风险提示"""
    risks = []
    
    if novelty.get("status") == "high_risk":
        risks.append({
            "level": "high",
            "title": "新颖性风险",
            "detail": novelty.get("reason", "存在高度相似的现有技术"),
            "suggestion": "建议重新审视技术方案的核心创新点，或大幅修改技术特征组合",
        })
    
    if creativity.get("step3_obviousness") == "likely_obvious":
        risks.append({
            "level": "medium",
            "title": "创造性风险",
            "detail": creativity.get("conclusion", "区别特征可能被其他文献结合"),
            "suggestion": "建议补充预料不到的技术效果证明，或寻找新的区别特征组合",
        })
    
    if creativity.get("step3_obviousness") == "fully_covered":
        risks.append({
            "level": "high",
            "title": "创造性风险",
            "detail": "最接近专利覆盖了全部技术特征",
            "suggestion": "建议考虑完全不同的技术路径，或使用创新挖掘功能寻找空白方向",
        })
    
    # 通用建议
    if len(disclosure.get("features", [])) < 2:
        risks.append({
            "level": "low",
            "title": "交底书质量",
            "detail": "技术特征拆解较少，可能影响检索精度",
            "suggestion": "建议补充更多技术细节，细化技术方案的各个组成部分",
        })
    
    tp = disclosure.get("technical_problem", "")
    if "未明确" in tp:
        risks.append({
            "level": "medium",
            "title": "技术问题不明确",
            "detail": "未清晰描述要解决的技术问题",
            "suggestion": "建议明确说明现有技术的具体缺陷和本发明要解决的核心问题",
        })
    
    if not risks:
        risks.append({
            "level": "low",
            "title": "一般性提示",
            "detail": "初步评估结果乐观",
            "suggestion": "仍建议请专业专利代理师进行最终评估，确保权利要求的合理界定",
        })
    
    return risks


def _generate_recommendation(novelty: dict, creativity: dict, overall: int) -> str:
    """生成最终建议"""
    if overall >= 75:
        return (
            f"✅ 综合评分{overall}分，具有较好的新颖性和创造性潜力。"
            f"建议尽快整理完善交底书并提交专利申请。"
            f"注意在权利要求中突出区别特征({', '.join(creativity.get('step2_distinguishing', []))})。"
        )
    elif overall >= 50:
        return (
            f"⚠️ 综合评分{overall}分，存在一定风险。"
            f"建议: 1) 补充区分性技术描述 2) 强化区别特征的技术效果证明 "
            f"3) 考虑增加新的技术特征组合 4) 咨询专业代理师评估可行性"
        )
    else:
        return (
            f"❌ 综合评分{overall}分，风险较高。"
            f"建议: 1) 重新评估技术方案的创新性 2) 大幅修改技术特征 "
            f"3) 使用创新挖掘功能探索替代方向 4) 考虑完全不同的技术路径"
        )


# ============================================================
# 主入口: 一键分析
# ============================================================

async def analyze_disclosure(text: str, limit: int = 15) -> dict:
    """
    一键交底书分析 - 完整管道
    
    输入: 交底书文本
    输出: 完整评估报告
    """
    print("[管道] 阶段1/5: 解析交底书...")
    disclosure = parse_disclosure(text)
    print(f"  -> 标题: {disclosure['title']}")
    print(f"  -> 特征数: {len(disclosure['features'])}")
    
    print("[管道] 阶段2/5: 构建检索策略...")
    strategy = build_search_strategy(disclosure["features"], disclosure)
    print(f"  -> 关键词数: {len(strategy['keywords'])}")
    print(f"  -> 检索式数: {len(strategy['queries'])}")
    
    print("[管道] 阶段3/5: 执行Lens搜索...")
    search_results = await execute_search(strategy, limit=limit)
    print(f"  -> 获取专利: {len(search_results['patents'])} 条")
    
    if not search_results["patents"]:
        return {
            "status": "error",
            "message": "未能检索到相关专利，请调整交底书内容或关键词",
            "disclosure": disclosure,
        }
    
    print("[管道] 阶段4/5: 特征对比分析...")
    comparison = compare_with_prior_art(disclosure["features"], search_results["patents"])
    
    print("[管道] 阶段5/5: 创新挖掘与报告生成...")
    innovations = mine_innovations(disclosure["features"], comparison)
    report = generate_evaluation_report(disclosure, search_results, comparison, innovations)
    
    report["status"] = "success"
    return report
