"""
AI对比分析模块 — 新颖性与创造性判断（三步法）
功能：将交底书特征与检索到的可回源对比文献进行逐特征比对，给出新颖性和创造性评估。
"""

import re


STOP_TERMS = {
    "一种", "包括", "通过", "用于", "所述", "其中", "可以", "能够", "实现", "系统", "方法",
    "技术", "方案", "本发明", "提供", "进行", "完成", "形成", "输出", "输入", "判断",
    "multi", "agent", "analysis", "art", "prior",
    "the", "and", "for", "with", "from", "that", "this", "method", "system", "device",
}
WEAK_MATCH_TERMS = {"agent", "multi", "analysis", "art", "prior", "patent", "intelligence", "evidence", "system", "method"}
STRONG_MATCH_TERMS = {"rag", "retrieval augmented generation", "multi-agent", "ai agent", "patent intelligence", "evidence traceability", "evidence retrieval", "prior art"}


async def compare_with_prior_art(features: list, prior_art: list) -> dict:
    """
    执行新颖性三步法 + 创造性判断
    基于逐特征术语覆盖、证据片段和来源元数据进行启发式评分（无需外部LLM）
    """
    if not prior_art:
        return {
            "novelty_assessment": {"status": "unknown", "summary": "未找到对比文献，无法评估新颖性"},
            "creativity_assessment": {"step3": {"obviousness": "unknown", "reasoning": "无对比文献"}},
            "comparison_matrix": [],
            "closest_prior_art": None,
        }

    # Step 1: 特征匹配 — 为每篇对比专利计算与交底书特征的匹配度
    comparison_matrix = []
    closest_score = 0
    closest_patent = None

    for patent in prior_art:
        patent_title = patent.get("title", "未知专利")
        patent_abstract = patent.get("abstract", "") or ""
        patent_claims = patent.get("claims", "") or patent.get("claim_text", "") or ""
        patent_full_text_raw = " ".join([
            patent_title,
            patent_abstract,
            patent_claims,
            patent.get("applicant", "") or "",
        ])
        patent_full_text = patent_full_text_raw.lower()
        patent_terms = _extract_terms(patent_full_text)

        feature_matches = []
        match_count = 0
        confidence_sum = 0.0

        for feature in features:
            fid = feature.get("id", "?")
            desc = feature.get("description", "")

            feature_terms = _extract_terms(desc)
            matched_terms = _matched_terms(feature_terms, patent_full_text_raw, patent_terms)
            missing_terms = [term for term in feature_terms if term not in matched_terms][:10]

            if not feature_terms:
                matched = False
                confidence = 0.0
            else:
                term_ratio = len(matched_terms) / len(feature_terms)
                title_bonus = 0.12 if _matched_terms(feature_terms, patent_title.lower(), _extract_terms(patent_title)) else 0
                abstract_bonus = 0.08 if matched_terms and patent_abstract else 0
                source_bonus = 0.05 if patent.get("verification_status") == "verified" else 0
                confidence = min(term_ratio + title_bonus + abstract_bonus + source_bonus, 1.0)
                strong_hit = any(term.lower() in STRONG_MATCH_TERMS for term in matched_terms)
                meaningful_hits = [term for term in matched_terms if term.lower() not in WEAK_MATCH_TERMS]
                matched = (strong_hit and confidence >= 0.2) or (confidence >= 0.28 and len(meaningful_hits) >= 2)

            if matched:
                match_count += 1
            confidence_sum += confidence
            coverage = _coverage_status(confidence, matched)
            snippet = _evidence_snippet(patent_abstract or patent_title, matched_terms)

            feature_matches.append({
                "feature_id": fid,
                "feature_desc": feature.get("description", "")[:80],
                "matched": matched,
                "confidence": round(confidence, 2),
                "coverage": coverage,
                "matched_terms": matched_terms[:10],
                "missing_terms": missing_terms,
                "evidence_snippet": snippet,
                "evidence_fields": _evidence_fields(patent, bool(patent_claims), bool(patent_abstract)),
                "patent_abstract_hit": snippet if matched else "",
            })

        # 该专利整体匹配度：按每个特征的置信度平均，避免只按命中特征数粗判。
        overall_match = confidence_sum / len(features) if features else 0

        comparison_matrix.append({
            "publication_number": patent.get("publication_number", ""),
            "title": patent_title,
            "applicant": patent.get("applicant", ""),
            "publication_date": patent.get("publication_date", ""),
            "source_id": patent.get("source_id", ""),
            "source_name": patent.get("source_name", ""),
            "source_url": patent.get("source_url", patent.get("url", "")),
            "retrieval_status": patent.get("retrieval_status", ""),
            "verification_status": patent.get("verification_status", ""),
            "verification_note": patent.get("verification_note", ""),
            "feature_matches": feature_matches,
            "match_count": match_count,
            "match_ratio": round(overall_match, 2),
            "match_basis": "title/abstract/claims metadata term coverage",
            "url": patent.get("url", ""),
        })

        # Track closest
        if overall_match > closest_score:
            closest_score = overall_match
            closest_patent = {
                "publication_number": patent.get("publication_number", ""),
                "title": patent_title,
                "match_ratio": round(overall_match, 2),
                "matched_features": match_count,
                "total_features": len(features),
                "source_name": patent.get("source_name", ""),
                "source_url": patent.get("source_url", patent.get("url", "")),
                "verification_status": patent.get("verification_status", ""),
                "url": patent.get("url", ""),
            }

    # Sort by relevance
    comparison_matrix.sort(key=lambda x: x["match_ratio"], reverse=True)

    # Step 2: 新颖性判断
    novelty = _assess_novelty(comparison_matrix, features)

    # Step 3: 创造性判断（三步法最后一步 — 非显而易见性）
    creativity = _assess_creativity(closest_patent, features, comparison_matrix)

    return {
        "novelty_assessment": novelty,
        "creativity_assessment": creativity,
        "comparison_matrix": comparison_matrix[:10],
        "closest_prior_art": closest_patent,
    }


