<template>
  <section v-if="!isAuthenticated" class="login-page">
    <div class="login-bg login-bg-one"></div>
    <div class="login-bg login-bg-two"></div>

    <article class="login-card" :class="{ 'register-card': authMode === 'register' }">
      <div class="login-brand">
        <span class="brand-mark">知</span>
        <div>
          <strong>知构学堂</strong>
          <small>个性化学习智能体</small>
        </div>
      </div>

      <div class="login-copy">
        <p class="section-kicker"></p>
        <h1>{{ authMode === 'login' ? '回到你的学习空间' : '创建你的学习账号' }}</h1>
        <p v-if="authMode === 'login'">
          每一次理解都值得被温柔记录。登录后继续你的学习路径，让知识一点点生长成清晰的脉络。
        </p>
        <p v-else>建立属于你的学习档案，让学习画像、个性化方案和成长记录持续保存在同一个账号中。</p>
      </div>

      <form v-if="authMode === 'login'" class="login-form" @submit.prevent="login">
        <label>
          <span>账号</span>
          <input v-model.trim="loginForm.username" type="text" autocomplete="username" placeholder="请输入账号，例如 student" />
        </label>

        <label>
          <span>密码</span>
          <input v-model="loginForm.password" type="password" autocomplete="current-password" maxlength="128" placeholder="请输入密码" />
        </label>

        <p v-if="loginError" class="login-error">{{ loginError }}</p>

        <button class="primary-button login-submit" type="submit" :disabled="loginLoading">
          <span>开始今天的学习</span>
          <b>→</b>
        </button>

        <p class="auth-switch">还没有账号？<button type="button" @click="showRegister">创建账号</button></p>
      </form>

      <form v-else class="login-form register-form" @submit.prevent="register">
        <label>
          <span>账号</span>
          <input v-model.trim="registerForm.username" type="text" autocomplete="username" minlength="3" maxlength="32" placeholder="请输入 3–32 位账号" />
        </label>

        <label>
          <span>昵称</span>
          <input v-model.trim="registerForm.nickname" type="text" autocomplete="nickname" maxlength="40" placeholder="请输入学习昵称" />
        </label>

        <label>
          <span>密码</span>
          <input v-model="registerForm.password" type="password" autocomplete="new-password" minlength="8" maxlength="128" placeholder="请输入 8–128 位密码" />
        </label>

        <label>
          <span>确认密码</span>
          <input v-model="registerForm.confirmPassword" type="password" autocomplete="new-password" maxlength="128" placeholder="请再次输入密码" />
        </label>

        <p v-if="loginError" class="login-error">{{ loginError }}</p>

        <button class="primary-button login-submit" type="submit" :disabled="loginLoading">
          <span>{{ loginLoading ? '正在创建...' : '创建账号并开始学习' }}</span>
          <b>→</b>
        </button>

        <p class="auth-switch">已有账号？<button type="button" @click="showLogin">返回登录</button></p>
      </form>

      <div class="login-features">
        <span>RAG 知识库</span>
        <span>多智能体协作</span>
        <span>个性化路径</span>
        <span>学习评估</span>
      </div>
    </article>
  </section>

  <div v-else class="app-shell">
    <aside class="sidebar">
      <button class="brand" type="button" @click="navigate('workspace')" aria-label="返回学习作战台">
        <span class="brand-mark">知</span>
        <span>
          <strong>知构学堂</strong>
          <small>数据结构学习助手</small>
        </span>
      </button>

      <div class="course-chip">
        <span class="course-dot"></span>
        <span>
          <small>当前课程</small>
          <b>{{ activeCourseName }}</b>
        </span>
      </div>

      <nav class="nav-list" aria-label="功能导航">
        <p class="nav-group-title">学习工作流</p>
        <button
          v-for="item in primaryNav"
          :key="item.key"
          type="button"
          class="nav-item"
          :class="{ active: activeNavKey === item.key }"
          :aria-current="activeNavKey === item.key ? 'page' : undefined"
          @click="navigate(item.key)"
        >
          <span class="nav-icon">{{ item.icon }}</span>
          <span>{{ item.label }}</span>
          <em v-if="item.badge" class="nav-badge">{{ item.badge }}</em>
        </button>

        <p class="nav-group-title nav-group-space">课程能力</p>
        <button
          v-for="item in secondaryNav"
          :key="item.key"
          type="button"
          class="nav-item"
          :class="{ active: activeNavKey === item.key }"
          :aria-current="activeNavKey === item.key ? 'page' : undefined"
          @click="navigate(item.key)"
        >
          <span class="nav-icon">{{ item.icon }}</span>
          <span>{{ item.label }}</span>
          <em v-if="item.badge" class="nav-badge muted">{{ item.badge }}</em>
        </button>
      </nav>

      <div class="sidebar-footer">
        <div class="agent-mini">
          <span class="agent-pulse" :class="{ 'connection-unavailable': connectionStatus.state !== 'online' }"></span>
          <span>{{ connectionStatus.state === 'online' ? '后端连接正常' : connectionStatus.state === 'offline' ? '后端连接异常' : '正在检查连接' }}</span>
        </div>
        <p>RAG 知识库 · 个性化路径</p>
      </div>
    </aside>

    <main class="main-panel">
      <header class="topbar">
        <div>

          <h1>{{ pageMeta.title }}</h1>
          <p class="page-summary">{{ pageMeta.desc }}</p>
        </div>
        <div class="topbar-actions">
          <div class="daily-progress-chip">
            <span>今日进度</span>
            <b>{{ dailyProgressLabel }}</b>
          </div>
          <ServiceStatus :key="currentUser.id" :request="apiFetch" @status="updateConnectionStatus" />
          <button class="icon-button" type="button" title="新建学习任务" @click="newTask">＋</button>
          <div class="user-chip">
            <span>{{ currentUser.name }}</span>
          </div>
          <a class="logout-button course-library-link" href="/course-library.html" title="上传教材，生成新课程（在当前标签页打开）">课程库</a>
          <select v-if="courseOptions.length" v-model="activeCourseId" class="course-select"
                  title="当前课程：影响生成方案与智能辅导使用的知识库" @change="onCourseChange">
            <option :value="null">内置《数据结构》</option>
            <option v-for="course in courseOptions" :key="course.id" :value="course.id">{{ course.name }}</option>
          </select>
          <button class="logout-button" type="button" @click="logout">退出</button>
        </div>
      </header>

      <div v-if="courseNotice" class="course-notice" role="status">
        <span>{{ courseNotice }}</span>
        <button type="button" class="course-notice-close" @click="courseNotice = ''">关闭</button>
      </div>

      <section v-if="activeView === 'workspace'" class="workspace-view">
        <LearningCoach ref="learningCoach" v-if="resultTab === 'overview' && !loading" :key="currentUser.id" :request="apiFetch" :student-id="currentUser.id" @updated="loadStudentHistory" @today="todayLearning = $event" @open-quiz="openCoachQuiz" @open-animation="openCoachAnimation" @open-programming="openCoachProgramming" @generate="startCoachPlan" />
        <template v-if="(!result || result.restored) && !loading && resultTab === 'overview'">
          <section class="learning-command-bar">
            <article class="continue-learning-card">
              <div class="continue-icon">↗</div>
              <div>
              
                <h3>继续完善学习目标</h3>
                <span>已为你保留学习需求，完善描述后即可生成个性化路径。</span>
              </div>
              <button type="button" class="continue-button" @click="focusLearningInput">
                继续学习 <b>→</b>
              </button>
            </article>

            <article class="today-task-card">
              <div class="today-task-head">
                <div><h3>首次学习指引</h3></div>
                <strong>3</strong>
              </div>
              <ul>
                <li><i></i><span>明确当前薄弱知识点</span><em>10 min</em></li>
                <li><i></i><span>生成个性化学习路径</span><em>{{ selectedPace }}</em></li>
                <li><i></i><span>完成首轮针对性练习</span><em>待开始</em></li>
              </ul>
            </article>
          </section>

          <section class="hero-card">
            <div class="hero-copy">
              <span class="hero-label">数据结构 · 个性化AI学习助手</span>
              <h2>把学习困惑，<br />转化为一条可执行的成长路线</h2>
              <p>
                知构学堂 将结合学习画像、课程知识库与多智能体协作，生成贴合你当前基础、时间安排和学习偏好的数据结构学习方案。
              </p>
              <div class="hero-tags">
                <span>学习画像</span>
                <span>薄弱点诊断</span>
                <span>RAG 检索</span>
                <span>路径规划</span>
              </div>
            </div>

            <div class="workflow-visual" aria-label="多智能体协作流程示意">
              <div class="orbit orbit-one"></div>
              <div class="orbit orbit-two"></div>
              <div class="core-node">
                <span>EA</span>
                <small>编排中枢</small>
              </div>
              <div class="agent-node agent-profile"><b>01</b><span>画像</span></div>
              <div class="agent-node agent-rag"><b>02</b><span>检索</span></div>
              <div class="agent-node agent-plan"><b>03</b><span>规划</span></div>
              <div class="agent-node agent-check"><b>04</b><span>审核</span></div>
              <p class="visual-caption">多智能体协同生成</p>
            </div>
          </section>

          <section class="task-builder">
            <div class="section-heading">
              <div>
                
                <h2>创建你的学习任务</h2>
              </div>
              <span class="required-hint">* 描述越具体，诊断越精准</span>
            </div>

            <div class="builder-grid">
              <div class="mission-input-wrap">
                <label for="learning-message">告诉 知构学堂 你的学习情况</label>
                <textarea
                  id="learning-message"
                  v-model="message"
                  class="mission-input"
                  placeholder="例如：我正在学习链表和二叉树，C 语言指针基础较弱，希望一周内复习并获得图解、代码案例和练习题……"
                ></textarea>

                <div class="voice-input-actions">
                  <button
                    type="button"
                    class="voice-button"
                    :class="{ recording: isRecording }"
                    @click="isRecording ? stopVoiceInput() : startVoiceInput()"
                  >
                    <span>{{ isRecording ? '●' : '🎙' }}</span>
                    {{ isRecording ? '正在听你说话' : '语音输入' }}
                  </button>

                  <button
                    v-if="message.trim()"
                    type="button"
                    class="clear-voice-button"
                    @click="message = ''"
                  >
                    清空输入
                  </button>

                  <small>{{ voiceHint }}</small>
                </div>

                <div class="input-footer">
                  <span>{{ message.length }} / 800</span>
                  <span>支持文字输入与语音输入，语音识别结果会自动写入学习需求</span>
                </div>
              </div>

              <div class="builder-options">
                <div class="option-block">
                  <p>学习周期</p>
                  <div class="option-list compact">
                    <button
                      v-for="item in paceOptions"
                      :key="item"
                      type="button"
                      :class="{ selected: selectedPace === item }"
                      @click="selectedPace = item"
                    >
                      {{ item }}
                    </button>
                  </div>
                </div>
                <div class="option-block">
                  <p>优先获取</p>
                  <div class="option-list">
                    <button
                      v-for="item in resourceOptions"
                      :key="item"
                      type="button"
                      :class="{ selected: selectedResources.includes(item) }"
                      @click="toggleResource(item)"
                    >
                      {{ item }}
                    </button>
                  </div>
                </div>
                <div class="builder-note">
                  <span>✦</span>
                  <p>系统将优先从课程资料中检索内容，并把讲义、PPT、题库、动画脚本、实操案例与项目材料编排成资源包。</p>
                </div>
              </div>
            </div>

            <div class="quick-prompts">
              <span>快捷示例</span>
              <button v-for="prompt in quickPrompts" :key="prompt.label" type="button" @click="applyPrompt(prompt.text)">
                {{ prompt.label }}
              </button>
            </div>

            <div class="builder-actions">
              <p v-if="error" class="error-message">{{ error }}</p>
              <button class="primary-button" type="button" @click="generatePlan">
                <span>启动个性化学习方案</span>
                <b>→</b>
              </button>
            </div>
          </section>

          <section class="capability-strip">
            <article>
              <span class="capability-index">01</span>
              <div><b>学习画像构建</b><p>从自然语言需求中提取基础、目标与偏好。</p></div>
            </article>
            <article>
              <span class="capability-index">02</span>
              <div><b>知识增强诊断</b><p>结合课程知识库定位薄弱知识点与成因。</p></div>
            </article>
            <article>
              <span class="capability-index">03</span>
              <div><b>个性化资源编排</b><p>输出路径、讲解、练习与代码案例。</p></div>
            </article>
            <article>
              <span class="capability-index">04</span>
              <div><b>多模态资源包</b><p>面向课堂展示、自主练习、动画演示和项目实操组织材料。</p></div>
            </article>
          </section>
        </template>

        <section v-else-if="loading" class="generating-card">
          <div class="generating-top">
            <div class="generating-badge"><span></span>任务执行中</div>
            <p>进度按实际完成的任务数计算，并非剩余时间。生成并保存后自动进入学习作战台。</p>
          </div>
          <div class="generating-title-row">
            <div>
              <h2>知构学堂 正在为你组装专属学习方案</h2>
              <p>多个智能体正围绕你的学习需求进行协同推理与内容编排。</p>
            </div>
            <strong>{{ progressPercent }}%</strong>
          </div>
          <div class="progress-track" role="progressbar" aria-label="方案生成任务进度" :aria-valuenow="progressPercent" aria-valuemin="0" aria-valuemax="100"><span :style="{ width: progressPercent + '%' }"></span></div>

          <div class="stage-list">
            <article v-for="(stage, index) in taskStages" :key="stage.key" :class="stage.status">
              <div class="stage-number">{{ index + 1 }}</div>
              <div class="stage-content">
                <div class="stage-title-line">
                  <h3>{{ stage.title }}</h3>
                  <span>{{ stageStatusText(stage.status) }}</span>
                </div>
                <p>{{ stage.desc }}</p>
              </div>
              <div class="stage-state"><i></i></div>
            </article>
          </div>

          <div class="execution-note">
            <span>✦</span>
            <p>当前执行链路：学习画像智能体 → RAG 检索智能体 → 诊断与规划智能体 → 资源生成智能体 → 内容审核智能体</p>
          </div>
        </section>

        <section v-else class="result-dashboard">
          <div class="result-banner">
            <div>
              
              <h2>你的数据结构学习作战台已生成</h2>
              <p>根据本次学习需求，系统已完成学习画像解析、知识检索、薄弱点诊断与资源编排。</p>
              <p v-if="result?.plan_id && resultCourseKnown" class="result-course-line">
                方案所属课程：<b>{{ resultCourseName }}</b>
                <span v-if="resultCourseMismatch" class="result-course-warning">· 当前已切换到 {{ activeCourseName }}，新生成的任务与辅导将使用新课程</span>
              </p>
            </div>
            <button class="secondary-button" type="button" @click="newTask">新建任务 <span>＋</span></button>
          </div>

          <div class="snapshot-grid">
            <article>
              <p>学习阶段</p>
              <strong>{{ profileValue('grade') }}</strong>
              <span>依据画像解析</span>
            </article>
            <article>
              <p>学习周期</p>
              <strong>{{ profileValue('time_arrangement') }}</strong>
              <span>按当前目标规划</span>
            </article>
            <article>
              <p>待攻克薄弱点</p>
              <strong>{{ diagnosisList.length || '—' }}</strong>
              <span>{{ diagnosisList.length ? '已完成优先级排序' : '等待诊断数据' }}</span>
            </article>
            <article>
              <p>检索资料片段</p>
              <strong>{{ knowledgeSources.length || '—' }}</strong>
              <span>{{ knowledgeSources.length ? '已记录可追溯来源' : '暂无返回来源' }}</span>
            </article>
          </div>

          <div class="result-tabs" role="tablist" aria-label="学习结果内容">
            <button v-for="tab in resultTabs" :key="tab.key" type="button" :class="{ active: resultTab === tab.key }" @click="resultTab = tab.key">
              {{ tab.label }}
            </button>
          </div>

          <section v-if="resultTab === 'overview'" class="result-grid overview-grid">
            <article class="panel-card plan-card">
              <div class="panel-heading">
                <div><p class="section-kicker"></p><h3>个性化学习路径</h3></div>
                <button type="button" class="text-button" @click="resultTab = 'path'">查看详情 →</button>
              </div>
              <div class="markdown-content compact-markdown plan-markdown" v-html="planHtml"></div>
            </article>

            <article class="panel-card priority-card">
              <div class="panel-heading">
                <div><p class="section-kicker">PRIORITY DIAGNOSIS</p><h3>优先攻克</h3></div>
                <span class="panel-badge">{{ diagnosisList.length }} 项</span>
              </div>
              <div v-if="diagnosisList.length" class="priority-list">
                <div v-for="(item, index) in diagnosisList.slice(0, 3)" :key="index" class="priority-item">
                  <span>{{ String(index + 1).padStart(2, '0') }}</span>
                  <div>
                    <b>{{ item.knowledge_point || '待确认知识点' }}</b>
                    <p>{{ item.problem || item.reason || '后端暂未提供该薄弱点的细化描述。' }}</p>
                  </div>
                  <em>{{ item.priority || '待排序' }}</em>
                </div>
              </div>
              <div v-else class="empty-inline">暂未返回结构化薄弱点数据。</div>
            </article>

            <article class="panel-card resource-card">
              <div class="panel-heading">
                <div><p class="section-kicker">RESOURCE PACK</p><h3>已生成学习资源</h3></div>
                <button type="button" class="text-button" @click="resultTab = 'resources'">打开资源包 →</button>
              </div>
              <div class="resource-summary">
                <div v-for="item in resourcePackSummary" :key="item.key"><span>{{ item.mark }}</span><b>{{ item.title }}</b><small>{{ item.status }}</small></div>
              </div>
            </article>

            <article class="panel-card quality-card">
              <div class="panel-heading quality-heading">
                <div>
                  <p class="section-kicker">QUALITY ASSURANCE</p>
                  <h3>内容质量检查</h3>
                </div>
                <div class="quality-status-wrap">
                  <span class="panel-badge quality-status" :class="qualityReview.statusClass">
                    质量校验：{{ qualityReview.status }}
                  </span>
                  <button v-if="result?.verify" type="button" class="text-button quality-detail-toggle" @click="qualityExpanded = !qualityExpanded">
                    {{ qualityExpanded ? '收起详情' : '查看详情' }}
                  </button>
                </div>
              </div>

              <div v-if="result?.verify" class="quality-assurance-summary">
                <div class="quality-metrics">
                  <span><b>内容质量</b>{{ qualityReview.status }}</span>
                  <span><b>来源可追溯</b>{{ knowledgeSources.length }} 个片段</span>
                  <span><b>审核结果</b>{{ qualityReview.status }}</span>
                </div>
                <div class="quality-check-list">
                  <div v-for="check in qualityChecks" :key="check.label" :class="check.state">
                    <i>{{ check.state === 'review' ? '△' : '✓' }}</i><span>{{ check.label }}</span>
                  </div>
                </div>
                <p class="quality-assurance-message">{{ qualityReview.message }}</p>
              </div>

              <div v-if="result?.verify && qualityExpanded" class="quality-review-content">
                <div v-if="qualityReview.items.length" class="quality-issue-list">
                  <article
                    v-for="(item, index) in qualityReview.items"
                    :key="`${item.type}-${index}`"
                    class="quality-issue-item"
                  >
                    <div class="quality-issue-head">
                      <span class="quality-issue-index">{{ String(index + 1).padStart(2, '0') }}</span>
                      <strong>{{ item.type }}</strong>
                    </div>

                    <div class="quality-issue-body">
                      <div v-if="item.problem" class="quality-issue-row problem-row">
                        <span>发现问题</span>
                        <p>{{ item.problem }}</p>
                      </div>
                      <div v-if="item.suggestion" class="quality-issue-row suggestion-row">
                        <span>优化建议</span>
                        <p>{{ item.suggestion }}</p>
                      </div>
                    </div>
                  </article>
                </div>

                <div v-else class="quality-empty-state">
                  <span>✓</span>
                  <div>
                    <b>本次内容未发现明确问题</b>
                    <p>已完成知识库一致性、题目答案和内容安全检查。</p>
                  </div>
                </div>
                <p class="quality-ai-note">AI 辅助审核结果，仅供参考；关键代码和题目建议人工复核。</p>
              </div>
              <div v-else class="empty-inline">质量校验将在学习方案生成后自动执行。</div>
            </article>
          </section>

          <section v-else-if="resultTab === 'profile'" class="panel-card profile-panel">
            <div class="panel-heading">
              <div><h3>学习画像</h3></div>
              <span class="panel-badge accent">动态生成</span>
            </div>
            <div v-if="result?.profile" class="profile-visual-layout">
              <div class="ability-radar-card profile-radar-panel">
                <div class="evolution-heading"><div><span class="evolution-eyebrow">练习驱动 · 持续更新</span><h3>学习表现雷达</h3></div><span class="evolution-version">{{ profileEvolution.version ? '第 ' + profileEvolution.version + ' 次更新' : '待评估' }}</span></div>
                <div class="profile-radar-legend"><span><i></i>最近判分</span><span><i class="previous"></i>同方案上次</span></div>
                <svg class="profile-radar-svg" viewBox="0 0 360 340" role="img" aria-label="学习表现雷达图：按知识点最近判分统计，灰色标签表示待评估">
                  <g class="profile-radar-grid"><polygon v-for="level in [25,50,75,100]" :key="level" :points="radarPolygon(level)" /><line v-for="(axis,index) in profileRadarAxes" :key="axis.name" x1="180" y1="170" :x2="radarPoint(index,100).x" :y2="radarPoint(index,100).y" /></g>
                  <polygon v-if="profileRadarAxes.every(axis => axis.score !== null)" class="profile-radar-area" :points="profileRadarAxes.map((axis,index) => radarCoordinates(index,axis.score)).join(' ')" />
                  <g v-for="(axis,index) in profileRadarAxes" :key="axis.name">
                    <line v-if="axis.score !== null && profileRadarAxes[(index+1)%5].score !== null" class="profile-radar-current-line" :x1="radarPoint(index,axis.score).x" :y1="radarPoint(index,axis.score).y" :x2="radarPoint((index+1)%5,profileRadarAxes[(index+1)%5].score).x" :y2="radarPoint((index+1)%5,profileRadarAxes[(index+1)%5].score).y" />
                    <line v-if="axis.previous !== null && profileRadarAxes[(index+1)%5].previous !== null" class="profile-radar-previous-line" :x1="radarPoint(index,axis.previous).x" :y1="radarPoint(index,axis.previous).y" :x2="radarPoint((index+1)%5,profileRadarAxes[(index+1)%5].previous).x" :y2="radarPoint((index+1)%5,profileRadarAxes[(index+1)%5].previous).y" />
                    <circle v-if="axis.previous !== null" class="profile-radar-old-dot" :cx="radarPoint(index,axis.previous).x" :cy="radarPoint(index,axis.previous).y" r="5"><title>{{ axis.name }}：同方案上次 {{ axis.previous }}%</title></circle>
                    <circle v-if="axis.score !== null" class="profile-radar-dot" :cx="radarPoint(index,axis.score).x" :cy="radarPoint(index,axis.score).y" r="4"><title>{{ axis.name }}：最近答对 {{ axis.correct }}/{{ axis.total }} 题</title></circle>
                    <text :x="axis.labelX" :y="axis.labelY" text-anchor="middle" class="profile-radar-label">{{ axis.name }}<tspan :x="axis.labelX" dy="17" :class="axis.score === null ? 'unknown' : 'measured'">{{ axis.score === null ? '待评估' : axis.score + '%' }}</tspan></text>
                  </g>
                  <text x="184" y="166" class="profile-radar-scale">0</text><text x="184" y="61" class="profile-radar-scale">100</text>
                </svg>
                <div class="radar-evidence-strip"><span v-for="axis in profileRadarAxes.filter(item => item.total)" :key="axis.name"><b>{{ axis.name }}</b> {{ axis.correct }}/{{ axis.total }} 题 <em v-if="axis.previous !== null">{{ axis.score-axis.previous > 0 ? '+' : '' }}{{ axis.score-axis.previous }} 个百分点</em></span><span v-if="!profileRadarAxes.some(item => item.total)">提交练习后，雷达图会根据实际判分更新。</span></div>
                <p class="profile-radar-note">按各知识点最近一次可判分结果汇总。未测维度保持待评估，不按零分连线；同方案重复练习仅反映作答变化，小样本不代表整体能力。</p>
                <details v-if="studentHistory.review_queue.length" class="radar-source-details"><summary>间隔复习证据 · {{ studentHistory.review_queue.length }} 项</summary><p v-for="item in studentHistory.review_queue" :key="item.key"><b>{{ item.knowledge_point }}</b>（方案 #{{ item.plan_id }} 第 {{ item.question_index+1 }} 题）：{{ item.suspended ? '待核实，已暂停' : item.status }} · 到期且未打开提示连续答对 {{ item.streak }} 次。<br />下一次：{{ formatHistoryTime(item.due_at) }}</p></details>
                <details v-if="profileEvolution.topics.length" class="radar-source-details"><summary>查看知识点依据与更新次数</summary><p v-for="topic in profileEvolution.topics" :key="topic.name"><b>{{ topic.name }}</b>：{{ topic.latest ? '最近答对 ' + topic.latest.correct + '/' + topic.latest.total + ' 题' : '待人工核验' }} · {{ topic.rounds }} 次练习<span v-if="topic.latest_activity.pending"> · 最近 {{ topic.latest_activity.pending }} 题待核验</span></p></details>
              </div>
              <div class="profile-grid">
                <article v-for="item in profileRows" :key="item.label">
                  <p>{{ item.label }}</p>
                  <b>{{ formatArray(item.value) }}</b>
                </article>
              </div>
            </div>
            <details v-if="profileEvolution.timeline.length" class="evolution-timeline"><summary>画像更新记录 · 已更新 {{ profileEvolution.version }} 次</summary>
              <div class="evolution-heading"><h3>画像更新记录</h3><span>最近 {{ profileEvolution.timeline.length }} 次</span></div>
              <ol><li v-for="entry in profileEvolution.timeline" :key="entry.attempt_id"><span class="timeline-version">{{ entry.version }}</span><div><b>第 {{ entry.version }} 次更新 · {{ entry.total ? '答对 ' + entry.correct + '/' + entry.total + ' 题' : '等待人工核验' }}</b><p>{{ entry.changes.join('；') }}</p><small>{{ formatHistoryTime(entry.time) }} · 方案 #{{ entry.plan_id ?? '旧记录' }}</small></div></li></ol>
            </details>
            <div v-if="!result?.profile" class="empty-inline">后端未返回学习画像数据。</div>
          </section>

          <section v-else-if="resultTab === 'diagnosis'" class="diagnosis-panel">
            <div class="panel-heading standalone-heading">
              <div><h3>薄弱点诊断与干预建议</h3></div>
              <span class="panel-badge">{{ diagnosisList.length }} 项诊断</span>
            </div>
            <article v-for="(item, index) in diagnosisList" :key="index" class="diagnosis-card">
              <div class="diagnosis-index">{{ String(index + 1).padStart(2, '0') }}</div>
              <div class="diagnosis-main">
                <div class="diagnosis-head"><h3>{{ item.knowledge_point || '待确认知识点' }}</h3><span>{{ item.priority || '待排序' }}</span></div>
                <div class="diagnosis-columns">
                  <div><p>问题表现</p><b>{{ item.problem || '暂无描述' }}</b></div>
                  <div><p>原因分析</p><b>{{ item.reason || '暂无描述' }}</b></div>
                  <div><p>推荐资源</p><b>{{ formatArray(item.recommended_resource) }}</b></div>
                </div>
              </div>
            </article>
            <div v-if="!diagnosisList.length" class="empty-panel">暂无结构化诊断结果，可检查后端返回字段 diagnosis / weak_points_analysis。</div>
          </section>

          <section v-else-if="resultTab === 'path'" class="panel-card full-content-panel">
            <div class="panel-heading"><div><p class="section-kicker"></p><h3>个性化学习路径</h3></div></div>
            <div class="markdown-content path-markdown plan-markdown" v-html="planHtml"></div>
          </section>

          <section v-else-if="resultTab === 'resources'" class="resource-stack">
            <article class="panel-card resource-command">
              <div>
                <p class="section-kicker"></p>
                <h3>多模态学习资源包</h3>
                <p>基于本次生成结果自动编排资源设计方案、PPT 大纲、题库、动画脚本、实操案例和实践项目材料。</p>
              </div>
              <div class="command-actions">
                <button type="button" class="secondary-button" @click="downloadResourcePack">导出资源包 Markdown</button>
                <button type="button" class="secondary-button" @click="downloadQuizBank">导出题库 JSON</button>
              </div>
            </article>

            <div class="resource-pack-grid">
              <article v-for="item in multimodalResources" :key="item.key" class="resource-pack-card">
                <div class="resource-pack-head">
                  <span>{{ item.mark }}</span>
                  <div>
                    <p>{{ item.type }}</p>
                    <h3>{{ item.title }}</h3>
                  </div>
                  <em>{{ item.status }}</em>
                </div>
                <p class="resource-pack-desc">{{ item.desc }}</p>
                <div class="resource-points">
                  <span v-for="point in item.points" :key="point">{{ point }}</span>
                </div>
                <div class="resource-card-actions">
                  <button type="button" class="text-button" @click="showResourceContent(item.key)">查看内容 →</button>
                  <button v-if="item.key === 'slides' || item.key === 'media'" type="button" class="secondary-button compact-button" :disabled="artifactLoading === item.key" @click="generateArtifact(item.key)">
                    {{ artifactLoading === item.key ? '正在生成...' : item.key === 'slides' ? '生成真实 PPT' : '生成真实动画' }}
                  </button>
                </div>
              </article>
            </div>

            <article ref="resourceDetailSection" class="panel-card full-content-panel resource-detail-panel">
              <div class="panel-heading">
                <div>
                  <p class="section-kicker">{{ activeResource?.type }}</p>
                  <h3>{{ activeResource?.title || '资源详情' }}</h3>
                </div>
                <div class="resource-detail-actions">
                  <button type="button" class="text-button" @click="toggleResourceCompletion(activeResourceKey)">
                    {{ isResourceCompleted(activeResourceKey) ? '已完成学习 ✓' : '标记已学习' }}
                  </button>
                  <button type="button" class="text-button" @click="downloadActiveResource">下载当前资源</button>
                </div>
              </div>
              <div class="resource-completion-tip">
                当前资源完成度：{{ resourceCompletionPercent }}%。标记资源后，学习评估会同步更新。
              </div>
              <AnimationPlayer v-if="activeResourceKey === 'media'" :key="currentUser.id + ':' + (result?.plan_id || 'draft') + ':' + animationInitialTopic" :initial-topic="animationInitialTopic" :request="apiFetch" :context="{ student_id: currentUser.id, plan_id: result?.plan_id ?? null, profile: result?.profile || {}, diagnosis: result?.diagnosis || null }" :exporting="!!artifactLoading" @updated="loadStudentHistory" @export="generateArtifact('media', $event)" />
              <div v-if="activeResourceKey === 'media' && latestAnimation" class="generated-animation-preview">
                <div><b>{{ latestAnimation.title }}</b><span>真实 GIF 动画文件</span><a :href="authorizedResourceUrl(latestAnimation.download_url)">下载动画</a></div>
              </div>
              <div v-if="activeResourceKey === 'slides' && latestPpt" class="generated-file-ready">
                <div><b>{{ latestPpt.title }}</b><span>PowerPoint 演示文稿已生成</span></div>
                <a class="secondary-button compact-button" :href="authorizedResourceUrl(latestPpt.download_url)">下载 .pptx</a>
              </div>
              <div class="markdown-content resource-markdown" :class="{ 'code-markdown': activeResourceKey === 'case' }" v-html="activeResourceHtml"></div>
            </article>

            <article class="panel-card quiz-panel">
              <div class="panel-heading quiz-heading">
                <div>
                  
                  <h3>个性化练习题库</h3>
                </div>
                <div class="quiz-actions">
                  <button type="button" class="secondary-button compact-button" @click="navigate('programming')">C 编程练习</button>
                  <span class="panel-badge" :class="{ accent: quizSubmitted }">
                    {{ quizSubmitted ? (quizStats.gradable ? `得分 ${quizStats.scorePercent}%` : '待人工核验') : `${quizList.length} 题` }}
                  </span>
                  <button v-if="quizList.length && !quizSubmitted" type="button" class="secondary-button compact-button" :disabled="quizSubmitting" @click="submitQuiz">
                    {{ quizSubmitting ? '正在保存…' : quizSubmissionRequest ? '重试保存本次答案' : '提交练习' }}
                  </button>
                  <button v-if="quizList.length && quizSubmitted" type="button" class="secondary-button compact-button" @click="resetQuiz">
                    重新练习
                  </button>
                </div>
              </div>

              <p v-if="quizDraftStatus" class="draft-status" role="status">{{ quizDraftStatus }}</p>
              <div v-if="quizList.length" class="quiz-progress-card">
                <div>
                  <p>答题进度</p>
                  <strong>{{ quizStats.answered }} / {{ quizStats.total }}</strong>
                </div>
                <div>
                  <p>可自动判分</p>
                  <strong>{{ quizSubmitted ? quizStats.gradable : '提交后确认' }}</strong>
                </div>
                <div>
                  <p>正确题数</p>
                  <strong>{{ quizSubmitted ? quizStats.correct : '待提交' }}</strong>
                </div>
                <div>
                  <p>错题知识点</p>
                  <strong>{{ quizSubmitted ? (wrongKnowledgePoints.length || '暂无') : '待分析' }}</strong>
                </div>
              </div>

              <div v-if="quizList.length" class="quiz-list interactive-quiz-list">
                <article
                  v-for="(question, index) in quizList"
                  :key="index"
                  class="quiz-item interactive-quiz-item"
                  :class="quizItemClass(question, index)"
                >
                  <span>{{ String(index + 1).padStart(2, '0') }}</span>
                  <div>
                    <h4>{{ question.question || '未返回题干' }}</h4>
                    <div class="quiz-meta">
                      <em>{{ question.type || '题型待定' }}</em>
                      <em>{{ question.knowledge_point || '知识点待定' }}</em>
                      <em>{{ question.difficulty || '难度待定' }}</em>
                    </div>

                    <template v-if="isProgrammingQuestion(question)">
                      <CodeEditor :model-value="selectedQuizAnswers[index] || ''" :language="question.language || 'C'" :disabled="quizSubmitted || !!quizSubmissionRequest" :status="quizSubmitted ? 'saved' : quizSubmitting ? 'saving' : quizSubmissionRequest ? 'pending' : 'editing'" @update:model-value="setQuizAnswer(index,$event)" />
                      <button type="button" class="secondary-button compact-button coding-question-link" @click="openProgrammingQuestion(index)">带入编程区，单独保存与评阅</button>
                    </template>
                    <div v-else-if="question.options?.length" class="quiz-option-list">
                      <button
                        v-for="(option, optionIndex) in question.options"
                        :key="optionIndex"
                        type="button"
                        class="quiz-option"
                        :class="quizOptionClass(question, index, option)"
                        :disabled="quizSubmitted || !!quizSubmissionRequest"
                        @click="setQuizAnswer(index, option)"
                      >
                        <span>{{ String.fromCharCode(65 + optionIndex) }}</span>
                        <b>{{ option }}</b>
                      </button>
                    </div>

                    <textarea
                      v-else
                      :value="selectedQuizAnswers[index] || ''"
                      @input="setQuizAnswer(index, $event.target.value)"
                      maxlength="10000"
                      class="quiz-text-answer"
                      :disabled="quizSubmitted || !!quizSubmissionRequest"
                      placeholder="请输入你的答案或代码思路，提交后可对照参考答案。"
                    ></textarea>

                    <QuestionSupport :key="currentUser.id + ':' + result.plan_id + ':' + index + ':' + (quizGrading?.attempt_id || 'draft')" :question="question" :request="apiFetch" :plan-id="result.plan_id" :question-index="index" :allow-solution="quizSubmitted" :reference-answer="quizGrading?.answers?.[index]?.correct_answer" :feedback="studentHistory.question_feedback.find(item => item.plan_id === result.plan_id && !item.practice_id && item.question_index === index)" @changed="refreshQuestionFeedback" />
                    <div v-if="quizSubmitted" class="quiz-feedback">
                      <p>
                        <b>{{ quizFeedbackTitle(question, index) }}</b>
                        <span>{{ quizFeedbackText(question, index) }}</span>
                      </p>
                      <div v-if="quizGrading?.answers?.[index]?.is_correct === false" class="quiz-next-actions">
                        <span>下一步：</span>
                        <button type="button" class="secondary-button compact-button" :disabled="tutorLoading" @click="reviewQuizWithTutor(question, index)">带着这道题问辅导</button>
                        <button v-if="relatedQuizAnimation(question)" type="button" class="secondary-button compact-button" @click="reviewQuizAnimation(question)">看相关动画</button>
                        <button type="button" class="secondary-button compact-button" @click="reviewQuizPractice(index)">进入专项训练</button>
                      </div>
                    </div>
                  </div>
                </article>
              </div>
              <pre v-else class="content-pre">{{ displayValue(result?.resources?.quiz, '暂无练习题。') }}</pre>
            </article>
          </section>

          <section v-else-if="resultTab === 'sources'" class="panel-card source-panel">
            <div class="panel-heading"><div><p class="section-kicker">RAG TRACEABILITY</p><h3>知识库检索依据</h3></div><span class="panel-badge accent">可追溯</span></div>
            <p class="soft-note">以下为本次任务后端返回的知识库来源信息，用于展示生成内容的检索依据。</p>
            <div v-if="knowledgeSources.length" class="source-list">
              <article v-for="(source, index) in knowledgeSources" :key="index">
                <span class="source-number">{{ String(index + 1).padStart(2, '0') }}</span>
                <div><b>{{ source.filename || source.name || '未命名资料' }}</b><p>片段标识：{{ source.chunk_id ?? source.id ?? '待确认' }}</p></div>
                <em>{{ source.score ?? '—' }}</em>
              </article>
            </div>
            <div v-else class="empty-panel">后端本次未返回知识来源信息。</div>
          </section>
        </section>
      </section>

      <ProgrammingPractice v-else-if="activeView === 'programming'" :key="currentUser.id+':'+(result?.plan_id || 'course')+':'+programmingQuestionId+':'+programmingInitialAttemptId" :request="apiFetch" :student-id="currentUser.id" :plan-id="result?.plan_id" :initial-question-id="programmingQuestionId" :initial-code="programmingInitialCode" :initial-attempt-id="programmingInitialAttemptId" :render-markdown="renderMarkdown" @updated="loadStudentHistory" />

      <section v-else-if="activeView === 'tutor'" class="tutor-view">
        <div class="section-heading compact-heading">
          <div>
            <p class="section-kicker">人工智能辅导助手</p>
            <h2>智能辅导问答</h2>
          </div>
          <span class="required-hint">回答成功后保存对话；连接异常时可重试同一次提问</span>
        </div>

        <div class="tutor-layout">
          <article class="panel-card tutor-chat-card">
            <div class="panel-heading">
              <div>
                
                <h3>学习问题对话区</h3>
              </div>
              <span class="panel-badge" :class="{ accent: result }">
                {{ result ? '已加载本次学习上下文' : '可先体验基础问答' }}
              </span>
              <button type="button" class="secondary-button compact-button" :disabled="tutorLoading || tutorRestoring" @click="newTutorConversation">新建对话</button>
            </div>

            <div class="tutor-session-tools">
              <label>历史会话 <select :value="tutorConversationId || ''" :disabled="tutorLoading || tutorRestoring" @change="openTutorConversation(Number($event.target.value))"><option value="" disabled>选择一段对话继续</option><option v-for="conversation in studentHistory.conversations" :key="conversation.id" :value="conversation.id">{{ conversation.title }} · {{ formatHistoryTime(conversation.create_time) }}</option></select></label>
              <span v-if="tutorRestoring">正在读取对话…</span>
              <p v-if="tutorNotice" role="status">{{ tutorNotice }}</p>
              <details v-if="tutorPendingRequests.length"><summary>未完成的提问 · {{ tutorPendingRequests.length }} 条</summary><button v-for="entry in tutorPendingRequests" :key="entry.request.request_id" type="button" :disabled="tutorLoading || tutorRestoring" @click="retryTutorQuestion(entry.request.request_id)">重试：{{ entry.request.question }}</button><small>重试沿用原来的提问内容；已保存的回答会直接恢复。</small></details>
            </div>

            <div class="tutor-messages">
              <div
                v-for="item in tutorMessages"
                :key="item.id"
                class="tutor-message"
                :class="item.role"
              >
                <span class="tutor-avatar">{{ item.role === 'assistant' ? 'AI' : '我' }}</span>
                <div class="tutor-bubble">
                  <div
                    v-if="item.role === 'assistant'"
                    class="markdown-content tutor-markdown"
                    v-html="renderMarkdown(item.content)"
                  ></div>
                  <p v-else class="tutor-user-text">{{ item.content }}</p>
                  <div v-if="item.sources?.length" class="tutor-source-tags">
                    <span v-for="source in item.sources" :key="source">{{ source }}</span>
                  </div>
                  <div v-if="item.toolTrace?.length" class="tutor-tool-tags">
                    <span v-for="(call, index) in item.toolTrace" :key="index" :class="{ failed: call.ok === false }">
                      {{ toolLabel(call.tool) }}<template v-if="call.ok === false"> · 失败</template>
                    </span>
                  </div>
                  <button v-if="item.retryId" type="button" class="secondary-button compact-button" :disabled="tutorLoading || tutorRestoring" @click="retryTutorQuestion(item.retryId)">重试这次提问</button>
                </div>
              </div>
            </div>

            <div class="tutor-input-wrap">
              <div class="tutor-question-field">
                <textarea
                  v-model="tutorInput"
                  class="tutor-input"
                  maxlength="4000"
                  :disabled="tutorRestoring"
                  placeholder="例如：为什么二叉树前序遍历是根左右？递归调用栈应该怎么看？"
                  @keydown.enter.exact.prevent="sendTutorQuestion"
                ></textarea>
                <div class="tutor-voice-tools">
                  <button
                    type="button"
                    class="tutor-voice-button"
                    :class="{ recording: tutorIsRecording }"
                    @click="tutorIsRecording ? stopTutorVoiceInput() : startTutorVoiceInput()"
                  >
                    <span>{{ tutorIsRecording ? '●' : '🎙' }}</span>
                    {{ tutorIsRecording ? '停止输入' : '语音提问' }}
                  </button>
                  <small>{{ tutorVoiceHint }}</small>
                </div>
              </div>
              <button
                type="button"
                class="primary-button tutor-send-button"
                :disabled="tutorLoading || tutorRestoring || !tutorInput.trim()"
                @click="sendTutorQuestion"
              >
                <span>{{ tutorLoading ? '生成中' : '发送问题' }}</span>
                <b>→</b>
              </button>
            </div>

            <div class="tutor-quick-prompts">
              <span>快捷追问</span>
              <button v-for="prompt in tutorQuickPrompts" :key="prompt" type="button" :disabled="tutorLoading || tutorRestoring" @click="askTutorQuick(prompt)">
                {{ prompt }}
              </button>
            </div>
          </article>

          <aside class="tutor-side-panel">
            <article class="panel-card tutor-context-card">
              
              <h3>来源与学习画像</h3>
              <div class="tutor-context-list">
                <div v-for="item in tutorContextCards" :key="item.label">
                  <p>{{ item.label }}</p>
                  <b>{{ item.value }}</b>
                  <span>{{ item.desc }}</span>
                </div>
              </div>
            </article>

            <article class="panel-card tutor-guide-card">
              
              <h3>建议这样提问</h3>
              <ul>
                <li>问概念：例如“递归终止条件为什么是 root == NULL？”</li>
                <li>问过程：例如“帮我一步步模拟前序遍历调用栈。”</li>
                <li>问错题：例如“我这道题为什么选错？”</li>
                <li>问代码：例如“这段二叉树遍历代码哪里容易写错？”</li>
              </ul>
            </article>
          </aside>
        </div>
      </section>

      <section v-else-if="activeView === 'knowledge'" class="knowledge-view">
  <div class="section-heading compact-heading">
    <div>
      <p class="section-kicker"></p>
      <h2>数据结构知识网络</h2>
    </div>
    <span class="required-hint">
      {{ result ? '已结合本次学习诊断动态映射' : '静态课程结构已接入' }}
    </span>
  </div>

  <div class="knowledge-overview-grid">
    <article v-for="item in knowledgeStats" :key="item.label" class="panel-card knowledge-stat-card">
      <p>{{ item.label }}</p>
      <strong>{{ item.value }}</strong>
      <span>{{ item.desc }}</span>
    </article>
  </div>

  <div class="knowledge-layout">
    <article class="panel-card knowledge-map-card">
      <div class="panel-heading">
        <div>
          <p class="section-kicker"></p>
          <h3>课程知识点关系图</h3>
        </div>
        <span class="panel-badge accent">可交互</span>
      </div>

      <div class="knowledge-legend">
        <span><i class="core"></i>核心课程</span>
        <span><i class="normal"></i>普通节点</span>
        <span><i class="recommended"></i>已命中资源</span>
        <span><i class="weak"></i>薄弱点</span>
      </div>

      <div class="knowledge-layers">
        <section v-for="layer in knowledgeLayers" :key="layer.name" class="knowledge-layer">
          <p>{{ layer.name }}</p>

          <div class="knowledge-node-row">
            <button
              v-for="node in layer.nodes"
              :key="node.key"
              type="button"
              class="knowledge-node"
              :class="[node.status, { selected: selectedKnowledgeKey === node.key, related: isKnowledgeNodeRelated(node) }]"
              @click="selectedKnowledgeKey = node.key"
            >
              <strong>{{ node.label }}</strong>
              <small>{{ node.short }}</small>
              <em v-if="node.weakCount">薄弱点 {{ node.weakCount }}</em>
              <em v-else-if="node.sourceCount">来源 {{ node.sourceCount }}</em>
            </button>
          </div>
        </section>
      </div>
    </article>

    <article class="panel-card knowledge-detail-card">
      <div class="panel-heading">
        <div>
          <p class="section-kicker"></p>
          <h3>{{ selectedKnowledgeNode?.label || '知识点详情' }}</h3>
        </div>
        <span class="panel-badge" :class="{ accent: selectedKnowledgeNode?.status === 'weak' }">
          {{ selectedKnowledgeNode?.statusText || '待评估' }}
        </span>
      </div>

      <p class="knowledge-desc">
        {{ selectedKnowledgeNode?.desc }}
      </p>

      <div class="knowledge-detail-list">
        <div>
          <p>先修依赖</p>
          <b>{{ formatArray(selectedKnowledgeNode?.prerequisites) }}</b>
        </div>

        <div>
          <p>关联知识</p>
          <b>{{ formatArray(selectedKnowledgeNode?.related) }}</b>
        </div>

        <div>
          <p>推荐学习动作</p>
          <b>{{ selectedKnowledgeNode?.action }}</b>
        </div>

        <div>
          <p>最近有效练习正确率</p>
          <b>{{ selectedKnowledgeNode?.masteryText }}</b>
        </div>
      </div>

      <div class="knowledge-source-box">
        <p>关联课程资料</p>
        <b>{{ selectedKnowledgeNode?.resource }}</b>
        <span>
          {{ selectedKnowledgeNode?.sourceCount ? `本次检索命中 ${selectedKnowledgeNode.sourceCount} 个相关片段` : '本次任务暂未命中该节点资料片段' }}
        </span>
      </div>

      <div class="knowledge-actions">
        <button type="button" class="secondary-button" @click="navigate('resources')">
          查看相关资源
        </button>
        <button type="button" class="secondary-button" @click="navigate('diagnosis')">
          查看薄弱点诊断
        </button>
      </div>
    </article>
  </div>

  <article class="panel-card knowledge-relation-card">
    <div class="panel-heading">
      <div>
        <p class="section-kicker"></p>
        <h3>知识点依赖关系</h3>
      </div>
    </div>

    <div class="relation-list">
      <div v-for="item in knowledgeRelations" :key="item.from + item.to">
        <span>{{ item.from }}</span>
        <i>→</i>
        <span>{{ item.to }}</span>
        <em>{{ item.reason }}</em>
      </div>
    </div>
  </article>
