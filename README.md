 知构学堂

  知构学堂是一个面向《数据结构》课程的个性化学习智能体系统。项目通过 Vue 3 前端、FastAPI 后端、本地 Markdown 课程知识库、SQLite 学习数据和大模型多智能体编排，为学习者生成学习画像、薄弱点诊断、个性化学习路径和配套学习资源。

系统的核心目标不是只给出一次性的 AI 回答，而是把“学习需求输入、课程知识检索、学习方案生成、练习反馈、历史沉淀、资源导出”串成一个完整闭环，便于学生持续学习，也便于后续制作智能体说明书、课程展示和项目答辩 PPT。

## 核心功能

- 用户注册、登录和 Bearer Token 身份认证。
- 从自然语言学习需求中提取学习基础、学习目标、薄弱点、时间安排和资源偏好。
- 基于 `backend/knowledge_base` 中的本地 Markdown 课程资料进行 RAG 检索。
- 通过多阶段智能体流程生成学习画像、薄弱点诊断、学习路径、讲解文档、思维导图、练习题、代码案例和拓展阅读。
- 在生成完整学习方案后执行内容审核，检查资源与学习画像、诊断结果和课程知识的匹配度。
- 支持智能辅导问答，结合学生画像、诊断结果、练习摘要、历史对话和 RAG 检索结果进行回答。
- 保存学习任务、学习画像、测试记录、错题记录、资源进度、辅导会话和生成资源。
- 根据练习结果更新学生薄弱点，并追加后续复习路径。
- 生成并下载个性化 PPT 课件和 GIF 动画演示。
- 前端支持浏览器语音输入；当浏览器不支持 Web Speech API 时可退回文字输入。

## 系统流程

```text
学生学习需求
    |
    v
学习画像智能体
    |
    v
第一轮 RAG 课程知识检索
    |
    v
薄弱点诊断智能体
    |
    v
第二轮 RAG 增强检索
    |
    v
并行生成学习资源
    |-- 学习路径
    |-- 讲解文档
    |-- 思维导图
    |-- 练习题
    |-- 代码案例
    |-- 拓展阅读
    |
    v
内容审核智能体
    |
    v
学习作战台 / 智能辅导 / 练习反馈 / 资源导出
```

完整方案生成时，后端会先调用学习画像智能体理解学生输入，再进行第一轮知识库检索；随后结合画像和课程上下文诊断薄弱点，并再次检索更聚焦的课程资料；最后并行生成多类资源，经过内容审核后返回给前端展示。

## 技术栈

| 模块 | 技术 |
| --- | --- |
| 前端 | Vue 3、Vite、原生 CSS |
| 后端 | Python、FastAPI、Uvicorn、Pydantic |
| 大模型调用 | LangChain `ChatOpenAI`（兼容 OpenAI 接口，可用纯 SDK 回退） |
| 多智能体编排 | LangGraph 1.2（StateGraph：串行阶段 + 6 路并行资源生成） |
| 知识检索 | LangChain `BaseRetriever`/`Document` 封装自研关键词 + IDF 排序 |
| Function Calling | LangGraph `ToolNode` + `ChatOpenAI.bind_tools`（智能辅导只读工具） |
| 数据存储 | SQLite |
| 知识库 | 本地 Markdown 文档、关键词检索、上下文拼接 |
| 资源生成 | python-pptx、Pillow |
| 接口认证 | 自定义会话 Token、Bearer Token |

## 项目结构

```text
study-agent/
├── README.md
├── frontend/
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   ├── vite.config.js
│   └── src/
│       ├── App.vue          # 单页应用主体：登录、工作台、结果展示、练习、辅导、资源工坊
│       ├── main.js          # Vue 应用入口
│       └── style.css        # 全局样式
└── backend/
    ├── main.py              # FastAPI 应用、接口定义、认证校验
    ├── agent.py             # 多智能体编排、RAG 调用、方案生成、智能辅导
    ├── agent_graph.py       # LangGraph 编排：画像→两轮检索→诊断→并行资源→审核
    ├── tutor_graph.py       # 智能辅导工具调用图：ToolNode + 条件边 + 轮次上限
    ├── prompts.py           # 各智能体提示词
    ├── llm.py               # 模型客户端（默认 LangChain ChatOpenAI，可用 SDK 回退）
    ├── knowledge.py         # 知识库检索入口（默认走 LangChain Retriever）
    ├── database.py          # SQLite 初始化与数据访问
    ├── auth_service.py      # 用户登录、会话 Token 生成与校验
    ├── profile_service.py   # 学习画像保存、读取与合并
    ├── resource_generator.py# PPT 与 GIF 资源生成
    ├── requirements.txt
    ├── eduagent.db          # 本地 SQLite 数据库
    ├── generated/           # 运行时生成的 PPT/GIF 文件
    ├── knowledge_base/      # 数据结构课程 Markdown 资料
    │   ├── 01_链表.md
    │   ├── 02_栈和队列.md
    │   ├── 03_二叉树.md
    │   ├── 04_排序算法.md
    │   └── example.md
    ├── knowledge_core/      # 文档加载、切分、存储、检索和上下文构造
    │   └── langchain_retriever.py  # LangChain BaseRetriever 适配层
    └── test_*.py            # 后端测试脚本
```

