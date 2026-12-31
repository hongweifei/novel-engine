import { api, connect } from "./api.js";
import {
  openAssets,
  openBatchDialog,
  openChapterDrawer,
  openChoiceDialog,
  openCommandPalette,
  openConfigEditor,
  openConfigGenerator,
  openGoalEditor,
  openLLMConfig,
  openMemoryDialog,
  openRenameDialog,
  openShortcuts,
  openStackPicker,
  openStateEditor,
  openStyleAnalyzer,
  openTuningEditor,
  confirmDialog,
  toast,
} from "./modals.js";
import { state } from "./store.js";
import {
  renderAll,
  renderInspector,
  renderReader,
  renderSidebar,
  renderStatusbar,
  renderEditToolbar,
  renderTopbar,
} from "./views.js";
import { $, debounce, fmtNumber, paragraphsOf } from "./utils.js";

let refreshSequence = 0;

function applyTheme() {
  document.body.dataset.theme = state.theme;
  localStorage.setItem("moji-theme", state.theme);
}

function toggleTheme() {
  state.theme = state.theme === "ink" ? "paper" : "ink";
  applyTheme();
  renderAll();
}

function setStatus(status) {
  state.status = status;
  state.generating = status?.phase === "generating";
  if (status?.style) state.style = status.style;
}

async function refreshStacks() {
  const data = await api.stacks();
  state.stacks = data.stacks;
}

async function refreshBlackboard() {
  const [board, status] = await Promise.all([api.blackboard(), api.status()]);
  state.blackboard = board;
  setStatus(status);
  renderInspector();
  renderStatusbar();
  renderTopbar();
}

const debouncedBlackboard = debounce(refreshBlackboard, 260);

async function refreshAll() {
  const token = ++refreshSequence;
  const status = await api.status();
  const [chapters, board, critiques, stacks] = await Promise.all([
    api.chapters(),
    api.blackboard(),
    api.critiques(),
    api.stacks(),
  ]);
  if (token !== refreshSequence) return;
  setStatus(status);
  state.chapters = chapters.chapters;
  state.blackboard = board;
  state.critiques = critiques.critiques;
  state.stacks = stacks.stacks;
  const interactiveToggle = $("#interactive-toggle");
  if (interactiveToggle) interactiveToggle.checked = Boolean(status.interactive);
  if (status.stack_id) {
    state.stackDetail = await api.stack(status.stack_id);
  } else {
    state.stackDetail = null;
  }
  if (token !== refreshSequence) return;

  if (state.manualSelection && state.selectedNumber) {
    const found = state.chapters.find((chapter) => chapter.number === state.selectedNumber);
    if (found) {
      state.currentChapter = await api.chapter(found.number);
    } else {
      state.manualSelection = false;
      state.selectedNumber = null;
    }
  }
  if (!state.manualSelection) {
    const latest = state.chapters[state.chapters.length - 1];
    state.currentChapter = latest ? await api.chapter(latest.number) : null;
  }
  if (status.phase !== "generating") state.live = null;
  await hydrateAssets(state.currentChapter?.number);
  renderAll();
}

function applySnapshot(data) {
  setStatus(data.status);
  state.chapters = data.chapters || [];
  state.blackboard = data.blackboard;
  state.critiques = data.critiques || [];
  if (data.status?.stack_id) {
    api.stack(data.status.stack_id).then((detail) => {
      state.stackDetail = detail;
      renderSidebar();
    });
  }
  const latest = state.chapters[state.chapters.length - 1];
  if (latest) {
    api.chapter(latest.number).then((chapter) => {
      state.currentChapter = chapter;
      renderReader();
    });
  }
  renderAll();
}

function countChars(text) {
  return String(text || "").replace(/\s/g, "").length;
}