</section>

      <section v-else-if="activeView === 'evaluation'" class="evaluation-view">
        <div class="section-heading compact-heading">
          <div>
            <p class="section-kicker"></p>
            <h2>学习评估中心</h2>
          </div>
          <span class="required-hint">基于画像、诊断与题库生成阶段性反馈</span>
        </div>

        <div v-if="result" class="evaluation-grid">
          <article class="panel-card evaluation-score-card evaluation-overall">
            <p class="section-kicker">OVERALL SCORE</p>
            <h3>本次练习正确率</h3>

            <div class="score-ring" :style="{ '--score': evaluationScore ?? 0 }">
              <strong :class="{ 'assessment-pending': evaluationScore === null }">{{ evaluationScore === null ? '待评估' : evaluationScore }}</strong>
              <span v-if="evaluationScore !== null">/100</span>
            </div>

            <p class="evaluation-note">
              依据本次提交的服务端自动判分结果：答对 {{ summarizeAssessment(assessmentAnswers).correct }} / {{ assessmentAnswers.length }} 题。人工核验题不计分，未提交时待评估；该结果不代表整体学习能力。
            </p>
          </article>

          <article class="panel-card evaluation-card evaluation-abilities">
            <div class="panel-heading">
              <div>
                <p class="section-kicker">ABILITY PROFILE</p>
                <h3>各维度本次正确率</h3>
              </div>
            </div>

            <div class="ability-list">
              <div v-for="item in abilityEvaluation" :key="item.name" class="ability-row" :title="item.basis">
                <span>{{ item.name }}</span>
                <div class="ability-track">
                  <i :style="{ width: (item.score ?? 0) + '%' }"></i>
                </div>
                <b>{{ item.score === null ? '待评估' : item.score + '%' }}</b>
                <small class="assessment-basis">{{ item.basis }}</small>
              </div>
            </div>
          </article>

          <article class="panel-card evaluation-card evaluation-practice">
            <div class="panel-heading">
              <div>
                <p class="section-kicker"></p>
                <h3>最近练习结果</h3>
              </div>
              <span class="panel-badge" :class="{ accent: quizSubmitted }">
                {{ quizScoreLabel }}
              </span>
            </div>

            <div class="practice-result-card">
              <strong>{{ quizSubmitted ? `${quizStats.correct}/${quizStats.gradable}` : '尚未完成练习' }}</strong>
              <p>{{ practiceResultText }}</p>
              <button type="button" class="secondary-button" @click="navigate('resources')">
                去完成题库训练
              </button>
            </div>
          </article>

          <article class="panel-card evaluation-card full-width evaluation-mastery">
            <div class="panel-heading">
              <div>
                <p class="section-kicker"></p>
                <h3>知识点练习证据</h3>
              </div>
              <span class="panel-badge">{{ masteryList.length }} 项</span>
            </div>

            <div v-if="masteryList.length" class="mastery-list">
              <div v-for="item in masteryList" :key="item.name" class="mastery-item">
                <div>
                  <b>{{ item.name }}</b>
                  <p>{{ item.desc }}</p>
                </div>

                <div class="mastery-side">
                  <strong>{{ item.score === null ? '待评估' : item.score + '%' }}</strong>
                  <span :class="item.levelClass">{{ item.level }}</span>
                </div>
              </div>
            </div>

            <div v-else class="empty-inline">
              暂无知识点诊断数据。
            </div>
          </article>

          <article class="panel-card evaluation-card evaluation-coverage">
            <div class="panel-heading">
              <div>
                <p class="section-kicker"></p>
                <h3>练习覆盖情况</h3>
              </div>
              <span class="panel-badge accent">{{ quizList.length }} 题</span>
            </div>

            <div class="quiz-coverage">
              <div>
                <strong>{{ quizList.length || 0 }}</strong>
                <span>已生成练习题</span>
              </div>

              <p>
                {{ quizCoverageText }}
              </p>
            </div>
          </article>

          <article class="panel-card evaluation-card evaluation-feedback">
            <div class="panel-heading">
              <div>
                <p class="section-kicker">AI FEEDBACK</p>
                <h3>下一阶段学习建议</h3>
              </div>
            </div>

            <p class="evaluation-advice">
              {{ evaluationAdvice }}
            </p>

            <button type="button" class="secondary-button" @click="navigate('resources')">
              去资源工坊训练
            </button>
          </article>

          <article class="panel-card evaluation-card evaluation-profile-update">
            <div class="panel-heading">
              <div>
                <p class="section-kicker"></p>
                <h3>学习画像动态更新记录</h3>
              </div>
              <span class="panel-badge accent">已保存作答记录</span>
            </div>

            <div class="profile-update-list">
              <div v-for="item in profileUpdateRecords" :key="item.title">
                <span>{{ item.time }}</span>
                <div>
                  <b>{{ item.title }}</b>
                  <p>{{ item.desc }}</p>
                </div>
              </div>
            </div>
          </article>
        </div>

        <div v-else class="placeholder-view evaluation-empty">
          <div class="placeholder-icon">◌</div>
          <p class="section-kicker">WAITING FOR LEARNING DATA</p>
          <h2>请先生成一次学习方案</h2>
          <p>
            学习评估需要基于学习画像、薄弱点诊断和个性化题库生成。请先返回学习作战台，启动一次个性化学习任务。
          </p>
          <button type="button" class="secondary-button" @click="navigate('workspace')">
            返回学习作战台
          </button>
        </div>
      </section>

      <section v-else-if="activeView === 'history'" class="evaluation-view">
        <div class="section-heading compact-heading">
          <div><p class="section-kicker"></p><h2>学习历史</h2></div>
          <div class="history-toolbar">
            <label class="history-filter">
              <span>课程筛选</span>
              <select v-model="historyCourseFilter" class="course-select" title="按课程查看学习历史">
                <option :value="null">全部课程</option>
                <option v-for="course in historyCourseOptions" :key="course.id" :value="course.id">
                  {{ course.name }}（{{ course.planCount }} 份方案）
                </option>
              </select>
            </label>
            <button type="button" class="secondary-button compact-button" @click="loadStudentHistory">刷新记录</button>
          </div>
        </div>
        <article class="panel-card history-course-summary">
          <div>
            <p class="section-kicker">最近方案所属课程</p>
            <h3>{{ currentCourseLabel }}</h3>
            <p>{{ currentCourseDescription }}</p>
          </div>
          <div class="history-course-metrics">
            <span><b>{{ currentCourse?.builtin === false ? '课程包' : '内置' }}</b>来源</span>
            <span><b>{{ currentCourseChapterCount }}</b>章节</span>
            <span><b>{{ currentCourseTermCount }}</b>术语</span>
          </div>
        </article>
        <p v-if="historyCourseFilter !== null" class="history-scope-note">
          正在查看 {{ historyScopeName }} 的学习记录；辅导对话不区分课程，仍显示全部会话。
        </p>
        <div class="history-stat-strip">
          <article class="history-stat">
            <span class="history-stat-icon" aria-hidden="true">▤</span>
            <div><b>{{ filteredHistory.plans.length }}</b><small>完整方案</small></div>
          </article>
          <article class="history-stat">
            <span class="history-stat-icon" aria-hidden="true">✓</span>
            <div><b>{{ filteredHistory.quiz_history.length }}</b><small>测验记录</small></div>
          </article>
          <article class="history-stat">
            <span class="history-stat-icon" aria-hidden="true">✕</span>
            <div><b>{{ filteredHistory.wrong_answers.length }}</b><small>历史错题</small></div>
          </article>
          <article class="history-stat">
            <span class="history-stat-icon" aria-hidden="true">◍</span>
            <div><b>{{ studentHistory.conversations.length }}</b><small>辅导对话</small></div>
          </article>
        </div>
        <div v-if="historyLoading" class="placeholder-view"><p>正在读取学习记录...</p></div>
        <div v-else class="history-grid">
          <article class="panel-card history-card history-plan-card">
            <div class="panel-heading"><div><p class="section-kicker"></p><h3>完整学习方案</h3></div><span class="panel-badge">{{ filteredHistory.plans.length }}</span></div>
            <p v-if="planRestoreError" role="alert" class="empty-inline">{{ planRestoreError }}</p>
            <div v-if="filteredHistory.plans.length" class="history-list history-plan-list">
              <div v-for="plan in filteredHistory.plans" :key="plan.id" class="history-item history-plan-item">
                <div class="history-item-heading"><b>{{ plan.title }}</b><span>{{ plan.course_id ? courseName(plan.course_id) : '内置《数据结构》' }} · {{ formatHistoryTime(plan.create_time) }}</span></div>
                <button type="button" class="secondary-button compact-button" :disabled="loading || !!artifactLoading || restoringPlanId !== null" @click="openSavedPlan(plan.id)">
                  {{ restoringPlanId === plan.id ? '正在恢复…' : result?.plan_id === plan.id ? '继续学习当前方案' : '打开完整方案' }}
                </button>
              </div>
            </div>
            <p v-else class="empty-inline">{{ historyCourseFilter === null ? '暂无完整方案。新生成的方案会自动保存，之后可在这里继续学习。' : '该课程下暂无完整方案。' }}</p>
            <template v-if="filteredHistory.tasks.length">
              <h3>旧版学习路径与复习建议</h3>
              <p class="empty-inline">旧版记录仅保存了路径文字，未保存的题库和讲解无法恢复。</p>
              <div class="history-list history-plan-list"><div v-for="task in filteredHistory.tasks" :key="task.id" class="history-item history-plan-item"><div class="history-item-heading"><b>{{ task.title }}</b><span>{{ formatHistoryTime(task.create_time) }}</span></div><div class="markdown-content history-plan-markdown" v-html="renderMarkdown(stripDuplicateDayHeader(task.description))"></div></div></div>
            </template>
          </article>
          <article class="panel-card history-card history-assessment-card">
            <div class="panel-heading"><div><p class="section-kicker"></p><h3>测验记录</h3></div><span class="panel-badge">{{ filteredHistory.quiz_history.length }}</span></div>
            <div v-if="filteredHistory.quiz_history.length" class="history-list"><div v-for="attempt in filteredHistory.quiz_history" :key="attempt.id" class="history-item history-quiz-item"><div class="history-item-top"><b>{{ attempt.knowledge_point || '综合练习' }}</b><span class="history-quiz-score" :class="historyScoreTone(attempt)">{{ historyScoreLabel(attempt) }}</span></div><span>{{ formatHistoryTime(attempt.create_time) }}</span><p>{{ attempt.total_score > 0 ? `得分 ${attempt.score} / ${attempt.total_score}` : '待人工核验，不计自动分数' }}</p></div></div>
            <p v-else class="empty-inline">暂无测验记录。</p>
          </article>
          <article class="panel-card history-card history-programming-card">
            <div class="panel-heading"><h3>编程练习记录</h3></div>
            <p class="empty-inline">按题目查看已保存的代码、参考实现和 AI 评阅，继续修改下一版。</p>
            <button type="button" class="secondary-button compact-button" @click="navigate('programming')">打开编程练习</button>
          </article>
          <article class="panel-card history-card history-progress-card">
            <div class="panel-heading"><div><p class="section-kicker"></p><h3>资源进度</h3></div><span class="panel-badge">{{ filteredHistory.progress.length }}</span></div>
            <div v-if="filteredHistory.progress.length" class="history-list"><div v-for="item in filteredHistory.progress" :key="item.id" class="history-item history-progress-item"><div class="history-item-top"><b>{{ resourceTitle(item.resource_name) }}</b><span>{{ item.completed ? '已完成' : `${item.progress}%` }}</span></div><div class="history-progress-bar" role="progressbar" :aria-valuenow="item.completed ? 100 : Math.max(0, Math.min(100, Number(item.progress) || 0))" aria-valuemin="0" aria-valuemax="100"><i :style="{ width: (item.completed ? 100 : Math.max(0, Math.min(100, Number(item.progress) || 0))) + '%' }"></i></div></div></div>
            <p v-else class="empty-inline">暂无资源学习记录。</p>
          </article>
          <article class="panel-card history-card history-wrong-card">
            <div class="panel-heading"><div><p class="section-kicker"></p><h3>历史错题</h3></div><span class="panel-badge">{{ filteredHistory.wrong_answers.length }}</span></div>
            <div v-if="filteredHistory.wrong_answers.length" class="history-list">
              <div v-for="answer in filteredHistory.wrong_answers.slice(0, 3)" :key="answer.id" class="history-item history-wrong-item"><b>{{ answer.question }}</b><div class="history-answer-row"><span class="history-answer is-wrong">你的答案：{{ answer.student_answer || '未作答' }}</span><span class="history-answer is-right">正确答案：{{ answer.correct_answer }}</span></div></div>
              <details v-if="filteredHistory.wrong_answers.length > 3" class="history-wrong-more">
                <summary><span class="history-wrong-arrow" aria-hidden="true">▼</span><span class="history-wrong-expand">展开其余 {{ filteredHistory.wrong_answers.length - 3 }} 道错题</span><span class="history-wrong-collapse">收起其余错题</span></summary>
                <div v-for="answer in filteredHistory.wrong_answers.slice(3)" :key="answer.id" class="history-item history-wrong-item"><b>{{ answer.question }}</b><div class="history-answer-row"><span class="history-answer is-wrong">你的答案：{{ answer.student_answer || '未作答' }}</span><span class="history-answer is-right">正确答案：{{ answer.correct_answer }}</span></div></div>
              </details>
            </div>
            <p v-else class="empty-inline">暂无错题记录。</p>
          </article>
          <article class="panel-card history-card history-tutor-card">
            <div class="panel-heading"><div><p class="section-kicker"></p><h3>辅导对话</h3></div><span class="panel-badge">{{ studentHistory.conversations.length }}</span></div>
            <div v-if="studentHistory.conversations.length" class="history-list"><div v-for="conversation in studentHistory.conversations" :key="conversation.id" class="history-item history-tutor-item"><b>{{ conversation.title }}</b><span>{{ formatHistoryTime(conversation.create_time) }}</span><p><span class="history-pill">{{ conversation.messages.length }} 条消息</span></p><button type="button" class="secondary-button compact-button" :disabled="tutorLoading || tutorRestoring" @click="navigate('tutor'); openTutorConversation(conversation.id)">继续这段对话</button></div></div>
            <p v-else class="empty-inline">暂无辅导对话。</p>
          </article>
        </div>
      </section>

      <section v-else-if="activeView === 'collaboration'" class="collaboration-view">
        <div class="section-heading compact-heading"><div><p class="section-kicker"></p><h2>多智能体协作链路</h2></div><span class="required-hint">基于当前 MVP 已串联流程</span></div>
        <div class="agent-flow">
          <article v-for="(stage, index) in taskStages" :key="stage.key" class="agent-flow-card" :class="{ finished: result, running: loading && stage.status === 'running' }">
            <span>{{ String(index + 1).padStart(2, '0') }}</span>
            <h3>{{ stage.title }}</h3>
            <p>{{ stage.desc }}</p>
            <em>{{ result ? '已完成本次执行' : loading && stage.status === 'running' ? '正在执行' : '等待任务触发' }}</em>
          </article>
        </div>
        <div class="panel-card orchestration-note"><p class="section-kicker"></p><h3>从“单轮回答”到“学习闭环”</h3><p>系统以学习画像作为任务约束，通过 RAG 补充课程依据，再由诊断、规划、资源与审核智能体协同输出可执行学习方案。该模块展示的是当前前端已串联的任务流程，不额外虚构模型执行结果。</p></div>
      </section>

      <section v-else class="placeholder-view">
        <div class="placeholder-icon">⌁</div>
        <p class="section-kicker"></p>
        <h2>{{ pageMeta.title }}正在建设中</h2>
        <p>{{ pageMeta.desc }}</p>
        <button type="button" class="secondary-button" @click="navigate('workspace')">返回学习作战台</button>
      </section>
    </main>
  </div>
