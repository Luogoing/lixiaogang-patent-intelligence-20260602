import re
from typing import Any


SECTION_PATTERNS = {
    "technical_field": ["技术领域", "属于", "应用于", "领域"],
    "background": ["背景技术", "现有技术", "传统", "目前", "不足", "缺陷"],
    "technical_problem": ["解决", "针对", "问题", "痛点", "不足", "缺陷"],
    "technical_solution": ["技术方案", "包括", "步骤", "模块", "单元", "通过", "采用", "设置"],
    "technical_effects": ["有益效果", "提高", "降低", "减少", "增强", "准确", "效率", "稳定"],
    "embodiment": ["实施例", "具体实施", "参数", "阈值", "范围", "流程", "实验"],
    "claim_clues": ["权利要求", "其特征在于", "特征在于", "从属"],
}

TECHNICAL_VERBS = ["采集", "识别", "控制", "检测", "生成", "传输", "判断", "调节", "计算", "匹配", "执行"]


def evaluate_patentability(
    mode: str,
    content: str,
    solution_card: dict[str, Any],
    features: list[dict[str, Any]],
    comparison: dict[str, Any],
    patents: list[dict[str, Any]],
    papers: list[dict[str, Any]],
    keywords: list[str],
) -> dict[str, Any]:
    metrics = _input_metrics(content, solution_card, features, keywords)
    evidence = _evidence_metrics(comparison, patents, papers)
    quality_gate = _quality_gate(mode, metrics)
    evidence_gate = _evidence_gate(evidence)
    dimensions = _dimension_scores(mode, quality_gate, evidence_gate, metrics, evidence)
    overall_score = _composite_score(dimensions, evidence_gate)
    reasoning = _reasoning_steps(quality_gate, evidence_gate, metrics, evidence, dimensions, overall_score)
    repair_plan = _repair_plan(quality_gate, metrics, dimensions)
    audit = _audit_trail(metrics, evidence, evidence_gate, dimensions, overall_score)

    return {
        "name": "专利三性量化评估",
        "mode": mode,
        "quality_gate": quality_gate,
        "evidence_gate": evidence_gate,
        "overall": {
            "score": overall_score,
            "label": _score_label(overall_score) if isinstance(overall_score, (int, float)) else "证据不足",
            "decision": _decision(overall_score, quality_gate),
            "status": evidence_gate["status"],
        },
        "dimensions": [
            dimensions["novelty"],
            dimensions["inventiveness"],
            dimensions["utility"],
        ],
        "data_basis": {
            "input": metrics,
            "evidence": evidence,
            "weights": [
                {"item": "新颖性", "weight": "35%"},
                {"item": "创造性", "weight": "40%"},
                {"item": "实用性", "weight": "25%"},
            ],
        },
        "reasoning": reasoning,
        "repair_plan": repair_plan,
        "audit": audit,
    }


