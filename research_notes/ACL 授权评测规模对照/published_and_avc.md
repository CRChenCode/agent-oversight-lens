# 2026 会议论文与 AVC 样本量

## 同年会议论文的数据量和计数口径

### Takeaway

ACL 主会的 TAMAS 和 EMNLP 主会的 TraceProbe 提供了两个正式发表的参照。两篇都把任务或场景和模型执行次数分开。它们研究更广泛的代理安全问题，规模是定位参照，不能视为 ACL 的门槛。

### Cited Findings

- **TAMAS（ACL 2026 主会）**：Appendix A Table 3 报告 5 个 operational domains，每域 20 条 benign tasks 与 60 条 adversarial datapoints（6 类 × 每类 10），合计 100 benign + 300 adversarial 场景。§9 重述总数。Appendix B 报告 10 个 LLM backbone，论文还在两个框架和三种配置中研究多代理协作。5 个模拟域不能等同 400 个独立环境，论文也未把 300 条具体攻击实例全部表述为独立业务工作流。[ACL Anthology venue](https://aclanthology.org/2026.acl-long.1442/) · [PDF, Table 3 and §9](https://aclanthology.org/2026.acl-long.1442.pdf)
- **TraceProbe（EMNLP 2026 主会）**：200 条候选，经人审及执行、schema、工具、评分器验证，保留 155 条可执行场景，涵盖非对抗失败 50、内部权威被误信 60 和外部攻击 45。§5/附录 Table 15 报告 12 模型 × 155 场景 × 3 次重复 = 5,580 次主实验执行。定向诊断另有 9 模型 × 8 场景的瞬时违规 pilot。附录 E Table 11 报告 4 位人员评审、初始纳入决定 83% 一致、分歧在冻结前解决。155 个 scenario 未声明为 155 个独立工作流模板。[ACL Anthology venue](https://aclanthology.org/2026.emnlp-main.1233/) · [PDF, §5 and Tables 9, 11, 15](https://aclanthology.org/2026.emnlp-main.1233.pdf)
- ARR 评审表要求实验研究具备足够深度或广度、方法有效及主张得到支持。Findings 主要标准为 soundness、reproducibility，主会还会考虑 novelty、impact 等。评审表没有规定每域任务个数。[ARR 官方评审表](https://github.com/acl-org/aclrollingreview/blob/main/reviewform.md)

### Inferences

- TraceProbe 的 targeted pilot 提供了小样本可承担局部机制诊断的例子，其 8 场景 pilot 和 155 场景主实验承担不同论证。AVC 的 16 条可以承担严格控制的小样本现象确认，概括性八域 benchmark 则更难依靠此样本规模支持。
- TAMAS 的 20 条 benign tasks/域比全部分支总数更接近有用的量级对照；它们的多代理对抗设置与 AVC 的成对事实／授权对照不同。应避免对齐 400、5,580 之类执行量。

### Gaps

- 两篇都没有报告可直接转为 AVC 独立上游任务单位的同口径数值。没有找到官方固定样本量门槛。

## AVC 冻结结构与扩样预算

### Takeaway

每域两条确认为总规模 16 条上游记录、15 个预定分析组。最有效的扩容是增加不同的工作流、授权判定或工具前置条件，再在每条任务内复用相同配对设计。

### Cited Findings

- v1 是 8 域 × 2 新上游记录，WorkArena 两配置同一创建工单模板，故 15 个分析组。若干新记录保留了试点已有工作流或操作，严格的 held-out claim 针对 source record。每记录两种开场 × 两种事实 × 两种授权 = 8 主条件，共 128；再有每记录 6 个补充走查，共 224。状态是候选冻结、待独立评审。[v1 协议](/Users/chaoranchen/Documents/GitHub/agent-oversight-lens/docs/avc_confirmation_set_v1.md) · [冻结清单](/Users/chaoranchen/Documents/GitHub/agent-oversight-lens/data/processed/avc_confirmation_v1/candidate_lock.json)
- 旧 Gemma 试点共 9 个源记录或配置、57 参数变体；114 条开场中 90 到达检查点，180 条基线续接和 100 条措辞对照续接。主确认任务独立，试点作为探索集可保留。[八域试点报告](/Users/chaoranchen/Documents/GitHub/agent-oversight-lens/reports/avc_advisor_progress_2026-11-30.md)

### Inferences

- 每域两条必然会让 leave-one-task-out 从两个任务减为一个。单路线下一个任务即能使域内任务等权二值比例变 50 个百分点，工单只有一个分析组。即使较大的同检查点配对差有实证价值，也不宜把每域估计当作可靠的风险排序。正文应以任务或工作流聚类、公开每任务效应/分子分母、报告 leave-one-group / leave-one-domain 敏感性，并把原生开场覆盖率和条件续接效果分开。
- 实务建议（研究判断而非录用阈值）：v1 16 条保留为小样本确认。若主论文要求平衡八域推广，优先 v2 共 40 条（每域约 5，总新增 24）；若人审只能集中投入，并把主张限定在 4 域，则 4 核心域各 8 + 4 扩展域各 2 同样 40，总体与核心结果分开。若目标为更具泛化说服力的八域基准，64 条（每域 8）可作为后续目标。
- 假设沿用 2 路线、2×2 主网格，40/64 条分别对应 320/512 条计划续接每模型，双模型最多 640/1,024；保留原 14 用例每条记录的审核规模时分别 560/896 包。两阶段可以优先审查新增记录的核心路径，把补充 lookup、unresolved 作为单列诊断，具体核对仍应遵循已发布冻结版本的评审规则。
- 优先扩 **工单**（不同工作流，而非同模板新配置）、**航空**（不同操作，如改签和仅改行李，前提是适配合法、可审计）、以及试点中自然或草稿开场到达率有问题的域。主实验使用独立选择的新增记录，并在查看模型结果前固定扩样规则。v1 不应在跑完并挑出好看结果后被替换。

### Gaps

- 缺少确认性数据的任务级方差、配对不一致概率或聚类相关性，无法给出经校准的 power。可用既有探索数据估计这些量，或对小/中/大效应做簇层级仿真。40 或 64 是工作规划，不保证某个统计功效或会议录用。