## 环境要求

- Python 3.10 或更高版本。
- Node.js `^20.19.0` 或 `>=22.12.0`，与当前 Vite 版本要求一致。
- 一个兼容 OpenAI Chat Completions 的大模型接口。
- Windows、macOS 或 Linux 均可运行；当前生成 PPT/GIF 的字体选择对 Windows 环境更友好。

## 快速开始

以下命令均从仓库根目录 `study-agent` 开始执行。

### 1. 安装后端依赖

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements.txt
```

macOS / Linux 可使用：

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
```

### 2. 配置大模型接口

在 `backend` 目录下创建 `.env` 文件：

```dotenv
LLM_API_KEY=your_api_key
LLM_BASE_URL=https://your-openai-compatible-endpoint/v1
LLM_MODEL_NAME=deepseek-chat
LLM_TIMEOUT_SECONDS=120
LLM_MAX_RETRIES=2
```

说明：

- `LLM_API_KEY`：大模型服务的 API Key。
- `LLM_BASE_URL`：兼容 OpenAI SDK 的接口地址。
- `LLM_MODEL_NAME`：模型名称，未设置时默认使用 `deepseek-chat`。
- `LLM_TIMEOUT_SECONDS` / `LLM_MAX_RETRIES`：单次模型请求的超时秒数与失败重试次数，默认 120 秒 / 2 次。
- 后端默认通过 LangChain `ChatOpenAI` 调用模型，接口需兼容 Chat Completions 格式；`EDUAGENT_LLM_BACKEND=sdk` 可回退为直接使用 OpenAI Python SDK。

### 3. 启动后端

```powershell
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

启动后可访问：

- 服务状态：<http://127.0.0.1:8000/>
- Swagger 接口文档：<http://127.0.0.1:8000/docs>

后端启动时会自动初始化 `backend/eduagent.db`，并加载 `backend/knowledge_base` 中的 Markdown 课程资料。

### 4. 启动前端

另开一个终端：

```powershell
cd frontend
npm install
npm run dev
```

浏览器访问：<http://localhost:5173>

前端 Vite 开发服务已在 `frontend/vite.config.js` 中配置 `/api` 代理，开发环境下会自动把 `/api` 请求转发到 `http://127.0.0.1:8000`。

## 登录与演示账号

系统支持自行注册，账号长度 3–32 位，支持文字、数字、下划线、点和短横线；新密码长度 8–128 位，保留首尾空格但不能全为空白。

启动时自动把已有明文密码迁移为 PBKDF2-HMAC-SHA256 哈希（随机盐，600000 次迭代），原有账号和密码仍可登录。重复启动不会重复哈希。退出登录会撤销当前会话；修改密码会撤销该账号全部会话。

默认不创建固定密码账号。仅本地演示需要时，可在 `backend/.env` 设置 `EDUAGENT_DEMO_MODE=1`，重启后生成 `student1` 至 `student9`，密码分别为 `111111` 至 `999999`。关闭演示模式不会删除已有账号。

同一账号连续 10 次失败尝试、或同一来源 15 分钟内 60 次登录尝试后，会暂时限制登录。成功登录会清除该账号的失败计数。前端不再提供自动注册固定密码账号的快捷入口。

## 使用流程

1. 注册或登录账号。
2. 在学习工作台输入学习情况，例如当前基础、正在学习的章节、薄弱点、目标、学习周期和资源偏好。
3. 点击生成个性化学习方案，等待系统完成画像解析、知识库检索、薄弱点诊断、资源生成和内容审核。
4. 在结果页查看学习画像、薄弱点诊断、学习路径、课程资料来源和多类型学习资源。
5. 完成系统生成的练习题，提交后系统会保存测验记录和单题答题记录。
6. 系统根据错题和得分更新学习画像中的薄弱点，并生成后续复习建议。
7. 在智能辅导中继续提问，系统会结合当前画像、诊断结果、练习摘要和 RAG 检索上下文回答。
8. 在资源工坊生成或下载 PPT、GIF 动画和 Markdown 资源包。
9. 在学习历史中查看已保存的方案、测试、错题、资源进度、会话和生成资源。

完整方案会自动保存画像、诊断、路径、题库、讲解、导图、代码、拓展阅读、知识来源和审核结果。重新登录后自动恢复最近生成的完整方案；也可在“学习历史 → 完整学习方案”中打开任意历史方案。资源完成进度和新生成的 PPT/GIF 按方案关联。

历史方案保留生成时的内容，练习后的复习建议单独保存，不会替换完整方案。旧版仅保存路径文字的记录仍可查看，但未入库的资源无法恢复；重新生成一次即可启用完整恢复。打开方案会重置本轮未提交的作答，已提交的测验记录仍在学习历史中。