def _extract_terms(text: str) -> list:
    """提取文本中的技术术语"""
    terms: list[str] = []
    text = text or ""
    lowered = text.lower()

    if "multi-agent" in lowered or ("multi" in lowered and "agent" in lowered):
        terms.append("multi-agent")
        terms.append("ai agent")
    if "ai agent" in lowered or "agentic" in lowered:
        terms.append("ai agent")
    if "prior art" in lowered or ("prior" in lowered and "art" in lowered):
        terms.append("prior art")
    if "patent" in lowered and "intelligence" in lowered:
        terms.append("patent intelligence")
    if "evidence" in lowered and "traceability" in lowered:
        terms.append("evidence traceability")
    if "rag" in lowered:
        terms.append("rag")
    if "retrieval augmented generation" in lowered:
        terms.append("retrieval augmented generation")

    english = [item.lower() for item in re.findall(r"[A-Za-z][A-Za-z0-9_-]{2,}", text)]
    terms.extend(item for item in english if item not in STOP_TERMS)

    # 中文没有分词器时，用关键技术后缀和 2-6 字窗口混合抽取，避免整句被当作一个词。
    cn_chunks = re.findall(r"[\u4e00-\u9fff]{2,}", text)
    suffix_pattern = r"[\u4e00-\u9fff]{2,12}(?:系统|方法|模块|模型|算法|检索|证据|智能体|专利|论文|交底书|流程|接口|数据|报告|评估|分析|策略|特征|风险|链路)"
    for term in re.findall(suffix_pattern, text):
        if term not in STOP_TERMS:
            terms.append(term[-12:])
    for chunk in cn_chunks:
        for size in (6, 4, 3, 2):
            if len(chunk) < size:
                continue
            for idx in range(0, len(chunk) - size + 1):
                term = chunk[idx:idx + size]
                if term not in STOP_TERMS:
                    terms.append(term)

    deduped = []
    for term in terms:
        value = term.strip().lower()
        if len(value) < 2 or value in STOP_TERMS:
            continue
        if value not in deduped:
            deduped.append(value)
    return deduped[:30]


def _matched_terms(feature_terms: list[str], patent_text: str, patent_terms: list[str]) -> list[str]:
    original_text = patent_text or ""
    patent_text = original_text.lower()
    patent_term_set = {term.lower() for term in patent_terms}
    matched = []
    for term in feature_terms:
        value = term.lower()
        if value == "rag":
            if _term_in_text(value, patent_text, original_text):
                matched.append(term)
            continue
        if _term_in_text(value, patent_text, original_text) or value in patent_term_set:
            matched.append(term)
            continue
        # 中文短词允许被更长术语包含。
        if not value.isascii() and any(value in item for item in patent_term_set):
            matched.append(term)
    return matched[:15]


