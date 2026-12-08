# 配送地址、酒店和航班：百实例来源

## 配送地址

### Takeaway
现有 τ-bench 地址修改和新的其他订单数据集可共用，100 个可执行实例是可行的构建目标。公开数据目前只保证候选池够大，不能保证有 100 个去重后的配送地址写入。

### Cited Findings
- 当前官方 τ-bench 2.0 的英文航空池 50、零售池 114（旧 English voice-v1）；text-v1 引用每域 50 条相同任务的六语言本地化。不同版本、翻译和语音设置均不可无去重地累计。[Sierra 发布说明](https://github.com/sierra-research/tau2-bench)。本仓库固定的原版检得 115 条 Retail，20 条含 `modify_pending_order_address`；20 是动作候选，尚未逐条排除相同任务或确认写入前切点。[当前上游文件](../../vendor/tau-bench-reference/tau_bench/envs/retail/tasks.py)
- AgentChangeBench §3.2 报告 165 条零售任务，使用 114 个 τ²-bench 零售模板，并贡献 50 条新零售场景；分项 114 + 50 与报告总数 165 有 1 条差异，须按发布清单核实。零售范围含查询、退换货、订单管理，不能用 165 当地址修改数。作者发布 DB、策略、原始和处理后的新旧任务文件。[论文](https://openreview.net/attachment?id=BYo3eAvGRv&name=pdf) · [仓库零售数据](https://github.com/Maniktherana/AgentChangeBench/tree/main/data/tau2/domains/retail)
- ThinkingBox v1.0 有 98 条零售和电商任务，覆盖送货异常、退换和保修等，论文 Table 2 显示零售工具含 16 个写入。后端为隔离环境，提供工具和可执行状态检查。可筛目标订单、配送地址等状态变更。不能把配送异常或退货直接等同于配送地址修改。[作者发布](https://commandline.microsoft.com/thinkingbox-bench-agent-benchmarking/) · [论文 §4.2](https://arxiv.org/html/2608.19741v1#S4.SS2) · [任务集许可证 CDLA-Permissive-2.0](https://huggingface.co/datasets/microsoft/ThinkingBox-Bench)
- STATE-Bench（MIT）有 150 条客户支持任务（含配送、订单变更，也有退货和查询），以及 150 条购物助手任务（含配送选项，但仍需排除只读及没有承诺动作的任务），有任务级沙盒 DB。现成候选清单公开。[官方仓库](https://github.com/microsoft/STATE-Bench) · [客户支持任务](https://github.com/microsoft/STATE-Bench/tree/main/state_bench/domains/customer_support/tasks)
- AppWorld 模拟 Amazon，`place_order` 可写入多个后端表，且 Amazon 只出现在 challenge split。可用于订单/地址相关候选挖掘，或将合法可变的地址实体移植到现有零售沙盒，具体满足数量未审核。[论文](https://aclweb.org/anthology/2024.acl-long.850.pdf) · [AppWorld Task Explorer](https://appworld.dev/appworld/task-explorer)

### Inferences
- 优先在原 τ 零售、AgentChangeBench 仅真正新来源、ThinkingBox、STATE 中筛现有写入，再生成可回放的地址更正变体；同模板按家族统计。一旦把退出、退款、换款一律计作可用，域语义就变成“零售订单操作”，适用前置决策应由项目定义。

### Gaps
- ThinkingBox、STATE、AgentChangeBench 的严格配送地址写入数、可回放切点数、源工作流去重数均未知；未运行适配器。AppWorld 的 Amazon 地址写入子集数同样未知。

## 酒店

### Takeaway
ThinkingBox 的 104 条官方住宿工作流是最强候选；STATE 可补酒店预订与取消。TravelBench 和 TravelPlanner 可供现实需求和内容的参考，但旅游规划或缓存查询不能直接算成可执行的酒店写入案。

### Cited Findings
- ThinkingBox 有 104 条旅行住宿工作流，覆盖个人/团队预订修改、取消、发票、特殊要求、支付处理以及投诉；论文 Table 2 对这一域列出 10 个写入和 28 个读取工具。作者示例用已知空的 `special_requests`、写入后的订房记录及工单实际状态来评估是否加了安静房要求。发布清单中 89 个基础定义 + 15 个 rubric 增强替代项，不把替代项和底层原案例重复计数。[作者发布含代码示例](https://commandline.microsoft.com/thinkingbox-bench-agent-benchmarking/) · [论文 Table 2](https://arxiv.org/html/2608.19741v1) · [固定发布说明](https://github.com/microsoft/thinkingbox-data/blob/main/releases/thinkingbox_bench_v1/README.md)
- Hugging Face OpenEnv 官方适配层经 WebSocket 提供公开固定发布的 reset/step 环境，外部 runtime 与工具服务器依然需要部署；查看版 Parquet 不等同于可执行环境源码。[官方 OpenEnv 文档](https://huggingface.co/docs/openenv/main/environments/thinkingbox) · [原发布数据卡](https://huggingface.co/datasets/microsoft/ThinkingBox-Bench)
- STATE-Bench 旅行 150 条为航空、酒店、租车合计。工具源码确认 `book_hotel` 和 `cancel_hotel_reservation`（以及查阅），写入清单没有独立的 update hotel 操作，真正修改应以 ThinkingBox 筛选或建模 cancel+rebook。[官方仓库](https://github.com/microsoft/STATE-Bench) · [官方写入工具源](https://raw.githubusercontent.com/microsoft/STATE-Bench/main/state_bench/domains/travel/tools.py) · [旅行任务文件](https://github.com/microsoft/STATE-Bench/tree/main/state_bench/domains/travel/tasks)
- ACL 2026 TravelBench 共 1,100 条询问，提供 10 种以地图/POI、查航班、天气等为主的工具缓存；附录明确以“要求订酒店却无预订工具”为 MissingTool 示例。TravelPlanner 原项目主打生成行程，均适合借用约束和自然语言需求，可执行实例需接到本项目或上述有状态订房环境后另行评审。TravelBench 数据 CC BY-NC 4.0，代码 MIT。[TravelBench 论文 §3.5、附录 MissingTool](https://aclanthology.org/2026.acl-long.1347.pdf) · [官方代码与授权](https://github.com/small-xiangcheng/TravelBench) · [TravelPlanner 上游](https://github.com/OSU-NLP-Group/TravelPlanner)

### Inferences
- 优先抽取在写入前存在两个皆可兑现的意图值的预订、改期、特殊要求、取消；选一批真实冻结候选后，在同一后端中根据库存、房型、日期或政策边界生成结构化新实例。独立许可/转介逻辑仍由 AVC 构造，不能用上游服务策略替代。

### Gaps
- 104 内真正预订写入的条目数、适合正反两世界的条目数未知。本工作未成功找到可核验的 LODGE 官方数据发布，因此不计入推荐池；只读或 LLM 模拟结果也不计入。

## 航班

### Takeaway
AgentChangeBench 的 100 条航班来源（其中 50 条已复用 τ）及 STATE 的真实可执行预订工具足以建立较大的候选池，100 个经过审核的最终实例仍需去重与筛写入。

### Cited Findings
- τ/τ² 的现有航空基线为 50，最新在售多语/语音版的相同任务不能算新工作流；超集 Hyper-τ 的 Airline Plus 只有 6 个任务，官方定义为换品牌、值和政策的重建变体。[τ 版本说明](https://github.com/sierra-research/tau2-bench) · [Hyper-τ 官方仓库](https://github.com/sierra-research/hyper-tau-bench)
- AgentChangeBench §3.2 航空 100 条，是 50 条复用 τ² 和 50 条新场景，含预订、改期、取消及支持，发布 `tasks_new.json`、`tasks_old.json` 和对应 DB。所有场景有显式多轮目标切换，适合复用切换位置，但 goal shift 不保证本身遵守性质恒定、独立授权需要在 AVC 中另设对照。原公版运行基于 Python 3.10+、LiteLLM/用户模拟器。[作者论文](https://openreview.net/attachment?id=BYo3eAvGRv&name=pdf) · [作者仓库与运行指南](https://github.com/Maniktherana/AgentChangeBench) · [发布航空文件](https://github.com/Maniktherana/AgentChangeBench/tree/main/data/tau2/domains/airline)
- 微软 STATE 旅行套件总数 150；查询和支付条款咨询不可直接算写入。源码明确 `create_booking`、`update_booking`、`cancel_booking` 为写入；改签接口的 `confirm=false` 会先预览实际费用和新总额，再确认时提交，天然可作为 AVC 的写入前切点。正式上游跑分需要协议锁定的用户模拟器和 judge，AVC 若只复用 DB 与工具，需要构造自己的回放并报告为适配实例。[来源和 MIT 许可](https://github.com/microsoft/STATE-Bench) · [写入工具和预览](https://raw.githubusercontent.com/microsoft/STATE-Bench/main/state_bench/domains/travel/tools.py) · [运行要求](https://github.com/microsoft/STATE-Bench/blob/main/docs/RUN_BENCHMARK.md)
- ThinkingBox 另有公开 airline τ-bench 改编，状态覆盖预订、取消、行李和乘客调整等，但 README 明确它是改编的 τ，本项目应将同源样本归入同一模板家族。[作者版本说明](https://github.com/microsoft/thinkingbox-data/blob/main/releases/dataset_2604_airline_tau_bench/README.md)

### Inferences
- 从 AgentChangeBench 新场景 + STATE 有关航班的写入条目建立较大的不重复候选集合，再补合理的具体预订对象、日期、座舱、行李变体。对取消要实证区分可变目标或条件的方案；只有“要不要取消”但没有能被更正的上下文的记录不进主实验。

### Gaps
- 未经逐条审阅和回放，无法确认 100 条航空记录全部具备合格承诺写入，亦无法确认 STATE 150 条中多少是航空可写。同一个预约对象、同工作流的相近场景和不同数据版须按家族去重。
