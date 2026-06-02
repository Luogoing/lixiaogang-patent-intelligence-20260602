"""
创新挖掘模块
功能：基于特征组合、技术空白分析，识别潜在创新机会与拓展方向
"""


def mine_innovations(features: list, comparison_result: dict) -> dict:
    """
    执行创新挖掘
    - 特征组合分析
    - 技术空白识别
    - 创新方向推荐
    - 拓展潜力评估
    """
    # Feature combination matrix
    combination_matrix = _analyze_combinations(features)

    # Technical gaps based on comparison
    technical_gaps = _find_technical_gaps(features, comparison_result)

    # Innovation directions
    innovation_directions = _suggest_innovation_directions(features, technical_gaps)

    # Expansion potential
    expansion = _evaluate_expansion_potential(features, comparison_result)

    return {
        "combination_matrix": combination_matrix,
        "technical_gaps": technical_gaps,
        "innovation_directions": innovation_directions,
        "expansion_potential": expansion,
    }


def _analyze_combinations(features: list) -> dict:
    """
    分析特征之间的组合关系
    返回组合统计
    """
    n = len(features)
    combinations = []

    for i in range(min(n, 6)):  # Limit to first 6 features
        for j in range(i + 1, min(n, 6)):
            fi = features[i]
            fj = features[j]

            combo_type = _determine_combo_type(fi.get("type", "method"), fj.get("type", "method"))

            combinations.append({
                "pair": f"[{fi['id']}] + [{fj['id']}]",
                "type": combo_type,
                "synergy": _estimate_synergy(fi.get("type", ""), fj.get("type", "")),
                "description": f"特征{fi['id']}与特征{fj['id']}的协同组合",
            })

    # Statistics
    type_counts = {}
    for c in combinations:
        t = c["type"]
        type_counts[t] = type_counts.get(t, 0) + 1

    return {
        "total_combinations": len(combinations),
        "combinations": combinations[:12],
        "statistics": {
            "feature_count": n,
            "combination_count": len(combinations),
            "type_distribution": type_counts,
        },
    }


def _determine_combo_type(t1: str, t2: str) -> str:
    """判断组合类型"""
    if t1 == "component" and t2 == "method":
        return "硬件+算法"
    elif t1 == "method" and t2 == "component":
        return "算法+硬件"
    elif t1 == "component" and t2 == "component":
        return "结构集成"
    elif t1 == "method" and t2 == "method":
        return "流程优化"
    elif t1 == "parameter" or t2 == "parameter":
        return "参数调优"
    elif t1 == "material" or t2 == "material":
        return "材料创新"
    else:
        return "组合创新"


def _estimate_synergy(t1: str, t2: str) -> str:
    """估算协同效应"""
    high_synergy = {
        ("component", "method"), ("method", "component"),
        ("component", "parameter"), ("parameter", "component"),
    }
    if (t1, t2) in high_synergy or (t2, t1) in high_synergy:
        return "高"
    return "中"


def _find_technical_gaps(features: list, comparison_result: dict) -> list:
    """
    基于对比结果识别技术空白
    """
    gaps = []
    novelty = comparison_result.get("novelty_assessment", {})
    differences = novelty.get("differences", [])

    # Gap from uncovered features
    if differences and differences != ["无对比文献"]:
        gaps.append({
            "type": "feature_gap",
            "description": f"现有技术未覆盖{len(differences)}个区别特征，这些是创新突破口。",
            "features": differences[:5],
            "opportunity": "围绕这些区别特征构建从属权利要求，形成专利护城河。",
        })

    # Gap from feature types
    type_distribution = {}
    for f in features:
        ft = f.get("type", "method")
        type_distribution[ft] = type_distribution.get(ft, 0) + 1

    if "component" not in type_distribution:
        gaps.append({
            "type": "architecture_gap",
            "description": "技术方案中未涉及具体的硬件组件/装置实现。",
            "opportunity": "可补充具体实施方式，将方法创新转化为装置专利，扩大保护范围。",
        })

    if "parameter" not in type_distribution:
        gaps.append({
            "type": "parameter_gap",
            "description": "缺少具体的技术参数和范围限定。",
            "opportunity": "补充关键参数的优化范围，通过参数限定增强创造性主张。",
        })

    if "material" not in type_distribution:
        gaps.append({
            "type": "material_gap",
            "description": "未涉及材料层面的创新。",
            "opportunity": "如果适用，可探索材料替换或表面处理等方向的分案申请。",
        })

    # Gap from novelty assessment
    if novelty.get("status") == "medium_risk":
        gaps.append({
            "type": "novelty_gap",
            "description": "存在中等相关的对比文献，新颖性有一定风险。",
            "opportunity": "建议在技术方案中增加与对比文献的区别特征，或强调协同效果。",
        })

    return gaps


