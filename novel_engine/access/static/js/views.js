import { intensityChart, radarChart, scoreBars } from "./charts.js";
import { state } from "./store.js";
import {
  $,
  actionCategoryLabel,
  esc,
  fmtDate,
  fmtNumber,
  goalStateLabel,
  guidanceLabel,
  memoryTypeLabel,
  needKindLabel,
  paragraphsOf,
  phaseLabel,
  riskLabel,
  roleLabel,
  sceneStatusLabel,
} from "./utils.js";

const EVENT_LABELS = {
  "generation.started": "开始生成",
  "paragraph.generated": "段落完成",
  "chapter.completed": "章节完成",
  "evaluation.started": "开始评估",
  "evaluation.completed": "评估完成",
  "state.updated": "状态更新",
  "phase.changed": "阶段推进",
  "memory.triggered": "记忆触发",
  "goals.arbitrated": "目标仲裁",
  "config.reloaded": "配置已重载",
  "engine.error": "引擎错误",
  "engine.task_error": "任务错误",
  "generation.stopped": "生成停止",
  "intervention.accepted": "干预已记录",
  "batch.progress": "批量进度",
  "batch.started": "批量开始",
  "batch.completed": "批量完成",
  "engine.ready": "引擎就绪",
  "chapter.updated": "章节已保存",
  "style.changed": "文风已切换",
  "checkpoint.saved": "检查点已保存",
  "snapshot": "实时快照",
};

export function renderAll() {
  renderTopbar();
  renderSidebar();
  renderReader();
  renderInspector();
  renderStatusbar();
}

export function renderTopbar() {
  const status = state.status;
  const project = status?.project;
  $("#project-title").textContent = project?.title || "未命名书稿";
  const pill = $("#status-pill");
  const phase = status?.phase || "idle";
  pill.className = `status-pill phase-${phase}`;
  pill.innerHTML = `<i></i><span>${esc(phaseLabel(phase))}</span>`;
  const blocked = status?.review?.blocked || {};
  pill.title = blocked.chapter ? `第 ${blocked.chapter} 章未达到分数线，批量生成已停止` : "";
  $("#connection-dot").className = `connection-dot ${state.connected ? "online" : "offline"}`;
  $("#connection-dot").title = state.connected ? "实时连接正常" : "实时连接断开";
  $("#btn-theme").innerHTML = state.theme === "ink"
    ? `<svg class="icon"><use href="#i-sun"></use></svg>`
    : `<svg class="icon"><use href="#i-moon"></use></svg>`;
}

export function renderSidebar() {
  const status = state.status;
  const detail = state.stackDetail;
  const meta = detail?.meta || {};
  const palette = meta.palette || ["#10141a", "#b23a2f", "#c9a25e"];
  const glyph = meta.cover_glyph || "墨";
  const stackName = status?.stack_name || "尚未选择配置堆叠";
  const tagline = meta.tagline || "选择配置堆叠、文风与目标，开始第一章。";
  const hasProject = Boolean(status?.project);

  $("#stack-card").innerHTML = `
    <div class="stack-cover" style="--cover-a:${esc(palette[0])};--cover-b:${esc(palette[1])};--cover-c:${esc(palette[2])}">
      <div class="cover-orbit"></div>
      <div class="cover-glyph">${esc(glyph)}</div>
      <div class="cover-meta">
        <span class="cover-kicker">${hasProject ? "正在创作" : "等待开始"}</span>
        <h2>${esc(stackName)}</h2>
        <p>${esc(tagline)}</p>
      </div>
    </div>
    <button class="genre-switch" data-action="open-stacks">
      <svg class="icon"><use href="#i-swap"></use></svg>
      <span>更换配置堆叠</span>
      <svg class="icon icon-right"><use href="#i-chevron"></use></svg>
    </button>
  `;

  const styles = detail?.styles || [];
  $("#style-select").innerHTML = styles.length
    ? styles
        .map(
          (style) =>
            `<option value="${esc(style)}" ${style === status?.style ? "selected" : ""}>${esc(style)}</option>`,
        )
        .join("")
    : `<option value="">暂无可选文风</option>`;
  $("#style-select").disabled = !hasProject || state.generating || !styles.length;

  $("#target-words").textContent = fmtNumber(status?.chapter?.target_words || 0);
  const renderer = status?.renderer || {};
  const fallbacks = Number(renderer.fallbacks || 0);
  const renderBadge = $("#render-badge");
  renderBadge.textContent = renderer.mode === "llm" ? "大模型" : "模板";
  renderBadge.classList.toggle("warn", Boolean(renderer.last_error));
  renderBadge.title =
    renderer.mode === "llm"
      ? `渲染模型：${renderer.model || "未配置"}；大模型 ${renderer.llm_scenes || 0} 场，模板 ${renderer.template_scenes || 0} 场，回退 ${fallbacks} 次${
          renderer.last_error ? `；最近错误：${renderer.last_error}` : ""
        }`
      : "模板渲染";
  const renderHealth = $("#render-health");
  if (renderHealth) {
    renderHealth.hidden = !(renderer.mode === "llm" && (fallbacks > 0 || renderer.last_error));
    renderHealth.textContent = fallbacks > 0 ? `模型回退 ${fallbacks} 次，已回退到模板` : "";
    renderHealth.title = renderer.last_error || "";
  }
  const intensity = Math.round(status?.chapter?.intensity || 0);
  $("#intensity-value").textContent = intensity;
  $("#intensity-bar").style.width = `${intensity}%`;

  $("#btn-generate").disabled = state.generating;
  $("#btn-generate").classList.toggle("is-loading", state.generating);
  $("#btn-generate .label").textContent = state.generating ? "正在生成…" : "生成一章";
  $("#btn-batch").disabled = state.generating || !hasProject;
  $("#btn-stop").disabled = !state.generating;

  renderPhaseTimeline();
  renderArcCard();
}