## 前端功能模块

前端是一个 Vue 单页应用，主要包含以下页面或区域：

- 登录 / 注册页：完成账号创建、登录。
- 学习工作台：输入学习需求，选择学习周期和资源偏好，触发完整学习方案生成。
- 生成进度页：展示多智能体流程的执行阶段和进度状态。
- 结果总览：展示学习画像摘要、薄弱点数量、知识来源数量和学习路径概览。
- 学习路径与资源页：展示讲解文档、思维导图、练习题、代码案例、拓展阅读等资源。
- 练习与反馈：支持选择题等可自动判分题型，保存测验和错题，并触发学习反思。
- 智能辅导：围绕数据结构问题进行追问，并保存对话历史。
- 资源工坊：生成 PPT、GIF 动画，导出 Markdown 资源包和题库 JSON。
- 学习历史：读取当前账号的画像、任务、测验、错题、进度、会话和生成资源。

## 后端智能体设计

后端的核心编排位于 `backend/agent.py`，主要包含两个入口：

- `run_full_agent(user_input)`：生成完整学习方案。
- `run_tutor_agent(...)`：生成智能辅导回答。

完整学习方案包含以下阶段：

1. 学习画像生成：分析学生自然语言输入，提取基础、目标、偏好等字段。
2. 第一轮 RAG 检索：根据原始需求和画像从本地课程知识库中检索相关内容。
3. 薄弱点诊断：结合画像和课程上下文判断学习问题与优先级。
4. 第二轮 RAG 检索：围绕薄弱点重新检索，得到更聚焦的上下文。
5. 并行资源生成：使用线程池并行生成学习路径、讲解文档、思维导图、练习题、代码案例和拓展阅读。
6. 内容审核：检查生成结果是否与画像、诊断和课程资料一致。
7. 持久化：保存学习画像和学习任务，前端后续可保存测验、错题、进度和会话。

上述流程由 `backend/agent_graph.py` 的 LangGraph `StateGraph` 编排：

```text
START → profile → rag1 → diagnosis → rag2 ─┬─ plan ────┐
                                           ├─ doc ─────┤
                                           ├─ mindmap ─┼→ verify → END
                                           ├─ quiz ────┤
                                           ├─ code ────┤
                                           └─ reading ─┘
```

- 画像、诊断、审核与两轮检索是串行节点；六个资源节点在同一 superstep 并行执行，全部完成后才进入审核。
- 节点内部仍调用 `backend/agent.py` 中的提示词、检索和 `call_llm`，因此进度事件（`on_progress(key, 'running'|'done'|'failed')`）、返回结构和测试替换点保持不变；`main.py`、前端和既有测试无需改动。
- 默认使用 LangGraph 编排；设置环境变量 `EDUAGENT_ORCHESTRATOR=legacy` 可回退到 `run_full_agent_legacy` 的旧顺序实现，二者入参和返回值完全一致。
- 模型层与检索层也已接入 LangChain，接入范围见下方“LangChain 接入范围”。

### LangChain 接入范围

- 模型层：`backend/llm.py` 默认使用 `langchain-openai` 的 `ChatOpenAI`，保留 `base_url` 兼容任意 OpenAI 协议服务，并新增 `LLM_TIMEOUT_SECONDS`（默认 120 秒）与 `LLM_MAX_RETRIES`（默认 2 次）；`EDUAGENT_LLM_BACKEND=sdk` 可回退原来的 OpenAI Python SDK 实现。
- 检索层：`backend/knowledge_core/langchain_retriever.py` 把内置知识库检索封装为 LangChain `BaseRetriever`，返回带 `chunk_id`/`score`/`matched_keywords` 元数据的 `Document`；排序仍复用 `retriever.py`，上下文仍由 `context.py` 构造，因此 `/api/rag/query` 的返回结构与之前完全一致。`EDUAGENT_RETRIEVER_BACKEND=legacy` 可回退。
- 编排层：`backend/agent_graph.py` 使用 `StateGraph`，见上一节。
- 未使用：`AgentExecutor`、LCEL 链、向量数据库与 Embedding；上传教材的课程包检索仍为自研两阶段排序（按章节聚合 + 多样化选取），未被包成 LangChain Retriever。

### 智能辅导的 Function Calling

智能辅导默认让模型自主决定是否调用只读工具，不再每次都预先检索：

```text
START → chatbot ─┬─(需要课程依据/成绩)─→ tools ─→ chatbot ─┐
                 ├─(轮次用尽)──────────→ summarize → END  │
                 └─(可直接回答)────────→ END              │
                        ↑                                 │
                        └─────────────────────────────────┘
```