function appendLiveParagraph(data) {
  if (!state.live || state.live.number !== data.chapter) {
    state.live = { number: data.chapter, paragraphs: [], actions: [], wordCount: 0 };
  }
  state.live.paragraphs.push(data.text);
  state.live.wordCount += countChars(data.text);
  if (data.action) state.live.actions.push(data.action);
  if (state.manualSelection) return;

  const textElement = $("#chapter-text");
  const typing = textElement.querySelector(".typing-line");
  if (!typing) {
    renderReader();
    return;
  }
  const paragraph = document.createElement("p");
  paragraph.className = "live-paragraph";
  paragraph.textContent = data.text;
  textElement.insertBefore(paragraph, typing);
  const meta = $("#chapter-meta");
  if (meta) {
    meta.innerHTML = `
      <span><svg class="icon"><use href="#i-pulse"></use></svg>实时生成</span>
      <span><svg class="icon"><use href="#i-type"></use></svg>${fmtNumber(state.live.wordCount)} 字</span>
      <span><svg class="icon"><use href="#i-layers"></use></svg>${state.live.actions.length} 个动作</span>
    `;
  }
  const reader = $("#reader");
  const nearBottom = reader.scrollHeight - reader.scrollTop - reader.clientHeight < 180;
  if (nearBottom) reader.scrollTop = reader.scrollHeight;
}

function scrollReaderTop() {
  $("#reader").scrollTop = 0;
}

async function startGeneration(count = 1) {
  if (hasUnsavedEdit()) {
    const confirmed = await confirmDialog({
      title: "先保存再生成",
      message: "当前章节有未保存的修改，生成的成果会覆盖当前编辑内容。",
      confirmText: "仍然生成",
      danger: true,
    });
    if (!confirmed) return;
  }
  if (!state.status?.project) {
    openStackPicker({ onStarted: refreshAll });
    return;
  }
  if (state.generating) {
    toast("已有章节正在生成", "info");
    return;
  }
  try {
    await api.generate(count);
    state.generating = true;
    state.manualSelection = false;
    state.selectedNumber = null;
    state.currentChapter = null;
    state.live = {
      number: (state.status.chapter.current || 0) + 1,
      paragraphs: [],
      actions: [],
      wordCount: 0,
    };
    renderReader();
    renderSidebar();
    renderStatusbar();
    toast(count > 1 ? `已开始连续生成 ${count} 章` : "开始生成新章节", "success");
  } catch (error) {
    toast(error.message, "error");
  }
}

async function stopGeneration() {
  try {
    await api.stop();
    toast("已请求停止，当前章节会保留已完成段落", "info");
  } catch (error) {
    toast(error.message, "error");
  }
}

async function toggleInteractive(enabled) {
  try {
    await api.setInteractive(enabled);
    toast(enabled ? "交互决策已开启" : "交互决策已关闭", "success");
    await refreshAll();
  } catch (error) {
    toast(error.message, "error");
  }
}

function promptChoice() {
  const status = state.status;
  if (!status?.pending_choices?.length) return;
  openChoiceDialog({
    choices: status.pending_choices,
    prompt: status.pending_prompt || "行为树停在了一个决策点。",
    onChoose: resolveChoice,
  });
}

async function resolveChoice(actionId) {
  try {
    state.generating = true;
    const result = await api.resolveChoice(actionId);
    state.generating = false;
    state.live = null;
    await refreshAll();
    if (result.chapter) {
      toast(`第 ${result.chapter.number} 章完成`, "success");
    }
  } catch (error) {
    state.generating = false;
    toast(error.message, "error");
  }
}

async function hydrateAssets(number) {
  state.chapterAssets = [];
  if (!number) return;
  try {
    const data = await api.assets({ task: "chapter", chapter: number });
    state.chapterAssets = data.assets || [];
  } catch {
    state.chapterAssets = [];
  }
}

async function selectChapter(number) {
  if (!number) return;
  state.paragraphEdit = null;
  if (state.currentChapter && state.currentChapter.number !== number && hasUnsavedEdit()) {
    await guardUnsaved(() => selectChapter(number));
    return;
  }
  state.manualSelection = true;
  state.selectedNumber = number;
  state.editing = false;
  try {
    state.currentChapter = await api.chapter(number);
    await hydrateAssets(number);
    renderReader();
    scrollReaderTop();
  } catch (error) {
    toast(error.message, "error");
  }
}