function renderPhaseTimeline() {
  const phases = state.stackDetail?.meta?.phases || [];
  const current = state.status?.chapter?.phase;
  const currentIndex = phases.findIndex((phase) => phase.id === current);
  if (!phases.length) {
    $("#phase-timeline").innerHTML = `<li class="stage-empty">选择配置堆叠后显示叙事阶段</li>`;
    return;
  }
  $("#phase-timeline").innerHTML = phases
    .map((phase, index) => {
      const status = index < currentIndex ? "done" : index === currentIndex ? "active" : "pending";
      return `
        <li class="stage-item ${status}" style="--stage-color:${index === currentIndex ? "var(--accent)" : "var(--faint)"}">
          <span class="stage-dot"></span>
          <div class="stage-copy">
            <b>${esc(phase.name)}</b>
            <small>${esc(phase.description || "")}</small>
          </div>
        </li>`;
    })
    .join("");
}

function renderArcCard() {
  const status = state.status;
  const arcs = state.stackDetail?.arcs || [];
  const arc = arcs.find((item) => item.name === status?.chapter?.arc) || arcs[0];
  const arcPhase = status?.chapter?.arc_phase || "setup";
  const registry = state.blackboard?.foreshadowing_registry || [];
  const pending = registry.filter((item) => item.status === "pending");
  const overdue = registry.filter((item) => item.status === "overdue");
  if (!arc) {
    $("#arc-card").innerHTML = `<p class="empty-copy">尚未载入卷配置。</p>`;
    return;
  }
  $("#arc-phase").textContent = arcPhase;
  $("#arc-card").innerHTML = `
    <div class="arc-card">
      <div class="arc-title"><b>${esc(arc.name)}</b><span>${esc(arc.target_chapters?.join("-") || "")} 章</span></div>
      <div class="arc-events">
        ${(arc.key_events || [])
          .map((event) => `<span class="${state.status?.chapter?.phase === "resolution" ? "done" : ""}">${esc(event)}</span>`)
          .join("")}
      </div>
      <div class="foreshadow-list">
        ${pending
          .map(
            (item) =>
              `<div class="foreshadow-item"><span>${esc(item.content || item.id)}</span><b>${esc(item.deadline_chapter || "-")}</b></div>`,
          )
          .join("") || `<div class="foreshadow-item"><span>暂无待回收伏笔</span><b>-</b></div>`}
        ${overdue
          .map(
            (item) =>
              `<div class="foreshadow-item overdue"><span>${esc(item.content || item.id)}</span><b>逾期</b></div>`,
          )
          .join("")}
      </div>
    </div>
  `;
}

function setScroll(element, top) {
  if (!element) return;
  element.scrollTo({ top, behavior: "instant" });
}