</template>

<script setup>
import AnimationPlayer from './AnimationPlayer.vue'
import LearningCoach from './LearningCoach.vue'
import QuestionSupport from './QuestionSupport.vue'
import ServiceStatus from './ServiceStatus.vue'
import CodeEditor from './CodeEditor.vue'
import ProgrammingPractice from './ProgrammingPractice.vue'
import { computed, nextTick, onBeforeUnmount, ref } from 'vue'

const defaultLearningMessage =
  '我是计算机科学与技术专业大二学生，正在学习数据结构。我的 C 语言基础一般，链表插入删除和二叉树遍历比较薄弱，尤其是不太理解指针变化和递归过程。我希望一周内完成复习，最好能给我图解、代码案例和练习题。'
const message = ref(defaultLearningMessage)
const loading = ref(false)
const error = ref('')
const result = ref(null)
const activeView = ref('workspace')
const resultTab = ref('overview')
const activeResourceKey = ref('design')
const animationInitialTopic = ref('')
const programmingQuestionId = ref(''), programmingInitialCode = ref(''), programmingInitialAttemptId = ref(null)
const learningCoach = ref(null)
const resourceDetailSection = ref(null)
const selectedPace = ref('7天冲刺')
const selectedResources = ref(['图解优先', '代码案例', '针对性练习'])
const progressPercent = ref(0)
const isRecording = ref(false)
const voiceSupported = ref(true)
const voiceHint = ref('点击语音输入后，请允许浏览器使用麦克风。')
const selectedQuizAnswers = ref({})
const quizSubmitted = ref(false)
const quizSubmitting = ref(false)
const quizGrading = ref(null)
const quizSubmissionRequest = ref(null)
const quizDraftStatus = ref('')
const quizAttempts = ref([])
const completedResourceKeys = ref([])
const artifactLoading = ref('')
const generatedArtifacts = ref([])
const qualityExpanded = ref(false)
const tutorInput = ref('')
const tutorLoading = ref(false)
const tutorIsRecording = ref(false)
const tutorVoiceHint = ref('点击语音提问，可以直接说出你的问题。')
const createWelcomeMessages = () => ([
  {
    id: 1,
    role: 'assistant',
    content: '你好，我是 知构学堂 智能辅导助手。你可以先生成学习方案，也可以直接问我数据结构中的概念、代码、错题和学习路径问题。',
    sources: []
  }
])
const tutorMessages = ref(createWelcomeMessages())
let tutorMessageId = 2
let recognition = null
let voiceBaseText = ''
let voiceFinalTranscript = ''
let keepVoiceListening = false
let voiceRestartTimer = null
let tutorRecognition = null
let tutorVoiceBaseText = ''
let tutorVoiceFinalTranscript = ''
let keepTutorVoiceListening = false
let tutorVoiceRestartTimer = null
const isAuthenticated = ref(false)
const authMode = ref('login')
const accessToken = ref('')
const courseOptions = ref([])
const activeCourseId = ref(null)
const ACTIVE_COURSE_KEY = 'eduagent.activeCourseId'
let courseChoiceExplicit = false
try {
  const savedCourse = sessionStorage.getItem(ACTIVE_COURSE_KEY)
  if (savedCourse !== null) {
    courseChoiceExplicit = true
    activeCourseId.value = savedCourse === '0' ? null : (Number(savedCourse) || null)
  }
} catch { /* 隐私模式下不可用 */ }
const courseNotice = ref('')
const historyCourseFilter = ref(null)
const currentCourse = ref(null)
const currentCourseProfile = ref(null)
const loginError = ref('')
const loginLoading = ref(false)
const currentUser = ref({ id: null, name: '演示学生' })
const accountProfile = ref(null)
const tutorConversationId = ref(null)
const tutorRestoring = ref(false), tutorNotice = ref(''), tutorPendingRequests = ref([])
let tutorInitialized = false, tutorSessionVersion = 0
const historyLoading = ref(false)
let historyRequestVersion = 0
const todayLearning = ref(null)
const connectionStatus = ref({state:'checking',day:null})
const dailyProgressLabel = computed(() => {
  const day=connectionStatus.value.day || new Date(Date.now()+8*60*60*1000).toISOString().slice(0,10)
  const today=todayLearning.value
  return today?.day===day && Array.isArray(today.tasks) ? `${today.tasks.filter(task=>task.done===true).length}/${today.tasks.length}` : '待同步'
})
function updateConnectionStatus(status) {
  const previousState=connectionStatus.value.state
  connectionStatus.value=status
  if(status.state==='online' && status.day && !historyLoading.value &&
    (todayLearning.value?.day!==status.day || previousState==='offline'))loadStudentHistory()
}
const restoringPlanId = ref(null)
const planRestoreError = ref('')
let planSelectionVersion = 0
const studentHistory = ref({ profile_evolution: null, review_queue: [], question_feedback: [], plans: [], tasks: [], quiz_history: [], wrong_answers: [], progress: [], conversations: [], generated_resources: [], history_courses: [] })