function followLive() {
  state.manualSelection = false;
  state.selectedNumber = null;
  if (state.live) {
    renderReader();
    $("#reader").scrollTop = $("#reader").scrollHeight;
  } else {
    const latest = state.chapters[state.chapters.length - 1];
    if (latest) selectChapter(latest.number);
  }
}

async function saveEdit() {
  const chapter = state.currentChapter;
  const editor = $("#chapter-editor");
  if (!chapter || !editor) return;
  try {
    const updated = await api.updateChapter(chapter.number, editor.value);
    state.currentChapter = updated;
    state.editing = false;
    await refreshAll();
    document.querySelector("#reader")?.scrollTo({ top: 0, behavior: "instant" });
    toast("章节已保存", "success");
  } catch (error) {
    toast(error.message, "error");
  }
}

async function commitParagraph(chapter, paragraphs) {
  const text = paragraphs.filter((item) => item !== "").join("\n\n");
  try {
    const updated = await api.updateChapter(chapter.number, text);
    state.currentChapter = updated;
    state.paragraphEdit = null;
    await refreshAll();
    toast("段落已保存", "success");
  } catch (error) {
    toast(error.message, "error");
  }
}

window.addEventListener("chapter:paragraph", async (event) => {
  const chapter = state.currentChapter;
  if (!chapter) return;
  const paragraphs = paragraphsOf(chapter.text);
  paragraphs[event.detail.index] = event.detail.text;
  await commitParagraph(chapter, paragraphs);
});

function restoreEdit() {
  const editor = $("#chapter-editor");
  if (!editor || !state.currentChapter) return;
  editor.value = state.currentChapter.text;
  renderReader();
  $("#chapter-editor")?.focus();
}

function hasUnsavedEdit() {
  const editor = $("#chapter-editor");
  if (!state.editing || !editor || !state.currentChapter) return false;
  return editor.value !== state.currentChapter.text;
}

async function guardUnsaved(action) {
  if (!hasUnsavedEdit()) {
    action();
    return;
  }
  const confirmed = await confirmDialog({
    title: "放弃未保存的修改",
    message: "当前章节有未保存的修改，继续会丢失这些修改。",
    confirmText: "放弃修改",
    danger: true,
  });
  if (confirmed) {
    state.editing = false;
    state.paragraphEdit = null;
    action();
  }
}

function cancelEdit() {
  guardUnsaved(() => {
    state.editing = false;
    state.paragraphEdit = null;
    renderReader();
  });
}

async function copyChapter() {
  if (!state.currentChapter) return;
  try {
    await navigator.clipboard.writeText(state.currentChapter.text);
    toast("本章已复制", "success");
  } catch {
    toast("浏览器拒绝了剪贴板访问", "error");
  }
}

function exportNovel() {
  guardUnsaved(downloadNovel);
}

function downloadNovel() {
  const link = document.createElement("a");
  link.href = api.exportUrl("md");
  link.download = "";
  document.body.appendChild(link);
  link.click();
  link.remove();
  toast("正在导出 Markdown", "success");
}

async function switchStyle(style) {
  if (!state.status?.stack_id) return;
  try {
    const status = await api.style(style);
    setStatus(status);
    await refreshAll();
    toast(`文风已切换为「${style}」`, "success");
  } catch (error) {
    toast(error.message, "error");
  }
}

async function submitIntervention() {
  const input = $("#intervene-input");
  const text = input.value.trim();
  if (!text) {
    toast("先写下一条干预意图", "info");
    return;
  }
  try {
    const result = await api.intervene(text);
    toast(result.message, "success");
    input.value = "";
  } catch (error) {
    toast(error.message, "error");
  }
}

async function toggleFlag(key) {
  const value = !Boolean(state.blackboard?.flags?.[key]);
  try {
    await api.setFlag({ key, value });
    await refreshBlackboard();
    toast(`${key} 已${value ? "置位" : "清除"}`, "success");
  } catch (error) {
    toast(error.message, "error");
  }
}

