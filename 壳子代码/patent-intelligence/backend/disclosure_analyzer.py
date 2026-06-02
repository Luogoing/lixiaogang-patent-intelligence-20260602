"""
交底书自动分析引擎
流程：解析交底书 -> 特征提取 -> PatSnap/智慧芽或 Lens 检索 -> 特征比对 -> 三步法评估 -> 生成报告
方法论依据：四阶九步分析法 + 专利审查指南三步法
"""
import asyncio
import uuid
import re
import json
from datetime import datetime
from typing import Optional

from feature_extract import (
    parse_disclosure, decompose_features, extract_tech_keywords,
    extract_title, extract_technical_field, extract_technical_problem,
    extract_technical_solution, extract_technical_effects,
    extract_invention_points, extract_background,
    validate_disclosure_content,
)
from patent_search import search_patents_real, rank_patents
from ai_compare import compare_with_prior_art
from search_matrix import build_search_matrix, expand_keywords
from innovation_mining import generate_combination_matrix


# ============================================================
# IPC 分类映射表 — 用于补充检索
# ============================================================
IPC_TECH_MAP = {
    "电池": ["H01M", "H01M10", "H01M50"],
    "热管理": ["H01M10/60", "H01M10/613", "H01M10/625", "H01M10/655"],
    "传感器": ["G01D", "G01B", "G01C", "G01F", "G01L", "G01K"],
    "算法": ["G06F", "G06N", "G06Q", "G06T"],
    "无线": ["H04B", "H04W", "H04L"],
    "控制": ["G05B", "G05D"],
    "通信": ["H04B", "H04W", "H04L"],
    "神经网络": ["G06N3", "G06N20"],
    "图像处理": ["G06T", "G06V"],
    "电机": ["H02K", "H02P"],
}