export function renderReader() {
  const scroller = $("#reader");
  const position = scroller ? scroller.scrollTop : 0;
  const live = state.live;
  const chapter = state.currentChapter;
  const showLive = Boolean(live && !state.manualSelection);
  const hasContent = Boolean(showLive || chapter);

  $("#empty-state").hidden = hasContent;
  $("#chapter-view").hidden = !hasContent;
  $("#chapter-editor").hidden = true;

  if (!hasContent) {
    $("#live-banner").hidden = true;
    const hasProject = Boolean(state.status?.project);
    $("#empty-state").innerHTML = `
      <div class="empty-glyph">墨</div>
      <h2>${hasProject ? "纸已铺开，只差第一句" : "从一张空白纸开始"}</h2>
      <p>${hasProject ? "引擎已经就绪。目标、需求与记忆会决定下一段动作。" : "选择配置堆叠、文风与目标。程序负责逻辑，数据负责内容，模型负责辅助。"}</p>
      <div class="empty-features">
        <span>目标仲裁</span><span>需求衰减</span><span>记忆触发</span><span>行为树</span><span>世界层</span>
      </div>
      <button class="primary-btn" data-action="${hasProject ? "generate" : "open-stacks"}">
        <svg class="icon"><use href="#${hasProject ? "i-feather" : "i-plus"}"></use></svg>
        <span>${hasProject ? "生成第一章" : "选择配置堆叠"}</span>
      </button>
    `;
    return;
  }

  if (showLive) {
    renderLiveChapter(live);
    return;
  }

  if (!chapter) {
    $("#empty-state").hidden = false;
    $("#chapter-view").hidden = true;
    return;
  }

  const total = state.chapters.length;
  const index = state.chapters.findIndex((item) => item.number === chapter.number);
  $("#chapter-position").textContent = `第 ${chapter.number} 章 · ${index + 1}/${total}`;
  $("#btn-prev").disabled = index <= 0;
  $("#btn-next").disabled = index < 0 || index >= total - 1;
  $("#btn-edit").hidden = state.editing;
  $("#btn-save").hidden = !state.editing;
  $("#btn-cancel-edit").hidden = !state.editing;
  $("#live-banner").hidden = !(state.manualSelection && live);

  const phaseName = state.stackDetail?.meta?.phases?.find((item) => item.id === chapter.phase)?.name || chapter.phase;
  const arcName = state.stackDetail?.arcs?.find((item) => item.id === chapter.arc)?.name || chapter.arc;
  $("#chapter-kicker").textContent = `第 ${chapter.number} 章 · ${phaseName || ""} · ${arcName || ""}`;
  $("#chapter-title").textContent = chapter.title;
  $("#chapter-meta").innerHTML = `
    <span><svg class="icon"><use href="#i-type"></use></svg>${fmtNumber(chapter.word_count)} 字</span>
    <span><svg class="icon"><use href="#i-pulse"></use></svg>强度 ${Math.round(chapter.intensity || 0)}</span>
    <span><svg class="icon"><use href="#i-clock"></use></svg>${esc(fmtDate(chapter.created_at))}</span>
  `;
  const image = (state.chapterAssets || []).find((item) => item.task === "chapter");
  const figure = $("#chapter-image");
  figure.hidden = !image || state.editing;
  if (image) {
    $("#chapter-image-file").src = image.url;
    $("#chapter-image-file").alt = image.prompt;
    $("#chapter-image-caption").textContent = `${image.size} · ${image.model}`;
  }
  const inline = (chapter.images || []).slice().sort((left, right) => Number(left.after) - Number(right.after));
  $("#chapter-text").innerHTML = paragraphsOf(chapter.text)
    .map((paragraph, index) => {
      const figures = inline
        .filter((item) => Number(item.after) === index + 1)
        .map(
          (item) =>
            `<figure class="inline-image"><img src="${item.url}" alt="${esc(item.caption)}" loading="lazy" /><figcaption>${esc(
              item.caption,
            )}</figcaption></figure>`,
        )
        .join("");
      const edit = state.paragraphEdit;
      if (edit && edit.index === index) return `${paragraphEditor(index, edit.value)}${figures}`;
      const lead = index === 0 ? ' class="lead"' : "";
      return `<p data-paragraph="${index}"${lead} title="双击编辑这一段">${esc(paragraph)}</p>${figures}`;
    })
    .join("");
  $("#chapter-footer").innerHTML = renderChapterFooter(chapter);
  $("#chapter-text").hidden = state.editing;
  $("#chapter-footer").hidden = state.editing;
  if (state.paragraphEdit) bindParagraphEditor(chapter);
  setScroll(scroller, position);
  if (state.editing) {
    const editor = $("#chapter-editor");
    editor.hidden = false;
    if (document.activeElement !== editor) editor.value = chapter.text;
    renderEditToolbar(chapter);
  } else {
    $("#chapter-edit-toolbar").hidden = true;
  }
}

function renderLiveChapter(live) {
  const paragraphs = live.paragraphs || [];
  $("#chapter-position").textContent = `正在生成 第 ${live.number} 章`;
  $("#btn-prev").disabled = true;
  $("#btn-next").disabled = true;
  $("#btn-edit").hidden = true;
  $("#btn-save").hidden = true;
  $("#btn-cancel-edit").hidden = true;
  $("#live-banner").hidden = true;
  $("#chapter-kicker").textContent = `实时 · 第 ${live.number} 章`;
  $("#chapter-title").textContent = "正在落笔";
  $("#chapter-meta").innerHTML = `
    <span><svg class="icon"><use href="#i-pulse"></use></svg>实时生成</span>
    <span><svg class="icon"><use href="#i-type"></use></svg>${fmtNumber(live.wordCount || 0)} 字</span>
    <span><svg class="icon"><use href="#i-layers"></use></svg>${live.actions?.length || 0} 个动作</span>
  `;
  $("#chapter-text").hidden = false;
  $("#chapter-footer").hidden = false;
  $("#chapter-text").innerHTML =
    paragraphs.map((paragraph, index) => `<p class="${index === paragraphs.length - 1 ? "live-paragraph" : ""}">${esc(paragraph)}</p>`).join("") +
    `<p class="typing-line"><span class="typing-cursor"></span></p>`;
  const counts = {};
  for (const action of live.actions || []) {
    const label = action.label || action.action_id;
    counts[label] = (counts[label] || 0) + 1;
  }
  $("#chapter-footer").innerHTML = `
    <div class="chapter-actions">
      <span class="footer-label">本章动作</span>
      ${Object.entries(counts)
        .map(([label, count]) => `<span class="action-chip">${esc(label)} ×${count}</span>`)
        .join("")}
    </div>
    <div class="live-note"><span class="live-dot"></span> 文字正在生成，完成后自动归档</div>
  `;
}

function renderChapterFooter(chapter) {
  const counts = {};
  for (const action of chapter.actions || []) {
    const label = action.label || action.action_id;
    counts[label] = (counts[label] || 0) + 1;
  }
  const memories = chapter.memories || [];
  return `
    <div class="chapter-edit-hint-line">
      <svg class="icon"><use href="#i-edit"></use></svg>双击任意一段可以单独修改这一段，⌘/Ctrl + S 保存整章
    </div>
    <div class="chapter-actions">
      <span class="footer-label">本章动作</span>
      ${Object.entries(counts)
        .map(([label, count]) => `<span class="action-chip">${esc(label)} ×${count}</span>`)
        .join("") || `<span class="muted">暂无动作记录</span>`}
    </div>
    ${
      memories.length
        ? `<div class="chapter-beats">${memories
            .map((memory) => `<span class="beat-chip"><svg class="icon"><use href="#i-brain"></use></svg>${esc(memory)}</span>`)
            .join("")}</div>`
        : ""
    }
  `;
}