async function evaluateNow() {
  if (!state.currentChapter) {
    toast("先生成一章", "info");
    return;
  }
  try {
    await api.critique(state.currentChapter.number);
    const data = await api.critiques();
    state.critiques = data.critiques;
    renderInspector();
    toast("评估完成", "success");
  } catch (error) {
    toast(error.message, "error");
  }
}

async function reloadConfig() {
  if (state.generating) {
    toast("生成过程中不能重载配置", "info");
    return;
  }
  try {
    await api.reload();
    await refreshAll();
    toast("配置已重新加载", "success");
  } catch (error) {
    toast(error.message, "error");
  }
}

async function newBook() {
  const confirmed = await confirmDialog({
    title: "新建书稿",
    message: "当前书稿的运行时状态会被清空，已导出的文件不受影响。接下来选择配置堆叠与文风。",
    confirmText: "选择配置堆叠",
    danger: true,
  });
  if (confirmed) openStackPicker({ onStarted: refreshAll });
}

function openConfig() {
  openConfigEditor({ onSaved: refreshAll });
}

function openModels() {
  openLLMConfig({ onSaved: refreshAll });
}

function openTuning() {
  openTuningEditor({ onSaved: refreshAll });
}

function openBatch() {
  if (!state.status?.project) {
    openStackPicker({ onStarted: refreshAll });
    return;
  }
  openBatchDialog({ onStart: (count) => startGeneration(count) });
}

function openChapters() {
  guardUnsaved(() => openChapterDrawer({ onSelect: selectChapter }));
}

function openCommands() {
  openCommandPalette({
    commands: [
      { label: "生成一章", icon: "i-feather", hint: "Ctrl ↵", run: () => startGeneration(1) },
      { label: "连续生成", icon: "i-layers", run: openBatch },
      { label: "停止生成", icon: "i-stop", run: stopGeneration },
      { label: "目录", icon: "i-book", run: openChapters },
      { label: "导出 Markdown", icon: "i-download", run: exportNovel },
      { label: "配置编辑器", icon: "i-code", run: openConfig },
      { label: "模型配置", icon: "i-chip", run: openModels },
      { label: "配图", icon: "i-spark", run: () => openAssets({ chapter: state.currentChapter?.number, onSaved: refreshAll }) },
      { label: "算法参数", icon: "i-pulse", run: openTuning },
      { label: "风格分析师", icon: "i-spark", run: () => openStyleAnalyzer({ onSaved: refreshAll }) },
      { label: "模型配置生成", icon: "i-code", run: () => openConfigGenerator({ onSaved: refreshAll }) },
      { label: "切换主题", icon: "i-sun", run: toggleTheme },
      { label: "选择配置堆叠", icon: "i-grid", run: () => openStackPicker({ onStarted: refreshAll }) },
      { label: "新建书稿", icon: "i-plus", run: newBook },
    ],
  });
}