const activeCourseName = computed(() => activeCourseId.value ? courseName(activeCourseId.value) : '数据结构')
const historyScopeName = computed(() => historyCourseFilter.value === null ? '全部课程' : courseName(historyCourseFilter.value))
const currentCourseLabel = computed(() => currentCourse.value?.name || '数据结构')
const currentCourseChapterCount = computed(() => Array.isArray(currentCourseProfile.value?.chapters) ? currentCourseProfile.value.chapters.length : 0)
const currentCourseTermCount = computed(() => Array.isArray(currentCourseProfile.value?.terminology) ? currentCourseProfile.value.terminology.length : 0)
const currentCourseDescription = computed(() => {
  const course = currentCourse.value
  if (!course || course.builtin) return '当前按内置《数据结构》课程组织方案、题库与辅导；上传教材后可在课程库切换。'
  const summary = currentCourseProfile.value?.summary
  return summary || `正在使用课程 #${course.id} 的知识库与课程画像。`
})
const historyCourseOptions = computed(() => {
  const options = []
  const seen = new Set()
  const push = (id, name, planCount = 0) => {
    if (seen.has(id)) return
    seen.add(id)
    options.push({ id, name, planCount })
  }
  for (const item of studentHistory.value.history_courses || []) push(item.id, item.name, item.plan_count || 0)
  push(0, '内置《数据结构》')
  for (const course of courseOptions.value) push(course.id, course.name)
  return options.sort((first, second) => first.id - second.id)
})
const historyPlanCourses = computed(() => new Map(
  studentHistory.value.plans.map(plan => [plan.id, plan.course_id ?? 0])
))
function historyRecordCourse(item) {
  if (!item || typeof item !== 'object') return 0
  if (Object.prototype.hasOwnProperty.call(item, 'course_id')) return item.course_id ?? 0
  return historyPlanCourses.value.get(item.plan_id) ?? 0
}
const filteredHistory = computed(() => {
  const scope = historyCourseFilter.value
  const history = studentHistory.value
  const match = item => scope === null || historyRecordCourse(item) === scope
  return {
    plans: scope === null ? history.plans : history.plans.filter(plan => (plan.course_id ?? 0) === scope),
    tasks: scope === null || scope === 0 ? history.tasks : [],
    quiz_history: history.quiz_history.filter(match),
    wrong_answers: history.wrong_answers.filter(match),
    progress: history.progress.filter(match),
    question_feedback: history.question_feedback.filter(match),
    review_queue: history.review_queue.filter(match),
    generated_resources: history.generated_resources.filter(match)
  }
})
const resultCourseId = computed(() => {
  if (!result.value?.plan_id) return undefined
  if (Object.prototype.hasOwnProperty.call(result.value, 'course_id')) return result.value.course_id ?? null
  const plan = studentHistory.value.plans.find(item => item.id === result.value.plan_id)
  return plan ? (plan.course_id ?? null) : undefined
})
const resultCourseKnown = computed(() => resultCourseId.value !== undefined)
const resultCourseName = computed(() => resultCourseKnown.value ? courseName(resultCourseId.value) : '')
const resultCourseMismatch = computed(() =>
  resultCourseKnown.value && (activeCourseId.value ?? 0) !== (resultCourseId.value ?? 0))
const loginForm = ref({
  username: '',
  password: ''
})
const registerForm = ref({
  username: '',
  nickname: '',
  password: '',
  confirmPassword: ''
})
let accountController = new AbortController()

// Each login attempt owns its requests, including response parsing and follow-up requests.
function isCurrentAccount(controller) {
  return controller === accountController && !controller.signal.aborted
}

function resetAccountState() {
  accountController.abort()
  accountController = new AbortController()
  clearTimeout(voiceRestartTimer)
  clearTimeout(tutorVoiceRestartTimer)
  keepVoiceListening = false
  keepTutorVoiceListening = false
  for (const recognizer of [recognition, tutorRecognition]) {
    if (!recognizer) continue
    recognizer.onstart = recognizer.onresult = recognizer.onerror = recognizer.onend = null
    try { recognizer.abort() } catch { /* Recognition may already be stopped. */ }
  }
  recognition = tutorRecognition = null
  voiceBaseText = voiceFinalTranscript = tutorVoiceBaseText = tutorVoiceFinalTranscript = ''
  isRecording.value = tutorIsRecording.value = false
  voiceHint.value = '点击语音输入后，请允许浏览器使用麦克风。'
  tutorVoiceHint.value = '点击语音提问，可以直接说出你的问题。'
  isAuthenticated.value = false
  accessToken.value = ''
  try {
    sessionStorage.removeItem('eduagent.accessToken')
    sessionStorage.removeItem('eduagent.studentId')
    sessionStorage.removeItem('eduagent.username')
    sessionStorage.removeItem(ACTIVE_COURSE_KEY)
  } catch { /* 隐私模式下不可用 */ }
  currentUser.value = { id: null, name: '' }
  accountProfile.value = null
  todayLearning.value = null
  activeCourseId.value = null
  courseChoiceExplicit = false
  courseNotice.value = ''
  historyCourseFilter.value = null
  currentCourse.value = null
  currentCourseProfile.value = null
  connectionStatus.value = {state:'checking',day:null}
  planSelectionVersion++
  restoringPlanId.value = null
  planRestoreError.value = ''
  result.value = null
  message.value = defaultLearningMessage
  selectedPace.value = '7天冲刺'
  selectedResources.value = ['图解优先', '代码案例', '针对性练习']
  activeView.value = 'workspace'
  resultTab.value = 'overview'
  activeResourceKey.value = 'design'
  selectedKnowledgeKey.value = 'binary-tree'
  qualityExpanded.value = false
  error.value = loginError.value = ''
  loading.value = loginLoading.value = historyLoading.value = tutorLoading.value = false
  artifactLoading.value = ''
  selectedQuizAnswers.value = {}
  quizSubmitted.value = false
  quizGrading.value = null
  quizDraftStatus.value = ''
  animationInitialTopic.value = ''
  programmingQuestionId.value = programmingInitialCode.value = ''
  programmingInitialAttemptId.value = null
  learningCoach.value = null
  quizSubmissionRequest.value = null
  quizSubmitting.value = false
  quizAttempts.value = []
  completedResourceKeys.value = []
  generatedArtifacts.value = []
  tutorInput.value = ''
  tutorMessages.value = createWelcomeMessages()
  tutorMessageId = 2
  tutorConversationId.value = null
  tutorRestoring.value = false
  tutorNotice.value = ''
  tutorPendingRequests.value = []
  tutorInitialized = false
  tutorSessionVersion++
  studentHistory.value = { profile_evolution: null, review_queue: [], question_feedback: [], plans: [], tasks: [], quiz_history: [], wrong_answers: [], progress: [], conversations: [], generated_resources: [], history_courses: [] }
  loginForm.value = { username: '', password: '' }
  registerForm.value = { username: '', nickname: '', password: '', confirmPassword: '' }
  authMode.value = 'login'
  resetStages()
}

const activeNavKey = computed(() => {
  if (activeView.value !== 'workspace') return activeView.value
  if (!loading.value && result.value && ['profile', 'diagnosis', 'path', 'resources'].includes(resultTab.value)) {
    return resultTab.value
  }
  return 'workspace'
})

const primaryNav = [
  { key: 'workspace', label: '学习作战台', icon: '◈' },
  { key: 'tutor', label: '智能辅导', icon: '✦' },
  { key: 'profile', label: '学习画像', icon: '◎' },
  { key: 'diagnosis', label: '薄弱点诊断', icon: '⌁' },
  { key: 'path', label: '路径规划', icon: '↗' },
  { key: 'resources', label: '资源工坊', icon: '✦' },
  { key: 'programming', label: '编程练习', icon: '⌨' }
]

const secondaryNav = [
  { key: 'history', label: '学习历史', icon: '◷' },
  { key: 'knowledge', label: '知识网络', icon: '⌘' },
  { key: 'evaluation', label: '学习评估', icon: '◌' },
  { key: 'collaboration', label: '智能体协作', icon: '◇' }
]

const paceOptions = ['7天冲刺', '14天稳固', '考前复盘']
const resourceOptions = ['资源设计方案', 'PPT 大纲', '题库训练', '动画脚本', '实操案例', '实践项目']
const quickPrompts = [
  { label: '链表与指针', text: '我正在复习单链表插入、删除和反转，C 语言指针基础不牢，想在一周内通过图解、代码案例和练习题掌握。' },
  { label: '树与递归', text: '我对二叉树遍历和递归过程理解较弱，尤其容易混淆递归调用栈，希望获得循序渐进的讲解和针对性练习。' },
  { label: '期末冲刺', text: '我两周后要参加数据结构期末考试，线性表、树和图掌握不均衡，希望得到按优先级排序的复习路径和高频练习。' }
]

const taskStages = ref([
  { key: 'profile', title: '学习画像解析', desc: '', status: 'pending' },
  { key: 'rag1', title: '初次知识检索', desc: '', status: 'pending' },
  { key: 'diagnosis', title: '薄弱点诊断', desc: '', status: 'pending' },
  { key: 'rag2', title: '针对性知识检索', desc: '', status: 'pending' },
  { key: 'plan', title: '学习路径', desc: '', status: 'pending' },
  { key: 'doc', title: '讲解文档', desc: '', status: 'pending' },
  { key: 'mindmap', title: '思维导图', desc: '', status: 'pending' },
  { key: 'quiz', title: '练习题', desc: '', status: 'pending' },
  { key: 'code', title: '代码案例', desc: '', status: 'pending' },
  { key: 'reading', title: '拓展阅读', desc: '', status: 'pending' },
  { key: 'verify', title: '内容审核', desc: '', status: 'pending' },
  { key: 'save', title: '保存完整方案', desc: '', status: 'pending' }
])

const resultTabs = [
  { key: 'overview', label: '作战总览' },
  { key: 'profile', label: '学习画像' },
  { key: 'diagnosis', label: '薄弱点诊断' },
  { key: 'path', label: '学习路径' },
  { key: 'resources', label: '资源工坊' },
  { key: 'sources', label: '检索依据' }
]

const selectedKnowledgeKey = ref('binary-tree')

const knowledgeBaseNodes = [
  {
    key: 'data-structure',
    label: '数据结构',
    short: '课程总览',
    layer: '课程总览',
    resource: '课程知识库',
    desc: '数据结构研究数据的逻辑组织、存储方式和基本操作，是算法设计与程序开发的重要基础。',
    prerequisites: ['C语言基础', '程序设计基础'],
    related: ['线性结构', '树结构', '排序算法'],
    action: '先建立整体知识框架，再按线性结构、树结构和算法模块逐步学习。',
    keywords: ['数据结构', '课程', '算法', '结构']
  },
  {
    key: 'linked-list',
    label: '链表',
    short: '指针与节点',
    layer: '线性结构',
    resource: '01_链表.md',
    desc: '链表是一种通过指针连接节点的线性结构，重点在于理解节点、指针变化、插入和删除操作。',
    prerequisites: ['C语言指针', '结构体'],
    related: ['单链表', '插入删除', '反转链表'],
    action: '建议画出节点连接关系，重点观察插入和删除时指针的变化顺序。',
    keywords: ['链表', '单链表', '指针', '插入', '删除', '反转', '节点']
  },
  {
    key: 'stack',
    label: '栈',
    short: '后进先出',
    layer: '线性结构',
    resource: '02_栈和队列.md',
    desc: '栈是一种后进先出的线性结构，常用于括号匹配、表达式求值和递归调用过程理解。',
    prerequisites: ['线性表', '数组或链表'],
    related: ['递归', '调用栈', '表达式求值'],
    action: '重点理解入栈、出栈顺序，并用调用栈解释递归执行过程。',
    keywords: ['栈', '后进先出', 'LIFO', '入栈', '出栈', '递归', '调用栈']
  },
  {
    key: 'queue',
    label: '队列',
    short: '先进先出',
    layer: '线性结构',
    resource: '02_栈和队列.md',
    desc: '队列是一种先进先出的线性结构，常用于层序遍历、广度优先搜索和任务调度。',
    prerequisites: ['线性表', '数组或链表'],
    related: ['层序遍历', 'BFS', '循环队列'],
    action: '建议结合二叉树层序遍历理解队列的入队和出队过程。',
    keywords: ['队列', '先进先出', 'FIFO', '入队', '出队', '层序遍历', 'BFS']
  },
  {
    key: 'binary-tree',
    label: '二叉树',
    short: '树形结构',
    layer: '树结构',
    resource: '03_二叉树.md',
    desc: '二叉树是每个节点最多有两个孩子的树结构，重点在于理解根节点、左子树、右子树和遍历规则。',
    prerequisites: ['递归思想', '指针基础'],
    related: ['前序遍历', '中序遍历', '后序遍历', '层序遍历'],
    action: '建议先画树，再分别写出前序、中序、后序和层序遍历结果。',
    keywords: ['二叉树', '树', '根节点', '叶子节点', '完全二叉树', '满二叉树']
  },
  {
    key: 'tree-traversal',
    label: '二叉树遍历',
    short: '根左右',
    layer: '树结构',
    resource: '03_二叉树.md',
    desc: '二叉树遍历包括前序、中序、后序和层序遍历，核心区别在于根节点的访问时机。',
    prerequisites: ['二叉树', '递归思想'],
    related: ['前序遍历', '中序遍历', '后序遍历', '层序遍历'],
    action: '重点比较根节点在不同遍历顺序中的位置，并用小树反复推导。',
    keywords: ['二叉树遍历', '前序遍历', '先序遍历', '中序遍历', '后序遍历', '层序遍历', '根左右', '左根右', '左右根']
  },
  {
    key: 'recursion',
    label: '递归',
    short: '调用过程',
    layer: '算法基础',
    resource: '03_二叉树.md',
    desc: '递归是解决树结构问题的重要思想，关键在于递归终止条件、递归调用和返回过程。',
    prerequisites: ['函数调用', '条件判断'],
    related: ['调用栈', '二叉树遍历', '分治思想'],
    action: '建议画出递归调用栈，标出每次进入函数、返回函数和执行输出的位置。',
    keywords: ['递归', '递归终止条件', '递归调用', '调用栈', '返回过程']
  },
  {
    key: 'sorting',
    label: '排序算法',
    short: '比较与交换',
    layer: '算法基础',
    resource: '04_排序算法.md',
    desc: '排序算法用于按照一定规则重新排列数据，重点包括排序过程、时间复杂度和稳定性。',
    prerequisites: ['数组', '循环', '比较交换'],
    related: ['冒泡排序', '快速排序', '归并排序'],
    action: '建议通过手算数组变化过程理解不同排序算法的执行步骤。',
    keywords: ['排序', '排序算法', '冒泡排序', '快速排序', '归并排序', '稳定性', '时间复杂度']
  }
]

const knowledgeRelations = [
  { from: 'C语言指针', to: '链表', reason: '链表节点依靠指针连接，指针基础直接影响链表操作理解。' },
  { from: '链表', to: '栈 / 队列', reason: '栈和队列可以基于顺序结构或链式结构实现。' },
  { from: '递归', to: '二叉树遍历', reason: '前序、中序、后序遍历通常依靠递归思想实现。' },
  { from: '队列', to: '层序遍历', reason: '二叉树层序遍历需要用队列保存下一层待访问节点。' },
  { from: '数组', to: '排序算法', reason: '多数基础排序算法以数组为主要操作对象。' }
]

const knowledgeGraphNodes = computed(() => {
  return knowledgeBaseNodes.map((node) => {
    const weakMatches = diagnosisList.value.filter((item) => {
      const text = `${item.knowledge_point || ''} ${item.problem || ''} ${item.reason || ''}`
      return matchKnowledgeText(node, text)
    })

    const quizMatches = quizList.value.filter((item) => {
      const text = `${item.knowledge_point || ''} ${item.question || ''} ${item.analysis || ''}`
      return matchKnowledgeText(node, text)
    })

    const sourceMatches = knowledgeSources.value.filter((source) => {
      const text = `${source.filename || ''} ${source.name || ''} ${source.chunk_id || ''} ${source.id || ''}`
      return matchKnowledgeText(node, text)
    })

    let status = 'normal'
    if (node.key === 'data-structure') {
      status = 'core'
    }
    if (sourceMatches.length || quizMatches.length) {
      status = 'recommended'
    }
    if (weakMatches.length) {
      status = 'weak'
    }

    const patterns = {'linked-list':/链表/,stack:/栈/,queue:/队列/,'binary-tree':/树|堆|哈夫曼/,
      'tree-traversal':/树.*遍历|前序|先序|中序|后序|层序/,recursion:/递归/,sorting:/排序/}
    const evidence=profileEvolution.value.topics.filter(topic=>topic.latest?.total>0 &&
      (node.key==='data-structure' || patterns[node.key]?.test(topic.name)))
    const total=evidence.reduce((sum,topic)=>sum+topic.latest.total,0)
    const correct=evidence.reduce((sum,topic)=>sum+topic.latest.correct,0)
    if(total)status=correct<total ? 'weak' : node.key==='data-structure' ? 'core' : 'recommended'

    return {
      ...node,
      weakCount: weakMatches.length,
      quizCount: quizMatches.length,
      sourceCount: sourceMatches.length,
      status,
      statusText:
        status === 'weak'
            ? (total ? '仍需复习' : '诊断提示薄弱')
          : status === 'recommended'
            ? '已命中'
            : status === 'core'
              ? '课程核心'
              : '待学习',
      masteryText: total ? `${Math.round(correct/total*100)}%（答对 ${correct}/${total} 题）` : '待评估 · 暂无有效作答证据'
    }
  })
})

const knowledgeLayers = computed(() => {
  const layerOrder = ['课程总览', '线性结构', '树结构', '算法基础']

  return layerOrder
    .map((layer) => ({
      name: layer,
      nodes: knowledgeGraphNodes.value.filter((node) => node.layer === layer)
    }))
    .filter((layer) => layer.nodes.length)
})

const selectedKnowledgeNode = computed(() => {
  return knowledgeGraphNodes.value.find((node) => node.key === selectedKnowledgeKey.value) || knowledgeGraphNodes.value[0]
})

function isKnowledgeNodeRelated(node) {
  const selected = selectedKnowledgeNode.value
  if (!selected || node.key === selected.key) return false

  const selectedRelations = [...(selected.prerequisites || []), ...(selected.related || [])]
  const nodeRelations = [...(node.prerequisites || []), ...(node.related || [])]

  return selectedRelations.some((label) => node.label.includes(label) || String(label).includes(node.label))
    || nodeRelations.some((label) => selected.label.includes(label) || String(label).includes(selected.label))
}

const knowledgeStats = computed(() => {
  const weakCount = knowledgeGraphNodes.value.filter((node) => node.status === 'weak').length
  const sourceHitCount = knowledgeGraphNodes.value.filter((node) => node.sourceCount > 0).length
  const quizHitCount = knowledgeGraphNodes.value.filter((node) => node.quizCount > 0).length

  return [
    {
      label: '课程节点',
      value: knowledgeBaseNodes.length,
      desc: '已接入基础知识结构'
    },
    {
      label: '薄弱点映射',
      value: result.value ? weakCount : '待生成',
      desc: result.value ? '来自本次诊断结果' : '生成方案后自动标记'
    },
    {
      label: '检索命中',
      value: result.value ? sourceHitCount : '待检索',
      desc: '根据 RAG 来源映射'
    },
    {
      label: '练习覆盖',
      value: result.value ? quizHitCount : '待训练',
      desc: '根据题库知识点映射'
    }
  ]
})

function matchKnowledgeText(node, text) {
  if (!text) return false

  const target = String(text)
  return [node.label, ...(node.keywords || [])].some((keyword) => keyword && target.includes(keyword))
}