class DisclosureAnalyzer:
    """专利交底书自动分析引擎"""

    def __init__(self):
        self.trace_id = str(uuid.uuid4())[:8].upper()

    async def analyze(self, text: str) -> dict:
        """
        完整分析流程
        输入：交底书文本
        输出：结构化分析报告
        """
        report = {
            "trace_id": self.trace_id,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "data_source": "PatSnap/智慧芽或 Lens 可回源候选记录",
        }

        # ── Stage 1: 解析交底书 ──
        report["step1_parse"] = "processing"
        disclosure = parse_disclosure(text)
        quality = validate_disclosure_content(text)
        report["step1_parse"] = "done"
        report["quality"] = {
            "score": quality.get("score", 0),
            "valid": quality.get("valid", False),
            "found_sections": quality.get("found_sections", []),
            "issues": quality.get("issues", []),
        }

        # 基本信息
        report["disclosure"] = {
            "title": disclosure.get("title", ""),
            "technical_field": disclosure.get("technical_field", ""),
            "technical_problem": disclosure.get("technical_problem", ""),
            "background": disclosure.get("background", ""),
            "technical_solution": disclosure.get("technical_solution", ""),
            "technical_effects": disclosure.get("technical_effects", ""),
            "core_invention_points": disclosure.get("core_invention_points", []),
            "keywords": disclosure.get("keywords", []),
        }

        # ── Stage 2: 特征拆解 ──
        report["step2_features"] = "processing"
        features = disclosure.get("features", [])
        report["features"] = features
        report["feature_count"] = len(features)
        report["step2_features"] = "done"

        if not features:
            report["warning"] = "未能提取到足够的技术特征，可能影响分析准确性"
            report["status"] = "incomplete"
            return report

        # ── Stage 3: 构建检索矩阵 ──
        report["step3_matrix"] = "processing"
        search_matrix = build_search_matrix(features)
        report["search_matrix"] = search_matrix
        report["step3_matrix"] = "done"

        # ── Stage 4: 执行检索 (PatSnap/Lens) ──
        report["step4_search"] = "processing"
        search_keywords = disclosure.get("keywords", [])[:8]

        # 从检索矩阵中收集关键词
        matrix_keywords = set()
        for feat_id, matrix_data in search_matrix.items():
            matrix_keywords.update(matrix_data.get("keywords", []))

        # 合并关键词
        all_keywords = list(dict.fromkeys(search_keywords + list(matrix_keywords)))
        all_keywords = all_keywords[:10]  # 限制关键词数量

        print(f"[DisclosureAnalyzer] 检索关键词: {all_keywords}")

        prior_art = await search_patents_real(all_keywords, limit=15)
        prior_art = rank_patents(prior_art, all_keywords)

        report["search_info"] = {
            "keywords_used": all_keywords,
            "total_results": len(prior_art),
            "database": "PatSnap/智慧芽或 Lens",
        }
        report["prior_art"] = prior_art[:10]  # 只保留前10篇
        report["step4_search"] = "done"

        if not prior_art:
            report["warning"] = "已配置专利接口未返回可回源候选记录"
            report["status"] = "no_results"
            return report

        # ── Stage 5: 特征比对分析 ──
        report["step5_compare"] = "processing"
        comparison = await compare_with_prior_art(features, prior_art)
        report["comparison"] = comparison
        report["step5_compare"] = "done"

        # ── Stage 6: 创新挖掘 (空白分析) ──
        report["step6_innovation"] = "processing"
        innovation = generate_combination_matrix(features, {"patents": prior_art})
        report["innovation"] = innovation
        report["step6_innovation"] = "done"

        # ── Stage 7: 综合评估 ──
        report["step7_assessment"] = "processing"
        assessment = self._generate_assessment(disclosure, features, comparison, innovation, prior_art)
        report["assessment"] = assessment
        report["step7_assessment"] = "done"

        report["status"] = "complete"
        return report

    def _generate_assessment(self, disclosure: dict, features: list,
                             comparison: dict, innovation: dict, prior_art: list) -> dict:
        """生成综合评估结论"""
        novelty = comparison.get("novelty_assessment", {})
        creativity = comparison.get("creativity_assessment", {})
        cpa = comparison.get("closest_prior_art", {})

        # 新颖性评分
        novelty_status = novelty.get("status", "unknown")
        if novelty_status == "promising":
            novelty_score = 85
        elif novelty_status == "medium_risk":
            novelty_score = 55
        elif novelty_status == "high_risk":
            novelty_score = 20
        else:
            novelty_score = 50

        # 创造性评分
        creative_status = creativity.get("step3_obviousness", "unknown")
        if creative_status == "non_obvious":
            creativity_score = 80
        elif creative_status == "likely_obvious":
            creativity_score = 40
        elif creative_status == "partially_obvious":
            creativity_score = 55
        else:
            creativity_score = 50

        # 实用性评分 (基于技术效果和特征完整性)
        effects = disclosure.get("technical_effects", "")
        utility_score = min(90, 50 + len(features) * 5 + (20 if len(effects) > 20 else 0))

        # 综合评分
        overall_score = int(novelty_score * 0.4 + creativity_score * 0.4 + utility_score * 0.2)

        # 推荐建议
        if overall_score >= 75:
            recommendation = "✅ 建议尽快提交专利申请。该技术方案具有较好的新颖性和创造性潜力。"
        elif overall_score >= 55:
            recommendation = "⚠️ 建议优化后申请。需强化区别特征描述，补充预料不到的技术效果证明。"
        else:
            recommendation = "❌ 新颖性或创造性存在较大风险。建议进行重大修改或考虑创新挖掘中的替代方向。"

        # 检索策略总结
        search_summary = f"使用 {len(features)} 个技术特征构建检索矩阵，通过已配置 PatSnap/智慧芽或 Lens 接口检索到 {len(prior_art)} 篇可回源候选专利。"

        return {
            "overall_score": overall_score,
            "novelty_score": novelty_score,
            "creativity_score": creativity_score,
            "utility_score": utility_score,
            "novelty_status": novelty.get("label", "待评估"),
            "creativity_conclusion": creativity.get("conclusion", "待评估"),
            "cpa_info": {
                "patent_number": cpa.get("patent_number", "N/A"),
                "title": (cpa.get("patent", {}) or {}).get("title", "N/A"),
                "coverage_ratio": cpa.get("feature_coverage_ratio", 0),
            },
            "innovation_opportunities": innovation.get("innovation_opportunities", [])[:3],
            "recommendation": recommendation,
            "search_summary": search_summary,
            "disclaimer": "本评估基于已配置专利接口返回的可回源候选记录自动生成，仅供参考，不构成正式查新报告或法律依据。权利要求、法律状态和同族信息需人工复核。",
        }


async def analyze_disclosure(text: str) -> dict:
    """快捷函数：分析交底书"""
    analyzer = DisclosureAnalyzer()
    return await analyzer.analyze(text)