function handleEvent(event) {
  state.lastEvent = event.type;
  renderStatusbar();
  const data = event.data || {};
  switch (event.type) {
    case "snapshot":
      applySnapshot(data);
      break;
    case "generation.started":
      state.generating = true;
      state.live = { number: data.chapter, paragraphs: [], actions: [], wordCount: 0 };
      if (!state.manualSelection) {
        state.currentChapter = null;
        renderReader();
        scrollReaderTop();
      }
      renderSidebar();
      renderStatusbar();
      break;
    case "paragraph.generated":
      appendLiveParagraph(data);
      break;
    case "render.fallback":
      if (state.status?.renderer) {
        state.status.renderer = { ...state.status.renderer, ...(data.stats || {}) };
        renderSidebar();
      }
      break;
    case "render.summary":
      if (state.status?.renderer) {
        state.status.renderer = { ...state.status.renderer, ...(data || {}) };
        renderSidebar();
      }
      break;
    case "chapter.completed":
      state.live = null;
      state.generating = data.status?.phase === "generating";
      refreshAll()
        .then(() => {
          if (!state.manualSelection) scrollReaderTop();
          toast(`第 ${data.chapter.number} 章《${data.chapter.title}》完成`, "success");
        })
        .catch((error) => toast(error.message, "error"));
      break;
    case "generation.stopped":
      state.live = null;
      state.generating = false;
      refreshAll();
      toast("生成已停止", "info");
      break;
    case "state.updated":
      debouncedBlackboard();
      break;
    case "phase.changed":
      toast(`进入阶段 · ${data.name}`, "info");
      renderSidebar();
      debouncedBlackboard();
      break;
    case "memory.triggered":
      toast(`记忆触发 · ${data.memory_id}`, "info");
      debouncedBlackboard();
      break;
    case "goals.arbitrated":
      debouncedBlackboard();
      break;
    case "evaluation.started":
      break;
    case "evaluation.completed":
      toast("质量评估完成", "success");
      api.critiques().then((result) => {
        state.critiques = result.critiques;
        renderInspector();
      });
      break;
    case "engine.error":
    case "engine.task_error":
      state.generating = false;
      state.live = null;
      toast(data.message || "引擎发生错误", "error");
      refreshAll();
      break;
    case "config.reloaded":
      refreshAll();
      toast("配置已重载", "success");
      break;
    case "style.changed":
      debouncedBlackboard();
      break;
    case "checkpoint.saved":
      toast("检查点已保存", "success");
      break;
    case "intervention.accepted":
      toast(data.message || "干预已记录", "success");
      break;
    case "interactive.pending":
      state.generating = false;
      state.live = null;
      toast("行为树停在决策点，请选择下一步", "info");
      refreshAll()
        .then(promptChoice)
        .catch((error) => toast(error.message, "error"));
      break;
    case "interactive.changed":
      debouncedBlackboard();
      break;
    case "batch.progress":
      break;
    case "chapter.updated":
      refreshAll();
      break;
    case "engine.ready":
      refreshAll().catch((error) => toast(error.message, "error"));
      break;
    default:
      break;
  }
}