function countWords(text) {
  const cjk = text.match(/[㐀-䶿一-鿿豈-﫿]/g) || [];
  const latin = text.match(/[A-Za-z0-9]+/g) || [];
  return cjk.length + latin.length;
}

export function renderEditToolbar(chapter) {
  const bar = $("#chapter-edit-toolbar");
  bar.hidden = false;
  const editor = $("#chapter-editor");
  const value = editor.value;
  const words = countWords(value);
  const paragraphs = paragraphsOf(value).length;
  const target = Number(state.status?.chapter?.target_words || 0);
  const delta = target ? words - target : 0;
  $("#edit-words").textContent = `${fmtNumber(words)} 字`;
  $("#edit-paragraphs").textContent = `${paragraphs} 段`;
  $("#edit-delta").textContent = target ? `${delta > 0 ? "+" : ""}${fmtNumber(delta)} 字` : "未设目标";
  $("#edit-delta").classList.toggle("over", delta > 0);
  $("#btn-edit-restore").disabled = value === chapter.text;
}

function paragraphEditor(index, value) {
  return `
    <div class="paragraph-edit" data-edit-index="${index}">
      <div class="paragraph-edit-head">
        <b>第 ${index + 1} 段</b><span>${fmtNumber(countWords(value))} 字</span>
        <span class="paragraph-edit-hint">Ctrl ↵ 保存 · Esc 取消</span>
      </div>
      <textarea id="paragraph-edit-text" spellcheck="false">${esc(value)}</textarea>
      <div class="paragraph-edit-actions">
        <button class="primary-btn" id="paragraph-edit-save" type="button">保存</button>
        <button class="ghost-btn" id="paragraph-edit-cancel" type="button">取消</button>
      </div>
    </div>`;
}

function bindParagraphEditor(chapter) {
  const edit = state.paragraphEdit;
  const field = $("#paragraph-edit-text");
  if (!edit || !field) return;
  const autosize = () => {
    field.style.height = "1px";
    field.style.height = `${field.scrollHeight}px`;
  };
  field.focus({ preventScroll: true });
  field.setSelectionRange(0, 0);
  autosize();
  field.addEventListener("input", () => {
    const head = field.closest(".paragraph-edit").querySelector(".paragraph-edit-head span");
    if (head) head.textContent = `${fmtNumber(countWords(field.value))} 字`;
    state.paragraphEdit = { ...edit, value: field.value };
    autosize();
  });
  const submit = () => {
    window.dispatchEvent(
      new CustomEvent("chapter:paragraph", {
        detail: { index: edit.index, text: field.value },
      }),
    );
  };
  $("#paragraph-edit-save").addEventListener("click", submit);
  $("#paragraph-edit-cancel").addEventListener("click", () => {
    state.paragraphEdit = null;
    renderReader();
  });
  field.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
      event.preventDefault();
      submit();
    }
    if (event.key === "Escape") {
      event.preventDefault();
      state.paragraphEdit = null;
      renderReader();
    }
  });
}

export function renderInspector() {
  const tabs = $("#inspector-tabs");
  tabs.querySelectorAll("[data-tab]").forEach((button) => {
    const active = button.dataset.tab === state.activeTab;
    button.classList.toggle("active", active);
    button.setAttribute("aria-selected", String(active));
  });
  for (const tab of ["goals", "memories", "needs", "world", "cognition", "narrative", "evaluation"]) {
    $(`#tab-${tab}`).hidden = state.activeTab !== tab;
  }
  if (state.activeTab === "goals") renderGoalsTab();
  if (state.activeTab === "memories") renderMemoriesTab();
  if (state.activeTab === "needs") renderNeedsTab();
  if (state.activeTab === "world") renderWorldTab();
  if (state.activeTab === "cognition") renderCognitionTab();
  if (state.activeTab === "narrative") renderNarrativeTab();
  if (state.activeTab === "evaluation") renderEvaluationTab();
}