const diagnosisList = computed(() => {
  const diagnosis = result.value?.diagnosis
  if (!diagnosis) return []
  if (Array.isArray(diagnosis.diagnosis)) return diagnosis.diagnosis
  if (Array.isArray(diagnosis.weak_points_analysis)) return diagnosis.weak_points_analysis
  if (Array.isArray(diagnosis)) return diagnosis
  return []
})

const quizList = computed(() => {
  const quiz = result.value?.resources?.quiz
  if (!quiz) return []
  if (Array.isArray(quiz.questions)) return quiz.questions
  if (Array.isArray(quiz)) return quiz
  return []
})

const knowledgeSources = computed(() => {
  const sources = result.value?.knowledge_sources
  return Array.isArray(sources) ? sources : []
})

const highPriorityCount = computed(() => {
  return diagnosisList.value.filter((item) => String(item.priority || '').includes('高')).length
})

const gradableQuizItems = computed(() => {
  return quizList.value.filter((question) => isQuestionGradable(question))
})

const quizStats = computed(() => {
  const total = quizList.value.length
  const gradable = quizGrading.value?.total_score ?? gradableQuizItems.value.length
  const answered = quizList.value.filter((_, index) => String(selectedQuizAnswers.value[index] || '').trim()).length
  const correct = quizSubmitted.value
    ? (quizGrading.value?.score ?? 0)
    : 0
  const wrong = quizSubmitted.value ? Math.max(0, gradable - correct) : 0
  const scorePercent = quizGrading.value
    ? quizGrading.value.score_percent
    : gradable ? Math.round((correct / gradable) * 100) : null

  return { total, gradable, answered, correct, wrong, scorePercent }
})

const quizScoreLabel = computed(() => {
  if (!quizSubmitted.value) return '待提交'
  return quizStats.value.gradable ? `${quizStats.value.scorePercent}%` : '待人工核验'
})

const wrongKnowledgePoints = computed(() => {
  if (!quizSubmitted.value) return []
  if (quizGrading.value) return quizGrading.value.wrong_points || []

  const points = quizList.value
    .filter((question, index) => isQuestionGradable(question) && !isQuizAnswerCorrect(question, index))
    .map((question) => question.knowledge_point || '未标注知识点')
    .filter(Boolean)

  return [...new Set(points)]
})

const resourceCompletionPercent = computed(() => {
  const total = multimodalResources.value.length || 1
  return Math.round((completedResourceKeys.value.length / total) * 100)
})

// Only server-graded answers from the current submission count as evidence.
const assessmentAnswers = computed(() => {
  if (!quizSubmitted.value || !Array.isArray(quizGrading.value?.answers)) return []
  return quizGrading.value.answers.filter(answer => answer.gradable === true && typeof answer.is_correct === 'boolean')
})
function summarizeAssessment(answers) {
  const total = answers.length
  const correct = answers.filter(answer => answer.is_correct).length
  return { total, correct, score: total ? Math.round(correct / total * 100) : null }
}
const evaluationScore = computed(() => summarizeAssessment(assessmentAnswers.value).score)
const abilityEvaluation = computed(() => [
  { name: '线性结构', pattern: /线性|链表|顺序表|数组|栈|队列/ },
  { name: '树结构', pattern: /树|堆|哈夫曼/ },
  { name: '图结构', pattern: /图|最短路径|拓扑|生成树/ },
  { name: '排序与查找', pattern: /排序|查找|搜索|散列|哈希/ },
  { name: '递归与复杂度', pattern: /递归|复杂度/ }
].map(({ name, pattern }) => {
  const evidence = summarizeAssessment(assessmentAnswers.value.filter(answer => pattern.test(answer.knowledge_point || '')))
  return { name, ...evidence, basis: evidence.total ? `本次答对 ${evidence.correct}/${evidence.total} 题` : '本次尚无可自动判分的对应题目' }
}))

const masteryList = computed(() => {
  const names = [...new Set([
    ...diagnosisList.value.map(item => item.knowledge_point).filter(Boolean),
    ...assessmentAnswers.value.map(answer => answer.knowledge_point).filter(point => point && point !== '未标注知识点')
  ])]
  return names.map(name => {
    const evidence = summarizeAssessment(assessmentAnswers.value.filter(answer => answer.knowledge_point === name))
    return { name, ...evidence,
      desc: evidence.total ? `本次答对 ${evidence.correct}/${evidence.total} 题，仅反映本次练习表现。` : '暂无该知识点的自动判分证据，诊断优先级不换算为掌握分数。',
      level: evidence.total ? '本次正确率' : '待评估',
      levelClass: evidence.total ? (evidence.correct < evidence.total ? 'warning' : 'success') : 'warning' }
  })
})

const quizCoverageText = computed(() => {
  if (!quizList.value.length) {
    return '当前后端尚未返回结构化题库，建议检查 resources.quiz 字段。'
  }

  const points = quizList.value
    .map((item) => item.knowledge_point)
    .filter(Boolean)

  const uniquePoints = [...new Set(points)]

  if (quizSubmitted.value) {
    if (!quizStats.value.gradable) return '本次作答已保存，题目均待人工核验，不计入自动评分。'
    const wrongText = wrongKnowledgePoints.value.length ? `，错题集中在 ${wrongKnowledgePoints.value.join('、')}` : '，本次未发现明显错题知识点'
    return `当前题库已完成一次练习，自动判分 ${quizStats.value.scorePercent}%${wrongText}。`
  }

  if (!uniquePoints.length) {
    return '题库已生成，但暂未标注知识点字段，可后续优化题库结构。'
  }

  return `当前题库覆盖 ${uniquePoints.join('、')} 等知识点，可用于后续学习效果检测。`
})

const practiceResultText = computed(() => {
  if (!quizList.value.length) return '后端暂未返回题库，无法进行练习评估。'
  if (!quizSubmitted.value) return '题库已生成，但还没有提交练习。提交后系统会统计得分、错题知识点，并同步更新学习评估。'
  if (!quizStats.value.gradable) return '本次作答已保存，全部题目待人工核验，暂不评定掌握程度。'
  if (!wrongKnowledgePoints.value.length) return '本次练习表现较好，建议继续完成代码案例和拓展阅读，巩固迁移应用能力。'
  return `本次错题主要集中在 ${wrongKnowledgePoints.value.join('、')}，建议回到资源工坊复习对应讲解和代码案例。`
})

const profileUpdateRecords = computed(() => {
  if (profileEvolution.value.timeline.length) return profileEvolution.value.timeline.map(entry => ({
    time: formatHistoryTime(entry.time), title: `第 ${entry.version} 次画像更新`,
    desc: entry.changes.join('；')
  }))
  return [{ time: '等待练习', title: '画像尚无逐题评估依据', desc: '完成练习后会保存每次更新，形成知识点表现和复习重点的变化记录。' }]
})

const evaluationAdvice = computed(() => {
  if (!result.value) {
    return '完成一次学习任务后，系统会根据画像、诊断和练习题生成阶段性评估。'
  }

  if (quizSubmitted.value && wrongKnowledgePoints.value.length) {
    return `当前建议优先复盘 ${wrongKnowledgePoints.value.join('、')}。先回看资源工坊中的讲解文档和代码案例，再重做错题并补充一轮智能辅导追问。`
  }

  if (!diagnosisList.value.length) {
    return '当前未发现结构化薄弱点，可继续通过题库训练和代码实践巩固学习效果。'
  }

  const points = diagnosisList.value
    .map((item) => item.knowledge_point)
    .filter(Boolean)
    .slice(0, 3)
    .join('、')

  return `当前建议优先突破 ${points || '关键薄弱知识点'}。可以先查看资源工坊中的讲解文档和动画脚本，再完成个性化题库训练，最后通过代码案例进行实践巩固。`
})

const resourcePackSummary = computed(() => [
  { key: 'design', mark: '案', title: '资源设计方案', status: result.value ? '已编排' : '待生成' },
  { key: 'slides', mark: 'PPT', title: '个性化课件', status: latestPpt.value ? 'PPT 已生成' : result.value ? '可生成' : '待生成' },
  { key: 'quiz', mark: '题', title: '训练题库', status: quizList.value.length ? `${quizList.value.length} 道题` : '待补充' },
  { key: 'media', mark: '动', title: '数据结构动画', status: latestAnimation.value ? '动画已生成' : result.value ? '可生成' : '待生成' },
  { key: 'case', mark: '做', title: '实操案例', status: hasResource('code') ? '含代码' : '待补充' },
  { key: 'project', mark: '项', title: '实践项目材料', status: result.value ? '已编排' : '待生成' }
])

const multimodalResources = computed(() => [
  {
    key: 'design',
    mark: '案',
    type: '',
    title: '资源设计方案',
    status: '可交付',
    desc: '说明本资源包面向的学习者、学习目标、资源组合和使用顺序。',
    points: ['学习目标', '资源矩阵', '使用路径']
  },
  {
    key: 'slides',
    mark: 'PPT',
    type: '',
    title: '个性化 PPT 课件',
    status: latestPpt.value ? '已生成' : '可生成',
    desc: '把学习路径与薄弱点自动排版为可直接下载和编辑的 PowerPoint 课件。',
    points: ['封面', '知识讲解', '课堂练习']
  },
  {
    key: 'quiz',
    mark: '题',
    type: '',
    title: '个性化题库',
    status: quizList.value.length ? `${quizList.value.length} 题` : '待补充',
    desc: '按知识点和难度组织训练题，支持导出 JSON 进入评测模块。',
    points: ['题干', '答案', '解析']
  },
  {
    key: 'media',
    mark: '动',
    type: '',
    title: '数据结构动画',
    status: '可交互播放',
    desc: '分步观察链表指针、三种树遍历和冒泡排序，可暂停、单步查看并下载 GIF。',
    points: ['单步控制', '调用栈与伪代码', 'GIF 下载']
  },
  {
    key: 'case',
    mark: '做',
    type: '',
    title: '实操案例材料',
    status: hasResource('code') ? '含代码' : '待补充',
    desc: '把代码案例组织为可跟练任务，包含操作步骤、观察点和调试提示。',
    points: ['任务步骤', '代码实验', '调试提示']
  },
  {
    key: 'project',
    mark: '项',
    type: '',
    title: '实践项目学习材料',
    status: '项目包',
    desc: '把学习内容沉淀成小型项目，包含需求、里程碑、验收标准和扩展方向。',
    points: ['项目需求', '里程碑', '验收标准']
  }
])

const activeResource = computed(() => {
  return multimodalResources.value.find((item) => item.key === activeResourceKey.value) || multimodalResources.value[0]
})

const activeResourceContent = computed(() => buildResourceContent(activeResourceKey.value))
const planHtml = computed(() => renderMarkdown(stripDuplicateDayHeader(unwrapMarkdownDocument(displayValue(result.value?.plan, '后端暂未返回学习路径。')))))
const activeResourceHtml = computed(() => renderMarkdown(activeResourceContent.value))
const latestPpt = computed(() => generatedArtifacts.value.find((item) => item.resource_type === 'ppt'))
const latestAnimation = computed(() => generatedArtifacts.value.find((item) => item.resource_type === 'animation'))

async function showResourceContent(key) {
  const controller = accountController
  activeResourceKey.value = key
  await nextTick()
  if (!isCurrentAccount(controller)) return
  resourceDetailSection.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

// 将后端审核结果统一整理为前端可分条展示的数据。
// 同时兼容旧字段 problems / suggestions 和后续推荐的 issues 结构。
const qualityReview = computed(() => normalizeQualityReview(result.value?.verify))
const qualityChecks = computed(() => [
  { label: knowledgeSources.value.length ? '已提供检索来源（不代表内容已验证）' : '尚未提供检索来源', state: knowledgeSources.value.length ? 'passed' : 'review' },
  { label: `模型审核：${qualityReview.value.status}`, state: qualityReview.value.statusClass === 'success' ? 'passed' : 'review' },
  { label: '题目答案与代码运行仍建议人工复核', state: 'review' }
])

const profileEvolution = computed(() => studentHistory.value.profile_evolution || {
  version: 0, topics: [], timeline: [], latest: null, review_points: [], legacy_attempts: 0
})

const profileRadarAxes = computed(() => [
  { name: '线性结构', pattern: /线性|链表|顺序表|数组|栈|队列/, labelX: 180, labelY: 25 },
  { name: '树结构', pattern: /树|堆|哈夫曼/, labelX: 315, labelY: 124 },
  { name: '图结构', pattern: /图|最短路径|拓扑|生成树/, labelX: 268, labelY: 294 },
  { name: '排序与查找', pattern: /排序|查找|搜索|散列|哈希/, labelX: 92, labelY: 294 },
  { name: '递归与复杂度', pattern: /递归|复杂度/, labelX: 45, labelY: 124 }
].map(axis => {
  const topics = profileEvolution.value.topics.filter(topic => topic.latest?.total > 0 && axis.pattern.test(topic.name))
  const total = topics.reduce((sum,topic) => sum+topic.latest.total,0)
  const correct = topics.reduce((sum,topic) => sum+topic.latest.correct,0)
  const comparable = topics.length > 0 && topics.every(topic => topic.previous?.total > 0)
  const previousTotal = comparable ? topics.reduce((sum,topic) => sum+topic.previous.total,0) : 0
  const previousCorrect = comparable ? topics.reduce((sum,topic) => sum+topic.previous.correct,0) : 0
  return { ...axis, total, correct, score: total ? Math.round(correct/total*100) : null,
    previous: previousTotal ? Math.round(previousCorrect/previousTotal*100) : null }
}))
function radarPoint(index,score) {
  const angle = (-90+index*72)*Math.PI/180
  const radius = 110*score/100
  return { x: 180+Math.cos(angle)*radius, y: 170+Math.sin(angle)*radius }
}
function radarCoordinates(index,score) {
  const point = radarPoint(index,score)
  return `${point.x},${point.y}`
}
function radarPolygon(score) { return [0,1,2,3,4].map(index => radarCoordinates(index,score)).join(' ') }

const profileRows = computed(() => {
  const profile = accountProfile.value || result.value?.profile || {}
  return [
    { label: '专业背景', value: profile.major },
    { label: '年级阶段', value: profile.grade },
    { label: '当前课程', value: profile.course },
    { label: '编程基础', value: profile.programming_foundation },
    { label: '课程基础', value: profile.course_level },
    { label: '学习目标', value: formatLearningGoal(profile.learning_goal) },
    { label: '当前复习重点', value: profileEvolution.value.version ? (profileEvolution.value.review_points.length ? profileEvolution.value.review_points : '暂无自动判分错题；待核验题仍需复核') : profile.weak_points },
    { label: '学习偏好', value: profile.learning_preference },
    { label: '资源偏好', value: profile.resource_preference },
    { label: '学习周期', value: profile.time_arrangement }
  ]
})

const tutorQuickPrompts = computed(() => {
  const points = diagnosisList.value.map((item) => item.knowledge_point).filter(Boolean)
  if (points.length) {
    return [
      `请用图解思路讲一下${points[0]}`,
      `围绕${points[0]}出一道追问题`,
      '帮我总结本次错题应该怎么复习',
      '请解释递归调用栈应该怎么看'
    ]
  }

  return ['二叉树遍历怎么理解？', '递归终止条件为什么重要？', '链表插入删除哪里容易错？', '怎么安排数据结构复习？']
})

const tutorContextCards = computed(() => {
  const weakPoints = diagnosisList.value.map((item) => item.knowledge_point).filter(Boolean)
  const sourceNames = knowledgeSources.value.map((source) => source.filename || source.name).filter(Boolean)

  return [
    {
      label: '当前薄弱点',
      value: weakPoints.length ? weakPoints.join('、') : '等待诊断',
      desc: weakPoints.length ? '回答会优先围绕这些知识点展开' : '生成学习方案后可获得更精准辅导'
    },
    {
      label: '题库练习',
      value: quizSubmitted.value ? quizScoreLabel.value : quizList.value.length ? `${quizList.value.length} 题待提交` : '暂无题库',
      desc: quizSubmitted.value ? practiceResultText.value : '提交练习后可结合错题追问'
    },
    {
      label: '知识来源',
      value: sourceNames.length ? [...new Set(sourceNames)].join('、') : '暂无来源',
      desc: knowledgeSources.value.length ? `已记录 ${knowledgeSources.value.length} 条 RAG 来源` : '生成方案后可显示检索依据'
    }
  ]
})

const pageMeta = computed(() => {
  const map = {
    workspace: { title: '学习作战台', desc: '围绕一条真实的学习任务生成个性化方案。' },
    tutor: { title: '智能辅导', desc: '围绕知识点、错题、代码和学习路径进行持续追问。' },
    programming: { title: '编程练习', desc: '用 C 语言实现数据结构，保存每一版代码并获得修改建议。' },
    profile: { title: result.value ? '学习画像' : '学习画像', desc: '生成学习任务后，将在此呈现你的动态学习画像。' },
    diagnosis: { title: result.value ? '薄弱点诊断' : '薄弱点诊断', desc: '生成学习任务后，将在此呈现知识点薄弱环节与干预建议。' },
    path: { title: result.value ? '路径规划' : '路径规划', desc: '生成学习任务后，将在此呈现按优先级编排的学习路径。' },
    resources: { title: result.value ? '资源工坊' : '资源工坊', desc: '生成学习任务后，将在此呈现讲解、代码、练习与阅读资源。' },
    knowledge: { title: '知识网络', desc: '等待课程知识图谱数据接入后展示。' },
    history: { title: '学习历史', desc: '查看当前账号保存的学习方案、测验、资源进度与辅导记录，可按课程筛选。' },
    evaluation: { title: '学习评估', desc: '该模块将结合练习结果与学习行为形成成长反馈。' },
    collaboration: { title: '智能体协作', desc: '展示当前 MVP 中各智能体的任务编排关系。' }
  }
  return map[activeView.value] || map.workspace
})

async function login() {
  const username = loginForm.value.username.trim()
  const password = loginForm.value.password
  if (!username || !password) {
    loginError.value = '请输入账号和密码。'
    return
  }
  resetAccountState()
  loginForm.value.username = username
  await authenticate(username, password, accountController)
}

async function authenticate(username, password, controller) {
  if (!isCurrentAccount(controller)) return
  loginLoading.value = true
  try {
    const response = await apiFetch('/api/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password })
    }, controller)
    if (!response.ok) throw new Error(await getBackendErrorMessage(response) || '登录失败')
    const payload = await response.json()
    if (!isCurrentAccount(controller)) return
    accessToken.value = payload.access_token || ''
    try {
      sessionStorage.setItem('eduagent.accessToken', accessToken.value)
      sessionStorage.setItem('eduagent.studentId', String(payload.student_id))
      sessionStorage.setItem('eduagent.username', username)
    } catch { /* 隐私模式下不可用 */ }
    currentUser.value = { id: String(payload.student_id), name: username }
    isAuthenticated.value = true
    restorePendingTutorRequests()
    await loadCourseOptions()
    await loadStudentHistory()
    if (!isCurrentAccount(controller)) return
    window.scrollTo({ top: 0, behavior: 'smooth' })
  } catch (err) {
    if (!isCurrentAccount(controller)) return
    loginError.value = describeRequestError(err, '登录失败，请检查账号和密码。')
  } finally {
    if (isCurrentAccount(controller)) loginLoading.value = false
  }
}

function showRegister() {
  resetAccountState()
  authMode.value = 'register'
}

function showLogin() {
  resetAccountState()
}

async function register() {
  loginError.value = ''
  const { username, nickname, password, confirmPassword } = registerForm.value

  if (!username || !nickname || !password || !confirmPassword) {
    loginError.value = '请完整填写注册信息。'
    return
  }
  if (password.length < 8 || password.length > 128 || !password.trim()) {
    loginError.value = '密码须为 8–128 位，且不能全部为空白。'
    return
  }
  if (password !== confirmPassword) {
    loginError.value = '两次输入的密码不一致。'
    return
  }

  resetAccountState()
  const controller = accountController
  authMode.value = 'register'
  loginLoading.value = true
  try {
    const response = await apiFetch('/api/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, nickname, password })
    })
    if (!response.ok) throw new Error(await getBackendErrorMessage(response) || '注册失败')
    if (!isCurrentAccount(controller)) return
    await authenticate(username, password, controller)
  } catch (err) {
    if (!isCurrentAccount(controller)) return
    loginError.value = describeRequestError(err, '注册失败，请稍后重试。')
  } finally {
    if (isCurrentAccount(controller)) loginLoading.value = false
  }
}