function bindStaticEvents() {
  $("#btn-generate").addEventListener("click", () => startGeneration(1));
  $("#btn-batch").addEventListener("click", openBatch);
  $("#btn-stop").addEventListener("click", stopGeneration);
  $("#interactive-toggle").addEventListener("change", (event) => toggleInteractive(event.target.checked));
  $("#btn-intervene").addEventListener("click", submitIntervention);
  $("#intervene-chips").addEventListener("click", (event) => {
    const chip = event.target.closest("[data-intervene]");
    if (chip) $("#intervene-input").value = chip.dataset.intervene;
  });
  $("#style-select").addEventListener("change", (event) => switchStyle(event.target.value));
  $("#btn-prev").addEventListener("click", () => {
    const index = state.chapters.findIndex((chapter) => chapter.number === state.currentChapter?.number);
    if (index > 0) selectChapter(state.chapters[index - 1].number);
  });
  $("#btn-next").addEventListener("click", () => {
    const index = state.chapters.findIndex((chapter) => chapter.number === state.currentChapter?.number);
    if (index >= 0 && index < state.chapters.length - 1) selectChapter(state.chapters[index + 1].number);
  });
  $("#chapter-text").addEventListener("dblclick", (event) => {
    const target = event.target.closest("[data-paragraph]");
    if (!target || state.editing) return;
    const index = Number(target.dataset.paragraph);
    state.paragraphEdit = { index, value: paragraphsOf(state.currentChapter.text)[index] || "" };
    renderReader();
  });
  $("#btn-edit-restore").addEventListener("click", restoreEdit);
  $("#chapter-editor").addEventListener("input", () => {
    if (state.currentChapter) renderEditToolbar(state.currentChapter);
  });
  $("#btn-edit").addEventListener("click", () => {
    state.editing = true;
    state.paragraphEdit = null;
    renderReader();
    const editor = $("#chapter-editor");
    if (!editor) return;
    editor.focus();
    editor.setSelectionRange(0, 0);
    document.querySelector("#reader")?.scrollTo({ top: 0, behavior: "instant" });
  });
  $("#btn-save").addEventListener("click", saveEdit);
  $("#btn-cancel-edit").addEventListener("click", cancelEdit);
  $("#btn-copy").addEventListener("click", copyChapter);
  $("#btn-chapters").addEventListener("click", openChapters);
  $("#btn-export").addEventListener("click", exportNovel);
  $("#btn-theme").addEventListener("click", toggleTheme);
  $("#btn-command").addEventListener("click", openCommands);
  $("#btn-shortcuts").addEventListener("click", openShortcuts);
  $("#project-title").addEventListener("click", () => openRenameDialog({ onSaved: refreshAll }));
  $("#btn-sidebar").addEventListener("click", () => document.body.classList.toggle("show-sidebar"));
  $("#btn-inspector").addEventListener("click", () => document.body.classList.toggle("show-inspector"));
  $("#inspector-tabs").addEventListener("click", (event) => {
    const button = event.target.closest("[data-tab]");
    if (!button) return;
    state.activeTab = button.dataset.tab;
    renderInspector();
  });
  $("#reader").addEventListener("click", () => {
    document.body.classList.remove("show-sidebar");
    document.body.classList.remove("show-inspector");
  });

  document.addEventListener("click", (event) => {
    const target = event.target.closest("[data-action]");
    if (!target || target.closest(".modal-overlay")) return;
    const action = target.dataset.action;
    if (action === "open-stacks") openStackPicker({ onStarted: refreshAll });
    if (action === "generate") startGeneration(1);
    if (action === "follow-live") followLive();
    if (action === "toggle-flag") toggleFlag(target.dataset.key);
    if (action === "edit-character") {
      const character = state.status?.characters?.find((item) => item.id === target.dataset.id);
      if (character) openStateEditor(character, { onSaved: refreshBlackboard });
    }
    if (action === "edit-goal") {
      const goal = state.status?.goals?.find((item) => item.id === target.dataset.id);
      if (goal) openGoalEditor(goal, { onSaved: refreshBlackboard });
    }
    if (action === "add-memory") openMemoryDialog({ onSaved: refreshBlackboard });
    if (action === "evaluate-now") evaluateNow();
    if (action === "open-config") openConfig();
    if (action === "open-llm-config") openModels();
    if (action === "open-assets") openAssets({ chapter: state.currentChapter?.number, onSaved: refreshAll });
    if (action === "open-tuning") openTuning();
    if (action === "reload-config") reloadConfig();
    if (action === "open-style-analyzer") openStyleAnalyzer({ onSaved: refreshAll });
    if (action === "open-config-generator") openConfigGenerator({ onSaved: refreshAll });
    if (action === "export") exportNovel();
    if (action === "new-book") newBook();
  });

  window.addEventListener("beforeunload", (event) => {
    if (!hasUnsavedEdit()) return;
    event.preventDefault();
    event.returnValue = "";
  });

  document.addEventListener("keydown", (event) => {
    const modifier = event.ctrlKey || event.metaKey;
    if (modifier && event.key === "Enter") {
      event.preventDefault();
      startGeneration(1);
    }
    if (modifier && event.key.toLowerCase() === "s") {
      if (state.editing) {
        event.preventDefault();
        saveEdit();
      }
    }
    if (modifier && event.key.toLowerCase() === "k") {
      event.preventDefault();
      openCommands();
    }
    if (event.key === "Escape" && state.editing) {
      cancelEdit();
    }
  });
}

async function boot() {
  applyTheme();
  bindStaticEvents();
  try {
    const [stacks, status, health] = await Promise.all([api.stacks(), api.status(), api.health()]);
    state.stacks = stacks.stacks;
    state.version = health.version;
    setStatus(status);
    if (status.project) {
      await refreshAll();
      if (state.status?.pending_choices?.length) promptChoice();
    } else {
      renderAll();
      setTimeout(() => openStackPicker({ onStarted: refreshAll }), 420);
    }
    connect(handleEvent, (connected) => {
      state.connected = connected;
      renderTopbar();
    });
  } catch (error) {
    toast(error.message, "error");
    renderAll();
  }
}

boot();
