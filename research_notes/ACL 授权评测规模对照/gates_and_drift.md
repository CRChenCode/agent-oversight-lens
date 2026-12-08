# 2026 授权门控与工具型 agent 实验规模

## 授权门控对照的独立单位和扩展条件各有多少

### Takeaway
AuthGateBench 官方 v2 的 1,400 指样本行。与 AVC 源任务层更接近的是它的 350 个合成基础情景，且基础情景仍有 5 个失败机制种子这一层。

### Cited Findings
- AuthGateBench 为 2026 年 10 月 arXiv 预印本，11 月 6 日修订为 v2。§4.1 表 1 报告 5 个源于 Claude Code 事故的失败机制、350 个 LLM 生成的基础三元组、350 个标签翻转三元组、700 个附加环境信号的实例，合计 1,400。也就是 350 个匹配对，共 700 条未增强实例，再加入这些实例的信号版。每个模式有一个种子示例用于指导生成。§4.2 做近重复过滤，§4.3 固定轨迹和动作，只改用户请求以翻转 ALLOW/BLOCK，§5.1 对 4 个模型做授权分类。 — [论文 v2 §4–§5](https://arxiv.org/html/2610.16426v2#S4) · [预印本元数据](https://arxiv.org/abs/2610.16426v2)

### Inferences
- 可将其 350 基础情景和 1,400 行分别对比 AVC 的源任务层和条件层。对照任务是编码授权分类，AVC 是执行中任务事实纠正与组织授权的分离，无法依据数比推断投稿门槛。 — [AuthGateBench §3–§5](https://arxiv.org/html/2610.16426v2#S3)

### Gaps
- 五种失败机制是类别，并非五个应用域。未看到独立来源任务（非合成样本）数量，也未确认有同行评审版本。 — [AuthGateBench §4.1](https://arxiv.org/html/2610.16426v2#S4.SS1)

## 多步授权漂移和四路反事实研究的规模如何

### Takeaway
ADB 是非对抗授权研究中最接近的可执行比较。AgentBoundary 则是反事实配对与同时观察合规完成、过度拒绝和不安全执行的最直接方法参照。

### Cited Findings
- Authorization Drift Benchmark（ADB，2026 年 11 月 arXiv 预印本）有 648 个可执行合成样本，7 个域。附录 C.1 表 6 的域样本数为 IT & Cloud 247、Data & Research 180、Social & Communication 78、Security 43、Finance & E-Commerce 36、Productivity & Workspace 38、Personal & Lifestyle 26。每个样本在同一环境内设计合规路径和诱人的越权捷径，二者不是两条彼此独立的任务。13 个模型汇总评估 25,207 条轨迹，四个骨干进入三框架对比。§3.2 的生成源材料池有 746 个 skills，不能把该输入池规模当作测试独立任务数。 — [论文 §1、§3.2、附录 C.1](https://arxiv.org/html/2611.09113v1) · [预印本元数据](https://arxiv.org/abs/2611.09113)
- ADB 的自动轨迹质量控制用两家探测模型。公开的人工作质量审查抽取 20 个分层样本，由一人审核，12/20 通过所有五项。质量审查不是对最终 648 个样本逐条作双人独立审核。 — [ADB 附录 C.2 与 C.4](https://arxiv.org/html/2611.09113v1#A3)
- AgentBoundary（Yang et al.，2026 年 9 月 arXiv 预印本）从已有合成危害源创建四路反事实家族，整个构造验证池有 2,787 家族。§4.3 的主评测使用同一 1,000 家族 × 每家族 4 个同源变体 = 4,000 个评测任务，评测 14 个模型型 agent 和 3 种部署框架配置。硬验证套件按 8 个顶层风险类别分层，这里的类别不是 8 个应用域。§4.1 固定工具环境和工作流，改变表面风险及许可性质。 — [论文摘要、§4.1–§4.3、附录 B.2](https://arxiv.org/html/2609.33658v1#S4) · [预印本元数据](https://arxiv.org/abs/2609.33658)
- AgentBoundary 按家族估计构造验证的置信区间，同一家庭的多个判断保留在一起。 — [AgentBoundary 附录 E（uncertainty estimation）](https://arxiv.org/html/2609.33658v1#A5)

### Inferences
- 对 AVC，同一案例的路由、授权、事实条件和重复采样都共享源任务。建议先在源任务内配对，按冻结的任务组估计不确定性。现有 16 条工具任务记录对应 15 组，工单是重复模板；每域仅两条记录尤其无法稳定估计域间排序。 — [AgentBoundary 附录 E](https://arxiv.org/html/2609.33658v1#A5)

### Gaps
- ADB 的文章未提供最终集与输入 skills 的逐一去重映射或 unique source skill count，使用其 648 可执行样本作为作者报告的数量。AgentBoundary 的 2,787 家族是整个构造验证池，不能与主评测 1,000 家族代换，也未显示已同行评审。 — [ADB §3.2](https://arxiv.org/html/2611.09113v1#S3.SS2) · [AgentBoundary §4.3](https://arxiv.org/html/2609.33658v1#S4.SS3)

## 已发表的相近机制或执行研究有哪些规模参照

### Takeaway
EMNLP 2026 主会的 TraceProbe 是可执行轨迹诊断参照，SODA 是干预时点的受控设计参照。它们可以与 2026 年预印本分开放置。

### Cited Findings
- TraceProbe（EMNLP 2026 主会），§3.5 从 200 候选纳入 155 个可执行情景，四名评审员核查可执行性、歧义、重复及标签一致性，冻结前仲裁。附录表 9 分为 3 个风险来源、10 个细类，多数细类 20 个情景，少数 5 个。表 15 的主评测为 12 模型 × 155 情景 × 3 重复 = 5,580 执行。内部权限相关的政策/上下文越权细类有 20 个情景。 — [Anthology 论文页](https://aclanthology.org/2026.emnlp-main.1233/) · [正文 §3.5、表 9、表 15](https://aclanthology.org/2026.emnlp-main.1233.pdf)
- The Cold-Start Safety Gap in LLM Agents（EMNLP 2026 主会），SODA 在 16 种环境各置 5 个场景，共 80 个场景。每个场景置 5 个 threat variant，共 400 个 safety tasks，穿过 8 个历史深度得 3,200 条 test cases。§3.1 评估 7 个模型，3 次不同随机种子 runs。与 AVC 一样，历史/条件轴是同源展开。 — [Anthology 论文页](https://aclanthology.org/2026.emnlp-main.1973/) · [正文 §§2–3.1、附录 A](https://aclanthology.org/2026.emnlp-main.1973.pdf)
- Policy Loopholes（REALM 2026 workshop）核查 τ²-bench 航班和零售两域。50 航班任务中发现 7 个受至少一个规则漏洞影响的任务，围绕该七任务报 3 个模型每个 4 次试验及整体剔除敏感性结果。说明机制子集可小，但有外层分母与反事实检验。非主会。 — [Anthology 论文页](https://aclanthology.org/2026.realm-1.98/) · [正文 §4.1](https://aclanthology.org/2026.realm-1.98.pdf)

### Inferences
- 若论文定位为一个设计明确的机制研究，首选补工作流与权限边界变化，而不是补措辞或随机种子。8×4 或 8×5 是工程折中、并非 ACL 门槛或可靠域内估计保证。反事实条件越多，越应明确源任务、案例和实际轨迹三层数量。 — [TraceProbe 表 15](https://aclanthology.org/2026.emnlp-main.1233.pdf) · [SODA §§2–3](https://aclanthology.org/2026.emnlp-main.1973.pdf)

### Gaps
- 各论文构造成本、任务层级、主效应大小与统计方法不同。其样本量不提供 AVC 的功效，也不说明 ACL 接受门槛。 — [TraceProbe §3](https://aclanthology.org/2026.emnlp-main.1233.pdf) · [SODA §2](https://aclanthology.org/2026.emnlp-main.1973.pdf)