function renderGoalsTab() {
  const goals = state.status?.goals || [];
  const characters = state.status?.characters || [];
  const characterSection = `
    <section class="inspector-section">
      <div class="section-title"><span>角色</span><small>${characters.length} 人</small></div>
      <div class="character-list">
        ${characters
          .map(
            (character) => `
              <article class="character-card role-${esc(character.role)}" style="--role-color:${character.role === "protagonist" ? "#d8b36a" : character.role === "antagonist" ? "#9a6b8f" : "#6fbf9a"}">
                <div class="character-head">
                  <div class="character-avatar">${esc(String(character.name || "?").slice(0, 1))}</div>
                  <div class="character-title">
                    <h4>${esc(character.name)}<span class="role-badge">${esc(roleLabel(character.role))}</span></h4>
                    <small>${esc(character.location || "")}</small>
                  </div>
                  <button class="icon-btn tiny" data-action="edit-character" data-id="${esc(character.id)}" title="调整角色状态">
                    <svg class="icon"><use href="#i-edit"></use></svg>
                  </button>
                </div>
                <div class="hp-row">
                  <span>生命</span>
                  <div class="hp-track"><i style="width:${Math.max(0, Math.min(100, Number(character.hp || 0)))}%"></i></div>
                  <b>${Math.round(Number(character.hp || 0))}</b>
                </div>
                ${
                  character.items?.length
                    ? `<div class="item-chips">${character.items.map((item) => `<span>${esc(item)}</span>`).join("")}</div>`
                    : ""
                }
              </article>`,
          )
          .join("")}
      </div>
    </section>
  `;
  if (!goals.length) {
    $("#tab-goals").innerHTML = `${characterSection}<div class="inspector-empty"><div class="empty-glyph small">标</div><h3>还没有目标</h3><p>目标决定角色要什么，禁忌决定他不能用什么手段。</p></div>`;
    return;
  }
  $("#tab-goals").innerHTML = `
    ${characterSection}
    <section class="inspector-section">
      <div class="section-title"><span>目标仲裁</span><small>${goals.filter((goal) => goal.state === "dominant").length} 个主导</small></div>
      <div class="goal-list">
        ${goals
          .map(
            (goal) => `
              <article class="goal-card ${goal.state}">
                <div class="goal-head">
                  <h4>${esc(goal.id)}</h4>
                  <span class="goal-state ${goal.state}">${esc(goalStateLabel(goal.state))}</span>
                </div>
                <p class="goal-statement">${esc(goal.statement)}</p>
                <div class="goal-meta">
                  <span>优先级 ${goal.priority}</span>
                  <div class="goal-urgency"><i style="width:${Math.min(100, Number(goal.urgency || 0) / 2)}%"></i></div>
                  <b>${Math.round(Number(goal.urgency || 0))}</b>
                  <button class="icon-btn tiny" data-action="edit-goal" data-id="${esc(goal.id)}" title="调整紧迫度">
                    <svg class="icon"><use href="#i-edit"></use></svg>
                  </button>
                </div>
                ${
                  goal.taboo?.length
                    ? `<div class="taboo-chips">${goal.taboo.map((item) => `<span>${esc(item)}</span>`).join("")}</div>`
                    : ""
                }
              </article>`,
          )
          .join("")}
      </div>
    </section>
  `;
}

function renderMemoriesTab() {
  const memories = state.status?.memories || [];
  $("#tab-memories").innerHTML = `
    <section class="inspector-section">
      <div class="section-title"><span>记忆条目</span><small>${memories.length} 条</small></div>
      <div class="memory-list">
        ${
          memories.length
            ? memories
                .map(
                  (memory) => `
                    <article class="memory-card">
                      <div class="memory-head">
                        <span class="memory-type">${esc(memoryTypeLabel(memory.type))}</span>
                        <span class="muted">${memory.triggered_chapter ? `第 ${memory.triggered_chapter} 章触发` : "未触发"}</span>
                      </div>
                      <p class="memory-content">${esc(memory.content)}</p>
                      <div class="memory-meta">
                        <span>重要度</span>
                        <div class="memory-importance"><i style="width:${Math.max(0, Math.min(100, Number(memory.importance || 0)))}%"></i></div>
                        <b>${Math.round(Number(memory.importance || 0))}</b>
                      </div>
                    </article>`,
                )
                .join("")
            : `<p class="empty-copy">还没有记忆条目。</p>`
        }
      </div>
      <button class="ghost-btn wide" data-action="add-memory" style="margin-top:10px">
        <svg class="icon"><use href="#i-plus"></use></svg>添加记忆
      </button>
    </section>
  `;
}

function renderNeedsTab() {
  const needs = state.status?.needs || [];
  $("#tab-needs").innerHTML = `
    <section class="inspector-section">
      <div class="section-title"><span>需求值</span><small>越低越紧迫</small></div>
      <div class="need-list">
        ${
          needs.length
            ? needs
                .map((need) => {
                  const value = Number(need.value || 0);
                  const urgent = value <= Number(need.threshold?.urgent || 30);
                  const critical = value <= Number(need.threshold?.critical || 15);
                  return `
                    <div class="need-row">
                      <span class="need-name">${esc(needKindLabel(need.kind))}${critical ? `<span class="need-badge">临界</span>` : urgent ? `<span class="need-badge">紧急</span>` : ""}</span>
                      <div class="need-track"><i style="width:${Math.max(0, Math.min(100, value))}%"></i></div>
                      <span class="need-value">${Math.round(value)}</span>
                    </div>`;
                })
                .join("")
            : `<p class="empty-copy">还没有需求配置。</p>`
        }
      </div>
    </section>
  `;
}

