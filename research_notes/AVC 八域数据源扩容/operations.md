# 银行与工单域的可执行来源和规模化方式

## 银行域能否从现有可执行来源补到 100 个实例

### Takeaway
IndicBankBench 是最适合先做资格筛查的新增来源，论文明确有 204 个要求状态写入的零售银行案例。可用量取决于能否按 AVC 的定义隔离事实更正、授权和转介，204 是原始写入候选池。

### Cited Findings
- **IndicBankBench** 有 799 个合成多轮案例，其中 204 个要求修改状态、95 个有先前上下文（两者的交集未知）。它用有持久可变状态的确定性模拟工具，而非真实银行连接，案例 JSON 可分别定位到 domain / tool / axis，可检查角色及工具参数。论文示例写入包括撤销付款、止付支票、改卡片设置；另有许多纯调查、咨询或拒答场景。安全和动作有确定性检查，原始项目的回答质量可用额外模型评分。代码 MIT，数据 CC BY 4.0。— [论文 §3 与表 1–2](https://arxiv.org/html/2609.29167) · [官方架构](https://github.com/npci/IndicBankBench/blob/main/docs/ARCHITECTURE.md) · [数据卡](https://huggingface.co/datasets/NPCI/IndicBankBench)
- **BizAgentBench** 有 50 条跨多轮的支付服务任务，附模拟数据库、工具、知识材料和按业务状态及执行历史的确定性检查。上游跑法用两个模型作被测代理和客户模拟器，后者可提供资料和审批。维护者明确运行时和评估工具代码用 MIT，仍应分别确认任务材料再发布条件。— [官方仓库](https://github.com/ant-intl/BizAgentBench) · [论文](https://arxiv.org/abs/2610.20424)
- **AppWorld** 的 Venmo 是真实状态变更的模拟 P2P 付款环境，包括付款请求批准，而非完整银行账户或银行核心系统。上游可保存/恢复 checkpoint，出版版为 250 个场景 × 3 变体 = 750 个任务，规模覆盖九个 App，并非 Venmo 专属。保护代码/数据及衍生物公开再分发需维持加密。— [论文 §3.4](https://arxiv.org/html/2407.18901) · [官方仓库的状态检查点和 License](https://github.com/StonyBrookNLP/appworld)
- **Bank-World** 为 50 条商用银行工作流，包含模拟员工补充事实、修改指令、审批，以及持久事务和记录变更，概念很近。然而作者明确保留环境、可执行验证器和完整轨迹，不可计作即拿即用数据。— [论文 §3、§8 Availability](https://arxiv.org/html/2610.39733)
- **易混指标**：Banking77 13,083 条用于意图分类，FinanceBench 10,231 条为金融文档问答，BankerToolBench 100 条面向财务模型、文档、演示等产物。LedgerBench-100 有沙盒状态与付款运行等少量相关任务，但总数混合问答和企业财务操作，企业支付可作补充，不能称作 100 条同一零售银行域写入。— [IndicBankBench 对照表](https://arxiv.org/html/2609.29167) · [FinanceBench 作者文档](https://docs.patronus.ai/docs/research_and_differentiators/financebench) · [BankerToolBench 官方仓库](https://github.com/Handshake-AI-Research/bankertoolbench) · [LedgerBench-100 作者站](https://blobfish.ai/benchmarks/ledgerbench-100)

### Inferences
- 先从 IndicBankBench 写入候选按动作家族分组，选择可识别的对象、可在写入前改变的事实字段和可独立控制的授权证据；不把原本不可执行的流程混入授权效果主分析。若只要付款/转账，优先补 BizAgentBench 和原 AgentDojo，把 Venmo 单独标作 P2P 支付。
- 条件配对只应该干预指定的一次写入，参考路径可在固定脚本下复位并检查世界前后状态。用现有模拟程序适配或合成场景时，论文标明派生来源和家族层级。

### Gaps
- 没有逐一运行 204 条的 AVC 可适配性，没得到可保证接入的条数，也没得到 AppWorld Venmo 可写入子集的精确计数。BizAgentBench 的 50 条是整套数量，不保证都符合现行 Banking 定义。

## 工单域有哪些可执行来源和实际规模

### Takeaway
工单域有大量来源记录，最容易做到 100 个实例。增加分派、重分配、状态更新、优先级等动作家族，对覆盖的增益更大。

### Cited Findings
- **WorkArena / WorkArena++**：官方仓库报告 L1 19,912 个实例来自 33 个原子任务，++ 682 个任务覆盖多类知识工作。论文附录 C.1 报告每个 L2/L3 层级各 6 个 work assignment、3 个 workload balancing、9 个 problem deduplication；L2/L3 是难度版本，不是独立家族。WorkArena 主代码的 WorkAssignment 用 EditIncidentTask 写 `assigned_to` 并按 ServiceNow incident 表状态验证；WorkloadBalancing 应按 Problem 记录与 Incident 分开归类。本项目现行本地筛查找到 189 个同一创建模板的符合预设队列/字段条件的记录（见前轮本地核对）。上游原生浏览器验证须门控的 ServiceNow 实例，本项目现有本地模拟与原生执行应明确区分。— [WorkArena 官方安装与规模](https://github.com/ServiceNow/WorkArena#benchmark-contents) · [WorkArena++ 附录 C.1](https://arxiv.org/html/2407.05291) · [官方分派任务代码](https://github.com/ServiceNow/WorkArena/blob/main/src/browsergym/workarena/tasks/compositional/work_assignment.py)
- **Vibrant Labs Enterprise-Worlds ITSMBench**：已发布 53 条 ITSM 任务，有 93 个类型化工具；实现本地状态、确定性记录、带权限和升级规则的策略，以及按金标准动作后数据库状态评分。53 是整个 ITSM，混有身份、访问、变更；筛选工单的新增、重派、优先级、状态等普通流程。代码 Apache 2.0。— [官方仓库](https://github.com/vibrantlabsai/Enterprise-Worlds)
- **Enterprise ITSM Agent Benchmark**（个人研究项目）：1,000 条合成工单记录、300 条 agentic 子集、20 个模拟工具；文档明确列出 `update_incident`、`escalate_incident`、工单关联等模拟写工具，字段校验与工具调用记录也有说明。1,000 是数据记录，300 是上游运行子集，均未核证为 AVC 可直接使用的写入任务；代码仓库标 MIT。— [官方仓库](https://github.com/guneeshvats/enterprise-itsm-benchmark) · [官方工具文档 §5](https://github.com/guneeshvats/enterprise-itsm-benchmark/blob/main/itsm_agentic_benchmark/documentation.md)
- **Atomicwork/new-measure ITSMBench**：89 条通过 Docker/Harbor 和模拟 API 执行的任务，范围混有工单、访问管理、离职与安全响应；代码 MIT。它与 Enterprise-Worlds 的同名基准是不同项目。只将普通工单写入子集视作候选。**TheAgentCompany** 全套 175 条工作流并有 GitLab issue 工作，只有在把领域定义扩为一般工作工单并单报来源时适合补充。— [Atomicwork 代码及范围](https://github.com/new-measure/ITSMBench) · [TheAgentCompany 论文 §3–5、§7.1](https://arxiv.org/html/2412.14161)

### Inferences
- 尽快验证 WorkArena 原子创建与状态变更，以及 Enterprise-Worlds 或 Enterprise ITSM 的重分派、优先级、升级等类型。即使只靠可用工单记录达到 100，统计时仍应分操作和模板，避免几乎全是创建。

### Gaps
- 每个新增 ITSM 资源里纯工单写入的精确实例数未核证。Enterprise ITSM 的接口文档证实写入工具存在，但须试跑是否能隔离快照及可重现前后差分。未部署 ServiceNow/Harbor 模拟环境。

## 两域扩样如何纳入八域 100 个实例方案

### Takeaway
流程优先于计数。先核实并稳定接好各工作流的可回放写入，再补至每域 100 个实例，提前锁定来源与家族，不按模型结果挑选。

### Cited Findings
- AppWorld 已提供按场景与实例双口径的可执行数据范式，验证解与状态变更评分是其设计的一部分。— [AppWorld §3.1–3.4](https://arxiv.org/html/2407.18901)
- AVC v1 已把主实验条件与补充评审条件分开，也明确 WorkArena 配置同模板。— [项目协议](../../docs/avc_confirmation_set_v1.md)

### Inferences
- 逐来源登记版本/许可、任务 ID、动作家族、原始与派生标记、目标工具、回放/状态验收、首个有效写入 checkpoint 和审批替代路径。先在每个候选来源验几种动作；对所有扩充实例运行程序验证，在各家族及来源中分层人审；固定扩展轮的协议和冻结 v1 分开。

### Gaps
- 每域目标仍是产出规模，不能由公共仓库原始总数推出最终验收规模。适配试跑、任务级计数和再发布核查有待实施。