- 工具：`search_course_notes(topic)`（复用内置知识库或当前课程包检索）、`lookup_quiz_record()`（只查询当前登录学生最近三次成绩，无需参数）。
- 工具是请求级闭包，学生/课程归属由后端绑定，模型无法访问其他账号；参数用 Pydantic 校验（实测模型会乱填参数）。
- 最多 2 轮工具调用；超过上限时进入 `summarize` 节点，要求模型基于已有信息直接作答。每次工具结果截断到 4000 字符。
- 工具异常会作为 `ToolMessage` 返回给模型，不会让整次请求 500；模型不调用工具时直接回答。
- 响应新增 `tool_trace`（工具名、参数、耗时、是否成功），随对话保存并在前端显示为"已检索课程资料 / 已查询练习记录"标签。
- 回退：`EDUAGENT_TUTOR_TOOLS=0` 或 `EDUAGENT_LLM_BACKEND=sdk` 时走原来的固定检索流程 `run_tutor_agent_legacy`。
- 兼容性说明：讯飞星火兼容接口不返回 `finish_reason`，因此代码只检查 `message.tool_calls`；对象形式的强制 `tool_choice` 不可靠，使用 `auto`/`required`。

智能辅导会根据学生问题构建检索 query，并综合画像、诊断、练习摘要、历史对话和课程知识上下文生成回答，同时返回来源片段、相关知识点和下一步建议。

## 知识库维护

课程资料位于：

```text
backend/knowledge_base/
```

当前包含链表、栈和队列、二叉树、排序算法等 Markdown 文档。新增或修改知识库文档后，重启后端即可重新加载、切分和初始化检索索引。

建议维护规范：

- 每个知识点使用独立 Markdown 文件或清晰标题分区。
- 保留概念、操作步骤、复杂度、典型代码、易错点和练习建议。
- 文件名尽量体现章节顺序和主题，例如 `05_图.md`。
- 面向 RAG 检索的内容应表达明确，避免只放图片或过短标题。

## 数据存储

SQLite 数据库文件位于：

```text
backend/eduagent.db
```

主要数据表包括：

| 表 | 说明 |
| --- | --- |
| `users` | 用户账号、密码、昵称和角色 |
| `auth_sessions` | 登录会话 Token 哈希和过期时间 |
| `student_profile` | 学生学习画像 JSON |
| `learning_tasks` | AI 生成的学习任务和后续复习任务 |
| `tutor_conversations` | 智能辅导会话 |
| `tutor_messages` | 智能辅导消息记录 |
| `quiz_attempts` | 测验提交记录 |
| `quiz_answers` | 单题作答、参考答案和正误 |
| `resource_progress` | 学习资源完成度 |
| `generated_resources` | PPT/GIF 等生成资源的文件记录 |

运行过程中数据库会持续变化。提交代码前请确认是否需要保留本地测试数据。

## 生成文件

运行时生成的资源位于：

```text
backend/generated/
```

当前支持：

- PPT：由 `python-pptx` 生成，适合课堂讲解或答辩展示。
- GIF 动画：由 `Pillow` 生成，用于展示数据结构过程动画。
- Markdown 资源包：由前端根据生成结果打包下载。
- 题库 JSON：由前端根据生成练习题导出。

资源下载接口会校验当前登录用户，只允许访问属于自己账号的生成文件。

## 主要接口

| 方法 | 路径 | 说明 | 认证 |
| --- | --- | --- | --- |
| `GET` | `/` | 后端服务状态 | 否 |
| `POST` | `/api/register` | 注册账号 | 否 |
| `POST` | `/api/login` | 登录并获取访问 Token | 否 |
| `POST` | `/api/rag/query` | 检索课程知识库 | 否 |
| `POST` | `/api/agent/full-generate` | 生成完整个性化学习方案 | 是 |
| `POST` | `/api/agent/tutor-chat` | 智能辅导问答（模型可调用只读工具，响应含 `tool_trace`） | 是 |
| `GET` | `/api/student/{student_id}` | 获取当前账号画像、任务、历史、资源等聚合数据（可选 `course_id` 按课程筛选） | 是 |
| `POST` | `/api/quiz/submit` | 后端判分并原子保存成绩、答案、画像和复习建议 | 是 |
| `POST` | `/api/quiz/answer` | 已停用，返回 410 | 是 |
| `GET` | `/api/quiz/history/{student_id}` | 查询测验历史 | 是 |
| `GET` | `/api/quiz/wrong/{student_id}` | 查询错题记录 | 是 |
| `POST` | `/api/learning/reflect` | 已合并到练习提交，返回 410 | 是 |
| `GET` | `/api/progress/{student_id}` | 查询资源学习进度 | 是 |
| `POST` | `/api/progress` | 保存资源学习进度 | 是 |
| `POST` | `/api/tutor/create` | 创建辅导会话 | 是 |
| `POST` | `/api/tutor/message` | 保存辅导消息 | 是 |
| `GET` | `/api/tutor/history/{conversation_id}` | 查询辅导会话消息 | 是 |
| `POST` | `/api/resources/ppt` | 生成 PPT 课件 | 是 |
| `POST` | `/api/resources/animation` | 生成 GIF 动画 | 是 |
| `GET` | `/api/resources/download/{resource_id}` | 下载生成资源 | 是 |