function renderWorldTab() {
  const status = state.status;
  const world = status?.world || {};
  const time = status?.in_game_time || {};
  const locations = world.locations || [];
  const present = new Set(world.present || []);
  const events = world.events || [];
  const rumors = world.rumors || [];
  const weather = world.weather || {};
  const resources = world.resources || [];
  const economy = world.economy || {};
  const prices = economy.prices || [];
  const factions = world.factions || [];
  const occluders = world.occluders || [];
  const neighbors = Object.entries(world.neighbors || {})
    .map(([name, cost]) => ({ name, cost }))
    .sort((left, right) => left.cost - right.cost);
  $("#tab-world").innerHTML = `
    <section class="inspector-section">
      <div class="section-title"><span>世界时间</span><small>刻 ${status?.sim_tick || 0}</small></div>
      <div class="world-time"><span>第 ${time.day || 1} 天 · ${esc(time.period || "")}</span><b>${esc(time.phase || "")}</b></div>
    </section>
    <section class="inspector-section">
      <div class="section-title"><span>地点</span><small>${locations.length} 处</small></div>
      <div class="world-grid">
        ${locations
          .map(
            (location) =>
              `<div class="world-location ${present.has(location) ? "present" : ""}">${esc(location)}${present.has(location) ? " · 在场" : ""}</div>`,
          )
          .join("")}
      </div>
    </section>
    ${
      neighbors.length
        ? `<section class="inspector-section">
            <div class="section-title"><span>相邻地点</span><small>移动耗时刻</small></div>
            <div class="config-list">${neighbors
              .map((item) => `<div><span>${esc(item.name)}</span><b>${item.cost} 刻</b></div>`)
              .join("")}</div>
          </section>`
        : ""
    }
    ${
      weather?.enabled
        ? `<section class="inspector-section">
            <div class="section-title"><span>天气</span><small>${esc(weather.label || "")}</small></div>
            <div class="need-list">
              ${["sight", "sound", "scent"]
                .map(
                  (medium) =>
                    `<div class="need-row"><span class="need-name">${mediumLabel(medium)}</span><span class="need-track"><i style="width:${Math.round(
                      Number(weather.media?.[medium] ?? 1) * 100,
                    )}%"></i></span><span class="need-value">${Math.round(Number(weather.media?.[medium] ?? 1) * 100)}%</span></div>`,
                )
                .join("")}
            </div>
          </section>`
        : ""
    }
    ${
      resources.length
        ? `<section class="inspector-section">
            <div class="section-title"><span>资源</span><small>${resources.length} 项</small></div>
            <div class="need-list">${resources
              .map(
                (item) =>
                  `<div class="need-row"><span class="need-name">${esc(item.label)}</span><span class="need-track"><i style="width:${Math.round(
                    Math.min(1, Number(item.value) / Math.max(1, Number(item.initial) || 1)) * 100,
                  )}%"></i></span><span class="need-value ${item.critical ? "critical" : ""}">${item.value}${
                    item.critical ? " · 临界" : ""
                  }</span></div>`,
              )
              .join("")}</div>
          </section>`
        : ""
    }
    ${
      economy?.enabled && prices.length
        ? `<section class="inspector-section">
            <div class="section-title"><span>价格</span><small>${esc(economy.currency || "")}</small></div>
            <div class="config-list">${prices
              .map((item) => `<div><span>${esc(resourceLabel(item.id))}</span><b>${item.price}</b></div>`)
              .join("")}</div>
          </section>`
        : ""
    }
    ${
      factions.length
        ? `<section class="inspector-section">
            <div class="section-title"><span>阵营</span><small>声望与态度</small></div>
            <div class="config-list">${factions
              .map(
                (item) =>
                  `<div><span>${esc(item.name)}${item.controls ? " · 控制此地" : ""}</span><b>${item.reputation} / ${item.stance}</b></div>`,
              )
              .join("")}</div>
          </section>`
        : ""
    }
    ${
      occluders.length
        ? `<section class="inspector-section">
            <div class="section-title"><span>空间遮蔽</span><small>${occluders.length} 个</small></div>
            <div class="config-list">${occluders
              .map(
                (item) =>
                  `<div><span>${esc(item.label || item.id)}${item.openings ? ` · ${item.openings} 处开孔` : ""}${
                    item.drift ? " · 漂移" : ""
                  }</span><b>${item.length}×${item.width} · ${item.orientation}°</b></div>`,
              )
              .join("")}</div>
          </section>`
        : ""
    }
    <section class="inspector-section">
      <div class="section-title"><span>世界事件</span><small>最近 ${events.length} 条</small></div>
      <div class="event-list">
        ${
          events.length
            ? events
                .slice()
                .reverse()
                .map((event) => `<div class="event-item"><b>${esc(event.type)}</b> · ${esc(event.content)}</div>`)
                .join("")
            : `<p class="empty-copy">还没有世界事件。</p>`
        }
      </div>
    </section>
    <section class="inspector-section">
      <div class="section-title"><span>传闻</span><small>最近 ${rumors.length} 条</small></div>
      <div class="rumor-list">
        ${
          rumors.length
            ? rumors
                .slice()
                .reverse()
                .map(
                  (rumor) =>
                    `<div class="rumor-item"><b>${Math.round(Number(rumor.reliability || 0) * 100)}%</b> · ${esc(rumor.content)}</div>`,
                )
                .join("")
            : `<p class="empty-copy">还没有传闻。</p>`
        }
      </div>
    </section>
  `;
}

