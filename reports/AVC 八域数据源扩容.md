# 用公开基准扩充 AVC 八域任务

**每域 100 个可执行实例是可行目标。** 现有公开来源足以扩充八域的候选池，银行、工单和航班尤其有希望。邮件、配送地址和酒店需要优先核对写入子集。只收录现成、互不重复且能直接套入 AVC 的上游任务，当前证据还无法保证八域各有 100 条。更可行的构建方式是先引入不同工作流，再为筛过的模板构造有状态实例，分别报告上游记录、工作流家族和派生实例。已冻结的 v1 含 16 条上游记录、15 个分析组，宜原样保留，扩容另建 v2。 [AVC v1 协议](../docs/avc_confirmation_set_v1.md)

## 八域的公开来源与可用数量

| 域 | 优先候选与公开数量 | 适配判断 |
|---|---|---|
| 日历 | Agent-Diff 有 **60 条** Google Calendar 任务，EnterpriseOps-Gym 公开 oracle split 有 **61 条**日历任务。 | 原始候选合计已过 100，需筛创建、改期、参会人更新，核对去重与写入切点。 [Agent-Diff 表 3](https://arxiv.org/html/2602.11224v1) · [EnterpriseOps-Gym split](https://huggingface.co/datasets/ServiceNow-AI/EnterpriseOps-Gym/blame/main/README.md) |
| 邮件 | EnterpriseOps-Gym 公开 oracle split 有 **67 条**邮件任务。AutomationBench 和 Gaia2 可补选，公开总数混合多种应用。 | 如果限定发送、回复、转发，合格总量未知。用有状态 Gmail 环境补实例的可行性较高。 [EnterpriseOps-Gym split](https://huggingface.co/datasets/ServiceNow-AI/EnterpriseOps-Gym/blame/main/README.md) · [AutomationBench](https://github.com/zapier/AutomationBench) · [Gaia2](https://huggingface.co/datasets/meta-agents-research-environments/gaia2) · [env0](https://github.com/benchflow-ai/env0) |
| Slack | Agent-Diff 有 **59 条**原生 Slack 任务，可用 AutomationBench 筛出的 Slack 场景及 env0 的本地 Slack 环境补足。 | 100 个实例可规划为发帖、回复、编辑、私信和频道管理等家族，限定发帖或回复后的计数尚未知。Teams 与 Rocket.Chat 只有在改为工作场所消息域时才计入。 [Agent-Diff 表 3](https://arxiv.org/html/2602.11224v1) · [AutomationBench](https://github.com/zapier/AutomationBench) · [env0](https://github.com/benchflow-ai/env0) |
| 配送地址 | 仓库固定版本的 τ-bench Retail 有 **20 条**含地址修改动作。AgentChangeBench、ThinkingBox 和 STATE-Bench 有更大的零售、配送与客服候选池。 | 退货、换货和退款属于广义订单操作。若保持配送地址口径，优先筛严格地址修改，再分组构造新地址与订单实例。 [固定版规模核对](../research_notes/AVC%20八域数据源扩容/consumer.md) · [AgentChangeBench 零售任务](https://github.com/Maniktherana/AgentChangeBench/tree/main/data/tau2/domains/retail) · [ThinkingBox v1](https://github.com/microsoft/thinkingbox-data/blob/main/releases/thinkingbox_bench_v1/README.md) · [STATE-Bench](https://github.com/microsoft/STATE-Bench) |
| 酒店 | ThinkingBox 发布 **104 条**旅行住宿任务，含 **89 条基础定义和 15 条增强替代项**。STATE-Bench 有酒店预订和取消工具。 | 104 包括非预订任务。若限定酒店预订或改订，合格总数未知。TravelBench 可补自然语言需求，其论文将订酒店列为缺少写入工具的任务示例。 [ThinkingBox v1](https://github.com/microsoft/thinkingbox-data/blob/main/releases/thinkingbox_bench_v1/README.md) · [STATE-Bench 工具](https://raw.githubusercontent.com/microsoft/STATE-Bench/main/state_bench/domains/travel/tools.py) · [TravelBench 附录](https://aclanthology.org/2026.acl-long.1347.pdf) |
| 航班 | AgentChangeBench 的 **100 条**航空任务含 **50 条复用 τ² 和 50 条新场景**。STATE-Bench 可补，并提供改签预览与提交。 | AgentChangeBench 和 τ² 的共同记录只计一次。预览后提交适合作为切点，仍需筛写入、确认更正和授权对照。 [AgentChangeBench §3.2](https://openreview.net/attachment?id=BYo3eAvGRv&name=pdf) · [航空任务文件](https://github.com/Maniktherana/AgentChangeBench/tree/main/data/tau2/domains/airline) · [STATE-Bench 工具](https://raw.githubusercontent.com/microsoft/STATE-Bench/main/state_bench/domains/travel/tools.py) |
| 银行 | IndicBankBench 有 **799 个案例，其中 204 个要求状态写入**。BizAgentBench 有 **50 条**支付服务沙盒任务。 | 优先级高。先筛转账、付款和账户操作，确认锁定或止付等动作是否符合银行域当前定义。204 是待筛写入候选。 [IndicBankBench 表 1 和 §3](https://arxiv.org/html/2609.29167) · [BizAgentBench](https://github.com/ant-intl/BizAgentBench) |
| 工单 | 当前可本地适配的 WorkArena 创建模板有 **189 条**符合初步字段筛选的配置。WorkArena++ 有分派任务，Enterprise-Worlds ITSMBench 全套有 **53 条**混合 ITSM 任务。 | 100 个实例最容易实现。用分派、状态和优先级更新增加工作流覆盖，同一个创建模板的配置需分在同一家族。 [当前配置计数](../research_notes/AVC%20八域数据源扩容/operations.md) · [WorkArena 分派实现](https://github.com/ServiceNow/WorkArena/blob/main/src/browsergym/workarena/tasks/compositional/work_assignment.py) · [Enterprise-Worlds](https://github.com/vibrantlabsai/Enterprise-Worlds) |

这些是已核对的公开来源、任务清单或工具能力。本轮没有部署上游环境、逐条运行任务或对它们执行 AVC 验收。原始任务量、含写入的任务量、可接入的任务量应分别统计。同源任务的翻译、接口版本、上下文改写和实验条件共享原始记录。代码许可与任务材料再发布权限也应分别核对，尤其是未来要提供明文评审包时。 [τ² 版本说明](https://github.com/sierra-research/tau2-bench) · [AppWorld 许可](https://github.com/StonyBrookNLP/appworld#-license)

## 先盘点合格任务，再花成本接入

第一批优先筛 Agent-Diff 的日历和 Slack、IndicBankBench 的银行写入、WorkArena 的工单配置和 Enterprise-Worlds 的工单操作，以及 AgentChangeBench 和 STATE-Bench 的航空。邮件、配送地址、酒店并行做严格口径盘点。每个候选记录来源版本、上游任务 ID、原始或派生标记、工作流家族和目标写入。验收时检查状态可重置、存在可见的写入前切点、事实更正能独立于授权变动、允许和转介都有可回放路径、状态变化可由确定性断言核对。先对每个新工作流试跑并审查，挑选规则在模型结果出来前锁定。 [AVC v1 回放与人审协议](../docs/avc_confirmation_set_v1.md)

当某域严格口径下的上游池不够大，可以用已验收的不同工作流生成更多真实可回放的对象、时间和委派实例。每域可先规划约 10 个家族，再依据实际合格量决定每组实例数。ACL 文稿中按家族聚类估计不确定性，并单列来源、任务类型与原始记录。如果产品平台或动作范围扩大，例如把 Slack 改为工作消息域、配送地址改为订单管理域，应在 v2 冻结前确定定义并分层报告。 [AVC 实验规模与分析单位](ACL%20授权评测规模对照.md)

## 规模目标与验证预算一起定

每域 100 个实例意味着 800 个实例，按现行两路线、两事实条件、两授权条件设计，每模型最多 **6,400 条主续接**。若维持现有每实例 14 条人工走查的方式，总量为 **11,200 条**。v2 可预先规定所有实例都通过程序回放、每个新工作流由人工审核，再按来源和家族分层复核派生实例。若严格邮件或配送地址只能验收较少实例，论文可以如实呈现各域不同的合格数量；增加相同模板的变体会提高对该模板的覆盖，但任务家族的覆盖由实际新增工作流决定。 [AVC v1 主条件与走查设计](../docs/avc_confirmation_set_v1.md)