除注册、登录、服务状态和独立 RAG 检索外，业务接口都需要携带登录返回的 Bearer Token：

```http
Authorization: Bearer <access_token>
```

完整请求参数和响应结构以启动后的 Swagger 文档为准：<http://127.0.0.1:8000/docs>

## 常用命令

后端：

```powershell
python -m pip install -r backend\requirements.txt
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
python backend\database.py
```

前端：

```powershell
cd frontend
npm install
npm run dev
npm run build
npm run preview
```

测试：

```powershell
python -m unittest discover -s backend -t . -p "test_*.py"
cd frontend
npm test
```

测试使用临时数据库和模拟模型响应，不会覆盖本地学习数据或消耗模型额度。测试依赖包括 `httpx`（FastAPI TestClient）。

练习提交只接受 `plan_id`、UUID 格式的 `submission_id` 和 `answers`（每项为从 0 开始的 `question_index` 与 `answer`）。标准答案从已保存方案中读取，客户端分数不被接受。成绩、逐题记录、画像和复习建议在同一事务提交；失败全部回滚，同一提交编号重试不会重复计分。编程题、歧义答案和不支持的主观题标记待人工核验，不纳入自动评分。失败后前端保留原答案与提交编号，可直接重试。

## 注意事项

- 完整方案生成会连续调用多次大模型接口，并且会并行生成部分学习资源，耗时和费用取决于所配置的模型服务。
- 默认依赖 LangGraph 1.2 与 langchain-openai 1.4.3（固定 openai 2.x，避免被升级到 3.x）；可用 `EDUAGENT_ORCHESTRATOR=legacy`、`EDUAGENT_LLM_BACKEND=sdk`、`EDUAGENT_RETRIEVER_BACKEND=legacy`、`EDUAGENT_TUTOR_TOOLS=0` 分别回退编排、模型、检索和辅导工具调用。
- `.env` 中的 API Key 不应提交到版本库。
- 密码已使用带盐哈希；默认 CORS 允许本地 5173 端口。其他前端地址通过 `EDUAGENT_ALLOWED_ORIGINS` 配置（逗号分隔），公网部署还需 HTTPS。
- 浏览器语音输入依赖 Web Speech API，实际可用性取决于浏览器和运行环境。
- Vite 的 `/api` 代理只面向开发环境；生产部署时需要在反向代理或静态站点服务中配置 `/api` 转发。
- PPT 和 GIF 生成可能受本机字体影响；代码会尽量使用系统中文字体，缺失时可能退回默认字体。
- `backend/eduagent.db` 和 `backend/generated/` 都属于运行期数据，演示或提交前请确认是否需要清理或保留。

## 适合 PPT 展示的项目亮点

- 面向具体课程场景：聚焦《数据结构》，不是泛泛的聊天机器人。
- RAG 增强：优先利用本地课程资料，回答和资源生成更贴合教学内容。
- 多智能体编排：画像、检索、诊断、规划、资源生成、审核各司其职。
- 学习闭环：从生成方案到练习反馈，再到画像更新和后续路径推荐。
- 可沉淀数据：账号、画像、任务、错题、会话和资源进度都可持续保存。
- 可导出资源：支持 PPT、GIF、Markdown 资源包和题库 JSON，便于课堂汇报和复习。

## 后续可扩展方向

- 增加更多数据结构章节，如图、哈希表、堆、并查集和查找算法。
- 引入向量数据库或嵌入模型，提升 RAG 检索的语义匹配能力。
- 增加教师端，用于查看班级学习画像、共性薄弱点和资源使用情况。
- 接入更完整的自动判题能力，支持代码题运行、单元测试和复杂评分。
- 增加会话刷新、权限分级和审计日志。
- 支持多课程知识库，让系统从“数据结构智能体”扩展为通用课程学习智能体平台。


### 实际生成进度与交互教学动画

- 生成方案时，前端通过 `Accept: application/x-ndjson` 接收真实任务事件；未指定该请求头的客户端仍收到完整 JSON。12 个步骤包含两次检索、六类并行资源、审核和保存，完成比例按步骤数量计算，不预测剩余时间。
- 仅在完整方案保存成功后返回最终结果；失败显示所在阶段。连接断开后后台仍可能继续保存，先在学习历史检查，避免立即重复生成。每个后端进程最多同时接收两个流式生成任务，超出返回 429；任务暂不支持重启续跑。
- 进入“资源工坊 → 数据结构动画 → 查看内容”，使用播放、暂停、上/下一步、拖动进度和 0.5×/1×/2× 速度。可切换链表插入、链表删除、前序/中序/后序遍历、冒泡排序。
- 动画使用固定的小规模教学示例，显示指针变化、调用栈、输出序列及当前伪代码行。交互播放器与 GIF 导出使用同一份算法步骤；已有 GIF 文件保持原内容。
- `POST /api/resources/animation/trace` 返回教学步骤；`POST /api/resources/animation` 生成 GIF。两者均鉴权并检查方案归属；可选 `topic` 为 `list-insert`、`list-delete`、`tree-preorder`、`tree-inorder`、`tree-postorder`、`bubble-sort`。
- 回归检查：`python -m unittest discover -s backend -t . -p "test_*.py" -q`；前端目录执行 `npm test` 和 `npm run build`。测试使用临时数据库和模拟模型，不消耗模型额度。