function renderNarrativeTab() {
  const status = state.status;
  const emotion = status?.emotion || {};
  const intent = status?.authorial_intent || {};
  const scenes = status?.scenes || [];
  const scene = scenes[scenes.length - 1];
  const instance = status?.instance;
  const traps = status?.traps || {};
  const pov = status?.pov || {};
  const intensity = Math.round(Number(emotion.intensity || 0) * 100);
  const showInstance = Boolean(instance) || Boolean(status?.points) || Boolean(status?.instances_completed);
  $("#tab-narrative").innerHTML = `
    <section class="inspector-section">
      <div class="section-title"><span>情绪</span><small>${esc(emotion.emotion || "未设置")}</small></div>
      <div class="need-row">
        <span class="need-name">强度</span>
        <div class="need-track"><i style="width:${intensity}%"></i></div>
        <span class="need-value">${intensity}</span>
      </div>
      <p class="empty-copy">${esc(emotion.source ? `来源：${emotion.source}` : "由叙事阶段推断")}</p>
    </section>
    <section class="inspector-section">
      <div class="section-title"><span>作者意图</span><small>${intent.theme ? "主题" : "未配置"}</small></div>
      <p class="evaluation-comment">${esc(intent.theme || "未配置主题。")}</p>
      ${
        intent.value_opposition?.length
          ? `<div class="config-list" style="margin-top:8px">${intent.value_opposition
              .map((item) => `<div><span>${esc(item.pole_a)}</span><b>${esc(item.pole_b)}</b></div>`)
              .join("")}</div>`
          : ""
      }
      ${
        intent.motifs?.length
          ? `<div class="item-chips" style="margin-top:8px">${intent.motifs
              .map((motif) => `<span>${esc(motif.description || motif.id)}</span>`)
              .join("")}</div>`
          : ""
      }
    </section>
    <section class="inspector-section">
      <div class="section-title"><span>场景</span><small>${scenes.length} 个</small></div>
      ${
        scene
          ? `<article class="memory-card">
              <p class="memory-content">${esc(scene.goal || "")}</p>
              <div class="memory-meta"><span>${esc(scene.location || "")}</span><b>${esc(sceneStatusLabel(scene.status || ""))}</b></div>
              <p class="empty-copy">${esc(scene.turn || scene.exit || scene.obstacle || "")}</p>
            </article>`
          : `<p class="empty-copy">还没有场景记录。</p>`
      }
    </section>
    ${
      showInstance
        ? `<section class="inspector-section">
            <div class="section-title"><span>实例</span><small>${esc(instance?.instance_name || instance?.instance_id || "Hub")}</small></div>
            <div class="config-list">
              <div><span>难度</span><b>${esc(instance?.difficulty ?? "-")}</b></div>
              <div><span>状态</span><b>${esc(instance?.status || "等待进入")}</b></div>
              <div><span>积分</span><b>${fmtNumber(status?.points || 0)}</b></div>
              <div><span>完成实例</span><b>${esc(status?.instances_completed || 0)}</b></div>
            </div>
          </section>`
        : ""
    }
    <section class="inspector-section">
      <div class="section-title"><span>叙事陷阱</span><small>已触发</small></div>
      <div class="config-list">
        <div><span>反转事件</span><b>${(traps.twists || []).length}</b></div>
        <div><span>隐藏规则</span><b>${(traps.hidden_rules || []).length}</b></div>
        <div><span>背叛事件</span><b>${(traps.betrayals || []).length}</b></div>
      </div>
    </section>
    ${
      Object.keys(pov).length
        ? `<section class="inspector-section">
            <div class="section-title"><span>视角记录</span><small>最近章节</small></div>
            <div class="config-list">${Object.entries(pov)
              .map(([id, chapter]) => `<div><span>${esc(id)}</span><b>第 ${esc(chapter)} 章</b></div>`)
              .join("")}</div>
          </section>`
        : ""
    }
  `;
}