function logout() {
  const token = accessToken.value
  if (token) {
    // Revocation uses the captured token, independently of requests being cancelled.
    fetch('/api/logout', { method: 'POST', headers: { Authorization: `Bearer ${token}` }, keepalive: true }).catch(() => {})
  }
  resetAccountState()
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

function apiFetch(url, options = {}, controller = accountController) {
  if (!isCurrentAccount(controller)) return Promise.reject(new DOMException('Account changed', 'AbortError'))
  const headers = new Headers(options.headers || {})
  if (accessToken.value) headers.set('Authorization', `Bearer ${accessToken.value}`)
  if(!options.signal)return fetch(url, { ...options, headers, signal: controller.signal })
  return fetch(url,{...options,headers,signal:AbortSignal.any([controller.signal,options.signal])})
}

function authorizedResourceUrl(url) {
  if (!url || !accessToken.value) return url || ''
  const separator = url.includes('?') ? '&' : '?'
  return `${url}${separator}access_token=${encodeURIComponent(accessToken.value)}`
}

async function loadStudentHistory() {
  const controller = accountController
  const selectionVersion = planSelectionVersion
  const chatVersion = tutorSessionVersion
  if (!currentUser.value.id) return
  const requestVersion=++historyRequestVersion
  historyLoading.value = true
  try {
    const response = await apiFetch(`/api/student/${encodeURIComponent(currentUser.value.id)}`)
    if (response.status === 401) {
      logout()
      loginError.value = '登录状态已过期，请重新登录。'
      return
    }
    if (!response.ok) throw new Error(await getBackendErrorMessage(response))
    const payload = await response.json()
    if (!isCurrentAccount(controller) || requestVersion!==historyRequestVersion) return
    planRestoreError.value = ''
    todayLearning.value = payload.today || null
    currentCourse.value = payload.course || null
    currentCourseProfile.value = payload.course_profile && typeof payload.course_profile === 'object' ? payload.course_profile : null
    studentHistory.value = {
      question_feedback: payload.question_feedback || [],
      review_queue: payload.review_queue || [],
      profile_evolution: payload.profile_evolution || null,
      history_courses: payload.history_courses || [],
      plans: payload.plans || [],
      tasks: payload.tasks || [], quiz_history: payload.quiz_history || [],
      wrong_answers: payload.wrong_answers || [], progress: payload.progress || [], conversations: payload.conversations || [], generated_resources: payload.generated_resources || []
    }
    // 用户没有手动选过课程时，默认跟随最近方案所属课程，避免刷新后悄悄回到内置课程。
    if (!courseChoiceExplicit) {
      const derivedCourse = payload.course_id ?? null
      if (derivedCourse === null) activeCourseId.value = null
      else if (courseOptions.value.some(course => course.id === derivedCourse)) activeCourseId.value = derivedCourse
    }
    const savedProfile = payload.profile && typeof payload.profile === 'object' ? payload.profile : null
    accountProfile.value = savedProfile && Object.keys(savedProfile).length ? savedProfile : null
    const latestTask = studentHistory.value.tasks.find(task => task.title === 'AI生成学习计划')
    if (!result.value && !loading.value && selectionVersion === planSelectionVersion && payload.latest_plan) {
      restorePlan(payload.latest_plan)
    } else if (!result.value && !loading.value && selectionVersion === planSelectionVersion && (latestTask || accountProfile.value)) {
      result.value = {
        profile: savedProfile,
        diagnosis: null,
        plan: latestTask?.description || '暂无已保存的学习路径。',
        knowledge_sources: [],
        resources: {},
        verify: null,
        restored: true
      }
    }
    syncPlanResources()
    const latestConversation = studentHistory.value.conversations[0]
    if (!tutorInitialized && !tutorLoading.value && !tutorRestoring.value && chatVersion===tutorSessionVersion) {
      if(latestConversation?.messages?.length) {
        tutorConversationId.value = latestConversation.id
        tutorMessages.value = mapSavedTutorMessages(latestConversation.messages)
      }
      tutorInitialized=true
    }
  } catch (err) {
    if (!isCurrentAccount(controller) || requestVersion!==historyRequestVersion) return
    console.error('[History]', err)
    todayLearning.value = null
    planRestoreError.value = '学习记录读取失败，请在学习历史中刷新重试。'
  } finally {
    if (!isCurrentAccount(controller) || requestVersion!==historyRequestVersion) return
    historyLoading.value = false
  }
}

function syncPlanResources() {
  const planId = result.value?.plan_id ?? null
  const belongsToPlan = item => (item.plan_id ?? null) === planId
  generatedArtifacts.value = studentHistory.value.generated_resources.filter(belongsToPlan)
  completedResourceKeys.value = studentHistory.value.progress
    .filter(item => belongsToPlan(item) && item.completed).map(item => item.resource_name)
}

function restorePlan(plan) {
  courseNotice.value = ''
  result.value = { ...plan.data, plan_id: plan.id, course_id: plan.course_id ?? null }
  selectedQuizAnswers.value = {}
  quizSubmitted.value = false
  quizGrading.value = null
  quizSubmissionRequest.value = null
  quizSubmitting.value = false
  quizAttempts.value = []
  qualityExpanded.value = false
  activeResourceKey.value = 'design'
  error.value = ''
  restoreQuizState()
  syncPlanResources()
  completeStages()
}

async function openSavedPlan(planId) {
  if (loading.value || artifactLoading.value) return
  const controller = accountController
  const selectionVersion = ++planSelectionVersion
  restoringPlanId.value = planId
  planRestoreError.value = ''
  try {
    const response = await apiFetch(`/api/plans/${planId}`)
    if (!response.ok) throw new Error(await getBackendErrorMessage(response))
    const payload = await response.json()
    if (!isCurrentAccount(controller) || selectionVersion !== planSelectionVersion) return
    restorePlan(payload.plan)
    resultTab.value = 'overview'
    activeView.value = 'workspace'
    window.scrollTo({ top: 0, behavior: 'smooth' })
  } catch (err) {
    if (isCurrentAccount(controller) && selectionVersion === planSelectionVersion) {
      planRestoreError.value = `方案恢复失败：${err.message}`
    }
  } finally {
    if (isCurrentAccount(controller) && selectionVersion === planSelectionVersion) restoringPlanId.value = null
  }
}

async function startCoachPlan() {
  newTask()
  await nextTick()
  focusLearningInput()
}
async function openCoachQuiz(planId) {
  const controller=accountController
  await openSavedPlan(planId)
  if(!isCurrentAccount(controller) || result.value?.plan_id!==planId)return
  resultTab.value='resources';activeResourceKey.value='quiz'
}
async function openCoachAnimation({planId,topic}) {
  const controller=accountController
  await openSavedPlan(planId)
  if(!isCurrentAccount(controller) || result.value?.plan_id!==planId)return
  animationInitialTopic.value=topic
  resultTab.value='resources';activeResourceKey.value='media'
}

async function openCoachProgramming({questionId,attemptId=null,planId=null}) {
  const controller=accountController
  const sourcePlan=planId || Number(/^plan:(\d+):/.exec(questionId)?.[1])
  if(sourcePlan && result.value?.plan_id!==sourcePlan){
    await openSavedPlan(sourcePlan)
    if(!isCurrentAccount(controller) || result.value?.plan_id!==sourcePlan)return
  }
  if(!isCurrentAccount(controller))return
  programmingQuestionId.value=questionId
  programmingInitialCode.value=''
  programmingInitialAttemptId.value=attemptId
  activeView.value='programming'
  window.scrollTo({top:0,behavior:'smooth'})
}

function resourceTitle(key) {
  return multimodalResources.value.find((item) => item.key === key)?.title || key
}

function formatHistoryTime(value) {
  if (!value) return '时间未记录'

  const normalized = String(value).trim().replace(' ', 'T')
  const utcValue = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(normalized)
    ? normalized
    : `${normalized}Z`
  const date = new Date(utcValue)

  if (Number.isNaN(date.getTime())) return '时间未记录'

  const parts = new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', hourCycle: 'h23'
  }).formatToParts(date)
  const fields = Object.fromEntries(parts.map(part => [part.type, part.value]))
  return `${fields.year}-${fields.month}-${fields.day} ${fields.hour}:${fields.minute}`
}

function historyScoreLabel(attempt) {
  const total = Number(attempt?.total_score || 0)
  if (!total) return '待核验'
  return `${Math.round((Number(attempt.score || 0) / total) * 100)}%`
}

function historyScoreTone(attempt) {
  const total = Number(attempt?.total_score || 0)
  if (!total) return 'pending'
  const ratio = Number(attempt.score || 0) / total
  return ratio >= 0.8 ? 'good' : ratio >= 0.6 ? 'warn' : 'low'
}

function navigate(key) {
  error.value = ''
  if (key === 'programming') {
    programmingQuestionId.value = programmingInitialCode.value = ''
    programmingInitialAttemptId.value = null
  }
  if (key === 'workspace') resultTab.value = 'overview'
  if (key === 'history') loadStudentHistory()
  if (['profile', 'diagnosis', 'path', 'resources'].includes(key) && result.value) {
    activeView.value = 'workspace'
    resultTab.value = key
  } else {
    activeView.value = key
  }
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

function toggleResource(item) {
  if (selectedResources.value.includes(item)) {
    if (selectedResources.value.length > 1) {
      selectedResources.value = selectedResources.value.filter((resource) => resource !== item)
    }
  } else {
    selectedResources.value = [...selectedResources.value, item]
  }
}

function applyPrompt(text) {
  message.value = text
}

function focusLearningInput() {
  document.getElementById('learning-message')?.focus()
  document.getElementById('learning-message')?.scrollIntoView({ behavior: 'smooth', block: 'center' })
}

function mergeVoiceText(...parts) {
  return parts
    .map((part) => String(part || '').trim())
    .filter(Boolean)
    .join(' ')
    .replace(/\s+([，。！？；：、,.!?;:])/g, '$1')
    .slice(0, 800)
}

function renderVoiceTranscript(interimTranscript = '') {
  message.value = mergeVoiceText(voiceBaseText, voiceFinalTranscript, interimTranscript)
}

function initVoiceRecognition() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition

  if (!SpeechRecognition) {
    voiceSupported.value = false
    voiceHint.value = '当前浏览器暂不支持语音识别，请换用 Chrome 或 Edge 测试。'
    error.value = '当前浏览器暂不支持语音识别，请换用 Chrome 或 Edge 测试。'
    return null
  }

  const controller = accountController
  const recognizer = new SpeechRecognition()
  recognizer.lang = 'zh-CN'
  recognizer.continuous = true
  recognizer.interimResults = true
  recognizer.maxAlternatives = 1

  recognizer.onstart = () => {
    if (!isCurrentAccount(controller)) return
    isRecording.value = true
    error.value = ''
    voiceHint.value = '正在持续识别；可以自然停顿，说完后点击“停止输入”。'
  }

  recognizer.onresult = (event) => {
    if (!isCurrentAccount(controller)) return
    let interimTranscript = ''

    for (let i = event.resultIndex; i < event.results.length; i += 1) {
      const transcript = event.results[i][0]?.transcript || ''
      if (event.results[i].isFinal) voiceFinalTranscript = mergeVoiceText(voiceFinalTranscript, transcript)
      else interimTranscript += transcript
    }

    // 临时结果只用于覆盖预览，确认后的结果才进入累计文本，避免逐字重复追加。
    renderVoiceTranscript(interimTranscript)
  }

  recognizer.onerror = (event) => {
    if (!isCurrentAccount(controller)) return
    if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
      keepVoiceListening = false
      isRecording.value = false
      voiceHint.value = '麦克风权限被拒绝，请在浏览器地址栏允许麦克风权限。'
      error.value = '麦克风权限被拒绝，请允许浏览器使用麦克风。'
      return
    }

    if (event.error === 'no-speech') {
      voiceHint.value = '暂未听到语音，仍在继续聆听……'
      return
    }

    if (event.error === 'aborted' && !keepVoiceListening) return

    keepVoiceListening = false
    isRecording.value = false
    voiceHint.value = '语音识别失败，请重试或改用键盘输入。'
    error.value = '语音识别失败，请重试或改用键盘输入。'
  }

  recognizer.onend = () => {
    if (!isCurrentAccount(controller)) return
    // 去掉最后一个尚未确认的临时结果，并保存本轮已经确认的内容。
    voiceBaseText = mergeVoiceText(voiceBaseText, voiceFinalTranscript)
    voiceFinalTranscript = ''
    message.value = voiceBaseText

    if (keepVoiceListening) {
      voiceHint.value = '语音服务正在续接，请继续说话……'
      clearTimeout(voiceRestartTimer)
      voiceRestartTimer = setTimeout(() => {
        if (!isCurrentAccount(controller)) return
        try {
          recognizer.start()
        } catch (err) {
          console.error(err)
          keepVoiceListening = false
          isRecording.value = false
          voiceHint.value = '语音续接失败，请重新点击语音输入。'
        }
      }, 250)
      return
    }

    isRecording.value = false
    voiceHint.value = message.value.trim()
      ? '语音内容已写入输入框，你可以继续补充或直接生成学习方案。'
      : '语音识别已结束，如未出现文字，请再次点击语音输入。'
  }

  return recognizer
}

function startVoiceInput() {
  if (isRecording.value) return
  if (tutorIsRecording.value) {
    stopTutorVoiceInput()
    tutorVoiceBaseText = ''
    tutorVoiceFinalTranscript = ''
  }
  recognition = recognition || initVoiceRecognition()
  if (!recognition) return

  clearTimeout(voiceRestartTimer)
  voiceBaseText = message.value.trim()
  voiceFinalTranscript = ''
  keepVoiceListening = true

  try {
    recognition.start()
  } catch (err) {
    console.error(err)
    keepVoiceListening = false
    voiceHint.value = '语音识别正在初始化，请稍后再试。'
  }
}

function stopVoiceInput() {
  keepVoiceListening = false
  clearTimeout(voiceRestartTimer)
  if (recognition && isRecording.value) recognition.stop()
}

function renderTutorVoiceTranscript(interimTranscript = '') {
  tutorInput.value = mergeVoiceText(tutorVoiceBaseText, tutorVoiceFinalTranscript, interimTranscript)
}

function initTutorVoiceRecognition() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition

  if (!SpeechRecognition) {
    tutorVoiceHint.value = '当前浏览器不支持语音识别，请使用 Chrome 或 Edge。'
    return null
  }

  const controller = accountController
  const recognizer = new SpeechRecognition()
  recognizer.lang = 'zh-CN'
  recognizer.continuous = true
  recognizer.interimResults = true
  recognizer.maxAlternatives = 1

  recognizer.onstart = () => {
    if (!isCurrentAccount(controller)) return
    tutorIsRecording.value = true
    tutorVoiceHint.value = '正在聆听，可以自然停顿；说完后点击“停止输入”。'
  }

  recognizer.onresult = (event) => {
    if (!isCurrentAccount(controller)) return
    let interimTranscript = ''

    for (let i = event.resultIndex; i < event.results.length; i += 1) {
      const transcript = event.results[i][0]?.transcript || ''
      if (event.results[i].isFinal) {
        tutorVoiceFinalTranscript = mergeVoiceText(tutorVoiceFinalTranscript, transcript)
      } else {
        interimTranscript += transcript
      }
    }

    renderTutorVoiceTranscript(interimTranscript)
  }

  recognizer.onerror = (event) => {
    if (!isCurrentAccount(controller)) return
    if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
      keepTutorVoiceListening = false
      tutorIsRecording.value = false
      tutorVoiceHint.value = '麦克风权限被拒绝，请在浏览器地址栏允许使用麦克风。'
      return
    }

    if (event.error === 'no-speech') {
      tutorVoiceHint.value = '暂未听到语音，仍在继续聆听……'
      return
    }

    if (event.error === 'aborted' && !keepTutorVoiceListening) return

    keepTutorVoiceListening = false
    tutorIsRecording.value = false
    tutorVoiceHint.value = '语音识别失败，请重新点击或使用键盘输入。'
  }

  recognizer.onend = () => {
    if (!isCurrentAccount(controller)) return
    tutorVoiceBaseText = mergeVoiceText(tutorVoiceBaseText, tutorVoiceFinalTranscript)
    tutorVoiceFinalTranscript = ''
    tutorInput.value = tutorVoiceBaseText

    if (keepTutorVoiceListening) {
      tutorVoiceHint.value = '语音服务正在续接，请继续说话……'
      clearTimeout(tutorVoiceRestartTimer)
      tutorVoiceRestartTimer = setTimeout(() => {
        if (!isCurrentAccount(controller)) return
        try {
          recognizer.start()
        } catch (err) {
          console.error(err)
          keepTutorVoiceListening = false
          tutorIsRecording.value = false
          tutorVoiceHint.value = '语音续接失败，请重新点击语音提问。'
        }
      }, 250)
      return
    }

    tutorIsRecording.value = false
    tutorVoiceHint.value = tutorInput.value.trim()
      ? '问题已写入输入框，确认后即可发送。'
      : '未识别到内容，可以重新点击语音提问。'
  }

  return recognizer
}

function startTutorVoiceInput() {
  if (tutorIsRecording.value) return
  if (isRecording.value) stopVoiceInput()

  tutorRecognition = tutorRecognition || initTutorVoiceRecognition()
  if (!tutorRecognition) return

  clearTimeout(tutorVoiceRestartTimer)
  tutorVoiceBaseText = tutorInput.value.trim()
  tutorVoiceFinalTranscript = ''
  keepTutorVoiceListening = true

  try {
    tutorRecognition.start()
  } catch (err) {
    console.error(err)
    keepTutorVoiceListening = false
    tutorVoiceHint.value = '语音识别正在初始化，请稍后再试。'
  }
}

function stopTutorVoiceInput() {
  keepTutorVoiceListening = false
  clearTimeout(tutorVoiceRestartTimer)
  if (tutorRecognition && tutorIsRecording.value) tutorRecognition.stop()
}