### 学习画像迭代

学习画像使用当前账号历次已保存的逐题判分记录，按具体知识点展示最近答对题数、累计题次、复习重点和最近八次更新时间线。只比较同一方案的最近两次可自动判分结果，不把不同题库的正确率直接解释为能力变化。人工核验题不计自动分数，也不会清除已有薄弱证据；小样本和同题重做均有提示。旧记录缺少逐题明细时不估算分数。

画像由持久化作答记录重建，无需额外数据库迁移；重复提交同一编号不会增加更新次数。重新登录可恢复，切换历史方案仍展示当前账号的整体画像。`GET /api/student/{student_id}` 增加 `profile_evolution` 字段，沿用账号归属校验。


### 学习历史按课程筛选

- `GET /api/student/{student_id}` 新增可选查询参数 `course_id`：省略时返回全部课程（兼容旧行为），`0` 表示内置《数据结构》，正整数表示当前账号上传的课程（不存在或不属于自己返回 404）。
- 响应新增 `course_id`、`course`（当前课程名称、来源与知识块数）、`course_profile`（当前课程的教材画像：章节、术语、题型配比等）和 `history_courses`（按方案统计的课程筛选项）。
- 方案、测验、错题、资源进度、待核实题目、复习项和生成资源都带 `course_id`，前端据此按课程过滤；辅导会话不绑定课程，始终返回全部会话。
- 未传 `course_id` 时，`profile` 返回最近方案所属课程的学习画像；传 `course_id` 时返回该课程的独立画像。练习判分写入方案所属课程的 `student_course_profile`，不再污染内置课程或其它课程。
- 学习历史页提供“课程筛选”下拉和当前课程画像摘要；筛选只影响列表展示与计数，不改变今日任务和正在进行的练习。
- 顶栏“当前课程”按标签页保存；用户没有手动选择时跟随最近方案所属课程。切换课程会提示当前打开方案是否属于另一门课程，方案页同时显示“方案所属课程”，避免跨课程误用。
- 课程库选文件时会先检查格式与 15 MB 大小上限，超限直接显示中文提示；后端字段长度校验错误也会转换成可操作的中文说明。


### 作答恢复、专项训练与每日学习

- 原题与专项练习的未提交草稿按账号及方案/练习编号保存在当前浏览器的 localStorage。刷新或重新登录同一账号可继续；清理浏览器数据会清除草稿，未提交草稿不跨设备同步。已提交的判分结果保存在服务器，打开对应方案时恢复；“重新练习”新建空白草稿，保留历史成绩。
- 学习作战台总览新增“今日学习任务”和“错题专项训练”。错因由学生选择。链表插入/删除、二叉树遍历、冒泡排序的变式使用明确规则生成，并校验选项与答案；其他知识点标为原题复练。讲解来自原方案保存的解析，不宣称已人工审核。
- 专项练习由后端读取题目并原子判分，使用同一个提交编号重试不会重复保存。原题与专项练习分开记录；不同题目集合不直接计算前后提升幅度。专项练习记录入口支持继续未完成作答和查看历史判分。
- 今日任务按北京时间日期保存，提供具体入口和预计时长。自动确认题库提交、专项提交和动画预测；讲解复盘由学生确认。点击“按最新表现重新安排”会重建当日任务清单，但不会删除作答历史。“明天再复习”安排到北京时间次日零点。
- 动画在指针修改、首次节点访问或比较交换前暂停提问。播放和向前拖动都遵守预测停点；可以跳过，跳过不记录作答。预测由后端判分、单独保存，不计入正式题库成绩。
- 新增表：practice_sessions、daily_learning、animation_predictions；quiz_attempts 新增 nullable practice_id。启动时自动执行可重复的增量迁移，保留原有记录。
- 接口：GET /api/learning/hub；POST /api/practice/start；POST /api/practice/{id}/defer；POST /api/learning/today/rebuild；POST /api/learning/today/explanation；POST /api/animation/predict。均需登录且按当前账号隔离；专项练习复用 /api/quiz/submit 并传 practice_id。

### 题目反馈与分层提示

- 题库、原题复盘和专项练习提供“思路提示 → 关键步骤 → 完整解析”。前两层使用知识点规则提示，不调用模型；完整解析使用已保存的参考答案与解析，在提交后逐层展开。此限制用于练习界面引导，不是防作弊隔离。
- “题目有疑问”支持选择问题类型、填写说明、更新和撤回。反馈持久化到当前账号，标记待核实不表示已确认答案错误，也不会自动修改题目、通知教师或完成审核。
- 学习作战台总览提供可折叠的“待核实题目”入口，集中查看反馈说明、返回所属方案题库或专项练习，以及撤回反馈；撤回后同步刷新统计和题目状态。没有待核实记录时隐藏该入口。
- 待核实题目从有效评分、画像和新增原题专项训练入口中排除，保留原始作答快照；撤回后重新纳入统计。历史原始错题记录仍保留。原题与专项题的反馈分别生效。
- 新增 question_feedback 表，启动时增量创建；POST /api/questions/feedback 检查登录、方案及专项练习归属。待核实记录随学习历史和学习中心返回。

