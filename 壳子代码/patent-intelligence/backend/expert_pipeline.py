"""
专利交底书分析专家流水线
========================
功能：接收交底书（文本/文件）→ 解析特征 → PatSnap/智慧芽或 Lens 检索 → 三步法对比 → 创新挖掘 → PDF报告生成
角色：专业专利交底书分析专家

使用方式：
  1. CLI模式: python expert_pipeline.py --text "交底书文本..."
  2. CLI模式: python expert_pipeline.py --file /path/to/disclosure.docx
  3. API模式: 通过 /api/evaluate 或 /api/evaluate/upload 调用
"""
import asyncio
import argparse
import os
import sys
from datetime import datetime

# 确保能导入同级模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from feature_extract import parse_disclosure, parse_file, validate_disclosure_content, extract_tech_keywords
from patent_search import search_patents_real, rank_patents
from search_matrix import build_search_matrix
from ai_compare import compare_with_prior_art
from innovation_mining import mine_innovations
from eval_report import generate_pdf_report


class DisclosureAnalysisExpert:
    """专利交底书分析专家 — 模拟资深专利代理师的完整分析流程"""

    def __init__(self, verbose: bool = True):
        self.verbose = verbose
        self.log_prefix = "[专家分析]"

    def log(self, msg: str):
        if self.verbose:
            print(f"{self.log_prefix} {msg}")

    async def analyze(self, text: str, output_dir: str = None) -> dict:
        """
        完整分析流程：
          Step 1: 内容校验 → 确保是有效交底书
          Step 2: 特征拆解 → 提取技术特征 A, B, C, D...
          Step 3: 检索矩阵 → 构建关键词 + IPC 检索策略
          Step 4: PatSnap/智慧芽或 Lens 检索 → 获取可回源对比专利候选
          Step 5: 三步法对比 → 新颖性 + 创造性评估
          Step 6: 创新挖掘 → 技术空白 + 拓展方向
          Step 7: PDF报告 → 生成专业评估报告
        """
        self.log("=" * 60)
        self.log("开始专利交底书分析...")
        self.log("=" * 60)

        # ── Step 1: 内容校验 ──
        self.log("[Step 1/7] 内容校验...")
        validation = validate_disclosure_content(text)
        if not validation["valid"]:
            issues = "\n".join(f"  • {i}" for i in validation["issues"])
            raise ValueError(f"交底书内容不完整:\n{issues}")
        self.log(f"  ✓ 校验通过 (质量评分: {validation['score']}/100)")
        self.log(f"  ✓ 已识别章节: {', '.join(validation['found_sections'])}")

        # ── Step 2: 特征拆解 ──
        self.log("[Step 2/7] 技术特征拆解...")
        disclosure = parse_disclosure(text)
        features = disclosure.get("features", [])
        if not features:
            raise ValueError("未能提取到技术特征。请提供包含具体技术方案描述的交底书。")
        self.log(f"  ✓ 提取 {len(features)} 个技术特征:")
        for f in features:
            self.log(f"    [{f['id']}] ({f['type']}) {f['description'][:60]}...")
        self.log(f"  ✓ 关键词: {', '.join(disclosure.get('keywords', [])[:8])}")

        # ── Step 3: 检索矩阵 ──
        self.log("[Step 3/7] 构建检索矩阵...")
        search_mat = build_search_matrix(features, disclosure.get("keywords", []))
        all_keywords = search_mat.get("all_keywords", disclosure.get("keywords", []))
        all_ipcs = search_mat.get("all_ipcs", [])
        self.log(f"  ✓ 扩展关键词: {len(all_keywords)} 个")
        self.log(f"  ✓ IPC分类号: {len(all_ipcs)} 个")

        # ── Step 4: PatSnap/Lens 检索 ──
        self.log("[Step 4/7] PatSnap/智慧芽或 Lens 专利检索...")
        prior_art = await self._search_prior_art(all_keywords, features)
        self.log(f"  ✓ 检索到 {len(prior_art)} 篇对比专利")
        if prior_art:
            self.log(f"  ✓ 最相关: {prior_art[0]['title'][:60]}...")

        # ── Step 5: 三步法对比分析 ──
        self.log("[Step 5/7] 三步法对比分析 (新颖性 + 创造性)...")
        comparison = await compare_with_prior_art(features, prior_art)
        novelty = comparison.get("novelty_assessment", {})
        creativity = comparison.get("creativity_assessment", {})
        self.log(f"  ✓ 新颖性: {novelty.get('label', '评估中')}")
        self.log(f"  ✓ 创造性: {creativity.get('step3', {}).get('obviousness', '评估中')}")

        # ── Step 6: 创新挖掘 ──
        self.log("[Step 6/7] 创新机会挖掘...")
        innovation = mine_innovations(features, comparison)
        gaps = innovation.get("technical_gaps", [])
        directions = innovation.get("innovation_directions", [])
        self.log(f"  ✓ 识别技术空白: {len(gaps)} 个")
        self.log(f"  ✓ 建议创新方向: {len(directions)} 个")

        # ── Step 7: PDF报告生成 ──
        self.log("[Step 7/7] 生成评估报告...")
        report_path = None
        try:
            report_path = generate_pdf_report(
                disclosure=disclosure,
                comparison_result=comparison,
                innovation_result=innovation,
                search_matrix=search_mat,
                output_path=output_dir,
            )
            self.log(f"  ✓ 报告已生成: {report_path}")
        except Exception as e:
            self.log(f"  ⚠ 报告生成失败: {e}")

        # ── 综合结果 ──
        self.log("=" * 60)
        self.log("分析完成！")
        self.log("=" * 60)

        return {
            "disclosure": disclosure,
            "features": features,
            "search_matrix": search_mat,
            "prior_art": prior_art,
            "comparison": comparison,
            "innovation": innovation,
            "report_path": report_path,
            "validation": validation,
        }

    async def _search_prior_art(self, keywords: list, features: list, limit: int = 12) -> list:
        """使用已配置的 PatSnap/智慧芽或 Lens 接口检索对比专利"""
        if not keywords:
            keywords = ["技术"]
        try:
            results = await search_patents_real(keywords, limit=limit)
            if results:
                return results
            raise RuntimeError(f"PatSnap/Lens 无可回源候选记录 (关键词: {', '.join(keywords[:3])})")
        except Exception as e:
            raise RuntimeError(f"PatSnap/Lens 检索失败: {e}")


