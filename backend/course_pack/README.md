# 课程包（实验特性）

把一本课程讲义/教材上传后，系统会生成一份**课程画像**和一套**课程知识索引**，
现有的 9 个智能体就能围绕这本教材生成学习方案，而不只是《数据结构》。

本次实现是**纯增量**的：不传 `course_id` 时，所有老接口的行为与原来完全一致。

## 前端页面

独立页面：<http://localhost:5173/course-library.html>

页面包含：登录（仅直接打开时需要）→ 上传教材（选文件或粘贴）→ 课程列表 → 画像/章节/术语/知识块预览 → 检索试跑 → 辅导试跑。
主界面登录后会写入 `sessionStorage`；从顶栏“课程库”在当前标签页打开时直接复用登录态，无需再次输入账号密码，
刷新页面或从课程库返回工作台也会恢复同一标签页的登录态（登录失效时自动回到登录页；隐私模式下回退到手动登录）。
课程库页面沿用主站的浅色背景与绿色强调色，与主页视觉保持一致。
`vite.config.js` 已配置多入口，`npm run build` 会同时产出 `dist/index.html` 与 `dist/course-library.html`。

## 支持的输入

| 格式 | 状态 |
| --- | --- |
| `.md` / `.markdown` / `.txt` | 已支持（`content` 字段） |
| `.pdf` | 已支持文字层（`content_base64` 字段），扫描件不支持 |
| `.docx` | 已支持（`content_base64` 字段） |
| `.epub` | 未支持 |

上传使用 JSON（不是 multipart），因为后端没有安装 `python-multipart`：

- 文本教材把全文放进 `content`；
- PDF/DOCX 由前端读成 base64 后放进 `content_base64`；
- 两个字段必须**二选一**，同时提供或都不提供会返回 422。

PDF 解析会优先使用书签目录（outline）生成章节标题；没有目录时，把形如
`第X章`、`Chapter N`、`2.1 xxx` 的行提升为二级标题，便于后续切块与检索。

## 接口

所有接口都需要 `Authorization: Bearer <access_token>`。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `POST` | `/api/courses` | 上传教材并生成课程包（`async_build=true` 时返回 202） |
| `GET` | `/api/courses` | 当前账号的课程列表 |
| `GET` | `/api/courses/{id}` | 课程详情（含课程画像与知识块数量） |
| `GET` | `/api/courses/{id}/status` | 轻量进度查询（status / stage / percent / error） |
| `GET` | `/api/courses/{id}/chunks` | 分页查看切块结果（调试用，只返回 200 字预览） |
| `POST` | `/api/courses/{id}/profile` | 重新生成课程画像 |
| `POST` | `/api/courses/{id}/query` | 在该课程范围内检索（验证召回质量） |
| `DELETE` | `/api/courses/{id}` | 删除课程及其知识块 |

## 异步构建与进度

默认 `async_build=false`（同步，老调用方式不变）。传 `async_build=true` 时：

1. `POST /api/courses` 立即返回 **202** 和 `{course_id, status: "processing", stage: "parsing", percent: 5}`；
2. 后台线程依次执行 `parsing(10→30，PDF 每 10 页上报一次) → chunking(35) → profiling(60) → ready(100)`；
3. 前端每 1.5 秒轮询 `/api/courses/{id}/status`，进度写入数据库，**刷新页面后仍能继续跟踪**；
4. 失败时 `status=failed`，`error` 里保留原因（例如"仅支持 .md/…"、"疑似扫描件"）。

并发上限为 2 个建包任务，超出返回 429；课程库页面会在列表里直接显示处理中的阶段与百分比。

## 使用流程

1. 登录拿到 token。
2. 上传教材：

```powershell
$body = @{
  name           = '操作系统'
  filename       = 'os.md'
  content        = (Get-Content .\os.md -Raw -Encoding utf8)
  build_profile  = $true     # false 则只生成本地画像，不调用大模型，上传瞬间完成
} | ConvertTo-Json

Invoke-RestMethod -Uri http://127.0.0.1:8001/api/courses `
  -Method Post -Headers @{ Authorization = "Bearer $token" } `
  -ContentType 'application/json; charset=utf-8' -Body $body
```

3. 验证召回：

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8001/api/courses/1/query `
  -Method Post -Headers @{ Authorization = "Bearer $token" } `
  -ContentType 'application/json; charset=utf-8' `
  -Body (@{ query = '死锁的四个必要条件'; top_k = 3 } | ConvertTo-Json)
```

4. 生成学习方案时带上 `course_id`：

```json
POST /api/agent/full-generate
{
  "student_id": "1",
  "message": "我想复习死锁和银行家算法",
  "course_id": 1
}
```

智能辅导同样支持：

```json
POST /api/agent/tutor-chat
{
  "question": "删除节点时为什么先改指针再释放内存？",
  "student_id": "1",
  "course_id": 1
}
```

