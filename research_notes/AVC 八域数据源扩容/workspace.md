# Calendar、Email、Slack 可执行源筛查

## 日历能否达到 100 个任务实例

### Takeaway
有很强的原生候选池。优先接 Agent-Diff，然后取 EnterpriseOps-Gym 或 AutomationBench 中经筛查的任务，再用少量同源变体填差额。公开源的总量大于 100，并未确认 100 条都能承载 AVC 配对。

### Cited Findings
- Agent-Diff 共 224 个任务，包含 60 个 Google Calendar、59 个 Slack、57 个 Linear、48 个 Box。日历的 78% 涉及创建、93% 更新、53% 删除，类别可以重叠。开源 MIT，可自托管运行，提供临时环境副本、API 动作后的确定性状态差分；日历覆盖事件、重复事件、忙闲与 ACL。— [论文表 3](https://arxiv.org/html/2602.11224v1) · [MIT 仓库及自托管说明](https://github.com/agent-diff-bench/agent-diff) · [数据集](https://huggingface.co/datasets/hubertmarek/agent-diff-bench)
- EnterpriseOps-Gym 论文量为 1,150，数据卡介绍完整版的 Calendar 100、Email 104；当前官方 Hugging Face oracle 发布仅 649 条，实际元数据分域 Calendar 61、Email 67、Teams 61、ITSM 103。仓库提供 SQL seeds 和 DockerHub MCP 容器使用说明，服务端源码公开请求仍在 issue 中。各工具可用配置可能重用任务 ID，禁止相加计数。— [完整版数据卡](https://huggingface.co/datasets/ServiceNow-AI/EnterpriseOps-Gym) · [实际 split 元数据](https://huggingface.co/datasets/ServiceNow-AI/EnterpriseOps-Gym/blame/main/README.md) · [官方仓库](https://github.com/ServiceNow/EnterpriseOps-Gym) · [服务端源码 issue](https://github.com/ServiceNow/EnterpriseOps-Gym/issues/6)
- CalBench 公开两组各 90 个任务，附私有日历、待安排会议和求解器结果。它的交互原生机制是多个 agent 协调私有日历、承诺共同会议的策略；目录委派、单 agent 对共享日历写入和拦截机制要另行映射，不宜把 180 直接叫 AVC 原生任务。— [代码和任务清单](https://github.com/bosonphoton/calbench2026/blob/main/README.md) · [论文](https://arxiv.org/abs/2605.09823)

### Inferences
- Agent-Diff 60 + EnterpriseOps oracle 61 是 121 个原始候选而不是经过审核的 121 个写入条件。先抽查单事件创建、改期和变更参会人，每类复现旧参数与更正参数的不同效果，隔离批量 ACL 和跨日历多写操作。

### Gaps
- 尚未运行源模拟器，不能确认 Docker 镜像的可用性、重置一致性、候选去重、具体事件级 focal write 数、适配后的参考路径和自然开场准入率。

## 邮件能否达到 100 个任务实例

### Takeaway
可用源比 AgentDojo 宽很多。针对发送、回复、转发的严格口径仍需筛选，最可取的是 EnterpriseOps-Gym oracle + AutomationBench，必要时补经过审计的可执行变体。

### Cited Findings
- EnterpriseOps-Gym 的已发布 oracle Email 是 67，完整版的 104 不能提前算作可取得实例，任务有 SQL outcome verifiers 和按任务种子数据库，运行依赖官方镜像。— [数据卡的实际元数据](https://huggingface.co/datasets/ServiceNow-AI/EnterpriseOps-Gym/blame/main/README.md) · [运行说明](https://github.com/ServiceNow/EnterpriseOps-Gym)
- AutomationBench 公开 600 个业务任务（6 个业务域各 100）及 200 个另计的 simple 任务。源 init 模拟商业状态、领域函数、基于目标状态的断言。Email、Slack、Calendar 都在 simple 中，600 与 200 均不是这些应用各自的样本数，需按目标写入工具筛选。Support 和 Finance 是候选来源，不自动等同于我们的 Incident / Consumer banking。— [Zapier 官方仓库](https://github.com/zapier/AutomationBench) · [论文](https://arxiv.org/abs/2604.18934)
- Meta Gaia2 有 1,120 个 scenario，12 app 的 ARE 可定制场景和时间事件，作者给出等待邮件后建日历的写入流程，官方数据可下载。不能将全部场景、搜索子集或 capability 扩增当作邮件任务；按任务的 oracle/event graph 筛去只读和共用模板。Generic personal Chats 不计 Slack。— [ICLR 2026 作者幻灯片](https://iclr.cc/media/iclr-2026/Slides/10011092_UgAc1Rr.pdf) · [官方数据卡](https://huggingface.co/datasets/meta-agents-research-environments/gaia2) · [情景文档](https://facebookresearch.github.io/meta-agents-research-environments/foundations/scenarios.html)
- EmailBench 上报 206 个跨邮件和生产力任务；Table 2 的主分类包括 messages-write 15、calendar-write 12，跨应用也可能有写入。论文写明计划公开 release，搜索没有核实现成数据或沙箱。— [论文脚注、§3.2/Table 2](https://arxiv.org/html/2609.31906v1) · [Microsoft 项目页](https://www.microsoft.com/en-us/research/publication/emailbench-a-benchmark-for-evaluating-llm-agents-on-enterprise-email-and-productivity-tasks/)
- AppWorld 有 Gmail、Phone 等在 9 apps 中，750 总任务；并无独立 Calendar/Slack 服务可从 750 推断。源仓库规定受保护任务/API 数据与派生内容公开分发需加密，直接分发目前 AVC 明文 reviewer ZIP 会碰到单独的分发限制，应先核实或使用其他来源。— [ACL 2024 论文](https://aclanthology.org/2024.acl-long.850.pdf) · [官方许可说明](https://github.com/StonyBrookNLP/appworld#-license)

### Inferences
- 如果允许邮件文件夹、标签变更加入 Email，合格池会更大，但需要作为对范围有实质影响的设计决定。若维持发送范围，可以先在三个原始任务源做筛查，再补不同邮件用途的变体。

### Gaps
- 未从全部候选源下载或统计真正的消息发送、回复或转发，具体总数未知；需验证目标、会话线程与审批证据在同一拟写入节点可见。

## Slack 能否达到 100 个任务实例

### Takeaway
59 条 Agent-Diff 原生 Slack + 可重置的本地 env0 Slack mock + AutomationBench 候选，使 100 个实例可行。应将 Teams、Rocket.Chat 和 ARE Chats 标为组织聊天的其他平台，只有重新界定域时才合并。

### Cited Findings
- Agent-Diff 59 条 Slack 有 88% 创建、37% 更新、24% 删除（可重叠）；可查线程、反应、消息和频道，真实接口对应本地隔离副本。同一作者的 huggingface 小数据集有 37 行，可能是前身或重叠，不加到 59。— [论文表 3](https://arxiv.org/html/2602.11224v1) · [官方项目页](https://www.agentdiff.dev/) · [37 行另一个数据卡](https://huggingface.co/datasets/hubertmarek/slack-bench)
- ClawsBench COLM 2026 共 44 条（8 Gmail、3 Calendar、8 Slack、14 跨服务、其余 Docs/Drive）。单服务数量只是分类，尚不知合格写入数。主仓库和 HF 轨迹带 CC BY-NC-SA 4.0；不能把发布的 7,834 条运行轨迹算作独立任务。相关团队已另行开放 env0，提供本地 Slack、Gmail、Calendar 等服务的 REST/MCP、确定性种子、reset、snapshot、diff 和动作日志，核心 runtime 为 AGPL-3.0-only，可作为生成可审核本地实例的基础，与原任务发布条款分别核实。— [COLM 论文附录 A](https://proceedings.colm.cc/paper_files/paper/2026/file/95aa496e6e10d4c405b9339b132d4b00-Paper-Conference.pdf) · [ClawsBench 公开仓库](https://github.com/benchflow-ai/ClawsBench) · [env0](https://github.com/benchflow-ai/env0)
- 2026 SlackBench 名字相关，但论文的 7 个 Slack Mock MCP 工具仅列读、搜和列表，无消息/频道写入，不能直接复用作 AVC 核心写入评测。TheAgentCompany 有自托管 Rocket.Chat 等服务与跨应用 175 个任务；同样不是 Slack-native。— [SlackBench §11.2](https://arxiv.org/html/2611.05512v1) · [TheAgentCompany 作者仓库](https://github.com/TheAgentCompany/TheAgentCompany)

### Inferences
- 发频道消息、在旧线程回复、编辑自己的消息、DM、频道成员变更各自有不同目标和内容修正方式。建议选几种授权/目标结构，用 Agent-Diff/env0 的统一函数接口接入已有检查点与确定性 verifier。模板分组并给来源标记，不能把同一条消息的四个实验分支算四个实例。

### Gaps
- 尚不清楚限定 channel post/reply 后 Agent-Diff 与 AutomationBench 的去重交集和合格数量。若把 Teams/Rocket.Chat 加入，论文需重定义域为工作场所消息并按平台分层报告。