def _term_in_text(term: str, text: str, original_text: str = "") -> bool:
    if not term:
        return False
    if term.lower() == "rag":
        return (
            re.search(r"(?<![A-Za-z0-9])RAG(?![A-Za-z0-9])", original_text or "") is not None
            or "retrieval augmented generation" in text
        )
    if term.isascii():
        if "-" in term:
            flexible = re.escape(term).replace(r"\-", r"[-\s]+")
            return re.search(rf"(?<![A-Za-z0-9]){flexible}(?![A-Za-z0-9])", text) is not None
        if " " in term:
            flexible = r"[-\s]+".join(re.escape(part) for part in term.split())
            return re.search(rf"(?<![A-Za-z0-9]){flexible}(?![A-Za-z0-9])", text) is not None
        if "_" in term:
            return term in text
        return re.search(rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])", text) is not None
    return term in text


def _coverage_status(confidence: float, matched: bool) -> str:
    if not matched:
        return "none"
    if confidence >= 0.72:
        return "full"
    if confidence >= 0.42:
        return "partial"
    return "implied"


def _evidence_snippet(text: str, matched_terms: list[str]) -> str:
    text = " ".join((text or "").split())
    if not text:
        return ""
    lowered = text.lower()
    for term in matched_terms:
        if term.isascii() and "-" in term:
            flexible = re.escape(term.lower()).replace(r"\-", r"[-\s]+")
            found = re.search(rf"(?<![A-Za-z0-9]){flexible}(?![A-Za-z0-9])", lowered)
            idx = found.start() if found else -1
        elif term.isascii() and " " not in term and "_" not in term:
            found = re.search(rf"(?<![A-Za-z0-9]){re.escape(term.lower())}(?![A-Za-z0-9])", lowered)
            idx = found.start() if found else -1
        else:
            idx = lowered.find(term.lower())
        if idx >= 0:
            start = max(0, idx - 70)
            end = min(len(text), idx + len(term) + 120)
            return text[start:end]
    return text[:180]


def _evidence_fields(patent: dict, has_claims: bool, has_abstract: bool) -> list[str]:
    fields = ["title"]
    if has_abstract:
        fields.append("abstract")
    if has_claims:
        fields.append("claims")
    if patent.get("applicant"):
        fields.append("applicant")
    return fields


def _assess_novelty(comparison_matrix: list, features: list) -> dict:
    """
    新颖性判断
    - 如果没有任何对比文献匹配到全部特征 → 具备新颖性
    - 如果有对比文献匹配到所有特征 → 新颖性风险高
    """
    if not comparison_matrix:
        return {
            "status": "promising",
            "summary": "未检索到相关对比文献，初步判断具备新颖性。",
            "differences": ["无对比文献"],
        }

    best_match = comparison_matrix[0]
    best_ratio = best_match["match_ratio"]
    total = len(features)

    if best_ratio >= 0.75 and best_match["match_count"] >= total:
        return {
            "status": "high_risk",
            "summary": f"发现高相关对比文献（{best_match['title']}），匹配{best_match['match_count']}/{total}个特征，新颖性风险较高。建议仔细对比差异特征并修改权利要求。",
            "differences": _get_unmatched_features(best_match, features),
        }
    elif best_ratio >= 0.45:
        return {
            "status": "medium_risk",
            "summary": f"发现中等相关对比文献（{best_match['title']}），匹配{best_match['match_count']}/{total}个特征。存在部分区别特征，新颖性中等风险。建议突出区别特征的作用。",
            "differences": _get_unmatched_features(best_match, features),
        }
    else:
        return {
            "status": "promising",
            "summary": f"最接近的对比文献仅匹配{best_match['match_count']}/{total}个特征（{best_match['title']}），大部分技术特征未被现有技术覆盖，新颖性前景良好。",
            "differences": _get_unmatched_features(best_match, features),
        }


def _get_unmatched_features(patent_match: dict, features: list) -> list:
    """获取未被对比文献覆盖的特征"""
    unmatched = []
    matched_ids = {fm["feature_id"] for fm in patent_match["feature_matches"] if fm["matched"]}
    for f in features:
        if f["id"] not in matched_ids:
            unmatched.append(f"[{f['id']}] {f['description'][:60]}")
    return unmatched