def _input_metrics(
    content: str,
    solution_card: dict[str, Any],
    features: list[dict[str, Any]],
    keywords: list[str],
) -> dict[str, Any]:
    compact = re.sub(r"\s+", "", content or "")
    sentences = [s.strip() for s in re.split(r"[。；;!！?？\n]", content or "") if s.strip()]
    detected_sections = {key: any(pattern in (content or "") for pattern in patterns) for key, patterns in SECTION_PATTERNS.items()}
    explicit_numbers = re.findall(r"\d+(?:\.\d+)?%?|\d+(?:ms|s|mm|cm|m|MPa|℃|次|级)", content or "")
    technical_verb_hits = [verb for verb in TECHNICAL_VERBS if verb in (content or "")]
    effect_text = str(solution_card.get("technical_effects", ""))
    missing = []
    if not detected_sections["technical_problem"] and "需进一步明确" in str(solution_card.get("technical_problem", "")):
        missing.append("技术问题")
    if not detected_sections["technical_solution"] and len(features) < 3:
        missing.append("技术方案/核心特征")
    if not detected_sections["technical_effects"] and ("需补充" in effect_text or not effect_text):
        missing.append("技术效果")
    if not explicit_numbers:
        missing.append("参数或效果数据")

    section_score = round(sum(1 for value in detected_sections.values() if value) / len(detected_sections) * 100)
    feature_score = min(100, len(features) * 14)
    detail_score = min(100, len(compact) // 3 + len(explicit_numbers) * 8 + len(technical_verb_hits) * 5)
    quality_score = round(section_score * 0.35 + feature_score * 0.35 + detail_score * 0.30)

    return {
        "char_count": len(compact),
        "sentence_count": len(sentences),
        "feature_count": len(features),
        "keyword_count": len(keywords),
        "detected_sections": detected_sections,
        "section_score": section_score,
        "feature_score": feature_score,
        "detail_score": detail_score,
        "quality_score": quality_score,
        "explicit_numbers": explicit_numbers[:8],
        "technical_verb_hits": technical_verb_hits,
        "missing_items": missing,
    }


def _evidence_metrics(
    comparison: dict[str, Any],
    patents: list[dict[str, Any]],
    papers: list[dict[str, Any]],
) -> dict[str, Any]:
    cpa = comparison.get("closest_prior_art") or {}
    matrix = comparison.get("comparison_matrix") or []
    best_ratio = float(cpa.get("match_ratio") or cpa.get("feature_coverage_ratio") or 0)
    full = 0
    partial = 0
    uncovered = 0
    if matrix:
        best = matrix[0]
        matches = best.get("feature_matches") or []
        full = sum(1 for item in matches if item.get("matched") and float(item.get("confidence") or 0) >= 0.7)
        partial = sum(1 for item in matches if item.get("matched") and float(item.get("confidence") or 0) < 0.7)
        uncovered = sum(1 for item in matches if not item.get("matched"))

    verified_patents = sum(1 for item in patents if item.get("verification_status") == "verified")
    verified_papers = sum(1 for item in papers if item.get("verification_status") == "verified")
    candidate_patents = sum(1 for item in patents if item.get("verification_status") == "candidate")
    candidate_papers = sum(1 for item in papers if item.get("verification_status") == "candidate")
    demo_patents = sum(1 for item in patents if item.get("verification_status") == "demo")
    demo_papers = sum(1 for item in papers if item.get("verification_status") == "demo")
    claim_ready = sum(1 for item in patents if item.get("claims_preview"))
    abstract_ready = sum(1 for item in patents if item.get("abstract"))

    return {
        "patent_count": len(patents),
        "paper_count": len(papers),
        "verified_patent_count": verified_patents,
        "verified_paper_count": verified_papers,
        "candidate_patent_count": candidate_patents,
        "candidate_paper_count": candidate_papers,
        "supplement_patent_count": demo_patents,
        "supplement_paper_count": demo_papers,
        "claim_ready_patent_count": claim_ready,
        "abstract_ready_patent_count": abstract_ready,
        "closest_prior_art": cpa.get("publication_number") or cpa.get("patent_number") or "",
        "cpa_coverage_ratio": round(best_ratio, 2),
        "full_coverage_features": full,
        "partial_coverage_features": partial,
        "uncovered_features": uncovered,
        "total_prior_art_analyzed": len(matrix),
    }


def _evidence_gate(evidence: dict[str, Any]) -> dict[str, Any]:
    reasons: list[str] = []
    evidence_patents = evidence.get("verified_patent_count", 0) + evidence.get("candidate_patent_count", 0)
    evidence_papers = evidence.get("verified_paper_count", 0) + evidence.get("candidate_paper_count", 0)
    claim_or_abstract = evidence.get("claim_ready_patent_count", 0) + evidence.get("abstract_ready_patent_count", 0)
    if evidence_patents == 0:
        return {
            "passed": False,
            "status": "insufficient_evidence",
            "level": "D",
            "max_score": None,
            "reasons": ["没有可进入比对的专利候选；复核入口和演示数据不计入三性判断"],
            "action": "先补充可回源的专利检索结果，再进行新颖性/创造性判断。",
            "evidence_patents": evidence_patents,
            "evidence_papers": evidence_papers,
        }
    max_score = 100
    level = "A"
    if evidence_patents < 3:
        reasons.append("可比对专利候选少于3件，结论只能作为粗筛")
        max_score = min(max_score, 58)
        level = "C"
    if claim_or_abstract == 0:
        reasons.append("候选专利缺少权利要求或摘要文本，无法支撑权利要求级覆盖判断")
        max_score = min(max_score, 50)
        level = "C"
    if evidence.get("total_prior_art_analyzed", 0) == 0:
        reasons.append("未形成逐特征对比矩阵，三性结论需要降级")
        max_score = min(max_score, 55)
        level = "C"
    if evidence.get("verified_patent_count", 0) == 0 and level == "A":
        reasons.append("当前专利均为检索候选，尚无结构化已核验记录")
        max_score = min(max_score, 72)
        level = "B"
    return {
        "passed": not reasons,
        "status": "evaluable" if not reasons else "limited_evidence",
        "level": level,
        "max_score": max_score,
        "reasons": reasons,
        "action": "可以做初筛，但需人工核对权利要求、同族和法律状态。" if reasons else "证据基础可进入较完整初筛。",
        "evidence_patents": evidence_patents,
        "evidence_papers": evidence_papers,
    }


def _quality_gate(mode: str, metrics: dict[str, Any]) -> dict[str, Any]:
    reasons = []
    if metrics["char_count"] < 120:
        reasons.append("文本过短，无法支撑技术方案、效果和实施例判断")
    if metrics["sentence_count"] < 4:
        reasons.append("句子数量过少，像概念描述而不是交底书")
    if metrics["feature_count"] < 3:
        reasons.append("可拆解技术特征少于3个")
    if metrics["section_score"] < 45:
        reasons.append("技术领域、背景问题、方案、效果、实施例等结构缺失")
    if "参数或效果数据" in metrics["missing_items"]:
        reasons.append("缺少参数、实验数据或可量化技术效果")

    threshold = 3 if mode == "disclosure" else 4
    if len(reasons) >= threshold or (mode == "disclosure" and metrics["quality_score"] < 38):
        level = "太差"
        passed = False
        action = "先补交底材料，不建议进入正式新颖性/创造性结论。"
    elif metrics["quality_score"] < 55:
        level = "较差"
        passed = False
        action = "只能做粗筛，需先补技术问题、核心特征和效果数据。"
    elif metrics["quality_score"] < 72:
        level = "可初筛"
        passed = True
        action = "可以进入初筛，但结论应保守并需要人工复核。"
    else:
        level = "较完整"
        passed = True
        action = "可以开展较完整的初步三性评估。"
    return {"passed": passed, "level": level, "score": metrics["quality_score"], "reasons": reasons, "action": action}


def _dimension_scores(mode: str, gate: dict[str, Any], evidence_gate: dict[str, Any], metrics: dict[str, Any], evidence: dict[str, Any]) -> dict[str, dict[str, Any]]:
    if evidence_gate["status"] == "insufficient_evidence":
        return {
            "novelty": _dimension("新颖性", None, "证据不足", "没有可进入比对的专利候选，不能判断是否被单篇现有技术公开。", "硬门槛：可比对专利候选=0，不输出三性分"),
            "inventiveness": _dimension("创造性", None, "证据不足", "未形成最接近现有技术和区别特征链，不能进行三步法判断。", "硬门槛：无CPA/逐特征矩阵，不输出创造性分"),
            "utility": _dimension("实用性", None, "仅可看文本", "可实施性只能从交底文本初看，不能替代证据复核。", "证据不足时不与新颖性/创造性合成为综合分"),
        }
    if gate["level"] == "太差":
        return {
            "novelty": _dimension("新颖性", 18, "无法有效判断", "文本未形成清楚技术特征，不能稳定判断是否被单篇现有技术公开。", "质量闸门=太差，按保守下限18分"),
            "inventiveness": _dimension("创造性", 12, "基础不足", "缺少区别特征、技术问题和技术效果，无法完成三步法推导。", "质量闸门=太差，按保守下限12分"),
            "utility": _dimension("实用性", 22, "支撑不足", "缺少可实施步骤、参数或效果数据，工程可实施性证据不足。", "质量闸门=太差，按保守下限22分"),
        }

    cpa_penalty = round(evidence["cpa_coverage_ratio"] * 42)
    full_penalty = evidence["full_coverage_features"] * 14
    partial_penalty = evidence["partial_coverage_features"] * 6
    claim_bonus = min(10, evidence["claim_ready_patent_count"] * 2)
    novelty_score = _clamp(56 + claim_bonus - cpa_penalty - full_penalty - partial_penalty)
    distinction_bonus = min(16, evidence["uncovered_features"] * 4)
    inventive_score = _clamp(46 + distinction_bonus - round(evidence["cpa_coverage_ratio"] * 34) - evidence["full_coverage_features"] * 10 - evidence["partial_coverage_features"] * 5)
    effects_bonus = 12 if metrics["detected_sections"].get("technical_effects") else 0
    embodiment_bonus = 10 if metrics["detected_sections"].get("embodiment") else 0
    number_bonus = min(12, len(metrics["explicit_numbers"]) * 4)
    utility_score = _clamp(36 + round(metrics["detail_score"] * 0.25) + effects_bonus + embodiment_bonus + number_bonus)

    if mode == "disclosure" and gate["level"] == "较差":
        novelty_score = min(novelty_score, 45)
        inventive_score = min(inventive_score, 38)
        utility_score = min(utility_score, 50)
    if evidence_gate["status"] == "limited_evidence":
        cap = int(evidence_gate.get("max_score") or 60)
        novelty_score = min(novelty_score, cap)
        inventive_score = min(inventive_score, cap)
        utility_score = min(utility_score, max(cap, 65))

    return {
        "novelty": _dimension("新颖性", novelty_score, _score_label(novelty_score), f"按必要特征覆盖扣分：CPA覆盖率 {evidence['cpa_coverage_ratio']}，完全覆盖特征 {evidence['full_coverage_features']} 个，部分/隐含覆盖 {evidence['partial_coverage_features']} 个。", f"56 + 权利要求/摘要支撑{claim_bonus} - CPA扣分{cpa_penalty} - 完全覆盖扣分{full_penalty} - 部分覆盖扣分{partial_penalty}；证据闸门上限={evidence_gate.get('max_score')}"),
        "inventiveness": _dimension("创造性", inventive_score, _score_label(inventive_score), f"区别空间由未覆盖特征 {evidence['uncovered_features']} 个支撑；CPA覆盖和完全覆盖特征会扣分。", f"46 + 区别特征加成{distinction_bonus} - CPA扣分{round(evidence['cpa_coverage_ratio'] * 34)} - 完全覆盖扣分{evidence['full_coverage_features'] * 10} - 组合启示扣分{evidence['partial_coverage_features'] * 5}；证据闸门上限={evidence_gate.get('max_score')}"),
        "utility": _dimension("实用性", utility_score, _score_label(utility_score), f"基于实施细节、技术动词、参数/效果数据和实施例线索评分；量化数据 {len(metrics['explicit_numbers'])} 个。", f"36 + 细节分{round(metrics['detail_score'] * 0.25)} + 效果{effects_bonus} + 实施例{embodiment_bonus} + 数字{number_bonus}"),
    }


def _dimension(name: str, score: int | None, label: str, reasoning: str, formula: str = "") -> dict[str, Any]:
    return {"name": name, "score": _clamp(score) if isinstance(score, (int, float)) else None, "label": label, "reasoning": reasoning, "formula": formula}


def _composite_score(dimensions: dict[str, dict[str, Any]], evidence_gate: dict[str, Any]) -> int | None:
    scores = [dimensions["novelty"].get("score"), dimensions["inventiveness"].get("score"), dimensions["utility"].get("score")]
    if not all(isinstance(score, (int, float)) for score in scores):
        return None
    composite = round(scores[0] * 0.35 + scores[1] * 0.40 + scores[2] * 0.25)
    max_score = evidence_gate.get("max_score")
    return min(composite, int(max_score)) if isinstance(max_score, (int, float)) else composite


def _reasoning_steps(gate: dict[str, Any], evidence_gate: dict[str, Any], metrics: dict[str, Any], evidence: dict[str, Any], dimensions: dict[str, dict[str, Any]], composite: int | None) -> list[dict[str, Any]]:
    composite_text = "证据不足，未输出综合分" if composite is None else f"综合 {composite}"
    return [
        {"step": "1. 输入质量闸门", "observation": f"文本 {metrics['char_count']} 字、{metrics['sentence_count']} 句、拆出 {metrics['feature_count']} 个特征，结构完整度 {metrics['section_score']}/100。", "result": f"{gate['level']}：{gate['action']}"},
        {"step": "2. 证据压力", "observation": f"已核验专利 {evidence['verified_patent_count']} 件、检索候选专利 {evidence['candidate_patent_count']} 件、候选论文 {evidence['candidate_paper_count']} 篇；CPA覆盖率 {evidence['cpa_coverage_ratio']}。", "result": f"证据闸门 {evidence_gate['level']}：{evidence_gate['action']}"},
        {"step": "3. 三性量化", "observation": "按新颖性35%、创造性40%、实用性25%加权。", "result": f"新颖性 {dimensions['novelty']['score']}，创造性 {dimensions['inventiveness']['score']}，实用性 {dimensions['utility']['score']}，{composite_text}。"},
    ]


def _repair_plan(gate: dict[str, Any], metrics: dict[str, Any], dimensions: dict[str, dict[str, Any]]) -> list[dict[str, str]]:
    items = []
    if not gate["passed"]:
        items.append({"title": "先补交底书骨架", "detail": "补齐技术领域、背景缺陷、要解决的技术问题、完整技术方案、有益效果和至少一个实施例。"})
    if metrics["feature_count"] < 4:
        items.append({"title": "拆细核心技术特征", "detail": "把模块、步骤、数据流、控制逻辑、参数范围和协同关系分别写清楚。"})
    if not metrics["explicit_numbers"]:
        items.append({"title": "增加可验证数据", "detail": "补充准确率、响应时间、阈值、参数范围、实验条件或对比提升幅度。"})
    inventive_score = dimensions["inventiveness"].get("score")
    if isinstance(inventive_score, (int, float)) and inventive_score < 45:
        items.append({"title": "重构创造性支点", "detail": "明确区别特征产生的技术效果，并说明为什么现有技术没有给出组合启示。"})
    if not items:
        items.append({"title": "进入人工复核", "detail": "基于候选专利权利要求、同族、法律状态和论文证据进行人工复核。"})
    return items[:5]


def _audit_trail(metrics: dict[str, Any], evidence: dict[str, Any], evidence_gate: dict[str, Any], dimensions: dict[str, dict[str, Any]], composite: int | None) -> dict[str, Any]:
    evidence_items = evidence.get("verified_patent_count", 0) + evidence.get("candidate_patent_count", 0) + evidence.get("verified_paper_count", 0) + evidence.get("candidate_paper_count", 0)
    supplement_items = evidence.get("supplement_patent_count", 0) + evidence.get("supplement_paper_count", 0)
    quality_component = min(40, round(metrics.get("quality_score", 0) * 0.4))
    evidence_component = min(30, evidence.get("verified_patent_count", 0) * 8 + evidence.get("candidate_patent_count", 0) * 4 + evidence.get("candidate_paper_count", 0))
    claim_component = min(15, evidence.get("claim_ready_patent_count", 0) * 3)
    cpa_component = 10 if evidence.get("closest_prior_art") else 0
    confidence_score = _clamp(quality_component + evidence_component + claim_component + cpa_component)
    max_score = evidence_gate.get("max_score")
    if max_score is None:
        confidence_score = min(confidence_score, 32)
    elif max_score < 75:
        confidence_score = min(confidence_score, max_score)
    if confidence_score >= 75:
        label, reason = "A", "输入材料、实时数据和可复核证据都较充分。"
    elif confidence_score >= 55:
        label, reason = "B", "可做初筛，但仍需人工核对权利要求和论文来源。"
    elif confidence_score >= 35:
        label, reason = "C", "证据或逐特征覆盖不足，只能作为粗筛。"
    else:
        label, reason = "D", "可比对证据不足，不应输出授权倾向结论。"
    return {
        "overall_formula": "证据不足，未输出综合分" if composite is None else f"综合={dimensions['novelty']['score']}*35% + {dimensions['inventiveness']['score']}*40% + {dimensions['utility']['score']}*25% = {composite}；证据闸门上限={evidence_gate.get('max_score')}",
        "confidence": {
            "score": confidence_score,
            "label": label,
            "reason": reason,
            "evidence_items": evidence_items,
            "supplement_items": supplement_items,
            "claim_ready_patents": evidence.get("claim_ready_patent_count", 0),
            "evidence_gate": evidence_gate.get("level"),
        },
        "limits": [
            "自动评分只能支持初筛，不替代专利代理人对权利要求的正式判断。",
            "待复核补充证据不会被视为已核验事实；实时来源不足时应降低结论强度。",
        ],
    }


def _decision(composite: int | None, gate: dict[str, Any]) -> str:
    if composite is None:
        return "证据不足：当前只能输出检索和补料建议，不能给出稳定三性结论。"
    if gate["level"] == "太差":
        return "交底书质量太差：不能支撑三性判断，应先补料而不是直接申请。"
    if composite < 40:
        return "授权基础薄弱：三性初筛结论偏弱，需重写核心特征和技术效果。"
    if composite < 60:
        return "可做初筛但风险较高：建议先强化区别特征后再检索复核。"
    if composite < 75:
        return "具备初步评估价值：可进入人工复核和交底书深化。"
    return "材料相对完整：可进入更正式的检索复核和申请文件准备。"


def _score_label(score: int | None) -> str:
    if not isinstance(score, (int, float)):
        return "证据不足"
    if score < 30:
        return "很弱"
    if score < 45:
        return "偏弱"
    if score < 60:
        return "一般"
    if score < 75:
        return "较好"
    return "较强"


def _clamp(value: int | float, low: int = 0, high: int = 100) -> int:
    return max(low, min(high, round(value)))
