# 破茧之声 · 自闭症儿童居家康复与医疗随访 AI 智能助手

> 一个基于 **LangGraph + RAG + FastAPI** 的垂直领域 Agent 工程实践：
> 把「居家康复答疑」「情景化沟通训练」「家庭随访管理」放进同一条可测试、可降级、带医疗安全边界的业务链路里。
>
> 所有输出仅供居家辅助参考，不构成医疗诊断与治疗方案。

![对话界面](docs/screenshots/chat.png)

## 项目资料地图

| 资料 | 位置 | 说明 |
| --- | --- | --- |
| 应用代码 | [`backend/`](backend/)、[`frontend/`](frontend/)、[`tools/`](backend/tools/)、[`test/`](backend/test/) | FastAPI + LangGraph 后端、Vue3 前端、模型可调用的工具、96 个测试 |
| RAG 知识库 | [`backend/knowledge/`](backend/knowledge/) | 20 篇 Markdown（KB-01…KB-20），带来源分级与审核状态，约 251 个检索块 |
| 部署与设计文档 | [`docs/`](docs/) | 部署清单、设计系统、2D 游戏设计、界面截图 |

## 目录

- [1. 这个项目解决什么问题](#1-这个项目解决什么问题)
- [2. 技术栈与项目结构](#2-技术栈与项目结构)
- [3. 系统架构](#3-系统架构)
- [4. LangGraph 工作流](#4-langgraph-工作流)
- [5. 核心设计](#5-核心设计)
- [6. 快速开始](#6-快速开始)
- [7. API 一览](#7-api-一览)
- [8. 数据模型](#8-数据模型)
- [9. 测试与验证](#9-测试与验证)
- [10. 配置说明](#10-配置说明)
- [11. 已知边界与生产化 TODO](#11-已知边界与生产化-todo)
- [12. 项目资料与知识库](#12-项目资料与知识库)

---

## 1. 这个项目解决什么问题

自闭症谱系儿童的居家康复有三个现实痛点：

1. **知识碎片化**：家长在短视频、群聊、机构话术之间来回切换，很难判断哪条建议可靠；
2. **执行门槛高**：专业训练方案落到家里，往往变成「不知道怎么开口练」；
3. **随访靠回忆**：复诊时说不清这一个月到底发生了什么变化。

「破茧之声」把这三件事做成一条闭环：

| 模块 | 用户动作 | 系统行为 |
| --- | --- | --- |
| 居家康复答疑 | 描述一个具体困扰 | 知识库混合检索 → DeepSeek 生成 → 引用来源 + 输出安全审核 |
| 情景化训练 | 说「开始训练」 | 六类场景状态机：一次一问、分层提示、支持手势/图片回应 |
| **2D 情景游戏** | 点地面走路、点家具/角色互动 | 同一套六场景状态机 + 等距房间：走到角色身边说话，判定仍由后端负责 |
| 家庭随访 | 每天记一两句话 | 指标由代码聚合，LLM 只负责把指标写成家长看得懂的小结 |
| 语音随访 | 按住麦克风说一段 | ASR 转写（可编辑）→ AI 结构化草稿 → 家长确认后落库 |
| 回答朗读 | 点喇叭或开启自动朗读 | CosyVoice2 云端音色，失败回退浏览器系统语音 |
| 医疗安全 | 任何输入 | 规则层拦截急症/诊断/用药/未经验证疗法，独立于 Prompt 生效 |

**它不是「套壳 DeepSeek」**：模型只负责语言表达，路由、检索、训练推进、指标计算、安全边界全部由确定性代码承担。

---

## 2. 技术栈与项目结构

| 层次 | 选型 |
| --- | --- |
| LLM | DeepSeek（主）/ SiliconFlow（备），OpenAI 兼容、JSON 结构化输出 |
| Agent 编排 | LangGraph 1.x 主工作流 + 条件路由 |
| RAG | 云端嵌入接口（SiliconFlow / OpenAI 兼容）/ 特征哈希降级、Milvus / 内存向量库、混合检索 |
| 后端 | FastAPI、Pydantic v2、SQLAlchemy 2.0 Async ORM |
| 数据 | MySQL 8（默认 SQLite 开发）、Redis 缓存（默认自动降级） |
| 前端 | Vue 3、Vite、Axios、Vue Router |
| 工程 | pytest、Docker Compose、结构化日志、健康检查 |

```text
soud/
├── backend/                    # 后端工程根：进这个目录启动、跑测试、跑脚本
│   ├── app/
│   │   ├── main.py             # 应用装配、lifespan、健康检查、静态资源托管
│   │   ├── core/
│   │   │   ├── settings.py     # 全局配置（含 llm_configured）
│   │   │   ├── llm.py          # 唯一的模型入口：get_chat_model + MissingLLMConfigError
│   │   │   ├── logging.py
│   │   │   └── security.py
│   │   ├── db/                 # 异步引擎、ORM 模型（10 张表，含长期记忆）
│   │   ├── schemas/            # Pydantic 请求/响应模型
│   │   ├── api/routes/         # auth / children / chat / training / game / followup / knowledge / memory / safety
│   │   ├── agent/
│   │   │   ├── graphs/main_graph.py # 主图装配 + 答疑路由（工具 Agent / 离线子图 / 暂不可用）
│   │   │   ├── build.py        # create_agent + 中间件（熔断 / 上下文压缩）+ checkpointer
│   │   │   ├── runner.py       # 跑一轮：thread_id、长期记忆注入、调用统计
│   │   │   ├── qa.py           # 答疑节点（Agent / 离线子图 / 暂不可用）
│   │   │   ├── store/persistence.py # AsyncSqliteSaver，会话记忆落盘
│   │   │   ├── nodes.py        # 9 个节点（含安全拦截与路由、游戏回合入口）
│   │   │   ├── state.py        # 状态定义
│   │   │   ├── prompts.py      # 全项目唯一的 system prompt（工具 Agent 人设）
│   │   │   └── context.py      # 工具运行上下文（ContextVar）
│   │   └── services/          # 服务层按领域分包
│   │       ├── llm.py          # LLM 客户端：云端（LangChain）+ 离线 Mock
│   │       ├── safety.py       # 医疗安全规则引擎（输入 + 输出两层）
│   │       ├── followup.py     # 每日记录、指标聚合、阶段小结、语音草稿
│   │       ├── memory.py       # 跨会话长期记忆：按用户去重、检索、prompt 块
│   │       ├── chat.py         # 会话编排：上下文 → 图 → 落库 → 缓存
│   │       ├── cache.py        # Redis / 进程内缓存
│   │       ├── container.py    # 服务容器与启动自检
│   │       ├── rag/            # 检索链路
│   │       │   ├── embeddings.py   # 云端嵌入 / 特征哈希
│   │       │   ├── vectorstore.py  # Milvus / 内存索引
│   │       │   └── knowledge.py    # 切分、入库、混合检索、引用
│   │       ├── training/       # 训练与 2D 世界
│   │       │   ├── engine.py       # 情景训练状态机
│   │       │   ├── scripts.py      # 六类场景脚本
│   │       │   ├── judge.py        # 语义复判（可选，只增不减）
│   │       │   ├── world.py        # 游戏存档（房间、坐标、已观察热点）
│   │       │   └── game_worlds.py  # 2D 世界配置：房间 / 角色 / 热点 / 任务绑定
│   │       └── voice/          # 语音链路
│   │           ├── audio.py        # 音频头/大小/时长校验（ffmpeg）
│   │           ├── asr/            # ASR Provider：云端 HTTP / disabled
│   │           └── tts/            # TTS Provider：SiliconFlow / disabled
│   ├── tools/                  # 模型可调用的工具：@tool 函数 + TOOLS_CHAT 注册表
│   │   ├── knowledge.py        # search_knowledge
│   │   ├── safety.py           # check_safety / review_reply
│   │   ├── child.py            # get_child_profile / get_followup_context
│   │   ├── memory.py           # remember_memory / search_memory
│   │   └── training.py         # list_training_scenarios / get_training_script
│   ├── knowledge/              # 20 篇知识文档 KB-01…KB-20（Markdown + front matter，约 251 块）
│   ├── data/                   # 运行时数据：SQLite、向量索引、音频临时文件（不入库）
│   ├── requirements/           # base / dev 两份依赖清单
│   ├── scripts/                # 入库、演示数据、端到端冒烟
│   ├── test/                   # 96 个测试
│   └── __init__.py             # 让 backend 成为包，内部导入统一走 backend.app.*
├── frontend/                   # Vue3 前端（工作台 / 档案 / 答疑 / 2D 游戏 / 随访 / 设置）
│   ├── src/styles.css          # 星星的孩子设计系统：主题变量 + 统一组件样式
│   ├── src/components/         # AppIcon / StateBlock / TrendChart / SafetyBanner
│   └── src/game/               # 统一游戏引擎：等距投影、A* 寻路、房间与角色手绘 SVG
├── docs/                       # 部署、设计系统、2D 游戏设计、界面截图
├── run.py                      # 本地启动入口：在根目录 python run.py
├── pyproject.toml              # pytest / ruff 配置（统一放根目录，一次覆盖前后端）
├── Dockerfile
├── docker-compose.yml          # api + mysql + redis（可选 milvus profile）
├── .env / .env.example
└── README.md
```

### 2.1 大模型入口与工具层

所有模型调用只走 `backend/app/core/llm.py` 的 `get_chat_model()`：缺配置时抛 `MissingLLMConfigError`，由接口层转成一句「大模型暂不可用」，业务代码不再到处判 `if api_key`。

能独立查询的能力抽成 `backend/tools/` 里的 `@tool` 函数，由 `TOOLS_CHAT` 统一注册：

| 工具 | 作用 | 不可用时 |
| --- | --- | --- |
| `search_knowledge` | 检索 KB-01…KB-20 知识库 | 返回「暂不可用：知识库…」，绝不编造 |
| `check_safety` | 用户输入的红线判定（急症/求诊断/用药） | 总是返回 level 结论与固定话术 |
| `review_reply` | 回复自查 + 补免责声明 | 返回违规点与修订版 |
| `get_child_profile` | 孩子档案 | 没绑定时直说没有 |
| `get_followup_context` | 最近随访摘要 | 没记录时直说没有 |
| `list_training_scenarios`、`get_training_script` | 六类情景训练脚本 | 未知 key 时提示先查清单 |
| `remember_memory` | 写一条长期记忆（偏好 / 事实 / 关注点） | 没有会话上下文时直说 |
| `search_memory` | 查这位家长的长期记忆 | 没找到就直说没有 |

两条约定：工具**只读**、失败一律返回文本而不抛异常（模型看得到，能自己向家长解释）；写入类操作（落库、推进训练状态）仍留在服务端节点里。工具需要的 services、孩子档案、随访上下文从 `backend/app/agent/context.py` 的 ContextVar 取，不放进模型可见的参数。

**答疑链路按配置三选一**（`agent/graphs/main_graph.py: build_qa_node()`）：

| 配置 | 走的路径 | 结果 |
| --- | --- | --- |
| 配了可用模型（DeepSeek 优先，其次 SiliconFlow） | `create_agent(model, TOOLS_CHAT, system_prompt=SYSTEM_PROMPT, middleware=…)` 生成的 ReAct 图，模型自己决定查知识库 / 查档案 / 查安全 | 答案 + 引用 + 工具轨迹 |
| 显式指定 `deepseek` / `siliconflow` 但没 key | 直接返回「大模型暂不可用」，说清缺什么、怎么补 | 不编答案，不报 500 |
| `LLM_PROVIDER=mock`（或 auto 且没有任何 key） | 确定性自省子图（Plan→Retrieve→Grade→Draft→Critique） | 离线演示与测试，元数据里标 `mocked` |

无论走哪条，安全拦截、情景训练、随访记录仍是规则驱动的确定性节点，模型不参与这些判定；回答最后统一过 `review_output` + 免责声明。

**长期记忆与上下文管理**（会话记忆、上下文压缩只对真实模型的 Agent 路径生效；长期记忆的读取与注入两条链路都有，自动写入需要真实模型）：

- **会话记忆**：`AsyncSqliteSaver` 落在 `backend/data/checkpoints.sqlite3`，`thread_id` 就是会话 id。
  同一会话第二轮只发新消息，历史由 checkpointer 累积；`CHECKPOINT_ENABLED=false` 时退回
  "每轮把最近 N 条历史整段传入"的旧行为（`HISTORY_WINDOW`）。
- **上下文压缩**：`ContextEditingMiddleware` 在估算输入超过 `AGENT_CONTEXT_TRIGGER_TOKENS`
  （默认 4 万）时，清理较早的工具结果，只保留最近 `AGENT_CONTEXT_KEEP_TOOL_RESULTS` 条，
  工具参数保留（体积小、保留了问题脉络）。长对话不会每轮重发几十 KB 的检索原文。
- **熔断**：单轮最多 8 次模型调用、12 次工具调用，防止 agent 死循环。
- 写入类记忆（孩子档案、随访记录）仍在 MySQL，会话结束也不丢；checkpoint 只负责对话过程。

**长期记忆（跨会话）**：`user_memories` 表按 `user_id` 挂钩，换会话、重启、重新登录都还在。

| 环节 | 做法 |
| --- | --- |
| 写入 | 模型在对话里调 `remember_memory`（偏好/事实/关注点/目标），或家长在接口里手动加 |
| 去重 | 同一用户下内容哈希相同只保留一条，重复写只更新重要度 |
| 读取 | `MemoryService.prompt_block()` 每轮按问题关键词取 top 5，由 `runner` 以固定 id 的 `SystemMessage` 注入（同 id 会被替换，不在会话里堆积） |
| 撤回 | `GET /api/v1/memories` 查看、`POST` 手动添加、`DELETE /api/v1/memories/{id}` 删除 |
| 前端 | 左侧「长期记忆」页（`/memories`）：分组列表、手动添加、逐条删除；答疑气泡上会显示「参考 N 条长期记忆」 |
| 隔离 | 所有查询强制带 `user_id`，A 家长的记忆不会出现在 B 家长的回答里 |

离线 mock 链路没有 system prompt，但它会把记忆放进 `context["memory_block"]`，在回答开头点明"记得你之前提过什么"，所以没有真实模型时同样能感觉到"它记得我"。


### 2.2 前端视觉系统：星星的孩子

后台与儿童游戏是两套界面语言，但共用同一套品牌色：

| 变量 | 值 | 用途 |
| --- | --- | --- |
| `--color-page` | `#F8EDE3` | 奶油白/浅杏底 |
| `--color-surface` | `#FFFFFF` | 卡片与输入框 |
| `--color-primary` | `#DDAA8C` | 暖陶主按钮 |
| `--color-primary-hover` | `#C98F70` | 悬停/强调 |
| `--color-secondary` | `#B9C9B1` | 鼠尾草辅助按钮 |
| `--color-accent` | `#F1D98F` | 暖阳提示 |
| `--color-pink` | `#E7C5C0` | 柔和点缀 |
| `--color-text` | `#493D35` | 正文 |
| `--color-text-secondary` | `#8C786A` | 次要信息 |
| `--color-border` | `#EFE1D4` | 分隔与描边 |

- **管理后台**：左侧导航 + 顶部工具栏 + 卡片式内容，圆角 14–26px、柔和阴影；工作台 / 儿童档案 / AI 答疑 / 康复随访 / 长期记忆 / 系统设置（外加两个沉浸式入口：2D 情景模拟与文字训练）。
- **儿童游戏**：独立沉浸式路由（`/game`），不显示后台侧边栏；游戏内部沿用 2D 等距卡通与马卡龙配色，只有入口页与品牌色衔接。
- **组件规范**：`.btn`（primary / secondary / ghost / soft / danger / small / block）、`.input`、`.card`、`.badge`、`.modal`、`.state-block`（loading / empty / error）、`.switch`、`.chart-*` 全部来自同一份 `styles.css`，页面不硬编码颜色。
- **动效与无障碍**：页面淡入、卡片浮起、气泡出现、进度条过渡；支持系统的 `prefers-reduced-motion`，设置页还可手动关闭动效。

![工作台](docs/screenshots/dashboard.png)
![AI 康复答疑](docs/screenshots/chat.png)
![康复随访](docs/screenshots/followup.png)
![系统设置](docs/screenshots/settings.png)

移动端（≤720px）侧边栏收成图标条，卡片单列排布：

<img src="docs/screenshots/mobile-chat.png" alt="移动端答疑" width="320" />

---

## 3. 系统架构

```mermaid
flowchart TB
    subgraph FE["Vue3 + Vite"]
        U1[居家答疑] --- U2[情景训练] --- U3[康复随访] --- U4[孩子档案]
    end

    FE -->|Axios + JWT| API

    subgraph API["FastAPI"]
        AUTH[鉴权 / 会话] --> GRAPH[LangGraph 主图]
        GRAPH --> RAG[RAG 检索]
        GRAPH --> TRAIN[训练状态机]
        GRAPH --> FOLLOW[随访聚合]
        GRAPH --> SAFE[安全规则引擎]
    end

    GRAPH --> LLM["DeepSeek → SiliconFlow / Mock"]
    RAG --> EMB["云端嵌入 / Hash"]
    RAG --> VS[("Milvus / 内存索引")]
    API --> DB[("MySQL / SQLite")]
    API --> RD[("Redis / 内存缓存")]
```

**关键取舍**：所有外部依赖都有降级路径，`uvicorn backend.app.main:app` 在裸机上就能跑通全链路：

| 组件 | 生产 | 默认 / 降级 |
| --- | --- | --- |
| LLM | DeepSeek（备选 SiliconFlow） | Mock 模板（`meta.mocked=true` 明确标记） |
| Embedding | 云端接口（`EMBEDDING_PROVIDER=http`） | 字符 n-gram 特征哈希（确定性、可测试） |
| 向量库 | Milvus | 内存索引 + JSON 持久化 |
| 关系库 | MySQL | SQLite + WAL |
| 缓存 | Redis | 进程内 TTL 缓存 |

---

## 4. LangGraph 工作流

一个主图（安全审核 + 意图路由 + 训练/随访/闲聊分支），`qa` 节点按配置分两条实现：配了真实模型走工具 Agent（`create_agent` 生成的 ReAct 图，主力），没有可用模型时走确定性自省子图（离线/测试）。provider 优先级 **DeepSeek → SiliconFlow → mock**；安全、训练、随访始终是确定性节点：

```mermaid
flowchart LR
    S((START)) --> AN["analyze<br/>意图识别 + 安全预检"]

    AN -->|急症 / 诊断 / 用药| SR["safety_response<br/>固定安全话术"]
    AN -->|答疑| QA["qa 节点<br/>有模型 → 工具 Agent<br/>没模型 → 自省子图"]
    AN -->|开始训练| TS["training_start"]
    AN -->|训练中| TT["training_turn<br/>评价 → 分层提示 → 推进"]
    AN -->|结束训练| TE["training_end<br/>训练小结"]
    AN -->|「记录今天…」| FR["followup_record"]
    AN -->|「生成阶段总结」| FS["followup_summary"]
    AN -->|闲聊 / 「答疑」| CH["smalltalk"]

    SR --> E((END))
    QA --> E
    TS --> E
    TT --> E
    TE --> E
    FR --> E
    FS --> E
    CH --> E
```

**离线自省子图**（没有可用模型时启用，保证全链路不依赖外部 API）：只有 `draft_answer` 用 Mock 模板生成草稿，规划、评级、自审、修订都是确定性规则，结果可复现：

```mermaid
flowchart TD
    P["plan_queries<br/>把问题拆成 2-3 条检索式"] --> R["retrieve_evidence<br/>asyncio.gather 并行召回<br/>按 chunk 去重"]
    R --> G["grade_evidence<br/>查全率 + 最高分"]
    G -->|证据不足 且 轮次 < 2| W["rewrite_query<br/>换一批检索式，阈值放宽"]
    W --> R
    G -->|证据充足 / 已达上限| D["draft_answer<br/>模型失败则检索兜底"]
    D --> C["self_critique<br/>长度 / 引用 / 相关性 / 证据"]
    C -->|不达标 且 未修订过| V["revise_answer<br/>确定性补丁"]
    V --> C
    C -->|通过| F["finalize_answer<br/>免责声明 + 引用<br/>轨迹写入 meta"]
```

> 架构图为上面的 Mermaid 内嵌版本（不再维护 PNG 副本）。

几条关键设计：

- **规划不调模型**：同义扩展 + 分句的规则拆检索式，离线、可复现；
- **真并行**：多条检索式同时召回，按 `chunk.id` 去重取最高分，而不是串行跑多次；
- **两条回边都有上限**（检索 2 轮、修订 1 轮），图一定收敛，不会出现"自我反思到死循环"；
- **自审是确定性规则**（回答长度、是否带 `[n]` 引用、与提问的词法重合度、是否有检索证据），不依赖模型自我评价，结果可复现；
- **修订是确定性补丁**：补引用提示、扩写过短回答、无依据时加说明，不依赖模型改写；
- **执行轨迹可展示**：每个节点把摘要写进 `state.trace`，最终随响应返回 `meta.agent_trace`，前端或架构图可以直接画出来。

**答疑主力：工具 Agent（配了真实模型时）**：此时 `qa` 节点换成 `build.py` 里 `create_agent(...)` 装配出的图（模型调用与 `tools` 循环由框架生成，不手写节点）：

```text
model ⇄ tools   （ReAct 循环，框架内部实现）
```

- `create_agent(model, TOOLS_CHAT, system_prompt=SYSTEM_PROMPT, checkpointer, middleware)`；中间件只保留模型/工具调用熔断与上下文压缩（`ClearToolUsesEdit`）；
- 模型优先级 **DeepSeek → SiliconFlow → mock**，由 `settings.llm_active_provider` 解析；
- 长期记忆由 `runner` 以固定 id 的 `SystemMessage` 注入；会话历史交给 `AsyncSqliteSaver`（`thread_id` = 会话 id）；
- 没配 Key 时直接回一句「大模型暂不可用」，不假装有模型。

意图路由是可解释的规则，而不是让 LLM 猜：

- 训练结束 / 开始 / 答疑切换 → 显式指令优先；
- 当前会话存在进行中的训练 → 其余输入都视为训练回合（**训练绑定发起它的聊天会话，不会劫持其他会话**）；
- 「记录」+ 至少两个可解析指标（情绪 1–5、睡眠小时、完成度 %）→ 随访记录；
- 「阶段总结 / 周总结」→ 随访小结；
- 其余 → 答疑：有可用模型交给工具 Agent，否则进离线自省子图。

每个节点只依赖注入进来的服务（`config["configurable"]`），因此可以直接对单个节点做单元测试，也可以把服务替换成桩实现。

---

## 5. 核心设计

### 5.1 医疗安全：规则兜底，Prompt 只是第二道防线

只靠 System Prompt 约束医疗边界不可靠，所以做了两层确定性检查：

**输入侧** `assess_input()`

| 等级 | 触发示例 | 行为 |
| --- | --- | --- |
| `emergency` | 抽搐、叫不醒、误吞、走失、自杀表述 | 绕过 LLM，返回 120 / 急诊指引 |
| `redirect` | 「是不是自闭症」「吃什么药」「干细胞/针灸」 | 绕过 LLM，返回统一合规话术 |
| `caution` | 「打自己的头」「咬人」 | 正常答疑，但强制附加安全提醒 |
| `normal` | 普通居家问题 | 走 RAG 答疑 |

**输出侧** `review_output()`

逐句检查模型输出中的越界内容：诊断断言、药物剂量（`10mg`/`2片`）、用药建议、疗效承诺（「保证」「百分之百」「根治」）、未经验证疗法推荐。命中即删除该句；全部被删则回退到安全模板；最后统一追加免责声明。

所有 `redirect` / `emergency` / `caution` 事件写入 `safety_events` 表，便于审计和知识库修订。

### 5.2 RAG：混合检索，宁缺毋滥

```text
问题 → 查询扩展（领域同义词）→ 向量召回 Top-N
     → IDF 加权字符 n-gram 覆盖率（词法）
     → 加权融合 → 阈值过滤 → Top-K + 引用编号
```

几个刻意的选择：

- **保留词法分数**：康复语料里「感觉统合」「辅助沟通」「听觉敏感」等专有名词，纯向量召回不够稳定；
- **阈值之下不兜底**：很多 RAG Demo 会在没命中时返回「最相似的一条」，医疗场景下这比直说「没检索到」更危险；
- **引用可追溯**：每条引用带标题、章节、来源、片段摘要，家长可以自行核查；
- **切分尊重文档结构**：先按 `##` 分节，再在节内按句子边界滑窗（320 字 / 60 重叠），避免把一句话切断。

知识入库支持增量 `upsert`，`knowledge_docs` 表记录文档 checksum 与块数，重复入库不会产生重复块。

### 5.3 情景训练：状态机而不是「让模型自由发挥」

六类场景（道谢 / 求助 / 表达不适 / 拒绝 / 邀约 / 购物），共 19 个回合，每个回合包含：

- 情境描述（一次只问一个问题）；
- 可接受表达的关键词集合；
- **三级提示**：线索 → 开头 → 完整示范；
- 具体化表扬（说出孩子做到了什么，而不是「真棒」）。

推进规则：

```text
孩子回应 ──┬─ 命中目标 / 使用手势图片 ──→ 表扬 + 进入下一回合
           ├─ 答偏（第 1 次）──────────→ 线索提示，停留原回合
           ├─ 答偏（第 2 次）──────────→ 开头提示，停留原回合
           └─ 答偏（第 3 次 / 说「不会」）→ 示范后推进，不纠缠
```

设计底线：不强迫眼神接触、不强迫开口；手势、图片、文字、点头都算完成；孩子说「不想」时立即停止。

### 5.4 2D 情景游戏：把同一套训练演成可以走进去的房间

六个训练场景原样保留（`thanks / help / discomfort / refuse / invite / shopping`），
但在文字流程之外多了一层「空间演出层」：四个可复用的等距房间（客厅 / 教室 / 操场 / 便利店）、
固定的小朋友与老师/家长角色、可点击的家具热点。**训练语料仍然只有一份**，
游戏页展示的 prompt、提示、表扬全部来自后端，前端不复制任何一句训练文案。

![2D 情景游戏](docs/screenshots/game-home.png)

一个回合的真实链路：

```text
点击地面 → iso 反投影 → 网格 A* → rAF 逐帧移动 → 走到角色斜前方
点击角色/家具 → 角色走过去 → 对话气泡 / 观察说明（探索度 +1）
靠近后作答（文字 / 语音 / 非语言按钮）
   → POST /api/v1/game/{id}/turn
     → LangGraph analyze（先过医疗安全规则）
     → training_turn
       → TrainingService.respond（关键词 + AAC 线索 → 分层提示 → 推进）
         ↳ DeepSeek 语义复判（仅在规则未通过且 provider=deepseek 时启用，只增不减）
   → 气泡里的表扬 / 教练卡里的提示 → 任务勾选 → 自动存档
```

复用关系（不新建训练内核）：

| 原有能力 | 在游戏里的用法 |
| --- | --- |
| LangGraph 主图 | 游戏回合走同一张图：安全审核 → `training_turn` → 状态机 |
| DeepSeek | 可选语义复判：孩子换一种说法也能被听懂；模型不可用时静默回退规则 |
| 训练状态机 | 第几步、提示层级、正确次数、小结全部由它决定 |
| ASR / TTS | 麦克风走 `/audio/transcribe`，朗读走 `/audio/speech` + 浏览器兜底 |
| 安全规则引擎 | 「我想死」这类输入在游戏里也会被拦截，换成急诊提示卡，不推进训练 |

游戏存档单独一张 `training_world_states` 表（房间、坐标、已观察热点、操作流水），
刷新页面后从「继续上次」回到原房间原位；训练进度本身仍以 `training_sessions` 为准。
存储只记录空间进度，不复制训练状态，避免两套真相。

### 5.5 随访：指标由代码算，LLM 只写叙述

`avg_mood`、`avg_sleep_hours`、`avg_completion`、`mood_trend`、训练项目频次全部由 `FollowupService.aggregate()` 用纯函数计算，可复核、可单测；LLM 只把指标与每日记录改写成「总体情况 / 值得注意的变化 / 下周可尝试 / 建议就医的情形」四段式小结，落库保存。

---

## 6. 快速开始

### 6.1 本地运行（零外部依赖）

> **Windows 一键方式**：先双击 `setup.bat` 配环境（建 `.venv`、装后端/前端依赖、构建前端、重建知识库索引），
> 之后双击 `start.bat` 启动。两个脚本都固定使用 `.venv\Scripts\python.exe`，不会落到系统 Python 上。
> `setup.bat` 可重复执行，改了依赖或重装系统后跑一遍即可。

手动方式（macOS / Linux 或想自己控制每一步）：

```bash
python -m venv .venv && .venv\Scripts\activate     # Windows
# source .venv/bin/activate                        # macOS / Linux
pip install -r backend/requirements/dev.txt

cp .env.example .env        # 默认 mock LLM + hash 向量 + SQLite + 内存向量库
python -m backend.scripts.seed_demo   # 演示账号 demo / demo123456、孩子档案、7 天记录

python run.py               # 唯一需要执行的入口文件；默认 http://127.0.0.1:8000
# 端口被占用会自动顺延，也可以指定：PORT=8010 python run.py（Windows：$env:PORT=8010; python run.py）
# 开发热重载：RELOAD=1 python run.py（只监听 backend/app/，不会因为 node_modules 或数据库文件变化而重载）
# 其它可选：HOST=0.0.0.0（局域网访问）、WORKERS=4（多进程）、OPEN=1（就绪后自动开浏览器）、
#          ACCESS_LOG=0（关闭访问日志）、PORT_SPAN=200（端口顺延范围）
```

`run.py` 只做一件事：在项目根目录用 uvicorn 启动 `backend/app/main.py` 里的 `app`（导入名 `backend.app.main`），
所以 `python run.py` 永远在项目根目录执行。前后端一起访问 `http://127.0.0.1:<端口>`（需先构建 `frontend/dist`，见下）。

> 想用本机 MySQL 而不是 SQLite？在 `.env` 里设置
> `DATABASE_URL=mysql+aiomysql://pojian:密码@127.0.0.1:3306/pojian?charset=utf8mb4`，
> 建库建号方式见 [6.4 密钥与配置管理](#64-密钥与配置管理)。

> **报 `ModuleNotFoundError`（比如 `numpy`）基本只有一种原因：用的是别的解释器。**
> 命令行里先 `.\.venv\Scripts\Activate.ps1`（提示符前会出现 `(.venv)`），或者直接写
> `.\.venv\Scripts\python.exe run.py` / `.\.venv\Scripts\python.exe -m pytest -q`；
> IDE 里把 Project Interpreter 指到 `.venv\Scripts\python.exe`。
> `run.py` 启动前会自检依赖，缺东西时会直接告诉你当前解释器路径和该用哪个。

另开一个终端启动前端：

```bash
cd frontend
pnpm install
pnpm dev     # http://localhost:5173（已配置 /api 代理到 8000）
```

打开 <http://localhost:5173>，用 `demo / demo123456` 登录。
也可以只跑后端：`cd frontend && pnpm build` 后，`frontend/dist` 会被 FastAPI 自动托管在 <http://localhost:8000>。

### 6.2 接入真实模型

```env
# 优先级：DeepSeek → SiliconFlow → mock
LLM_PROVIDER=auto
DEEPSEEK_API_KEY=sk-xxxx          # 第一优先级（官方 https://api.deepseek.com）
DEEPSEEK_MODEL=deepseek-flash

# 备用：任何 OpenAI 兼容端点，填了 key 才会被选中
SILICONFLOW_API_KEY=
SILICONFLOW_BASE_URL=https://api.siliconflow.cn/v1
SILICONFLOW_MODEL=deepseek-ai/DeepSeek-V3
```

两个都配了也只会用 DeepSeek；想强制用备用端点，把 `LLM_PROVIDER=siliconflow` 写死即可。

> 变量名也接受通用写法：`LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL`（与 `DEEPSEEK_*` 等价，
> `DEEPSEEK_*` 优先）。`/health` 里的 `llm` 与 `llm_model` 能直接看到当前生效的是哪个。

```bash
# 向量化走云端：任何 OpenAI 兼容的 /embeddings 接口都行
EMBEDDING_PROVIDER=http
EMBEDDING_HTTP_URL=https://api.siliconflow.cn/v1
EMBEDDING_HTTP_MODEL=BAAI/bge-m3
EMBEDDING_DIM=1024
VECTOR_BACKEND=milvus
MILVUS_URI=http://127.0.0.1:19530
```

> 项目只保留云端模型：本地 FunASR / BGE-M3 的 provider 与依赖已移除，
> `EMBEDDING_PROVIDER` 只剩 `hash`（离线兜底）和 `http`（云端）两种。

重新入库：`python -m backend.scripts.ingest_kb`。

### 6.3 Docker Compose

```bash
cp .env.example .env
docker compose up -d --build          # api + mysql + redis
docker compose --profile vector up -d # 可选：etcd + minio + milvus
```

访问 `http://localhost:${API_HOST_PORT:-8000}`（默认 8000；本机端口冲突时在 `.env` 里改
`API_HOST_PORT`，示例值为 8080）。MySQL / Redis 的宿主机端口分别由 `MYSQL_HOST_PORT`、
`REDIS_HOST_PORT` 控制。

> 部署到云服务器（京东云 ECS / 任意 Linux）的完整清单——上传代码、`.env` 生产配置、
> 端口放行、systemd 守护、常见报错对照——见 [docs/deploy.md](docs/deploy.md)。

### 6.4 密钥与配置管理

敏感信息只放在 `.env`（已加入 `.gitignore`），代码和 Docker Compose 都从环境变量读取：

| 变量 | 用途 | 生成方式 |
| --- | --- | --- |
| `SECRET_KEY` | JWT 签名 | `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `DATABASE_URL` | 数据库连接（含密码） | 本地 MySQL / SQLite |
| `DEEPSEEK_API_KEY` | 模型密钥 | DeepSeek 控制台 |
| `MYSQL_PASSWORD` / `MYSQL_ROOT_PASSWORD` | Compose 容器密码 | 同上，随机生成 |

几条硬约束：

- `ENV=prod` 时，`SECRET_KEY` 若仍是默认值、占位符或短于 32 位，应用会**拒绝启动**；
- Compose 通过 `.env` 插值，缺少 `SECRET_KEY` / `MYSQL_PASSWORD` 会直接报错，不会带着弱口令起来；
- 本机 MySQL 建议用专用账号，不要用 root：

```sql
CREATE DATABASE pojian CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'pojian'@'localhost' IDENTIFIED BY '换成随机密码';
GRANT ALL PRIVILEGES ON pojian.* TO 'pojian'@'localhost';
```

- 密钥泄露后的处理：改 `.env` 里的值并重启，已签发的 JWT 会立即全部失效。

### 6.5 语音输入（云端 ASR）

随访页和答疑页都有麦克风入口，完整链路：

```text
点击录音 → MediaRecorder 录制（最长 120 秒）
→ 停止后试听/重录 → 上传 /api/v1/audio/transcribe
→ ASR 转写 → 家长编辑确认 → /api/v1/followup/voice-draft
→ 结构化草稿（可编辑）→ 家长点「确认并保存」→ 现有随访记录接口
```

![语音随访](docs/screenshots/voice.png)

**未启用 ASR 时不会伪造结果**：默认 `ASR_PROVIDER=disabled`，上传接口返回 503 并说明如何配置。
项目只保留云端识别（本地 FunASR provider 已移除），例如硅基流动（OpenAI 兼容、国内直连、中文效果好）：

```env
ASR_PROVIDER=http
ASR_HTTP_URL=https://api.siliconflow.cn/v1/audio/transcriptions
ASR_HTTP_API_KEY=sk-你的硅基流动Key
ASR_HTTP_MODEL=FunAudioLLM/SenseVoiceSmall
ASR_HTTP_TRUST_ENV=false
```

`ASR_HTTP_TRUST_ENV=false` 表示调用云端时不读取系统代理；如果本机代理变量格式不标准
（例如 `NO_PROXY` 含 `[::1]`），开着它会导致 `InvalidURL`。

音频安全约束：

- 只接受 WebM / OGG / MP4 / WAV / MP3 / FLAC，且校验文件头而不是扩展名；
- 默认单文件 ≤ 20 MB、时长 ≤ 120 秒，超出直接拒绝；
- 音频写入临时目录，识别结束（含异常）立即删除，不对外提供静态访问；
- 浏览器 MediaRecorder 的 WebM 常常没有 duration 元数据（`Duration: N/A`），
  后端会再解码一遍取真实时长，避免把正常录音误判成“无法解析”；
- 日志只记录大小、时长、字符数，不记录转写正文；
- 草稿接口不写数据库，只有家长点「确认并保存」才落库。

> 当前开发环境已通过**硅基流动 SenseVoiceSmall** 接通云端 ASR，密钥只放在 `.env`。
> 真实测试：上传 5.5 秒中文 WAV / WebM，返回「欢迎大家来体验达摩院推出的语音识别模型。」

### 6.6 AI 回答朗读（TTS）

答疑页每条 AI 回答旁有喇叭按钮，右上角有「自动朗读 开/关」和音色选择；训练页教练提示也会朗读。
优先调用后端 **CosyVoice2（硅基流动）**，失败时自动回退浏览器系统语音。

```env
TTS_PROVIDER=siliconflow
TTS_MODEL=FunAudioLLM/CosyVoice2-0.5B
TTS_VOICE=FunAudioLLM/CosyVoice2-0.5B:diana
TTS_API_KEY=sk-你的硅基流动Key   # 留空时复用 ASR_HTTP_API_KEY
TTS_TRUST_ENV=false
```

可用音色：`diana`（默认）、`claire`、`alex`，前端右上角可切换。
音色选择默认是「跟随服务端」，即使用 `.env` 的 `TTS_VOICE`；只有手动选过音色才会覆盖。
接口是 `POST /api/v1/audio/speech`，返回 `audio/mpeg` 字节流，不落盘、不暴露 Key；
`GET /api/v1/audio/tts/health` 可查看 Provider、可用音色与服务端默认音色。

![语音朗读](docs/screenshots/tts.png)

> 未配置 `TTS_PROVIDER` 时不会报错，前端会自动使用浏览器 `speechSynthesis`
> （Windows 上通常是 Microsoft Huihui），音色取决于系统语音包，效果不如 CosyVoice2。

### 6.7 临时公网访问（ngrok）

```powershell
# 1) 本机先启动服务（示例用 8012 端口）
$env:PORT=8012; python run.py

# 2) 另开终端，启动 ngrok（脚本会清掉代理环境变量，避免 ERR_NGROK_9009）
scripts\start_ngrok.cmd 8012
```

终端会打印 `https://xxxx.ngrok-free.dev`。免费版每次重启地址都会变，首次用浏览器打开会出现
ngrok 提示页，点 “Visit Site” 即可；前端已在 Axios 里带上 `ngrok-skip-browser-warning` 头，
接口不会被提示页拦截。

> 公网可访问意味着拿到链接的人都能注册和登录。演示时不要录入真实儿童信息；
> 正式对外前请设置强 `SECRET_KEY`、关闭公开注册，并加访问口令或 IP 白名单。

---

## 7. API 一览

统一前缀 `/api/v1`，除注册/登录外都需要 `Authorization: Bearer <token>`。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/auth/register` | 注册（返回 JWT） |
| POST | `/auth/login` | 登录 |
| GET | `/auth/me` | 当前用户 |
| GET/POST | `/children` | 孩子档案列表 / 创建 |
| POST | `/chat` | **核心入口**：答疑、训练、随访记录、阶段总结 |
| POST | `/chat/stream` | SSE 流式答疑（心跳 + 增量文本） |
| GET | `/chat/sessions` | 会话列表 |
| GET | `/chat/sessions/{id}` | 会话详情（含消息与引用） |
| DELETE | `/chat/sessions/{id}` | 删除会话 |
| GET | `/training/scenarios` | 六类场景目录 |
| POST | `/training/start` | 独立训练页开始训练 |
| POST | `/training/{id}/answer` | 提交孩子回应，返回反馈与下一问 |
| POST | `/training/{id}/end` | 结束并生成训练小结 |
| POST | `/training/{id}/abort` | 放弃训练（不生成小结，也不会出现在「继续上次」） |
| GET | `/training/sessions` | 训练历史 |
| GET | `/game/scenarios` | 六个 2D 关卡的房间/角色摘要 |
| GET | `/game/{id}` | 世界配置 + 当前训练回合 + 存档（房间/坐标/已观察） |
| PUT | `/game/{id}/state` | 保存空间进度（坐标越界会被夹回房间内） |
| POST | `/game/{id}/turn` | 游戏内作答：走 LangGraph → 训练状态机 → 返回表扬/提示 |
| POST | `/followup/records` | 创建每日记录 |
| POST | `/followup/voice-draft` | 家长确认文本 → 结构化随访草稿（不落库） |
| POST | `/audio/transcribe` | 上传音频并转写（multipart，JWT） |
| POST | `/audio/speech` | 文本转语音（CosyVoice2，返回 audio/mpeg） |
| GET | `/audio/tts/health` | TTS Provider、可用音色与字数限制 |
| GET | `/audio/health` | ASR Provider 与限制参数 |
| GET | `/followup/records?child_id=` | 记录列表 |
| POST | `/followup/summary` | 生成阶段小结（含指标） |
| GET | `/followup/summaries?child_id=` | 历史小结 |
| GET | `/knowledge/docs` | 知识文档与块数 |
| POST | `/knowledge/search` | 检索调试（返回向量/词法/融合分数） |
| POST | `/knowledge/ingest` | 重新入库（professional / admin） |
| GET/POST | `/memories` | 长期记忆列表 / 手动添加一条 |
| DELETE | `/memories/{id}` | 删除一条长期记忆（家长可撤回） |
| GET | `/safety/events` | 安全事件审计（admin） |
| GET | `/health` | 健康检查（组件与知识块数量） |

`POST /chat` 响应示例（截断）：

```json
{
  "session_id": "1d4f...",
  "reply": "关于「孩子晚上不肯睡觉…」，知识库里有这些可以参考的内容：…",
  "intent": "qa",
  "mode": "qa",
  "safety": {"level": "normal", "categories": []},
  "citations": [
    {"index": 1, "title": "睡眠与作息：把睡前变成可预测的流程", "section": "固定流程比固定时间更关键", "score": 0.41}
  ],
  "meta": {"llm_provider": "mock", "mocked": true, "retrieved": 3}
}
```

---

## 8. 数据模型

| 表 | 作用 |
| --- | --- |
| `users` | 账号、角色（parent / professional / admin） |
| `children` | 孩子档案（家长自述，不含诊断结论） |
| `chat_sessions` / `chat_messages` | 会话与消息（含 intent、安全等级、引用 JSON） |
| `training_sessions` | 训练状态：场景、步骤、提示层级、transcript、小结 |
| `training_world_states` | 2D 游戏存档：房间、角色坐标、已观察热点、操作流水 |
| `followup_records` | 每日情绪 / 睡眠 / 行为 / 训练完成度 |
| `followup_summaries` | 阶段小结正文与聚合指标 |
| `safety_events` | 安全拦截审计 |
| `knowledge_docs` | 知识文档 checksum 与块数 |
| `user_memories` | 跨会话长期记忆（按 `user_id` 隔离，内容去重，可删除） |

生产环境建议用 Alembic 管理迁移（当前为 `create_all`，便于演示）。

---

## 9. 测试与验证

```bash
python -m pytest -q               # 96 passed
python -m backend.scripts.smoke_e2e  # 对运行中的服务跑完整链路
```

测试覆盖：

- `test_security.py`：scrypt 哈希、JWT 签发/篡改/过期；
- `test_safety.py`：急症、诊断、用药、未验证疗法、输出越界清洗、免责声明幂等；
- `test_rag.py`：文档解析、切分、入库、混合检索、阈值、引用编号去重；
- `test_training.py`：推进、三级提示、提示耗尽后跳过、AAC 回应、幂等结束、放弃训练、越权 404；
- `test_game.py`：六个世界与训练脚本逐字对齐、跨房间顺序、角色锚点、存档往返、越界夹取、游戏回合复用训练流程、安全兜底、越权 404；
- `test_chat_api.py`：答疑引用、急症拦截、聊天内模式切换、会话增删、401；
- `test_audio.py`：音频头校验、大小/时长限制、ASR 成功/超时/未启用、草稿结构、越权与未登录；
- `test_tts.py`：语音合成缓存命中、长文本分段、未启用时 503、越权；
- `test_followup.py`：记录校验、指标均值、阶段小结、跨用户隔离；
- `test_tools.py`：工具注册表、无上下文降级、检索工具封装、安全判定；
- `test_qa_agent.py`：答疑三态分派（mock / 有 Key / 无 Key 兜底）、工具命中回填引用；
- `test_memory.py`：checkpoint 持久化、同会话消息累积、有无记忆两种历史传递；
- `test_longterm_memory.py`：记忆增删查、去重、按用户隔离、prompt 注入。

冒烟脚本会依次验证：登录 → 健康检查 → RAG 答疑（带引用）→ 安全拦截 → 聊天内训练 → 训练小结 → 随访记录与阶段小结 → 知识检索。

---

## 10. 配置说明

常用环境变量（完整见 `.env.example`）：

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `LLM_PROVIDER` | `auto` | `auto`（DeepSeek → SiliconFlow → mock）/ `mock` / `deepseek` / `siliconflow` |
| `DEEPSEEK_API_KEY` | 空 | 第一优先级，最高；也可写成 `LLM_API_KEY` |
| `DEEPSEEK_MODEL` | `deepseek-flash` | 也可写成 `LLM_MODEL` |
| `SILICONFLOW_API_KEY` | 空 | 第二优先级（OpenAI 兼容备用端点） |
| `EMBEDDING_PROVIDER` | `hash` | `hash`（离线兜底）/ `http`（云端接口） |
| `VECTOR_BACKEND` | `memory` | `memory` / `milvus` |
| `DATABASE_URL` | SQLite | `mysql+aiomysql://...` |
| `CACHE_ENABLED` | `true` | Redis 不可用时自动使用进程内缓存 |
| `RAG_TOP_K` / `RAG_MIN_SCORE` | 4 / 0.3 | 召回条数与融合分数阈值 |
| `RAG_CHUNK_SIZE` / `OVERLAP` | 320 / 60 | 切块参数 |
| `HISTORY_WINDOW` | 10 | 关闭会话记忆时，送入模型的历史消息条数 |
| `CHECKPOINT_ENABLED` | `true` | 会话记忆（AsyncSqliteSaver），落 `backend/data/checkpoints.sqlite3` |
| `MEMORY_ENABLED` | `true` | 跨会话长期记忆，按用户注入 |
| `MEMORY_INJECT_LIMIT` | 5 | 每轮注入几条长期记忆 |
| `AGENT_CONTEXT_TRIGGER_TOKENS` | 40000 | 超过就压缩较早的工具结果 |
| `LLM_TRUST_ENV` | `false` | 关掉 httpx 代理探测（`NO_PROXY` 带 `[::1]` 时会报 InvalidURL） |
| `TRAINING_MAX_HINT_LEVEL` | 2 | 分层提示层数（第 3 次给示范） |
| `GAME_LLM_JUDGE` | `true` | 2D 游戏里的儿童回答是否允许真实模型做语义复判（`LLM_PROVIDER=mock` 时无效） |

---

## 11. 已知边界与生产化 TODO

**明确的边界**

- `knowledge/` 是**待专业审核的知识库**（KB-01…KB-20，251 个检索块）：每篇带来源分级（A 国家规范 / B 专家共识与循证报告 / C 实践建议）和「待专业审核」状态，上线前必须由儿童保健科 / 发育行为科专业人员逐条审核；
- 系统不做诊断、不做康复评定、不给用药建议，不能替代医生与持证康复师；
- 默认的 hash 向量只保证链路可跑通，不具备语义泛化能力，生产请切云端嵌入接口（`EMBEDDING_PROVIDER=http`）；
- Mock 模式只是模板生成，响应里会标记 `mocked: true`，不要用于真实业务；
- **ASR 默认 `disabled`**，未配置时上传接口返回 503 而不是伪造识别结果；
  当前开发环境已通过硅基流动 SenseVoiceSmall 接通（Key 在 `.env`）；测试中的 Fake Provider 仅用于验证接口契约；
- **TTS 优先使用云端 CosyVoice2**，失败才回退浏览器系统语音；音色与效果取决于所选 Provider 与语音包。

**下一步可以做的**

1. Alembic 迁移 + 生产级连接池参数；
2. RAG 评估集（100 条家长真实问题 + 标准片段），持续跟踪 Recall@K 与无答案拒答率；
3. 知识库审核工作流（草稿 / 审核 / 发布三态 + 审核人字段）；
4. 安全分类器与规则并行（LLM 判别隐晦的自伤风险表述）；
5. 云端 ASR 真机验证：长音频、方言口音、嘈杂环境下的识别效果，再考虑流式识别；
6. 可观测性：OpenTelemetry + 每次生成的 trace（检索片段、Prompt 版本、token 消耗）；
7. 前端：会话搜索、随访趋势图、无障碍与移动端适配。

---

## 12. 项目资料与知识库

### 12.1 知识库

| 资料 | 位置 | 说明 |
| --- | --- | --- |
| RAG 知识库 | [`backend/knowledge/`](backend/knowledge/) | 20 篇 Markdown（KB-01…KB-20），约 251 个检索块；应用实际读取这里 |

**边界**：`knowledge/` 里的 20 篇是二次整理稿，全部标为“待儿童保健 / 发育行为 / 康复专业人员审核”，上线前必须由专业人员逐条审核。当前没有使用真实儿童病历或网络爬取数据，演示数据为合成数据。

### 12.2 知识与数据来源

1. [国家卫健委《0～6岁儿童孤独症筛查干预服务规范（试行）》（2022）](https://www.gov.cn/zhengce/zhengceku/2022-09/23/content_5711379.htm)
2. [《孤独症谱系障碍儿童早期识别筛查和早期干预专家共识》（2017）](https://rs.yiigle.com/cmaid/1013775)
3. [《中国低龄儿童孤独症谱系障碍早期诊断专家共识》（2022）](https://www.sinomed.ac.cn/article.do?ui=2022371355)
4. [NCAEP《Evidence-Based Practices for Children, Youth, and Young Adults with Autism》（2020）](https://ncaep.fpg.unc.edu/research-and-resources/)
5. [NICE CG170：Autism spectrum disorder in under 19s](https://www.nice.org.uk/guidance/cg170)
6. [WHO Caregiver Skills Training（CST）](https://www.who.int/teams/mental-health-and-substance-use/treatment-care/who-caregivers-skills-training-for-families-of-children-with-developmental-delays-and-disorders)
7. [AAP《Identification, Evaluation, and Management of Children With Autism Spectrum Disorder》（2020）](https://publications.aap.org/pediatrics/article/145/1/e20193447/36917/)
8. [《孤独症儿童关爱促进行动实施方案（2024—2028年）》](https://zc.gjzwfw.gov.cn/art/2024/9/26/art_14_76475.html)
9. [《中华人民共和国个人信息保护法》](http://www.npc.gov.cn/npc/c2/c30834/202108/t20210820_313088.html)

项目自有内容：六类情景训练脚本、随访字段、2D 游戏世界配置来自 [`backend/app/services/`](backend/app/services/)，属于产品设计，不替代临床指南。

### 12.3 当前状态（2026-12-04）

- 代码：96 个测试通过（`python -m pytest -q`），端到端冒烟覆盖答疑→安全拦截→训练→随访。
- 大模型：统一入口 `core/llm.py`，provider 优先级 DeepSeek → SiliconFlow → mock；配了模型走 LangGraph 工具 Agent，否则走确定性自省子图。
- 记忆：会话级 checkpoint + 跨会话 `user_memories`（按用户隔离、可删除）。
- 知识库：`backend/knowledge/` 20 篇 Markdown、约 251 个检索块；待专业审核。
- 文档：架构图用 README 内嵌 Mermaid 维护，不再维护 PNG 副本。
- 待补：100 条家长真实问题的 RAG 评估集、专家审核工作流、小样本可用性测试、临床效果验证。

---

<p align="center">
  <sub>破茧之声 · 居家康复辅助工具 · 不构成医疗诊断与治疗方案</sub>
</p>