### 真实进度与辅导会话恢复

- 今日专项任务只接受任务建立之后的新提交，读取任务时会修复旧版本保存的误完成状态。作答是否正确与任务是否完成分别统计；重新安排会建立新的提交基线。
- 顶部进度和今日任务共享服务器记录；知识网络按与画像相同的已保存有效作答计算最近正确率，显示答对题数，没有证据时显示待评估。初始引导与实际今日任务分开展示。
- 连接指示每 30 秒检查 `/api/health`，8 秒超时，可点击重试。它只代表后端连接，不检查模型额度；模型请求失败会在辅导消息中明确显示。
- 辅导支持新建对话、选择历史会话和从学习历史继续提问。刷新学习记录不会替换正在进行的对话；新保存的回答可恢复来源标签。
- 辅导提问带 `request_id`；重试沿用原始完整请求。同一编号返回已保存的结果，问题与回答在模型成功后一起提交，失败不留下孤立提问。模型运行期间不占用数据库写事务。
- 未完成提问按账号暂存在当前浏览器，可以重新登录后继续重试；清理浏览器数据会移除此重试信息。已完成会话保存在服务器。前端等待超过 120 秒提供重试，后台可能仍在处理，同一请求正在处理时会提示稍后重试。
- 新增 `tutor_requests` 表和 `tutor_messages.metadata_json` 字段，增量迁移保留旧对话。旧客户端不传 `request_id` 时仍可调用，但不具备跨请求去重能力。

### 按错因训练与间隔复习

- 支持的单链表插入/删除、二叉树前中后序遍历和升序冒泡排序，按学生选择的错因生成不同训练：“概念不清”做概念辨析，“代码看不懂”做代码追踪，“粗心”做边界检查。题目附训练步骤和两层具体提示；不支持的题型保留原题复练。已开始的练习保持原题和错因，完成后可以另选错因开始下一次。
- 专项练习首次自动判对后安排北京时间次日复习。到期、未打开提示且答对，后续间隔依次为 3、7、14 天，此后每隔 14 天；答错或复习时查看提示后答对，重新安排到次日并重置连续次数。普通专项重复答对和提前练习不会提升间隔复习阶段。该排期是产品规则，不代表已测出长期记忆水平。
- 作战台“间隔复习”列表展示到期时间和连续通过次数，到期项自动加入今日任务。学习画像保留雷达图，并增加间隔复习证据；查看提示后的作答明确标注。今日专项与间隔复习分别确认完成，提交重试不重复记分。
- 原题待核实时暂停其复习；专项题反馈仅排除对应记录。撤回反馈后按有效历史重新计算排期。排期已更新的旧练习不能继续提交，已完成记录仍可查看；间隔复习保留在到期列表，完成后才安排下一次。
- `practice_sessions` 增量增加 `purpose`、`review_due_at` 和 `hint_level`。新增 `POST /api/reviews/start`、`POST /api/practice/{id}/hint`；复习沿用原子提交接口，提交前由服务端再次核对归属、反馈状态和当前到期排期。界面打开提示成功记录后才展示，提交后查看解析不修改此次提示使用情况。

### C 语言编程练习

