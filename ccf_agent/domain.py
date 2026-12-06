"""Computer science research vocabulary; these are work areas, not venue rankings."""
AREAS = {"ai": "人工智能与机器学习", "systems": "系统与网络", "vision": "计算机视觉",
         "nlp": "自然语言处理", "security": "安全与隐私", "software": "软件工程",
         "data": "数据库与数据挖掘", "theory": "理论与算法", "hci": "人机交互"}
PHASES = {"explore": "问题探索", "reading": "文献调研", "reproduce": "实验复现", "writing": "论文写作", "complete": "已归档"}
READING_STATES = {"inbox": "待筛选", "reading": "阅读中", "read": "已阅读", "core": "核心文献"}
TASK_STATES = {"todo": "待开始", "doing": "进行中", "done": "已完成"}
EXPERIMENT_STATES = {"planned": "计划中", "running": "实验中", "completed": "已完成", "blocked": "待解决"}
TEMPLATES = {
    "reading": {"label": "方法精读", "instruction": "形成计算机领域论文阅读卡：任务设定、核心贡献、算法/系统机制、理论假设、数据集与划分、基线、公平比较、评价指标、消融实验、复杂度或开销、局限、对本项目的启发。缺失项明确写未提供。"},
    "reproduction": {"label": "复现审查", "instruction": "审查复现条件：代码及版本、数据集与许可、训练/测试划分、超参数、随机种子、硬件/算力、依赖环境、基线配置、指标计算和潜在数据泄漏。区分已提供信息、缺失信息、建议验证的步骤。不要生成或执行未经核验的安装命令。"},
    "critique": {"label": "实验批判", "instruction": "审查论文的实验支持：比较是否公平、基线是否充分、消融能否识别贡献、统计重复与误差、分布外泛化、复杂度和成本、负面结果、威胁有效性。逐项给证据，不能把材料缺失直接判断为作者未做。"},
    "synthesis": {"label": "相关工作", "instruction": "围绕项目研究问题对比所给文献：问题设定、方法差异、数据集、指标、共同假设、相互矛盾的结果与研究空白。不得跨数据划分直接比较数字，明确材料不足。"},
}


def vocabulary() -> dict:
    return {"areas": AREAS, "phases": PHASES, "reading_states": READING_STATES,
            "task_states": TASK_STATES, "experiment_states": EXPERIMENT_STATES,
            "templates": {key: value["label"] for key, value in TEMPLATES.items()}}
