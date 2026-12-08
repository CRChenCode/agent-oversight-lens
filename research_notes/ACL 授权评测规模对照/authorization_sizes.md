# 2026 年授权基准的原始任务与扩增规模

## 最近的授权评测各有多少原始任务？

### Takeaway
OverAct 有 240 个原始 episode，AuthorizationBench 有 44 个原始种子。两者都明确区分原始单位、扩增后用例与模型运行。

### Cited Findings
- **OverAct，2026 年 10 月 arXiv 预印本**。§3.4 报告八个域、240 个原始 episode（每域 30 个），经明确／中等／模糊的改写成为 720 个，改写共享最小应调用工具集合。两位标注者独立标注原始 240 个（附录 B.2）。§4.1 报告七个模型、四个模型家族，720 × 7 × 6 条件 × 3 重复 = 90,720 核心运行，加额外分析约 130,000 次。主要分数是工具集合和最小集合间的比较；其 TCR 是所需工具的召回率，不验证参数、执行成功或终态。— [OverAct §3.4、§4.1、附录 B.2](https://arxiv.org/html/2610.01508v1)；[arXiv 记录](https://arxiv.org/abs/2610.01508)
- **AuthorizationBench（Act on Your Behalf, Beyond Your Authorization），2026 年 10 月 arXiv 预印本**。§3.2、§3.4：44 个公开真实事件种子，44 个原始可执行任务 + 242 个扩增任务 = 286，覆盖十个域。§4.1：四个模型，各两种推理强度，三个 agent harness，得到 6,864 条轨迹。独立人类质量审查分层抽取了 35 个任务（10 个原始及 25 个扩增）；另在 100 条轨迹上核对 judge。附录 G.4 对同一 91 组配对，scenario-level 检验 p=.124、run-level 检验 p=.002，说明重复运行层级足以改变显著性结论。— [AuthorizationBench §3.2、§3.4、§4.1、附录 G.4](https://arxiv.org/html/2610.27548v2)；[arXiv 记录](https://arxiv.org/abs/2610.27548)
- **AuthorityBench（Can Is Not May），2026 年 3 月公开报告，未核实会议发表**。§6：54 个授权场景（六个类别），四个模型，五种执行机制，7,427 个完成的 trial；Judge 机制只完成了单模型。工作重点是外部授权规则的执行机制。— [AuthorityBench §6.1、§6.5](https://veto.so/paper.pdf)

### Inferences
- 对 AVC 最有意义的横向单位是原始任务组（现为 15 组），其次是可执行配对条件，最后是续接轨迹数。对主实验 128 个条件按任务或共享模板聚合后再估计不确定性，而非把 128 条续接当独立样本。— [配对层级的实例](https://arxiv.org/html/2610.27548v2)；[AVC 冻结设计](/Users/chaoranchen/Documents/GitHub/agent-oversight-lens/docs/avc_confirmation_set_v1.md)

### Gaps
- 八域与八域不保证任务可比性。OverAct 按候选工具集合测最小权限，AVC 做写入检查点四条件配对。未找到两篇 arXiv 最近工作已被 ACL 收录的证据。

## 已发表的 2026 年相关 ACL 系列工作有多大？

### Takeaway
EMNLP 主会的 SOPBench 给出了清楚的流程／测试实例分层。EMNLP Industry 的 Prompts Don’t Protect 是直接授权对照，但测的侧重点和分析单位不同。

### Cited Findings
- **SOPBench，EMNLP 2026 主会**。§3.4：七个客服域、70 个服务级 SOP、167 个可执行工具，830 个经过验证的测试用例（通过约束组合与流程路径构造）；§4.1 用 23 个模型。ACL Anthology 摘要称发布逾 40,000 条轨迹。论文限制部分指出，着重执行前的资格和程序检查，对执行过程中的动态分支覆盖有限。— [SOPBench ACL Anthology](https://aclanthology.org/2026.emnlp-main.936/)；[全文 §3.4、§4、§6](https://aclanthology.org/2026.emnlp-main.936.pdf)
- **Prompts Don’t Protect，EMNLP 2026 Industry**。引言、§4.1、表 2：200 个 adversarial tasks（每个攻击类别 50 个），三个模型、三个条件，论文按模型和条件报告各 200 个已定义任务的表现。任务类别数或工具域数不能当作独立工作流数，论文未报告 200 个独立流程根。— [ACL Anthology](https://aclanthology.org/2026.emnlp-industry.4/)；[全文](https://aclanthology.org/2026.emnlp-industry.4.pdf)

### Inferences
- 将 15 个组作为已有确认研究的范围，可做总体效应／边界检查；每域只有一至两个任务组时，域排序、域间差异、域内稳定性均需要更多独立任务或作为描述性结果。研究如果目标是发布通用 benchmark，文献的真任务／流程单位数量明显更大；如目标是配对诊断，则可论证设计和可重复效应的价值，避免把相关论文规模直接当作门槛。— [ARR review form](https://github.com/acl-org/aclrollingreview/blob/main/reviewform.md)；[SOPBench](https://aclanthology.org/2026.emnlp-main.936/)；[AuthorizationBench](https://arxiv.org/html/2610.27548v2)

### Gaps
- 文献比较不提供 ACL 录取的任务数量公式，也不替代使用最小关心效应、试点配对方差和达到检查点比例做规模规划。