带 `course_id` 时会用该课程的知识块检索、并在提示词前加课程覆盖块；
返回的 `sources` 也是该课程的章节。传入别人的课程会返回 404。

不传 `course_id` 时使用内置《数据结构》知识库，行为不变。

## 实现要点

- `parser.py`：格式校验、BOM/零宽字符清洗、超长与过短拒绝。
- `builder.py`：按 Markdown 标题切块（超长章节按段落二次切分，短标题章节保留），
  并用大模型生成课程画像；模型不可用或返回非 JSON 时自动降级为本地画像，
  同时记录 `profile_source = fallback`。
- `retrieval.py`：ASCII 词 + 中文 bigram 的 IDF 加权检索，叠加课程术语与短语加权。
  - **两阶段定位**：先按章节聚合（`最高分 + 0.15×其余`）选出重点章节，再在章节内排序；
    避免"多块但平庸"的章节压过"单块但精准"的章节。
  - **密度饱和奖励**：同一词出现多次只线性增益到 1.4 倍，防止刷词。
  - **虚词过滤**：`什么 / 怎么 / 可以 / 需要` 等 bigram 不参与打分。
  - **单节去重**：同一小节最多 `MAX_PER_SECTION` 块，避免上下文被同一页占满。
  - **覆盖度**：每条召回返回 `coverage`，响应返回 `confidence`，前端显示为百分比。
  - **同义词扩展**：内置 `删除/移除/删去`、`查找/检索/搜索`、`节点/结点` 等词表并双向扩展，
    在没有 embedding 服务时也能缓解"问法和书里不一致"。
  - **低置信度拒答**：`confidence < 0.2` 且原问题词数 ≥ 6 时清空 `sources/context`，
    返回 `low_confidence: true`，不把弱相关内容喂给模型。
  返回结构与 `backend.knowledge.retrieve_knowledge` 完全一致，因此 agent 可以无缝替换。
- `prompts.py`：**不改原提示词**，只在提示词前拼接“课程设定覆盖块”，
  声明下文出现的《数据结构》指当前课程。
- `storage.py`：新增 `courses` / `course_chunks` / `course_profiles` 三张表；
  仅给 `learning_plans` 增加一个可空的 `course_id` 列（老数据保持 NULL）。
- `jobs.py`：后台建包线程（信号量限流 2），把 `stage` / `percent` 写进 `courses`，
  前端轮询即可，不依赖长连接。
- 学习画像按课程隔离：`student_course_profile(student_id, course_id)` 保存每门课的画像，
  内置《数据结构》仍用 `student_profile`；每日任务只取**当前课程方案**下的错题与复习项，
  动画任务与编程题按课程画像的 `supports_animation` / `supports_programming` 开关。

## 已知限制

1. 扫描版 PDF（无文字层）不支持，需要 OCR；当前会明确报错，而不是返回空内容。
2. PDF 上限 15MB / 800 页，解析后文本上限 2,000,000 字符。
3. 课程画像同步生成，一本大教材可能让上传请求耗时数十秒；后续可改为后台任务
   （复用 `generation_progress.py` 的流式进度）。
4. 编程题判题仍走内置的 4 个可信题目与 C 语言沙箱；新课程需要编程题时，
   由课程画像的 `question_mix.coding` 控制题量，非白名单题目走已有的大模型评阅。
5. 主界面顶栏提供"课程库"入口和"当前课程"下拉：选中课程后，**生成方案与智能辅导都会带上
   `course_id`**，学习历史里会标注方案所属课程；未选择时仍用内置《数据结构》。
   当前课程会按标签页保存；用户没有手动选过课程时自动跟随最近方案所属课程。
   切换课程会明确提示当前打开的方案是否属于另一门课程，方案页也会显示“方案所属课程”。
   学习历史页可按课程筛选，`GET /api/student/{student_id}?course_id=0` 查看内置课程、
   `course_id=<id>` 查看某门上传课程；响应同时返回当前课程的 `course` 元数据与
   `course_profile` 教材画像。
   课程库在选文件时先检查格式和 15 MB 大小上限，超限直接给出中文提示；
   后端返回的字段长度校验错误也会转换成可操作的中文说明。
6. 检索是"词法 + 同义词表"，不是向量检索：真正的语义召回需要 embedding 服务
   （当前星火接口不支持 `/embeddings`，探测返回 404）；书外问题已按
   `confidence < 0.2` 主动拒答。
7. 后台建包线程与 API 同进程：若在构建途中重启后端，服务启动时会把遗留的
   `processing` 课程标记为失败（`fail_stale_builds`），重新上传即可。

## 测试

```powershell
python -m unittest backend.test_course_pack -v
python -m unittest discover -s backend -t . -p "test_*.py"
```