def _suggest_innovation_directions(features: list, gaps: list) -> list:
    """
    基于技术空白推荐创新方向
    """
    directions = []

    # Direction 1: Integration with related tech
    directions.append({
        "direction": "技术融合",
        "description": "将本技术与{领域}结合，拓展应用场景。",
        "examples": ["与AI/机器学习融合实现智能化", "与IoT结合实现远程监控", "与边缘计算结合实现实时处理"],
        "priority": "高",
    })

    # Direction 2: Optimization
    directions.append({
        "direction": "性能优化",
        "description": "针对现有方案的瓶颈进行优化改进。",
        "examples": ["降低能耗/成本", "提高处理精度/速度", "增强系统稳定性/可靠性"],
        "priority": "高",
    })

    # Direction 3: Application expansion
    directions.append({
        "direction": "应用场景拓展",
        "description": "将核心技术迁移到新的应用领域。",
        "examples": ["拓展到相邻技术领域", "跨行业应用迁移", "不同规模系统的适配"],
        "priority": "中",
    })

    # Direction 4: Standard/protocol
    if any(f.get("type") == "method" for f in features):
        directions.append({
            "direction": "标准/协议制定",
            "description": "将核心方法标准化，形成行业规范。",
            "examples": ["推动成为行业标准", "建立检测/评估规范", "制定接口协议"],
            "priority": "中",
        })

    # Direction 5: Patent layout
    directions.append({
        "direction": "专利布局建议",
        "description": "围绕核心创新构建专利组合。",
        "examples": ["方法专利+装置专利双保护", "申请PCT国际专利", "布局上下游关联专利"],
        "priority": "高",
    })

    return directions


def _evaluate_expansion_potential(features: list, comparison_result: dict) -> dict:
    """
    评估技术方案的拓展潜力
    """
    novelty_status = comparison_result.get("novelty_assessment", {}).get("status", "unknown")
    creativity_step3 = comparison_result.get("creativity_assessment", {}).get("step3", {})
    obviousness = creativity_step3.get("obviousness", "unknown")

    # Score calculation
    novelty_score = {"promising": 90, "medium_risk": 60, "high_risk": 30, "unknown": 50}.get(novelty_status, 50)
    creativity_score = {"non_obvious": 85, "partially_obvious": 55, "likely_obvious": 25, "unknown": 50}.get(obviousness, 50)
    feature_diversity = min(len(set(f.get("type") for f in features)) / 4, 1) * 20  # Max 20

    overall = round(novelty_score * 0.4 + creativity_score * 0.4 + feature_diversity * 1)

    if overall >= 75:
        level = "高"
        recommendation = "技术方案创新性强，建议尽快申请核心专利并布局外围专利。"
    elif overall >= 50:
        level = "中"
        recommendation = "技术方案具有一定创新性，建议完善技术方案后申请，同时关注竞争动态。"
    else:
        level = "低"
        recommendation = "技术方案创新性不足，建议进一步研究改进或寻找新的技术切入点。"

    return {
        "overall_score": overall,
        "level": level,
        "recommendation": recommendation,
        "breakdown": {
            "novelty_score": novelty_score,
            "creativity_score": creativity_score,
            "feature_diversity": round(feature_diversity, 1),
        },
        "patent_strategy": _suggest_patent_strategy(overall, novelty_status),
    }


def _suggest_patent_strategy(score: int, novelty_status: str) -> str:
    """根据评分给出专利策略建议"""
    if score >= 75 and novelty_status == "promising":
        return "建议策略：1) 立即提交发明专利申请 2) 同时申请实用新型作为双保护 3) 6个月内提交PCT国际申请 4) 围绕核心技术申请2-3件从属专利"
    elif score >= 50:
        return "建议策略：1) 完善技术方案后提交申请 2) 重点突出区别特征 3) 准备实验数据支持创造性 4) 考虑分案申请不同实施方式"
    else:
        return "建议策略：1) 暂停当前申请 2) 深入现有技术检索 3) 寻找新的创新点 4) 考虑技术秘密保护替代方案"