def print_expert_summary(result: dict):
    """打印专家分析摘要"""
    disclosure = result["disclosure"]
    comparison = result["comparison"]
    innovation = result["innovation"]
    features = result["features"]

    print("\n" + "=" * 60)
    print("📋 专利交底书评估报告摘要")
    print("=" * 60)

    # 基本信息
    print(f"\n📌 发明名称: {disclosure.get('title', 'N/A')}")
    print(f"🔬 技术领域: {disclosure.get('technical_field', 'N/A')}")
    print(f"🎯 技术问题: {disclosure.get('technical_problem', 'N/A')[:100]}")
    print(f"🔧 技术特征: {len(features)} 个")

    # 特征列表
    print("\n📝 技术特征拆解:")
    for f in features:
        print(f"  [{f['id']}] ({f['type']}) {f['description'][:80]}")

    # 检索结果
    prior_art = result["prior_art"]
    print(f"\n🔍 对比专利检索: {len(prior_art)} 篇 (PatSnap/Lens 可回源候选)")
    for i, p in enumerate(prior_art[:5], 1):
        print(f"  {i}. {p.get('title', 'N/A')[:60]}... [{p.get('publication_number', 'N/A')}]")

    # 新颖性
    novelty = comparison.get("novelty_assessment", {})
    print(f"\n💡 新颖性评估: {novelty.get('label', 'N/A')}")
    if novelty.get("distinguishing_features"):
        print(f"  区别特征: {', '.join(novelty['distinguishing_features'][:3])}")

    # 创造性
    creativity = comparison.get("creativity_assessment", {})
    step3 = creativity.get("step3", {})
    print(f"\n⚖️ 创造性评估 (三步法): {step3.get('obviousness', 'N/A')}")
    if step3.get("distinguishing_features"):
        print(f"  区别特征: {', '.join(step3['distinguishing_features'][:3])}")
    if step3.get("reasoning"):
        print(f"  分析推理: {step3['reasoning'][:100]}...")

    # 创新挖掘
    gaps = innovation.get("technical_gaps", [])
    directions = innovation.get("innovation_directions", [])
    print(f"\n🚀 创新机会:")
    if gaps:
        print(f"  技术空白: {gaps[0][:80]}...")
    if directions:
        print(f"  建议方向: {directions[0][:80]}...")

    # 报告路径
    if result.get("report_path"):
        print(f"\n📄 PDF报告: {result['report_path']}")

    print("\n" + "=" * 60)
    print("免责声明: 本报告基于自动化分析工具生成，结果仅供参考。")
    print("实际专利申请应委托专业专利代理机构进行详细检索和评估。")
    print("=" * 60)


async def main():
    parser = argparse.ArgumentParser(description="专利交底书分析专家")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--text", help="交底书文本内容")
    group.add_argument("--file", help="交底书文件路径 (.docx/.pdf/.txt)")
    parser.add_argument("--output-dir", help="报告输出目录", default=None)
    parser.add_argument("--quiet", action="store_true", help="静默模式")
    args = parser.parse_args()

    # 获取交底书文本
    if args.file:
        print(f"正在解析文件: {args.file}")
        text = parse_file(args.file)
    else:
        text = args.text

    # 运行分析
    expert = DisclosureAnalysisExpert(verbose=not args.quiet)
    result = await expert.analyze(text, output_dir=args.output_dir)

    # 打印摘要
    print_expert_summary(result)

    return result


if __name__ == "__main__":
    asyncio.run(main())
