"""Synthetic CS workspace. No real papers, measured results, or model calls are fabricated."""
from importlib.util import find_spec
from pathlib import Path

from .service import ResearchAgent

SAMPLES = [
    ("Hybrid Retrieval · 混合检索方法（非真实论文）", """# Synthetic demo: hybrid retrieval
This is synthetic software demo material, not a published paper. Do not cite it as research.

## Problem and mechanism
A retrieval augmented generation system needs both lexical precision and semantic recall.
This example combines sparse lexical retrieval and dense retrieval, followed by reciprocal rank fusion.
研究问题：混合检索是否能在相同计算预算下提供更可靠的候选证据？

## Evaluation plan
Use a held-out question set with document relevance labels. Split by source document, not by passage.
Compare lexical only, dense only and hybrid retrieval using identical document collections.
Record Recall@k, MRR, nDCG and retrieval latency under the same hardware and batch size.
数据集与评价：保留独立测试集；对比相同语料和硬件，记录召回、排序指标与延迟。

## Ablation and limitations
Remove one retriever at a time. Vary candidate count before re-ranking.
No experiments were performed for this synthetic document. No numeric improvement is established.
局限：本材料没有真实实验结果，不能据此判断方法优劣。
"""),
    ("Evidence-aware Reranking · 证据重排（非真实论文）", """# Synthetic demo: evidence-aware reranking
Software demo material only. This is not a published paper.

## Method
A reranker scores question-document pairs from a candidate retrieval stage.
The system preserves document identifiers and passage offsets with every score.
Re-ranking should be evaluated separately from answer generation.
方法：为候选证据重排，保留原文位置，区分检索误差与生成误差。

## Baselines and metrics
Compare to the original retrieval ordering at a fixed candidate set.
Measure nDCG, MRR and additional inference latency. Record model revision and input length.
An ablation can replace learned scores with lexical overlap, while keeping candidates unchanged.
基线与消融：候选集固定；更换排序方法，记录额外时延和计算预算。

## Missing evidence
The example has no model checkpoint, training dataset or measured results.
不能从这份示例材料推断算法在任何真实基准上的提升。
"""),
    ("RAG Evaluation Protocol · 评测协议（非真实论文）", """# Synthetic demo: RAG evaluation protocol
Synthetic material for demonstrating a research workflow; not a published paper.

## Research question
How can retrieval quality and answer grounding be evaluated independently?
Keep document-level train, validation and test splits. Audit near-duplicate documents.
研究问题：如何分离检索质量与答案证据支持度，避免数据泄漏？

## Proposed checklist
Record corpus snapshot, query source, label protocol, baseline versions, random seeds and hardware.
Store supporting source passages for every manually judged answer.
Use repeated runs and report variability rather than only a selected best run.
复现记录：数据集快照、随机种子、环境、基线版本与评价协议。

## Limits
This text proposes a checklist only. It contains no experimental validation or benchmark scores.
"""),
]


def seed(agent: ResearchAgent) -> dict:
    title = "RAG 系统的可靠性与效率 · 演示项目"
    for project in agent.store.projects():
        if project["name"] == title:
            return project
    secondary = agent.create_project("端侧推理与资源预算 · 演示项目", "如何在固定内存预算下评估端侧模型推理效率？", area="systems")
    with agent.store.connect() as db:
        db.execute("UPDATE projects SET created='2026-12-01T00:00:00+00:00' WHERE id=?", (secondary["id"],))
    project = agent.create_project(title, "如何在固定计算预算下，提升检索增强系统的证据可靠性与检索效率？", area="ai", phase="reading", venue="研究方案验证中")
    samples = agent.config.root / "samples"
    samples.mkdir(parents=True, exist_ok=True)
    for index, (paper_title, content) in enumerate(SAMPLES):
        path = samples / f"demo-{index + 1}.md"
        path.write_text(content, encoding="utf-8")
        paper = agent.import_file(project["id"], str(path), paper_title)
        profile = {"method": ["稀疏 + 稠密检索，RRF 融合", "候选证据重排，保留来源位置", "分离检索质量与生成质量"][index],
                   "datasets": "独立问题集（尚未选定真实数据）", "baselines": ["Lexical only / Dense only", "原始检索排序", "固定语料快照与协议"][index],
                   "metrics": ["Recall@k · MRR · nDCG · 延迟", "nDCG · MRR · 额外推理时延", "检索召回 · 证据支持度"][index],
                   "ablation": "逐个移除组件，保持候选与预算一致", "limitations": "合成材料，无实际实验结果",
                   "claim": "待验证假设；尚不构成研究结论"}
        source = agent.store.passages(project["id"], paper["id"])[0]
        if index == 0:
            profile["support_id"] = source["id"]
        agent.store.review_paper(project["id"], paper["id"], ["core", "reading", "inbox"][index], profile)
    agent.store.save_task(project["id"], "明确检索质量与生成质量的独立评价维度", "done")
    agent.store.save_task(project["id"], "选择数据集并检查文档级划分与近重复泄漏", "doing")
    agent.store.save_task(project["id"], "复现 lexical / dense 两类基线并记录硬件预算")
    agent.store.save_experiment(project["id"], {"title": "混合检索基线对照 · 演示计划", "hypothesis": "在相同候选预算下，比较不同检索策略的证据召回与延迟。",
        "dataset": "待选择独立测试集", "baseline": "Lexical / Dense / Hybrid", "metric": "Recall@k, nDCG, P95 latency",
        "seeds": "计划使用多次重复", "environment": "待记录 GPU/CPU、依赖版本与索引快照", "status": "planned"})
    agent.save_note(project["id"], "# 检索评测协议与研究想法\n\n> 合成演示笔记，非实验结果。\n\n## 关键问题\n\n需要分离检索召回、证据重排和生成支持度，避免把答案评分误当作检索性能。\n\n## 下一步验证\n\n- 固定候选数量与硬件预算。\n- 检查语料与问题的文档级划分。\n- 报告多次运行的变异。\n")
    return agent.store.project(project["id"])