- 左侧“编程练习”可直接使用 4 道课程题：单链表插入、单链表删除、二叉树后序遍历、冒泡排序；有完整方案时也列出该方案中的编程题。旧题未保存代码框架或示例时按原内容展示，新生成编程题要求返回函数接口、框架、实现要求、调用示例和检查清单。
- 编辑区支持行号、选中多行后 Tab 整块缩进、Shift + Tab 取消缩进与换行缩进，保留选区和滚动位置；按 Esc 后 Tab 可离开编辑区。保存中、等待确认、已保存分别显示，暂时不能编辑不会被误标成已保存。草稿按账号和题目保存在当前浏览器，提交后的原始代码保存在服务器。替换已有草稿为框架需要确认；查看历史不会覆盖正在编辑的草稿。题库里的编程题也使用代码编辑区，可带入编程区单独保存。
- 提交、AI 评阅、真实运行是独立步骤。提交成功后可以展开参考实现；点击“请求 AI 代码评阅”才会调用已有模型服务，点击“运行已保存代码”才在本地 WebAssembly 中编译运行课程题。AI 意见不是运行测试结果，编程活动暂不计入题库自动判分或学习画像雷达图。AI 失败时保留已提交代码，可重试；已成功保存的评阅直接恢复。
- 编程页按当前题目每次加载 10 条历史，显示稳定的版本编号，可继续加载全部旧版本。展开“对比两版代码”可选择已加载版本，查看新增、移除的行和行号；大段差异限制计算量，避免阻塞编辑。翻页、对比、刷新都保留当前草稿。题目内容随提交保存快照；代码保留原始换行、缩进，限 10000 字符。同一提交编号重试不会重复保存，改变代码需新建一版草稿。账号切换、切题或离开页面后，迟到的响应不会写入新页面。
- 今日任务增加一道编程练习，优先衔接相关薄弱点，其次选择方案编程题，再按日期轮换内置题。任务安排后，同一账号为指定题目成功保存新代码才算完成；查看旧代码、评阅旧提交、重复重试均不算新完成。可由“再看一次”打开完成该任务时保存的版本。既有每日进度保留，重新安排或跨日后需要新的提交；完成编程任务不等于代码正确或已掌握知识点，不改变自动判分与雷达图证据。
- 新增 `programming_attempts` 表及按账号、题目、记录编号的历史索引，启动时增量创建。接口均需登录：`GET /api/programming/questions?plan_id=...`、`GET /api/programming/attempts?question_id=...&page_size=10&before_id=...`、`GET /api/programming/attempts/{id}`、`POST /api/programming/submit`、`POST /api/programming/attempts/{id}/review`。历史分页返回 `attempts`、`total`、`has_more`、`next_before_id`；省略 `question_id` 的旧接口仍返回账号最近 50 条。方案题与历史记录检查当前账号归属；原题待核实时暂停新提交及评阅，原作答保留。

### 结构化评阅、分阶段训练与真实运行

- 新 AI 评阅展示“问题位置、实际代码片段、原因、修改提示、待验证用例”，并给出下一步。行号在服务端按提交代码校验，代码片段不采用模型编造的文本。再次修改并提交同一道题后，评阅会对照较早的结构化评阅，逐项显示“AI 认为已调整／仍需修改／待核查”。这些是静态意见，真实运行证据单独显示。旧 Markdown 评阅保持可读；模型未返回有效结构化 JSON 时保留原文，不伪造问题清单。
- 四个知识点各有“补全代码 → 找错改错 → 独立实现”三个阶段，共 12 题。原 4 道题和历史 ID 保留；新增 8 题复用明确的 C 函数接口和边界要求。阶段之间可以自由切换，草稿、提交次数与历史分别保存。新进入默认从补全代码开始，已有方案或今日任务入口仍打开指定题目；已有提交优先恢复，不用初始框架覆盖。
- 课程题每个知识点提供 10 个服务端维护的真实用例，涵盖空指针、边界位置、头尾节点、申请失败、释放目标节点、遍历顺序、重复与负数等。编译失败显示虚拟文件 `student.c` 的行号；通过编译后展示各例实际输出、标准错误、预期结果、运行异常或超时。通过有限用例不证明所有输入、渐近复杂度或知识点完全掌握。AI 生成的方案题未建立可信的函数接口与测试集时，只提供保存和静态评阅。
- 运行针对服务器已保存版本，前端不能提交分数、测试期望或运行指令。同一账号、版本和测试集版本复用已保存结果，刷新或重试不产生重复运行记录；改动代码后应保存新版本再运行。新增 `programming_runs` 表及 `programming_attempts.review_json` 列，均增量迁移。
- 新接口均需登录：`GET /api/programming/runner-status`、`GET /api/programming/attempts/{id}/run`、`POST /api/programming/attempts/{id}/run`。运行结果校验当前账号归属，编译期间不持有数据库写锁。

隔离工具链使用固定版本的 [binji/wasm-clang](https://github.com/binji/wasm-clang/tree/648c4a89997a351eef75cdaec3ef5b89d4937dec)（Clang/LLD 8，C11，WASI wasm32），代码与对应许可证保留在 `backend/wasm_toolchain/vendor`。编译器本身和学生程序都运行在 WebAssembly 中，只接触内存文件系统，未接入宿主文件、网络或应用环境变量；学生代码不会当作 JavaScript、Shell 或本地机器码执行。每次运行前验证下载文件哈希；编译最长 30 秒，每例最长 2 秒，整体子进程最长 60 秒；单后端进程最多同时运行一份代码。学生程序和运行时内存文件系统各限 64 MiB，编译阶段每块 WebAssembly 内存限 512 MiB，输出限 16 KiB。工作线程结束后才继续下一例。

当前本机已配置完成。换电脑拉取项目时，需要 Node.js 及一次性下载工具链（运行请求本身不联网下载）：

```powershell
python backend/wasm_toolchain/setup.py
```

安装器固定 Git 提交、检查文件大小与 Git 对象哈希，并生成 SHA-256 清单；大体积二进制放在被 Git 忽略的 `.runtime` 目录。工具链缺失时页面保留已保存代码和旧结果，并显示环境未就绪。真实隔离回归测试 `backend.test_programming_sandbox` 在工具链就绪时运行，否则明确跳过；正常全套回归仍不消耗模型额度。