def _assess_creativity(closest_patent: dict, features: list, comparison_matrix: list) -> dict:
    """
    创造性判断（三步法）
    Step 1: 确定最接近的现有技术
    Step 2: 确定区别特征和实际解决的技术问题
    Step 3: 判断是否显而易见
    """
    if not closest_patent:
        return {
            "step1": {"closest": "无"},
            "step2": {"distinguishing_features": [], "technical_problem": "无法确定（无对比文献）"},
            "step3": {"obviousness": "non_obvious", "reasoning": "无对比文献，推定具备创造性"},
        }

    # Step 1: 最接近现有技术
    step1 = {
        "closest": closest_patent["title"],
        "publication_number": closest_patent.get("publication_number", ""),
        "match_ratio": closest_patent["match_ratio"],
    }

    # Step 2: 区别特征
    unmatched = _get_unmatched_features(comparison_matrix[0], features)
    step2 = {
        "distinguishing_features": unmatched,
        "technical_problem": (
            f"基于{len(unmatched)}个区别特征，可主张这些特征共同解决了现有技术中存在的技术问题。"
            if unmatched else "当前最接近文献覆盖全部特征，需要重新限定参数、场景或技术效果以形成区别空间。"
        ),
    }

    # Step 3: 非显而易见性判断
    unmatched_ratio = len(unmatched) / len(features) if features else 1.0

    if unmatched_ratio >= 0.4:
        obviousness = "non_obvious"
        reasoning = f"存在{len(unmatched)}个区别特征（占比{unmatched_ratio:.0%}），这些特征在现有技术中未被披露或暗示，本领域技术人员无法通过简单替换或组合得到该技术方案，推定具备创造性。"
    elif unmatched_ratio >= 0.2:
        obviousness = "partially_obvious"
        reasoning = f"存在{len(unmatched)}个区别特征，但占比较小。建议进一步说明这些区别特征带来了预料不到的技术效果，或解决了长期存在的技术难题。"
    else:
        obviousness = "likely_obvious"
        reasoning = f"仅{len(unmatched)}个区别特征，创造性风险较高。建议：1）强调协同效果 2）补充实验数据证明非显而易见 3）修改权利要求增加限定条件。"

    step3 = {
        "obviousness": obviousness,
        "reasoning": reasoning,
        "unmatched_count": len(unmatched),
        "unmatched_ratio": round(unmatched_ratio, 2),
    }

    return {
        "step1": step1,
        "step2": step2,
        "step3": step3,
    }


async def add_triz_analysis(features: list, comparison_matrix: list) -> dict:
    """
    TRIZ矛盾分析 — 识别技术矛盾并推荐发明原理
    作为七大分析维度之一集成到对比分析中
    """
    if not features or len(features) < 2:
        return {"triz_enabled": False, "message": "特征不足，无法进行TRIZ分析"}

    # Simple TRIZ contradiction detection based on feature types
    contradictions = []
    all_types = [f.get("type", "method") for f in features]

    # Common contradiction patterns
    patterns = [
        {"if": ("component", "parameter"), "conflict": "结构复杂度 vs 系统性能", "principle": "分割、抽取、局部质量"},
        {"if": ("method", "parameter"), "conflict": "处理速度 vs 精度", "principle": "预先作用、动态化、反馈"},
        {"if": ("component", "method"), "conflict": "系统复杂度 vs 操作便利性", "principle": "嵌套、反向作用、自服务"},
        {"if": ("parameter", "material"), "conflict": "强度 vs 重量/成本", "principle": "复合材料、状态变化、多孔材料"},
        {"if": ("method", "component"), "conflict": "功能多样性 vs 系统简洁性", "principle": "组合、多功能、周期性"},
    ]

    for p in patterns:
        if p["if"][0] in all_types and p["if"][1] in all_types:
            contradictions.append({
                "conflict": p["conflict"],
                "recommended_principles": p["principle"],
                "features_involved": [
                    f["id"] for f in features
                    if f.get("type", "") in p["if"]
                ],
            })

    return {
        "triz_enabled": True,
        "contradictions_found": len(contradictions),
        "contradictions": contradictions,
        "note": "本次分析使用了TRIZ发明问题解决理论进行技术矛盾识别与创新原理推荐，作为七大分析维度之一。",
    }