function pendingTutorKey() { return `eduagent.tutor.pending.v1:${currentUser.value.id}` }
function persistPendingTutorRequests() {
  try { localStorage.setItem(pendingTutorKey(),JSON.stringify(tutorPendingRequests.value)) }
  catch { tutorNotice.value='当前浏览器无法保存重试信息，请在刷新前完成本次提问。' }
}
function restorePendingTutorRequests() {
  try {
    const entries=JSON.parse(localStorage.getItem(pendingTutorKey()) || '[]')
    tutorPendingRequests.value=Array.isArray(entries) ? entries.filter(entry=>entry?.request?.student_id===currentUser.value.id && typeof entry.request.request_id==='string' && typeof entry.request.question==='string' && Array.isArray(entry.context)) : []
  } catch { tutorPendingRequests.value=[] }
}
function mapSavedTutorMessages(messages) {
  return messages.map(item=>({id:tutorMessageId++,role:item.sender==='ai'?'assistant':'user',content:item.message,sources:formatTutorSources(item.sources || []),toolTrace:Array.isArray(item.tool_trace) ? item.tool_trace : []}))
}
function newTutorConversation() {
  if(tutorLoading.value || tutorRestoring.value)return
  tutorSessionVersion++;tutorInitialized=true;tutorConversationId.value=null
  tutorMessages.value=createWelcomeMessages();tutorInput.value='';tutorNotice.value='已新建对话，历史记录仍保留。'
}
async function openTutorConversation(id) {
  if(!id || tutorLoading.value || tutorRestoring.value)return
  const controller=accountController, version=++tutorSessionVersion
  tutorInitialized=true;tutorRestoring.value=true;tutorNotice.value=''
  try {
    const response=await apiFetch(`/api/tutor/history/${id}`)
    if(!response.ok)throw new Error(await getBackendErrorMessage(response) || '对话读取失败')
    const payload=await response.json()
    if(!isCurrentAccount(controller) || version!==tutorSessionVersion)return
    tutorConversationId.value=id;tutorMessages.value=mapSavedTutorMessages(payload.data || []);tutorInput.value=''
  } catch(err){if(isCurrentAccount(controller) && version===tutorSessionVersion)tutorNotice.value=err.message}
  finally{if(isCurrentAccount(controller) && version===tutorSessionVersion)tutorRestoring.value=false}
}
function askTutorQuick(prompt) {
  if(tutorLoading.value || tutorRestoring.value)return
  tutorInput.value = prompt
  sendTutorQuestion()
}
async function sendTutorQuestion() {
  const question=tutorInput.value.trim()
  if(!question || tutorLoading.value || tutorRestoring.value)return
  if(tutorIsRecording.value){stopTutorVoiceInput();tutorVoiceBaseText='';tutorVoiceFinalTranscript=''}
  tutorInitialized=true;tutorNotice.value=''
  const entry=JSON.parse(JSON.stringify({
    request:{...buildTutorRequestPayload(question),request_id:crypto.randomUUID()},
    context:tutorMessages.value.filter(item=>!item.retryId && !item.pending).slice(-16).map(item=>({role:item.role,content:item.content,sources:item.sources || []}))
  }))
  tutorPendingRequests.value.push(entry);persistPendingTutorRequests()
  tutorMessages.value.push({id:tutorMessageId++,role:'user',content:question,sources:[]})
  tutorInput.value=''
  await executeTutorRequest(entry)
}
async function retryTutorQuestion(id) {
  if(tutorLoading.value || tutorRestoring.value)return
  const entry=tutorPendingRequests.value.find(item=>item.request.request_id===id)
  if(!entry)return
  tutorInitialized=true;tutorSessionVersion++
  tutorConversationId.value=entry.request.conversation_id || null
  tutorMessages.value=[...entry.context.map(item=>({...item,id:tutorMessageId++})),{id:tutorMessageId++,role:'user',content:entry.request.question,sources:[]}]
  await executeTutorRequest(entry)
}
async function executeTutorRequest(entry) {
  const controller=accountController, version=tutorSessionVersion, pendingId=tutorMessageId++
  tutorLoading.value=true
  tutorMessages.value.push({id:pendingId,role:'assistant',content:'正在结合课程知识库、学习画像和当前练习情况生成辅导回答……',sources:[],pending:true})
  const reply=await requestTutorReply(entry.request)
  if(!isCurrentAccount(controller) || version!==tutorSessionVersion)return
  const index=tutorMessages.value.findIndex(item=>item.id===pendingId)
  const message={id:pendingId,role:'assistant',content:reply.content,sources:reply.sources || [],toolTrace:reply.toolTrace || [],retryId:reply.error ? entry.request.request_id : null}
  if(index>=0)tutorMessages.value.splice(index,1,message)
  if(!reply.error) {
    tutorConversationId.value=reply.conversationId
    tutorPendingRequests.value=tutorPendingRequests.value.filter(item=>item.request.request_id!==entry.request.request_id)
    persistPendingTutorRequests()
    // Reload the complete saved conversation, including later messages if this was an older retry.
    try {
      const response=await apiFetch(`/api/tutor/history/${reply.conversationId}`)
      if(response.ok) {
        const saved=await response.json()
        if(isCurrentAccount(controller) && version===tutorSessionVersion)tutorMessages.value=mapSavedTutorMessages(saved.data || [])
      }
    } catch { /* The confirmed response remains visible when history reload fails. */ }
    if(isCurrentAccount(controller) && version===tutorSessionVersion)await loadStudentHistory()
  }
  if(isCurrentAccount(controller) && version===tutorSessionVersion)tutorLoading.value=false
}
async function requestTutorReply(payload) {
  const controller=accountController, timeoutController=new AbortController()
  const timer=setTimeout(()=>timeoutController.abort(),120000)
  try {
    const response=await apiFetch('/api/agent/tutor-chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload),signal:timeoutController.signal})
    if(!response.ok)throw new Error(await getBackendErrorMessage(response) || '辅导服务暂不可用，请稍后重试。')
    const json=await response.json()
    if(!isCurrentAccount(controller))return
    const data=json.data || {}
    if(json.code!==200 || !data.answer || !json.conversation_id)throw new Error('尚未确认回答已保存，请重试这次提问。')
    return {content:data.answer,sources:formatTutorSources(data.sources || []),toolTrace:Array.isArray(data.tool_trace) ? data.tool_trace : [],conversationId:json.conversation_id}
  } catch(err) {
    if(!isCurrentAccount(controller))return
    return {error:true,content:(timeoutController.signal.aborted ? '等待回答超时。' : err.message)+' 本次提问已保留，可以重试；不会重复保存同一次提问。',sources:[]}
  } finally { clearTimeout(timer) }
}

async function loadCourseOptions() {
  try {
    const response = await apiFetch('/api/courses')
    if (!response.ok) return
    const payload = await response.json()
    const courses = (payload.data || []).filter(course => course.status === 'ready')
    courseOptions.value = courses
    if (activeCourseId.value && !courses.some(course => course.id === activeCourseId.value)) {
      activeCourseId.value = null
    }
  } catch { /* 课程库不可用时不影响主流程 */ }
}

function courseName(courseId) {
  if (!courseId) return '内置《数据结构》'
  const course = courseOptions.value.find(item => item.id === courseId)
    || (studentHistory.value.history_courses || []).find(item => item.id === courseId)
  return course ? course.name : `课程 #${courseId}`
}

function rememberActiveCourseChoice() {
  courseChoiceExplicit = true
  try {
    sessionStorage.setItem(ACTIVE_COURSE_KEY, activeCourseId.value ? String(activeCourseId.value) : '0')
  } catch { /* 隐私模式下不可用 */ }
}

function onCourseChange() {
  rememberActiveCourseChoice()
  tutorConversationId.value = null
  const nextName = courseName(activeCourseId.value)
  const mismatch = resultCourseKnown.value &&
    (activeCourseId.value ?? 0) !== (resultCourseId.value ?? 0)
  const base = `已切换课程：接下来的方案与辅导都基于${nextName}，辅导会开启新会话。`
  courseNotice.value = mismatch
    ? `${base} 当前打开的方案属于${resultCourseName.value}，如需继续原课程，请在学习历史中重新打开该方案。`
    : base
  tutorNotice.value = courseNotice.value
}

function buildTutorRequestPayload(question) {
  return {
    question,
    student_id: currentUser.value.id,
    conversation_id: tutorConversationId.value,
    profile: result.value?.profile || null,
    diagnosis: result.value?.diagnosis || diagnosisList.value,
    quiz_summary: buildQuizSummaryForTutor(),
    ...(activeCourseId.value ? { course_id: activeCourseId.value } : {}),
    chat_history: tutorMessages.value
      .filter((item) => item.content && !item.pending && !item.retryId)
      .slice(-8)
      .map((item) => ({
        role: item.role,
        content: item.content
      })),
    knowledge_sources: knowledgeSources.value
  }
}

async function getBackendErrorMessage(response) {
  const fallback = `请求失败（${response.status}），请稍后重试。`
  try {
    const payload = await response.json()
    if (typeof payload.detail === 'string') return payload.detail
    if (Array.isArray(payload.detail)) {
      return payload.detail
        .map((item) => `${item.loc?.join('.') || 'request'}: ${item.msg}`)
        .join('; ')
    }
    return payload.message || fallback
  } catch {
    // A gateway status means the dev proxy reached nothing: the backend is down.
    if (response.status === 502 || response.status === 503 || response.status === 504) {
      return '后端服务未启动或无法访问，请先启动 API 服务（uvicorn backend.main:app --port 8001）后重试。'
    }
    return fallback
  }
}

// Turn transport-level failures (backend down, request cancelled) into text a
// student can act on instead of the browser's raw English error.
function describeRequestError(err, fallback) {
  if (err?.name === 'AbortError') return ''
  if (err instanceof TypeError || /failed to fetch|networkerror/i.test(err?.message || '')) {
    return '无法连接后端服务，请确认 API 服务已启动后重试。'
  }
  return err?.message || fallback
}

function buildQuizSummaryForTutor() {
  return {
    submitted: quizSubmitted.value,
    score_percent: quizSubmitted.value && quizStats.value.gradable ? quizStats.value.scorePercent : null,
    pending_review: quizSubmitted.value ? quizStats.value.total - quizStats.value.gradable : 0,
    correct_count: quizStats.value.correct,
    total_count: quizStats.value.total,
    wrong_points: wrongKnowledgePoints.value,
    attempts: quizAttempts.value.slice(-3),
    completed_resources: completedResourceKeys.value
  }
}

function formatTutorSources(sources) {
  if (!Array.isArray(sources)) return []

  return sources
    .map((source) => {
      if (typeof source === 'string') return source

      const filename = source.filename || source.name || '知识库资料'
      const chunk = source.chunk_id || source.id

      return chunk ? `${filename} · ${chunk}` : filename
    })
    .filter(Boolean)
    .slice(0, 5)
}

function toolLabel(name) {
  const labels = {
    search_course_notes: '已检索课程资料',
    lookup_quiz_record: '已查询练习记录'
  }
  return labels[name] || name || '工具调用'
}

function buildTutorReply(question) {
  const matchedDiagnosis = diagnosisList.value.find((item) => {
    const text = `${item.knowledge_point || ''} ${item.problem || ''} ${item.reason || ''}`
    return text && question.includes(item.knowledge_point || '')
  })

  const matchedSource = knowledgeSources.value.find((source) => {
    const text = `${source.filename || ''} ${source.title || ''} ${source.preview || ''}`
    return ['二叉树', '递归', '链表', '栈', '队列', '排序'].some((keyword) => question.includes(keyword) && text.includes(keyword))
  })

  const wrongText = wrongKnowledgePoints.value.length ? `你最近错题集中在 ${wrongKnowledgePoints.value.join('、')}，建议把这部分作为下一轮追问重点。` : ''
  const sources = []
  if (matchedSource?.filename) sources.push(matchedSource.filename)
  if (matchedDiagnosis?.knowledge_point) sources.push(`诊断：${matchedDiagnosis.knowledge_point}`)

  if (!result.value) {
    return {
      content: `你问的是“${question}”。当前还没有生成学习方案，我可以先给出通用建议：先把问题拆成“概念是什么、过程怎么走、代码怎么写、哪里容易错”四步。为了获得更贴合你的回答，建议先回到学习作战台生成一次个性化学习方案。`,
      sources
    }
  }

  if (question.includes('递归')) {
    return {
      content: `递归建议按三件事理解：第一，明确当前函数处理的是哪个节点或子问题；第二，写清楚终止条件，例如二叉树里通常是 root == NULL；第三，观察递归调用返回后程序会继续执行哪一行。${matchedDiagnosis ? `你的诊断结果显示：${matchedDiagnosis.problem}` : ''}${wrongText}`,
      sources
    }
  }

  if (question.includes('遍历') || question.includes('二叉树')) {
    return {
      content: `二叉树遍历可以先不要背代码，而是先记“根节点什么时候被访问”。前序是根-左-右，中序是左-根-右，后序是左-右-根，层序通常借助队列逐层访问。做题时建议先画一棵小树，再手写访问顺序。${matchedDiagnosis ? `结合你的薄弱点，当前重点是：${matchedDiagnosis.reason}` : ''}${wrongText}`,
      sources
    }
  }

  if (question.includes('代码') || question.includes('指针')) {
    return {
      content: `代码类问题建议先定位变量含义，再跟踪每一步指针或递归参数变化。你可以把代码案例复制出来，用断点观察 root、root->left、root->right 的变化。如果是链表题，要特别注意“先保存后断链”的顺序；如果是树题，要先确认递归终止条件。`,
      sources
    }
  }

  if (question.includes('错题') || question.includes('复习')) {
    return {
      content: quizSubmitted.value
        ? !quizStats.value.gradable ? '本次作答已保存，全部题目待人工核验。请对照参考答案复盘，暂不计算自动分数。'
          : `你本次练习自动判分为 ${quizStats.value.scorePercent}%。${wrongKnowledgePoints.value.length ? `建议优先复习 ${wrongKnowledgePoints.value.join('、')}，先看讲解文档，再回到题库重做。` : '暂未发现集中错题，可以继续完成代码案例和实践项目。'}`
        : '你还没有提交题库练习。建议先到资源工坊完成一次题库提交，系统会根据错题知识点更新学习评估。',
      sources
    }
  }

  return {
    content: `我建议把这个问题拆成三步：先说明概念，再用一个小例子推导，最后对照代码或题目验证。你当前的学习目标是 ${formatLearningGoal(result.value?.profile?.learning_goal)}，可以围绕 ${formatArray(result.value?.profile?.weak_points)} 继续追问，我会结合当前诊断和资源给你更具体的解释。`,
    sources
  }
}

function buildRequestMessage() {
  const preference = selectedResources.value.join('、')
  const profileContext = accountProfile.value
    ? `\n【账号已有学习画像】${JSON.stringify(accountProfile.value)}`
    : ''
  return `${message.value.trim()}\n\n【学习周期偏好】${selectedPace.value}\n【资源偏好】${preference}${profileContext}\n【输出要求】请结合已有画像与本次需求，尽量覆盖资源设计方案、PPT大纲、题库、动画/视频脚本、实操案例和实践项目学习材料。`
}

function resetStages() {
  taskStages.value = taskStages.value.map(stage => ({ ...stage, status: 'pending' }))
  progressPercent.value = 0
}

async function readGeneration(response, controller, selectionVersion) {
  if (!response.headers?.get('content-type')?.includes('application/x-ndjson')) return response.json()
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  const consume = line => {
    if (!line.trim()) return null
    const event = JSON.parse(line)
    if (event.type === 'error') throw new Error(event.message)
    if (event.type === 'progress') {
      taskStages.value = event.stages
      progressPercent.value = event.percent
    }
    return event.type === 'result' ? event.payload : null
  }
  try {
    while (true) {
      let chunk
      try { chunk = await reader.read() } catch {
        throw new Error('生成连接已中断。后台可能仍在保存，请先查看学习历史，再决定是否重试。')
      }
      const { value, done } = chunk
      if (!isCurrentAccount(controller) || selectionVersion !== planSelectionVersion) return null
      buffer += decoder.decode(value, { stream: !done })
      const lines = buffer.split('\n')
      buffer = lines.pop()
      if (done && buffer.trim()) lines.push(buffer)
      for (const line of lines) {
        const payload = consume(line)
        if (payload) return payload
      }
      if (done) throw new Error('生成连接已中断。后台可能仍在保存，请先查看学习历史，再决定是否重试。')
    }
  } finally {
    await reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}

function completeStages() {
  taskStages.value = taskStages.value.map((stage) => ({ ...stage, status: 'done' }))
  progressPercent.value = 100
}

function stageStatusText(status) {
  if (status === 'done') return '已完成'
  if (status === 'running') return '执行中'
  if (status === 'failed') return '失败'
  return '等待中'
}

function newTask() {
  quizDraftStatus.value = ''
  courseNotice.value = ''
  planSelectionVersion++
  restoringPlanId.value = null
  planRestoreError.value = ''
  loading.value = false
  result.value = accountProfile.value
    ? { profile: accountProfile.value, diagnosis: null, plan: '', knowledge_sources: [], resources: {}, verify: null, restored: true }
    : null
  error.value = ''
  resultTab.value = 'overview'
  activeView.value = 'workspace'
  selectedQuizAnswers.value = {}
  quizSubmitted.value = false
  quizGrading.value = null
  quizSubmissionRequest.value = null
  quizSubmitting.value = false
  completedResourceKeys.value = []
  generatedArtifacts.value = []
  quizAttempts.value = []
  resetStages()
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

function cleanReviewText(value) {
  return String(value ?? '')
    .replace(/[`\"“”‘’]/g, '')
    .replace(/^[-*•·\d.、\s]+/, '')
    .replace(/^(发现问题|问题|优化建议|修改建议|建议)[:：\s]*/, '')
    .replace(/\s+/g, ' ')
    .trim()
}

function splitReviewText(value) {
  if (value === null || value === undefined || value === '') return []

  if (Array.isArray(value)) {
    return value.flatMap((item) => splitReviewText(item))
  }

  if (typeof value === 'object') {
    const text = value.description || value.problem || value.reason || value.suggestion || value.message || value.content
    return text ? splitReviewText(text) : []
  }

  const text = String(value).replace(/\r\n/g, '\n').trim()
  if (!text) return []

  // 后端偶尔会把多条意见塞进同一个字符串中，这里只在文本较长时按换行或句末分隔。
  const parts = text.length > 70
    ? text.split(/(?:\n+|[。；;](?=\s*(?:[-*•·]|\d+[.、]|学习路径|建议|存在|未明确|部分|时间|资源|任务|优先级)))/)
    : [text]

  return parts.map(cleanReviewText).filter(Boolean)
}

function reviewIssueType(text) {
  const value = cleanReviewText(text)
  if (/重复|冗余|反复/.test(value)) return '内容重复'
  if (/时间|安排|冲突|重叠|时长/.test(value)) return '时间安排'
  if (/资源|材料|推荐/.test(value)) return '资源推荐'
  if (/目标|成果|达成/.test(value)) return '学习目标'
  if (/优先级|顺序|先后|前置/.test(value)) return '优先级与顺序'
  if (/概念|混淆|区分|边界|重点/.test(value)) return '概念边界'
  return '内容质量'
}

function uniqueReviewTexts(values) {
  const seen = new Set()
  return values.filter((value) => {
    const key = cleanReviewText(value).replace(/[，。；、:：\s]/g, '')
    if (!key || seen.has(key)) return false
    seen.add(key)
    return true
  })
}

function normalizeQualityReview(verify) {
  const outcome = (status, statusClass, message, items = [], summary = '') => ({ status, statusClass, message, items, summary })
  if (verify === null || verify === undefined) return outcome('待检查', 'muted', '尚未取得审核结果。')
  if (typeof verify !== 'object' || Array.isArray(verify) || Object.hasOwn(verify, 'raw')) {
    return outcome('检查失败', 'warning', '审核结果无法解析，不能确认内容质量，请重新生成或人工复核。')
  }
  if (['error', '检查失败'].includes(verify.status)) return outcome('检查失败', 'warning', '审核未能完成，请人工复核。')
  const summary = typeof verify.summary === 'string' ? cleanReviewText(verify.summary) : ''
  const items = []
  let malformed = Object.hasOwn(verify, 'passed') && typeof verify.passed !== 'boolean'
  let hasIssueList = false
  for (const field of ['issues', 'problems']) {
    if (!Object.hasOwn(verify, field)) continue
    hasIssueList = true
    if (!Array.isArray(verify[field])) { malformed = true; continue }
    for (const item of verify[field]) {
      const text = typeof item === 'string' ? item : item && typeof item === 'object' ? (item.description || item.problem || item.reason || item.message) : null
      if (typeof text !== 'string' || !text.trim()) { malformed = true; continue }
      const advice = typeof item === 'object' && typeof item.suggestion === 'string' ? cleanReviewText(item.suggestion) : ''
      items.push({ type: reviewIssueType(text), problem: cleanReviewText(text), suggestion: advice })
    }
  }
  if (Object.hasOwn(verify, 'suggestions') && (!Array.isArray(verify.suggestions) || verify.suggestions.some(item => typeof item !== 'string'))) malformed = true
  const suggestions = Array.isArray(verify.suggestions) ? verify.suggestions : []
  items.forEach((item, index) => { if (!item.suggestion && typeof suggestions[index] === 'string') item.suggestion = cleanReviewText(suggestions[index]) })
  if (malformed) return outcome('检查失败', 'warning', '审核字段格式异常，不能标记为通过，请人工复核。', items, summary)
  const approved = verify.status === '通过' || verify.status === 'passed' || verify.passed === true
  const rejected = verify.status === '需要修改' || verify.status === 'failed' || verify.status === '需复核' || verify.passed === false
  if (items.length || rejected) return outcome('需复核', 'warning', items[0]?.problem || '审核明确要求复核，但未提供具体问题，请人工检查。', items, summary)
  if (approved && hasIssueList && (verify.status === undefined || ['通过', 'passed'].includes(verify.status))) {
    return outcome('已通过', 'success', '模型对本次送审内容返回通过。审核使用了内容节选，不等同于全文验证或代码运行测试。', [], summary)
  }
  return outcome('待复核', 'warning', '审核缺少明确结论或有效问题列表，暂不能确认通过。', items, summary)
}

function formatArray(value) {
  if (Array.isArray(value)) return value.length ? value.join('、') : '待确认'
  if (typeof value === 'string' || typeof value === 'number') return String(value)
  if (value === null || value === undefined || value === '') return '待确认'
  return JSON.stringify(value)
}

function formatLearningGoal(value) {
  const clean = text => String(text ?? '').replace(/^[\s，,、]+/, '').trim()
  if (Array.isArray(value)) return value.map(clean).filter(Boolean).join('、') || '待确认'
  return clean(formatArray(value)) || '待确认'
}

function displayValue(value, fallback) {
  if (value === null || value === undefined || value === '') return fallback
  if (typeof value === 'string') return value
  return JSON.stringify(value, null, 2)
}

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;')
}

function renderMarkdownInline(value) {
  return escapeHtml(value)
    .replace(/&lt;br\s*\/?&gt;/gi, '<br>')
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/\*([^*]+)\*/g, '<em>$1</em>')
}

function splitMarkdownRow(line) {
  return line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((cell) => cell.trim())
}

function isMarkdownTableDivider(line = '') {
  const cells = splitMarkdownRow(line)
  return cells.length > 1 && cells.every((cell) => /^:?-{3,}:?$/.test(cell))
}

function unwrapMarkdownDocument(value) {
  const text = String(value || '').trim()
  const fencedDocument = text.match(/^```(?:markdown|md)?\s*\n([\s\S]*?)\n```\s*$/i)
  if (fencedDocument) return fencedDocument[1].trim()

  const leadingMarkdownFence = text.match(/^```(?:markdown|md)\s*\n/i)
  if (!leadingMarkdownFence) return text

  const contentStart = leadingMarkdownFence[0].length
  const contentEnd = text.indexOf('\n```', contentStart)
  if (contentEnd === -1) return text.slice(contentStart).trim()

  return `${text.slice(contentStart, contentEnd)}\n${text.slice(contentEnd + 4)}`.trim()
}

// 模型偶尔把“第1天”同时写进表头和第一行数据；表头应留空，只保留数据行里的第1天。
function stripDuplicateDayHeader(value) {
  return String(value || '').replace(
    /(^[ \t]*\|)[ \t]*第[ \t]*\d+[ \t]*天[ \t]*(?=\|[ \t]*学习主题[ \t]*\|)/m,
    '$1 ',
  )
}

function renderMarkdown(value) {
  const lines = String(value || '').replace(/\r\n/g, '\n').split('\n')
  const html = []
  let index = 0

  while (index < lines.length) {
    const line = lines[index]
    const trimmed = line.trim()

    if (!trimmed) {
      index += 1
      continue
    }

    if (/^(?:-{3,}|\*{3,}|_{3,})$/.test(trimmed)) {
      html.push('<hr>')
      index += 1
      continue
    }

    if (/^>\s?/.test(trimmed)) {
      const quotes = []
      while (index < lines.length && /^>\s?/.test(lines[index].trim())) {
        quotes.push(lines[index].trim().replace(/^>\s?/, ''))
        index += 1
      }
      html.push(`<blockquote>${quotes.map(renderMarkdownInline).join('<br>')}</blockquote>`)
      continue
    }

    if (trimmed.startsWith('```')) {
      const language = trimmed.slice(3).trim()
      const code = []
      index += 1
      while (index < lines.length && !lines[index].trim().startsWith('```')) {
        code.push(lines[index])
        index += 1
      }
      index += 1
      html.push(`<pre class="markdown-code"><span>${escapeHtml(language || 'CODE')}</span><code>${escapeHtml(code.join('\n'))}</code></pre>`)
      continue
    }

    if (trimmed.includes('|') && isMarkdownTableDivider(lines[index + 1])) {
      const headers = splitMarkdownRow(trimmed)
      const rows = []
      index += 2
      while (index < lines.length && lines[index].trim().includes('|') && lines[index].trim()) {
        rows.push(splitMarkdownRow(lines[index]))
        index += 1
      }
      html.push(`
        <div class="markdown-table-wrap">
          <table>
            <thead><tr>${headers.map((cell) => `<th>${renderMarkdownInline(cell)}</th>`).join('')}</tr></thead>
            <tbody>${rows.map((row) => `<tr>${headers.map((_, cellIndex) => `<td>${renderMarkdownInline(row[cellIndex] || '')}</td>`).join('')}</tr>`).join('')}</tbody>
          </table>
        </div>
      `)
      continue
    }

    const heading = trimmed.match(/^(#{1,4})\s+(.+)$/)
    if (heading) {
      const level = Math.min(heading[1].length + 1, 5)
      html.push(`<h${level}>${renderMarkdownInline(heading[2])}</h${level}>`)
      index += 1
      continue
    }

    if (/^[-*]\s+/.test(trimmed)) {
      const items = []
      while (index < lines.length && /^[-*]\s+/.test(lines[index].trim())) {
        items.push(lines[index].trim().replace(/^[-*]\s+/, ''))
        index += 1
      }
      html.push(`<ul>${items.map((item) => `<li>${renderMarkdownInline(item)}</li>`).join('')}</ul>`)
      continue
    }

    if (/^\d+[.、]\s*/.test(trimmed)) {
      const items = []
      while (index < lines.length && /^\d+[.、]\s*/.test(lines[index].trim())) {
        items.push(lines[index].trim().replace(/^\d+[.、]\s*/, ''))
        index += 1
      }
      html.push(`<ol>${items.map((item) => `<li>${renderMarkdownInline(item)}</li>`).join('')}</ol>`)
      continue
    }

    const paragraph = [trimmed]
    index += 1
    while (
      index < lines.length
      && lines[index].trim()
      && !/^(#{1,4})\s+/.test(lines[index].trim())
      && !/^[-*]\s+/.test(lines[index].trim())
      && !/^\d+[.、]\s*/.test(lines[index].trim())
      && !lines[index].trim().startsWith('```')
      && !/^(?:-{3,}|\*{3,}|_{3,})$/.test(lines[index].trim())
      && !/^>\s?/.test(lines[index].trim())
      && !(lines[index].trim().includes('|') && isMarkdownTableDivider(lines[index + 1]))
    ) {
      paragraph.push(lines[index].trim())
      index += 1
    }
    html.push(`<p>${paragraph.map(renderMarkdownInline).join('<br>')}</p>`)
  }

  return html.join('')
}

function profileValue(key) {
  return formatArray(result.value?.profile?.[key])
}

function hasResource(key) {
  const value = result.value?.resources?.[key]
  return value !== null && value !== undefined && value !== ''
}

function clampScore(score) {
  return Math.max(45, Math.min(96, Math.round(score)))
}

function normalizeAnswer(value) {
  return String(value ?? '')
    .trim()
    .replace(/^[A-Da-d][\.、:：\s]+/, '')
    .replace(/\s+/g, '')
    .toLowerCase()
}

function gradeFor(question) {
  return quizGrading.value?.answers?.[quizList.value.indexOf(question)]
}

function isQuestionGradable(question) {
  const grade = gradeFor(question)
  if (grade) return grade.gradable
  return question && !isProgrammingQuestion(question) && !/program|编程|简答|essay|多选/i.test(question.type || '') && Boolean(question.answer)
}

function isProgrammingQuestion(question) {
  return /^(编程题|编程|代码题|代码实现题|程序设计题|coding|code|programming)$/i.test(String(question?.type || '').trim())
}

function openProgrammingQuestion(index) {
  if(!result.value?.plan_id || !isProgrammingQuestion(quizList.value[index]))return
  programmingInitialAttemptId.value=null
  programmingQuestionId.value=`plan:${result.value.plan_id}:${index}`
  programmingInitialCode.value=String(selectedQuizAnswers.value[index] || '')
  activeView.value='programming'
  window.scrollTo({top:0,behavior:'smooth'})
}

function isQuizAnswerCorrect(question, index) {
  return quizGrading.value?.answers?.[index]?.is_correct === true
}

function quizItemClass(question, index) {
  if (!quizSubmitted.value) return ''
  if (!isQuestionGradable(question)) return 'pending-review'
  return isQuizAnswerCorrect(question, index) ? 'correct' : 'wrong'
}

function quizOptionClass(question, index, option) {
  const classes = []
  const selected = selectedQuizAnswers.value[index] === option
  if (selected) classes.push('selected')
  if (quizSubmitted.value && isQuestionGradable(question)) {
    const correctIndex = quizGrading.value?.answers?.[index]?.correct_option_index
    if (correctIndex === question.options.indexOf(option)) classes.push('correct')
    if (selected && !isQuizAnswerCorrect(question, index)) classes.push('wrong')
  }
  return classes
}

function quizFeedbackTitle(question, index) {
  if(quizGrading.value?.answers?.[index]?.review_pending)return '题目待核实'
  if (!isQuestionGradable(question)) return '待人工核验'
  return isQuizAnswerCorrect(question, index) ? '回答正确' : '需要复习'
}

function quizFeedbackText(question, index) {
  if(quizGrading.value?.answers?.[index]?.review_pending)return '此题暂不计入自动评分及画像，原作答记录保留。'
  if (!isQuestionGradable(question)) return '该题不适合自动判分，请对照参考答案检查你的代码或思路。'
  if (isQuizAnswerCorrect(question, index)) return '本题回答正确，可以继续挑战下一题。'
  return `你的答案是“${selectedQuizAnswers.value[index] || '未作答'}”，建议回到相关知识点重新复习。`
}

async function refreshQuestionFeedback() {
  const controller=accountController, planId=result.value?.plan_id, attemptId=quizGrading.value?.attempt_id
  await loadStudentHistory()
  if(!isCurrentAccount(controller) || result.value?.plan_id!==planId)return
  if(quizSubmitted.value && quizGrading.value?.attempt_id===attemptId) {
    const row=studentHistory.value.quiz_history.find(item=>item.id===attemptId)
    if(row?.result_json)quizGrading.value=JSON.parse(row.result_json)
  }
}

function relatedQuizAnimation(question) {
  const point=String(question.knowledge_point || '')
  if(/链表/.test(point))return /删除/.test(point) && !/插入/.test(point) ? 'list-delete' : 'list-insert'
  if(/遍历/.test(point) && /树|递归/.test(point))return /中序/.test(point) ? 'tree-inorder' : /后序/.test(point) ? 'tree-postorder' : 'tree-preorder'
  if(/冒泡/.test(point))return 'bubble-sort'
  return null
}
function reviewQuizWithTutor(question,index) {
  if(tutorLoading.value)return
  const grading=quizGrading.value?.answers?.[index]
  tutorInput.value=[
    '请辅导我复盘这道错题，先分析我的思路并给一个提示，再引导我自己解答。参考答案如有疑点，请指出，不要直接认定它一定正确。',
    `知识点：${question.knowledge_point || '未标注'}`,
    `题目：${String(question.question || '').slice(0,1300)}`,
    `选项：${JSON.stringify(question.options || []).slice(0,600)}`,
    `我的作答：${String(grading?.student_answer || selectedQuizAnswers.value[index] || '未作答').slice(0,1000)}`,
    `参考答案：${String(grading?.correct_answer || question.answer || '').slice(0,500)}`
  ].join('\n')
  navigate('tutor')
}
async function reviewQuizAnimation(question) {
  const topic=relatedQuizAnimation(question)
  if(!topic)return
  animationInitialTopic.value=topic
  await showResourceContent('media')
}
async function reviewQuizPractice(index) {
  if(!quizGrading.value?.attempt_id)return
  const controller=accountController
  const target={attemptId:quizGrading.value.attempt_id,index}
  activeView.value='workspace';resultTab.value='overview'
  await nextTick()
  if(isCurrentAccount(controller) && activeView.value==='workspace' && resultTab.value==='overview') {
    await learningCoach.value?.focusQuestion(target)
  }
}

function quizDraftKey() {
  return currentUser.value.id && result.value?.plan_id ? `eduagent.quiz.v1:${currentUser.value.id}:${result.value.plan_id}` : null
}
function latestPlanAttempt() {
  return [...studentHistory.value.quiz_history].filter(item => item.plan_id === result.value?.plan_id && !item.practice_id && item.result_json).sort((a,b) => b.id-a.id)[0]
}
function setQuizAnswer(index, answer) {
  if (quizSubmitted.value || quizSubmissionRequest.value) return
  selectedQuizAnswers.value[index] = answer
  persistQuizDraft()
}
function persistQuizDraft() {
  const key = quizDraftKey()
  if (!key || quizSubmitted.value) return
  try {
    localStorage.setItem(key, JSON.stringify({answers:selectedQuizAnswers.value, pending:quizSubmissionRequest.value,
      baseline:latestPlanAttempt()?.id ?? null}))
    quizDraftStatus.value = '草稿已保存在本浏览器，重新登录同一账号可继续作答。'
  } catch { quizDraftStatus.value = '浏览器无法保存草稿，请勿刷新；提交后结果会保存到服务器。' }
}
function clearQuizDraft() {
  try { const key=quizDraftKey(); if (key) localStorage.removeItem(key) } catch {}
}
function restoreQuizState() {
  quizDraftStatus.value = ''
  const latest = latestPlanAttempt()
  let draft = null
  try { draft = JSON.parse(localStorage.getItem(quizDraftKey()) || 'null') } catch {}
  if (draft && draft.answers && typeof draft.answers === 'object' && !Array.isArray(draft.answers)
      && (draft.baseline ?? null) === (latest?.id ?? null)) {
    selectedQuizAnswers.value = Object.fromEntries(Object.entries(draft.answers).filter(([key,value]) => /^\d+$/.test(key) && Number(key)<quizList.value.length && typeof value === 'string'))
    quizSubmissionRequest.value = draft.pending?.plan_id === result.value.plan_id ? draft.pending : null
    quizDraftStatus.value = quizSubmissionRequest.value ? '已恢复上次待确认的提交，请重试保存；不会重复计分。' : '已恢复本浏览器的作答草稿。'
    return
  }
  if (!latest) return
  try {
    const saved = JSON.parse(latest.result_json)
    if (!Array.isArray(saved.answers)) return
    quizGrading.value = saved
    selectedQuizAnswers.value = Object.fromEntries(saved.answers.map(answer => [answer.question_index,answer.student_answer]))
    quizSubmitted.value = true
    quizSubmissionRequest.value = null
    clearQuizDraft()
    quizDraftStatus.value = '已恢复该方案最近一次作答与判分；点击“重新练习”开始新一轮。'
  } catch { quizDraftStatus.value = '历史作答记录无法解析，请在学习历史中检查。' }
}

async function submitQuiz() {
  const controller = accountController
  const selectionVersion = planSelectionVersion
  if (!quizList.value.length || quizSubmitting.value || quizSubmitted.value) return
  if (!result.value?.plan_id) {
    error.value = '请先生成并保存完整方案，再提交练习。'
    return
  }
  if (!quizSubmissionRequest.value) {
    quizSubmissionRequest.value = {
      plan_id: result.value.plan_id,
      submission_id: crypto.randomUUID(),
      answers: quizList.value.map((_, index) => ({ question_index: index, answer: String(selectedQuizAnswers.value[index] || '') }))
    }
  }
  persistQuizDraft()
  quizSubmitting.value = true
  error.value = ''
  try {
    const response = await apiFetch('/api/quiz/submit', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(quizSubmissionRequest.value)
    })
    if (!response.ok) throw new Error(await getBackendErrorMessage(response))
    const payload = await response.json()
    if (!isCurrentAccount(controller) || selectionVersion !== planSelectionVersion) return
    quizGrading.value = payload
    quizSubmitted.value = true
    clearQuizDraft()
    quizDraftStatus.value = '作答结果已保存到服务器。'
    quizAttempts.value.push({ time: new Date().toLocaleString(), score: payload.score_percent, wrongPoints: payload.wrong_points })
    accountProfile.value = payload.profile
    await loadStudentHistory()
  } catch (err) {
    if (!isCurrentAccount(controller) || selectionVersion !== planSelectionVersion) return
    error.value = `练习结果保存失败：${err.message}。可重试保存，不会重复计分。`
  } finally {
    if (isCurrentAccount(controller) && selectionVersion === planSelectionVersion) quizSubmitting.value = false
  }
}

function resetQuiz() {
  if (quizSubmitting.value) return
  selectedQuizAnswers.value = {}
  quizSubmitted.value = false
  quizGrading.value = null
  quizSubmissionRequest.value = null
  quizSubmitting.value = false
  persistQuizDraft()
}

function isResourceCompleted(key) {
  return completedResourceKeys.value.includes(key)
}

async function toggleResourceCompletion(key) {
  const controller = accountController
  const selectionVersion = planSelectionVersion
  if (!key) return
  if (isResourceCompleted(key)) {
    completedResourceKeys.value = completedResourceKeys.value.filter((item) => item !== key)
  } else {
    completedResourceKeys.value = [...completedResourceKeys.value, key]
  }
  try {
    const completed = isResourceCompleted(key)
    const response = await apiFetch('/api/progress', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ student_id: currentUser.value.id, plan_id: result.value?.plan_id ?? null, resource_name: key, progress: completed ? 100 : 0, completed: completed ? 1 : 0 })
    })
    if (!response.ok) throw new Error(await getBackendErrorMessage(response))
    const saved = await response.json()
    if (!isCurrentAccount(controller) || selectionVersion !== planSelectionVersion) return
    const planId = result.value?.plan_id ?? null
    studentHistory.value.progress = [
      ...studentHistory.value.progress.filter(item => !((item.plan_id ?? null) === planId && item.resource_name === key)),
      { id: saved.progress_id, plan_id: planId, resource_name: key, progress: completed ? 100 : 0, completed: completed ? 1 : 0 }
    ]
  } catch (err) {
    if (!isCurrentAccount(controller) || selectionVersion !== planSelectionVersion) return
    error.value = `资源进度保存失败：${err.message}`
  }
}

function fallbackText(value, fallback) {
  const text = displayValue(value, '').trim()
  return text || fallback
}

function projectExpansionMarkdown(value) {
  const rawContent = fallbackText(value, '补充更多例题、可视化演示或自动判题入口。')
  const fencedMarkdown = rawContent.match(/^```(?:markdown|md)?\s*\n([\s\S]*?)\n```\s*$/i)
  const content = fencedMarkdown ? fencedMarkdown[1].trim() : rawContent
  if (/^(?:#{1,6}\s|[-*]\s|\d+[.、]\s|>|```)/m.test(content)) return content

  return content
    .split(/[。；;\n]+/)
    .map((item) => item.trim())
    .filter(Boolean)
    .map((item) => `- ${item}`)
    .join('\n')
}

function buildResourceContent(key) {
  const profile = result.value?.profile || {}
  const weakPoints = diagnosisList.value.map((item) => item.knowledge_point || item.problem).filter(Boolean)
  const weakPointText = weakPoints.length ? weakPoints.join('、') : '链表、树、递归等待确认知识点'
  const goal = formatLearningGoal(profile.learning_goal)
  const period = formatArray(profile.time_arrangement)

  const sections = {
    design: [
      '# 资源设计方案',
      `适用对象：${formatArray(profile.grade)} / ${formatArray(profile.major)}`,
      `学习目标：${goal}`,
      `重点薄弱点：${weakPointText}`,
      `学习周期：${period}`,
      '',
      '## 资源组合',
      '- PPT：用于快速建立知识框架和课堂讲解顺序。',
      '- 题库：用于检测概念、代码阅读和综合应用能力。',
      '- 动画/视频脚本：用于解释指针变化、递归调用栈等动态过程。',
      '- 实操案例：用于把概念落实到 C 语言代码运行和调试。',
      '- 实践项目：用于完成一个可验收的小型数据结构任务。',
      '',
      '## 推荐使用顺序',
      '1. 先阅读讲解文档与学习路径。',
      '2. 根据 PPT 大纲完成一轮知识梳理。',
      '3. 观看或制作动画脚本对应的过程演示。',
      '4. 跟做实操案例并记录错误点。',
      '5. 完成题库训练和实践项目验收。'
    ].join('\n'),
    slides: [
      '# PPT 课件大纲',
      '1. 封面：数据结构个性化学习资源包',
      `2. 学习者画像：${formatArray(profile.programming_foundation)}，${formatArray(profile.course_level)}`,
      `3. 本轮学习目标：${goal}`,
      `4. 薄弱点地图：${weakPointText}`,
      '5. 核心知识讲解：结合 RAG 来源梳理概念、操作和复杂度。',
      '6. 动态过程演示：指针变化 / 递归调用栈 / 遍历顺序。',
      '7. 代码案例拆解：输入、过程、输出、易错点。',
      '8. 课堂练习：选择题、填空题、代码阅读题。',
      '9. 实践任务：完成小项目并按验收标准自查。',
      '10. 总结与下一步复习建议。'
    ].join('\n'),
    quiz: fallbackText(result.value?.resources?.quiz, '暂无结构化题库。可先使用“导出题库 JSON”检查后端返回。'),
    media: [
      '# 教学动画使用指南',
      '1. 选择主题，先观察初始结构；点击“下一步”预测并检查状态变化。',
      '2. 点击“播放”自动演示；可暂停、回退、拖动步骤或切换速度。',
      '3. 黄色节点表示当前操作对象，黄色代码行对应当前步骤。',
      '4. 树遍历中对照调用栈与输出，区分“进入节点”和“访问节点”。',
      '5. 点击“下载当前主题 GIF”生成文件，再点击下方下载链接保存。',
      '这些动画使用固定示例。切换主题会回到第一步，GIF 包含相同的步骤与说明。'
    ].join('\n'),
    case: [
      '# 实操案例材料',
      '## 实验目标',
      `围绕 ${weakPointText} 完成一次可运行、可调试、可解释的 C 语言练习。`,
      '',
      '## 操作步骤',
      '1. 阅读题目和输入输出要求。',
      '2. 手动画出关键结构变化。',
      '3. 编写核心函数并加入调试输出。',
      '4. 使用边界数据测试。',
      '5. 对照答案解释每一步变量变化。',
      '',
      '## 代码材料',
      fallbackText(result.value?.resources?.code, '后端暂未返回代码案例。')
    ].join('\n'),
    project: [
      '# 实践项目学习材料',
      '## 项目名称',
      '数据结构学习助手：薄弱点训练小工具',
      '',
      '## 项目目标',
      `围绕 ${weakPointText} 设计一个小型命令行程序，完成输入、处理、输出和结果解释。`,
      '',
      '## 里程碑',
      '1. 明确数据结构和核心操作。',
      '2. 完成基础功能实现。',
      '3. 增加 3 组正常测试和 2 组边界测试。',
      '4. 写出复杂度分析和易错点说明。',
      '',
      '## 验收标准',
      '- 程序可以独立运行。',
      '- 核心操作结果正确。',
      '- 能解释关键变量或结构变化。',
      '- 能说明时间复杂度和空间复杂度。',
      '',
      '## 拓展方向',
      projectExpansionMarkdown(result.value?.resources?.reading)
    ].join('\n')
  }

  return sections[key] || sections.design
}

function downloadText(filename, content, type = 'text/plain;charset=utf-8') {
  const blob = new Blob([content], { type })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}

function downloadActiveResource() {
  const name = activeResource.value?.title || '学习资源'
  downloadText(`${name}.md`, activeResourceContent.value, 'text/markdown;charset=utf-8')
}

async function generateArtifact(key, topic = null) {
  const controller = accountController
  const selectionVersion = planSelectionVersion
  if (!result.value || artifactLoading.value) return
  const type = key === 'slides' ? 'ppt' : 'animation'
  artifactLoading.value = key
  error.value = ''
  try {
    const response = await apiFetch(`/api/resources/${type}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        student_id: currentUser.value.id, plan_id: result.value?.plan_id ?? null,
        profile: result.value.profile || accountProfile.value || {},
        diagnosis: result.value.diagnosis || null,
        plan: result.value.plan || '',
        ...(type === 'animation' ? { topic } : {})
      })
    })
    if (!response.ok) throw new Error(await getBackendErrorMessage(response))
    const artifact = await response.json()
    if (!isCurrentAccount(controller) || selectionVersion !== planSelectionVersion) return
    generatedArtifacts.value = [
      { ...artifact, resource_type: type, status: 'ready' },
      ...generatedArtifacts.value.filter((item) => item.resource_id !== artifact.resource_id && item.id !== artifact.resource_id)
    ]
    studentHistory.value.generated_resources = [
      { ...artifact, resource_type: type, status: 'ready' },
      ...studentHistory.value.generated_resources
    ]
    activeResourceKey.value = key
  } catch (err) {
    if (!isCurrentAccount(controller) || selectionVersion !== planSelectionVersion) return
    error.value = `${type === 'ppt' ? 'PPT' : '动画'}生成失败：${err.message}`
  } finally {
    if (!isCurrentAccount(controller) || selectionVersion !== planSelectionVersion) return
    artifactLoading.value = ''
  }
}

function downloadResourcePack() {
  const content = multimodalResources.value
    .map((item) => `# ${item.title}\n\n${buildResourceContent(item.key)}`)
    .join('\n\n---\n\n')
  downloadText('知构学堂-多模态学习资源包.md', content, 'text/markdown;charset=utf-8')
}

function downloadQuizBank() {
  const quiz = quizList.value.length ? quizList.value : result.value?.resources?.quiz || []
  downloadText('知构学堂-个性化题库.json', JSON.stringify(quiz, null, 2), 'application/json;charset=utf-8')
}

async function generatePlan() {
  quizDraftStatus.value = ''
  const controller = accountController
  if (!message.value.trim()) {
    error.value = '请先描述你的学习情况、薄弱点或目标。'
    return
  }

  const selectionVersion = ++planSelectionVersion
  const generationCourseId = activeCourseId.value
  restoringPlanId.value = null
  planRestoreError.value = ''
  loading.value = true
  error.value = ''
  result.value = null
  qualityExpanded.value = false
  resetStages()

  try {
    const response = await apiFetch('/api/agent/full-generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/x-ndjson' },
      body: JSON.stringify({
        message: buildRequestMessage(),
        student_id: currentUser.value.id,
        ...(activeCourseId.value ? { course_id: activeCourseId.value } : {})
      })
    })

    if (!response.ok) {
      throw new Error(`后端接口请求失败: ${await getBackendErrorMessage(response)}`)
    }

    const json = await readGeneration(response, controller, selectionVersion)
    if (!isCurrentAccount(controller) || selectionVersion !== planSelectionVersion) return
    if (json.code !== 200) throw new Error(json.message || '生成失败')

    result.value = { ...json.data, plan_id: json.plan_id, course_id: generationCourseId ?? null }
    accountProfile.value = json.data?.profile || accountProfile.value
    await loadStudentHistory()
    if (!isCurrentAccount(controller) || selectionVersion !== planSelectionVersion) return
    selectedQuizAnswers.value = {}
    quizSubmitted.value = false
    quizGrading.value = null
    quizSubmissionRequest.value = null
    quizSubmitting.value = false
    completedResourceKeys.value = []
    completeStages()
    resultTab.value = 'overview'
  } catch (err) {
    if (!isCurrentAccount(controller) || selectionVersion !== planSelectionVersion) return
    console.error(err)
    error.value = err.message || '请求失败，请检查后端服务是否启动。'
  } finally {
    if (!isCurrentAccount(controller) || selectionVersion !== planSelectionVersion) return
    loading.value = false
  }
}

onBeforeUnmount(() => {
  resetAccountState()
})

// 刷新页面或从课程库返回同一标签页时，沿用 sessionStorage 中的登录态。
function restoreStoredSession() {
  let savedToken = ''
  let savedStudent = ''
  let savedName = ''
  try {
    savedToken = sessionStorage.getItem('eduagent.accessToken') || ''
    savedStudent = sessionStorage.getItem('eduagent.studentId') || ''
    savedName = sessionStorage.getItem('eduagent.username') || ''
  } catch { return }
  if (!savedToken || !savedStudent) return
  accessToken.value = savedToken
  currentUser.value = { id: String(savedStudent), name: savedName || '同学' }
  isAuthenticated.value = true
  restorePendingTutorRequests()
  // 先拿到课程列表，历史里的最近方案才能安全地同步到“当前课程”。
  loadCourseOptions().then(() => loadStudentHistory())
}

restoreStoredSession()
</script>