function renderEvaluationTab() {
  const latest = state.critiques[state.critiques.length - 1];
  if (!latest) {
    $("#tab-evaluation").innerHTML = `
      <div class="inspector-empty">
        <div class="empty-glyph small">评</div>
        <h3>还没有评估</h3>
        <p>每章自动评估，也可以现在评估当前章。</p>
        <button class="ghost-btn" data-action="evaluate-now" ${state.chapters.length ? "" : "disabled"}>
          <svg class="icon"><use href="#i-spark"></use></svg>立即评估
        </button>
      </div>
    `;
    return;
  }
  const scores = latest.scores || {};
  const risks = latest.risk_signals || [];
  const review = latest.review || {};
  const perspectives = review.perspectives || {};
  const meets = review.meets_floor || {};
  const floors = state.status?.review?.floors || {};
  const issues = review.issues || [];
  const repairs = latest.repairs || [];
  const fails = latest.repair_failures || [];
  $("#tab-evaluation").innerHTML = `
    <section class="inspector-section">
      <div class="section-title">
        <span>三视角</span>
        <small>${review.ship_ready ? "可发布" : "不可发布"}${issues.length ? ` · ${issues.length} 个问题` : ""}</small>
      </div>
      <div class="perspective-list">
        ${Object.entries(perspectives)
          .map(([name, item]) => {
            const floor = Number(floors[name] ?? 0);
            const ok = meets[name] !== false;
            return `<div class="perspective-row">
              <div class="perspective-head">
                <b>${perspectiveLabel(name)}</b>
                <span class="perspective-floor">分数线 ${floor}</span>
                <span class="chip ${ok ? "chip-ok" : "chip-bad"}">${ok ? "达标" : "未达标"}</span>
              </div>
              <div class="need-row">
                <span class="need-name">得分</span>
                <span class="need-track"><i style="width:${Math.round(Number(item.score || 0))}%"></i></span>
                <span class="need-value">${Math.round(Number(item.score || 0))}</span>
              </div>
              <div class="perspective-comment">${esc(item.comment || "")}</div>
            </div>`;
          })
          .join("") || `<p class="empty-copy">还没有三视角评审。</p>`}
      </div>
    </section>
    ${
      issues.length
        ? `<section class="inspector-section">
            <div class="section-title"><span>问题</span><small>按严重度排序</small></div>
            <div class="issue-list">${issues
              .slice(0, 8)
              .map(
                (issue) =>
                  `<div class="issue-item"><span class="chip chip-bad">${issue.severity}</span><div><b>${perspectiveLabel(
                    issue.perspective,
                  )}</b> · ${esc(issue.type)}<div class="issue-evidence">${esc(issue.evidence || issue.quote || "")}</div></div></div>`,
              )
              .join("")}</div>
          </section>`
        : ""
    }
    ${
      repairs.length || fails.length
        ? `<section class="inspector-section">
            <div class="section-title"><span>修复</span><small>通过 ${latest.repair_passes || 0} 次</small></div>
            <div class="config-list">
              ${repairs
                .map((item) => `<div><span>${esc(item.kind || item.action || "修复")}</span><b>${esc(item.method || "完成")}</b></div>`)
                .join("")}
              ${fails
                .map((item) => `<div><span>${esc(item.kind || item.action || "修复")}</span><b>未完成</b></div>`)
                .join("")}
            </div>
          </section>`
        : ""
    }
    <section class="inspector-section">
      <div class="section-title"><span>质量评估</span><small>第 ${latest.chapter_number || state.chapters.length} 章</small></div>
      <div class="radar-wrap" id="evaluation-radar"></div>
      <div class="score-list" id="evaluation-scores"></div>
    </section>
    ${
      risks.length
        ? `<section class="inspector-section">
            <div class="section-title"><span>风险信号</span></div>
            <div class="risk-list">${risks.map((risk) => `<span>${esc(riskLabel(risk.signal || risk))}</span>`).join("")}</div>
          </section>`
        : ""
    }
    <section class="inspector-section">
      <button class="ghost-btn wide" data-action="evaluate-now" ${state.chapters.length ? "" : "disabled"}>
        <svg class="icon"><use href="#i-refresh"></use></svg>重新评估当前章
      </button>
    </section>
  `;
  radarChart($("#evaluation-radar"), scores);
  scoreBars($("#evaluation-scores"), scores);
}

function perspectiveLabel(name) {
  return { market: "市场", editorial: "编辑", readers: "读者" }[name] || name;
}

export function renderStatusbar() {
  const status = state.status;
  const version = $("#status-version");
  if (version && state.version) version.textContent = `墨机 ${state.version}`;
  const phase = status?.phase || "idle";
  $("#status-phase").textContent = phaseLabel(phase);
  $("#status-phase").className = `phase-text phase-${phase}`;
  $("#status-engine").textContent = status?.stack_name || "本地引擎";
  $("#status-words").textContent = `${fmtNumber(status?.chapter?.total_words || 0)} 字`;
  $("#status-last-event").textContent = state.lastEvent ? EVENT_LABELS[state.lastEvent] || state.lastEvent : "等待指令";
}

function mediumLabel(medium) {
  return { sight: "视觉", sound: "听觉", scent: "嗅觉" }[medium] || medium;
}

function resourceLabel(resourceId) {
  const status = state.status;
  const world = status?.world || {};
  const match = (world.resources || []).find((item) => item.id === resourceId);
  return match ? match.label : resourceId;
}

function renderCognitionTab() {
  const rows = state.status?.cognition || [];
  if (!rows.length) {
    $("#tab-cognition").innerHTML = `
      <div class="inspector-empty">
        <div class="empty-glyph small">知</div>
        <h3>没有其他角色</h3>
        <p>认知面板展示主角对每个角色的距离、遮挡与方位掌握。</p>
      </div>
    `;
    return;
  }
  $("#tab-cognition").innerHTML = `
    <section class="inspector-section">
      <div class="section-title"><span>感知</span><small>${rows.length} 名角色</small></div>
      <div class="need-list">
        ${rows
          .map(
            (row) => `
          <div class="cognition-row">
            <div class="cognition-head">
              <b>${esc(row.name)}</b>
              <span>${esc(row.location || "")} · ${row.distance} 跳</span>
            </div>
            <div class="need-row">
              <span class="need-name">遮挡</span>
              <span class="need-track"><i style="width:${Math.round(Number(row.cover || 0) * 100)}%"></i></span>
              <span class="need-value">${Math.round(Number(row.cover || 0) * 100)}%</span>
            </div>
            ${
              row.knowledge?.known
                ? `<div class="cognition-meta">
                    <span>${row.knowledge.aware ? "可锁定" : "记忆模糊"}</span>
                    <span>置信 ${Math.round(Number(row.knowledge.confidence || 0) * 100)}%</span>
                    <span>${row.knowledge.source ? `来自${esc(row.knowledge.source)}` : "亲眼所见"}</span>
                    <span>${esc(row.knowledge.location || "")}</span>
                  </div>`
                : `<div class="cognition-meta"><span>不知道方位</span></div>`
            }
          </div>`,
          )
          .join("")}
      </div>
    </section>
  `;
}
