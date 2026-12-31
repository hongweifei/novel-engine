import { api } from "./api.js";
import { state } from "./store.js";
import { $, esc, fmtNumber, roleLabel } from "./utils.js";

let activeModal = null;

export function openModal({
  title,
  subtitle = "",
  content = "",
  actions = [],
  size = "normal",
  onMount,
} = {}) {
  closeModal();
  const root = $("#modal-root");
  const overlay = document.createElement("div");
  overlay.className = "modal-overlay";
  overlay.innerHTML = `
    <div class="modal ${size}" role="dialog" aria-modal="true" aria-label="${esc(title)}">
      <header class="modal-header">
        <div>
          <h2>${esc(title)}</h2>
          ${subtitle ? `<p>${esc(subtitle)}</p>` : ""}
        </div>
        <button class="modal-close" type="button" aria-label="关闭">
          <svg class="icon"><use href="#i-close"></use></svg>
        </button>
      </header>
      <div class="modal-body"></div>
      <footer class="modal-actions" ${actions.length ? "" : "hidden"}></footer>
    </div>
  `;
  const modal = overlay.querySelector(".modal");
  const body = overlay.querySelector(".modal-body");
  const footer = overlay.querySelector(".modal-actions");
  if (content instanceof HTMLElement) body.appendChild(content);
  else body.innerHTML = content;

  const close = () => {
    if (activeModal?.overlay === overlay) activeModal = null;
    overlay.remove();
    document.removeEventListener("keydown", onKeydown);
  };

  const onKeydown = (event) => {
    if (event.key === "Escape") close();
  };
  document.addEventListener("keydown", onKeydown);
  overlay.addEventListener("click", (event) => {
    if (event.target === overlay) close();
  });
  overlay.querySelector(".modal-close").addEventListener("click", close);

  for (const action of actions) {
    const button = document.createElement("button");
    button.className = action.kind === "primary" ? "primary-btn" : "ghost-btn";
    if (action.kind === "danger") button.classList.add("danger");
    button.innerHTML = `${action.icon ? `<svg class="icon"><use href="#${action.icon}"></use></svg>` : ""}${esc(action.label)}`;
    button.addEventListener("click", async () => {
      if (action.onClick) {
        button.disabled = true;
        try {
          const result = await action.onClick({ close, body, modal });
          if (result !== false && action.close !== false) close();
        } catch (error) {
          showModalError(body, error);
        } finally {
          button.disabled = false;
        }
      } else if (action.close !== false) {
        close();
      }
    });
    footer.appendChild(button);
  }

  root.appendChild(overlay);
  activeModal = { overlay, close, body, modal, onKeydown };
  onMount?.(body, close, modal);
  requestAnimationFrame(() => {
    const focusTarget = body.querySelector("input, textarea, select, button");
    focusTarget?.focus();
  });
  return { close, body, modal, overlay };
}

export function closeModal() {
  if (activeModal) {
    activeModal.overlay.remove();
    document.removeEventListener("keydown", activeModal.onKeydown);
    activeModal = null;
  }
  $("#modal-root").innerHTML = "";
}

function showModalError(body, error) {
  let box = body.querySelector(".modal-error");
  if (!box) {
    box = document.createElement("div");
    box.className = "modal-error";
    body.appendChild(box);
  }
  box.textContent = error?.message || String(error);
}

export function toast(message, type = "info", duration = 3800) {
  const container = $("#toasts");
  while (container.children.length >= 3) {
    container.firstElementChild?.remove();
  }
  const element = document.createElement("div");
  element.className = `toast ${type}`;
  element.textContent = message;
  container.appendChild(element);
  setTimeout(() => {
    element.style.opacity = "0";
    element.style.transform = "translateX(12px)";
    element.style.transition = "0.25s ease";
    setTimeout(() => element.remove(), 260);
  }, duration);
}

export function confirmDialog({ title, message, confirmText = "确认", danger = false }) {
  return new Promise((resolve) => {
    let settled = false;
    const finish = (value) => {
      if (settled) return;
      settled = true;
      resolve(value);
    };
    openModal({
      title,
      content: `<p style="margin:0;color:var(--muted);font-size:12px;line-height:1.8">${esc(message)}</p>`,
      size: "small",
      actions: [
        { label: "取消", onClick: () => finish(false) },
        {
          label: confirmText,
          kind: danger ? "danger" : "primary",
          onClick: () => finish(true),
        },
      ],
    });
    const observer = new MutationObserver(() => {
      if (!document.body.contains(document.querySelector(".modal-overlay"))) {
        finish(false);
        observer.disconnect();
      }
    });
    observer.observe(document.body, { childList: true, subtree: true });
  });
}

export function openStackPicker({ onStarted } = {}) {
  const stacks = state.stacks;
  const content = document.createElement("div");
  content.innerHTML = `
    <div class="genre-grid">
      ${stacks
        .map((stack) => {
          const palette = stack.palette || ["#10141a", "#b23a2f", "#c9a25e"];
          return `
            <button class="genre-option" data-stack="${esc(stack.id)}">
              <div class="genre-option-cover" style="--cover-a:${esc(palette[0])};--cover-b:${esc(palette[1])};--cover-c:${esc(palette[2])}">
                <div class="glyph">${esc(stack.cover_glyph || "墨")}</div>
                <h3>${esc(stack.name)}</h3>
              </div>
              <div class="genre-option-body">
                <p>${esc(stack.tagline || stack.description || "")}</p>
                <small>${esc((stack.styles || []).join(" · "))}</small>
              </div>
            </button>`;
        })
        .join("")}
    </div>
  `;
  openModal({
    title: "选择配置堆叠",
    subtitle: "配置堆叠决定世界、角色、目标、需求、记忆与行为树。",
    content,
    size: "wide",
    onMount: (body, close) => {
      body.querySelectorAll("[data-stack]").forEach((button) => {
        button.addEventListener("click", () => {
          close();
          openStartDialog(button.dataset.stack, { onStarted });
        });
      });
    },
  });
}

export async function openStartDialog(stackId, { onStarted } = {}) {
  let detail;
  try {
    detail = await api.stack(stackId);
  } catch (error) {
    toast(error.message, "error");
    return;
  }
  const current = state.status?.project;
  const sameProject = current?.stack_id === stackId;
  const styles = detail.styles || [];
  const defaultStyle = sameProject ? state.status?.style : styles[0];
  const content = document.createElement("div");
  content.innerHTML = `
    <div class="start-layout">
      <div class="start-world">
        <h3>${esc(detail.world.name)}</h3>
        <p>${esc(detail.meta.description || detail.meta.tagline || "")}</p>
        <dl>
          <dt>主角</dt><dd>${esc(detail.characters.find((item) => item.id === detail.meta.protagonist)?.name || "")}</dd>
          <dt>角色</dt><dd>${detail.characters.length} 人</dd>
          <dt>卷</dt><dd>${detail.arcs.length} 卷</dd>
          <dt>章节</dt><dd>目标 ${detail.meta.target_words} 字</dd>
        </dl>
      </div>
      <div class="start-fields">
        <label>书稿标题
          <input id="start-title" value="${esc(sameProject ? current.title : detail.meta.name)}" maxlength="80" />
        </label>
        <div>
          <div class="field-label">文风</div>
          <div class="style-options">
            ${styles
              .map(
                (style) => `
                  <label class="style-option">
                    <input type="radio" name="start-style" value="${esc(style)}" ${style === defaultStyle ? "checked" : ""} />
                    <span><b>${esc(style)}</b><small>${esc(styleDescription(detail, style))}</small></span>
                  </label>`,
              )
              .join("")}
          </div>
        </div>
      </div>
    </div>
  `;
  openModal({
    title: sameProject ? "继续这本书" : "开始新书",
    subtitle: `${detail.meta.name} · ${detail.world.tagline || ""}`,
    content,
    actions: [
      { label: "取消" },
      ...(sameProject
        ? [
            {
              label: "继续当前书稿",
              onClick: async ({ body }) => {
                const style = body.querySelector("input[name='start-style']:checked")?.value;
                await api.start({ stack_id: stackId, style, new_book: false });
                toast("已继续当前书稿", "success");
                await onStarted?.();
              },
            },
          ]
        : []),
      {
        label: sameProject ? "新建书稿" : "开始新书",
        kind: "primary",
        icon: "i-feather",
        onClick: async ({ body }) => {
          const style = body.querySelector("input[name='start-style']:checked")?.value;
          const title = body.querySelector("#start-title")?.value?.trim();
          await api.start({ stack_id: stackId, style, new_book: true, title });
          toast("新书稿已创建", "success");
          await onStarted?.();
        },
      },
    ],
  });
}

function styleDescription(detail, styleName) {
  const styles = detail.styles || [];
  if (styleName === "noir_cold") return "短句、冷硬、省略连接词";
  if (styleName === "noir_hard") return "更长的句子、更直接的判断";
  return styles.length > 1 ? "切换表达方式" : "默认表达方式";
}

export function openBatchDialog({ onStart } = {}) {
  let count = 3;
  const content = document.createElement("div");
  content.innerHTML = `
    <p style="margin:0 0 10px;color:var(--muted);font-size:12px">连续生成会在后台逐章完成，随时可以停止。停止会保留当前已完成章节。</p>
    <div class="field-label">生成章数</div>
    <div class="batch-options">
      ${[3, 5, 10].map((value) => `<button data-count="${value}" class="${value === count ? "active" : ""}">${value} 章</button>`).join("")}
    </div>
    <label class="field-label" for="batch-count">自定义数量</label>
    <div class="number-field"><input id="batch-count" type="number" min="1" max="50" value="${count}" /><span>章</span></div>
  `;
  openModal({
    title: "连续生成",
    content,
    actions: [
      { label: "取消" },
      {
        label: "开始",
        kind: "primary",
        icon: "i-play",
        onClick: async ({ body }) => {
          const value = Number(body.querySelector("#batch-count")?.value || count);
          await onStart?.(Math.max(1, Math.min(50, value)));
        },
      },
    ],
    onMount: (body) => {
      body.querySelectorAll("[data-count]").forEach((button) => {
        button.addEventListener("click", () => {
          count = Number(button.dataset.count);
          body.querySelector("#batch-count").value = count;
          body.querySelectorAll("[data-count]").forEach((item) => item.classList.toggle("active", item === button));
        });
      });
    },
  });
}

export function openChoiceDialog({ choices = [], prompt = "", onChoose } = {}) {
  const content = document.createElement("div");
  content.innerHTML = `
    <p style="margin:0 0 12px;color:var(--muted);font-size:12px;line-height:1.8">${esc(prompt || "行为树停在了一个决策点。")}</p>
    <div class="choice-list">
      ${choices
        .map(
          (choice) => `
            <button class="choice-option" data-action-id="${esc(choice.action_id)}">
              <b>${esc(choice.label || choice.action_id)}</b>
              <small>${esc(choice.action_id)}</small>
            </button>`,
        )
        .join("")}
    </div>
  `;
  return openModal({
    title: "关键抉择",
    subtitle: "选择后继续生成本章",
    content,
    size: "normal",
    onMount: (body, close) => {
      body.querySelectorAll("[data-action-id]").forEach((button) => {
        button.addEventListener("click", async () => {
          close();
          await onChoose?.(button.dataset.actionId);
        });
      });
    },
  });
}

export function openChapterDrawer({ onSelect } = {}) {
  const chapters = state.chapters;
  const arcs = state.stackDetail?.arcs || [];
  const phases = state.stackDetail?.meta?.phases || [];
  const arcName = (id) => arcs.find((item) => item.id === id)?.name || id || "未归卷";
  const phaseName = (id) => phases.find((item) => item.id === id)?.name || id || "";
  const totalWords = chapters.reduce((sum, item) => sum + Number(item.word_count || 0), 0);
  const target = Number(state.status?.chapter?.target_words || 0);
  let query = "";
  let focus = state.currentChapter?.number || chapters[0]?.number;
  const collapsed = new Set();

  const matches = (chapter) => {
    if (!query) return true;
    const needle = query.toLowerCase();
    return (
      String(chapter.number).includes(needle) ||
      String(chapter.title || "").toLowerCase().includes(needle) ||
      String(chapter.summary || "").toLowerCase().includes(needle)
    );
  };

  const visible = () => chapters.filter(matches);

  const groups = () => {
    const map = new Map();
    for (const chapter of visible()) {
      const key = chapter.arc || "";
      if (!map.has(key)) map.set(key, []);
      map.get(key).push(chapter);
    }
    return [...map.entries()];
  };

  const row = (chapter) => {
    const ready = chapter.ship_ready;
    const tone = ready ? "ok" : chapter.meets_floor && Object.keys(chapter.meets_floor).length ? "warn" : "muted";
    return `
      <button class="chapter-row ${chapter.number === state.currentChapter?.number ? "active" : ""} ${
        chapter.number === focus ? "focused" : ""
      }" data-action="select-chapter" data-number="${chapter.number}" type="button">
        <span class="chapter-number">${String(chapter.number).padStart(2, "0")}</span>
        <span class="chapter-row-copy">
          <b>${esc(chapter.title)}</b>
          <small>${esc(phaseName(chapter.phase))} · ${fmtNumber(chapter.word_count)} 字 · 强度 ${Math.round(
            chapter.intensity || 0,
          )}${chapter.images ? ` · ${chapter.images} 图` : ""}</small>
        </span>
        <span class="chapter-row-tone">
          <span class="chapter-status ${tone}">${ready ? "可发布" : tone === "warn" ? "未达标" : "未评审"}</span>
        </span>
        <svg class="icon chapter-row-go"><use href="#i-chevron"></use></svg>
      </button>`;
  };

  const groupBlock = ([arc, items]) => {
    const key = arc || "";
    const folded = !query && collapsed.has(key);
    const words = items.reduce((sum, item) => sum + Number(item.word_count || 0), 0);
    return `
      <section class="chapter-group">
        <button class="chapter-group-head" data-group="${esc(key)}" type="button">
          <svg class="icon ${folded ? "folded" : ""}"><use href="#i-chevron"></use></svg>
          <span class="chapter-group-name">${esc(arcName(arc))}</span>
          <span class="chapter-group-meta">${items.length} 章 · ${fmtNumber(words)} 字</span>
        </button>
        ${folded ? "" : `<div class="chapter-drawer-list">${items.map(row).join("")}</div>`}
      </section>`;
  };

  const progress = () => {
    const percent = target ? Math.min(100, Math.round((totalWords / target) * 100)) : 0;
    return `
      <div class="chapter-drawer-progress">
        <span>总字数 <b>${fmtNumber(totalWords)}</b>${target ? ` / 目标 ${fmtNumber(target)}` : ""}</span>
        <span class="chapter-drawer-track"><i style="width:${percent}%"></i></span>
        <span class="chapter-drawer-percent">${target ? `${percent}%` : "—"}</span>
      </div>`;
  };

  const content = document.createElement("div");
  content.className = "chapter-drawer";
  content.innerHTML = `
    <div class="chapter-drawer-tools">
      <div class="chapter-search">
        <svg class="icon"><use href="#i-search"></use></svg>
        <input id="chapter-search" placeholder="搜索章号、标题或摘要…" autocomplete="off" />
      </div>
      <span class="chapter-drawer-count" id="chapter-drawer-count" hidden></span>
    </div>
    ${progress()}
    <div class="chapter-drawer-body" id="chapter-drawer-body"></div>
    <p class="chapter-drawer-hint">↑ ↓ 选择 · Enter 打开 · Esc 关闭</p>
  `;

  const body = content.querySelector("#chapter-drawer-body");
  const count = content.querySelector("#chapter-drawer-count");

  const render = () => {
    const items = visible();
    count.hidden = !query;
    count.textContent = query ? `${items.length} / ${chapters.length} 章` : "";
    if (!items.length) {
      body.innerHTML = `<p class="empty-copy">没有匹配的章节。</p>`;
      return;
    }
    body.innerHTML = groups()
      .map(groupBlock)
      .join("");
    body.querySelectorAll("[data-action='select-chapter']").forEach((button) => {
      button.addEventListener("click", () => {
        const number = Number(button.dataset.number);
        closeDrawer();
        if (state.currentChapter?.number !== number) onSelect?.(number);
      });
    });
    body.querySelectorAll("[data-group]").forEach((button) => {
      button.addEventListener("click", () => {
        const key = button.dataset.group;
        if (collapsed.has(key)) collapsed.delete(key);
        else collapsed.add(key);
        render();
      });
    });
  };

  const closeDrawer = () => content.closest(".modal")?.querySelector(".modal-close")?.click();

  const move = (step) => {
    const items = visible();
    if (!items.length) return;
    const index = items.findIndex((item) => item.number === focus);
    const next = Math.min(items.length - 1, Math.max(0, (index < 0 ? 0 : index) + step));
    focus = items[next].number;
    render();
    body.querySelector(".chapter-row.focused")?.scrollIntoView({ block: "nearest" });
  };

  content.querySelector("#chapter-search").addEventListener("input", (event) => {
    query = event.target.value.trim();
    render();
  });
  content.querySelector("#chapter-search").addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      move(1);
    }
    if (event.key === "ArrowUp") {
      event.preventDefault();
      move(-1);
    }
    if (event.key === "Enter") {
      event.preventDefault();
      closeDrawer();
      onSelect?.(focus);
    }
  });
  content.querySelector("#chapter-drawer-body").addEventListener("keydown", (event) => {
    if (event.key === "Enter" && document.activeElement?.dataset?.number) {
      closeDrawer();
      onSelect?.(Number(document.activeElement.dataset.number));
    }
  });

  openModal({
    title: "目录",
    subtitle: state.status?.project?.title || state.status?.stack_name || "",
    content,
    size: "drawer",
    onMount: (modal) => {
      render();
      modal.querySelector("#chapter-search")?.focus();
    },
  });
}

export function openStateEditor(character, { onSaved } = {}) {
  const locations = state.stackDetail?.world?.world_map?.locations || {};
  const content = document.createElement("div");
  content.innerHTML = `
    <div class="state-form">
      <label>生命
        <input id="state-hp" type="number" min="0" max="999" value="${esc(character.hp)}" />
      </label>
      <label>地点
        <select id="state-location">
          ${Object.keys(locations)
            .map(
              (location) =>
                `<option value="${esc(location)}" ${location === character.location ? "selected" : ""}>${esc(location)}</option>`,
            )
            .join("")}
        </select>
      </label>
      <label>状态效果
        <input id="state-statuses" value="${esc((character.status_effects || []).join("、"))}" placeholder="受伤、中毒" />
      </label>
      <label class="full">物品
        <textarea id="state-items" rows="3">${esc((character.items || []).join("、"))}</textarea>
      </label>
    </div>
    <p style="margin:10px 0 0;color:var(--faint);font-size:10px">修改会立即写入黑板，并影响下一段生成。</p>
  `;
  openModal({
    title: `调整 · ${character.name}`,
    subtitle: `${roleLabel(character.role)} · ${character.location || ""}`,
    content,
    actions: [
      { label: "取消" },
      {
        label: "保存状态",
        kind: "primary",
        icon: "i-check",
        onClick: async () => {
          const hp = Number($("#state-hp").value);
          const location = $("#state-location").value;
          const statuses = splitList($("#state-statuses").value);
          const items = splitList($("#state-items").value);
          await api.setCharacter({ character_id: character.id, attr: "hp", value: hp });
          await api.setCharacter({ character_id: character.id, attr: "location", value: location });
          await api.setCharacter({ character_id: character.id, attr: "status_effects", value: statuses });
          await api.setCharacter({ character_id: character.id, attr: "items", value: items });
          toast("角色状态已更新", "success");
          await onSaved?.();
        },
      },
    ],
  });
}

export function openGoalEditor(goal, { onSaved } = {}) {
  const content = document.createElement("div");
  content.innerHTML = `
    <p style="margin:0 0 10px;color:var(--muted);font-size:11px;line-height:1.7">${esc(goal.statement)}</p>
    <label class="field-label" for="goal-urgency">目标紧迫度</label>
    <div class="number-field"><input id="goal-urgency" type="number" min="0" max="200" value="${esc(Math.round(Number(goal.urgency || 0)))}" /><span>/ 200</span></div>
    <p style="margin:10px 0 0;color:var(--faint);font-size:10px">紧迫度越高，目标越容易成为主导目标。</p>
  `;
  openModal({
    title: `调整目标 · ${goal.id}`,
    content,
    actions: [
      { label: "取消" },
      {
        label: "保存",
        kind: "primary",
        onClick: async () => {
          const urgency = Number($("#goal-urgency").value);
          await api.setGoal({ goal_id: goal.id, urgency });
          toast("目标紧迫度已更新", "success");
          await onSaved?.();
        },
      },
    ],
  });
}

export function openMemoryDialog({ onSaved } = {}) {
  const protagonist = state.status?.characters?.find((item) => item.role === "protagonist");
  const content = document.createElement("div");
  content.innerHTML = `
    <div class="memory-form">
      <label>角色
        <select id="memory-character">
          ${(state.status?.characters || [])
            .map(
              (character) =>
                `<option value="${esc(character.id)}" ${character.id === protagonist?.id ? "selected" : ""}>${esc(character.name)}</option>`,
            )
            .join("")}
        </select>
      </label>
      <label>类型
        <select id="memory-type">
          <option value="episodic">情景记忆</option>
          <option value="hearsay">转述记忆</option>
          <option value="inferred">推断记忆</option>
          <option value="origin">来源记忆</option>
        </select>
      </label>
      <label>内容
        <textarea id="memory-content" placeholder="例如：三天前在码头看到一个不该出现的人"></textarea>
      </label>
      <label>重要度
        <input id="memory-importance" type="number" min="0" max="100" value="60" />
      </label>
    </div>
  `;
  openModal({
    title: "添加记忆",
    content,
    actions: [
      { label: "取消" },
      {
        label: "写入记忆",
        kind: "primary",
        icon: "i-brain",
        onClick: async () => {
          const characterId = $("#memory-character").value;
          const type = $("#memory-type").value;
          const contentText = $("#memory-content").value.trim();
          const importance = Number($("#memory-importance").value);
          if (!contentText) throw new Error("记忆内容不能为空");
          await api.addMemory({
            character_id: characterId,
            entry: {
              type,
              tick: Number(state.status?.sim_tick || 0),
              location: state.status?.characters?.find((item) => item.id === characterId)?.location || "",
              participants: [],
              content: contentText,
              importance,
              trigger: { keywords: [] },
              effects: { on_trigger: [] },
              decay: { enabled: true },
            },
          });
          toast("记忆已写入", "success");
          await onSaved?.();
        },
      },
    ],
  });
}

export async function openLLMConfig({ onSaved } = {}) {
  let config;
  try {
    config = await api.llmConfig();
  } catch (error) {
    toast(error.message, "error");
    return;
  }
  const modalities = config.modalities || [];
  const taskOptions = config.task_options || [];
  const modalityLabel = (id) => modalities.find((item) => item.id === id)?.label || id;
  const textCapable = (model) =>
    model.input_modalities.includes("text") && model.output_modalities.includes("text");
  const publicModel = (model) => ({
    id: model.id,
    label: model.label,
    provider: model.provider || "",
    model: model.model,
    base_url: model.base_url,
    api_key_env: model.api_key_env,
    endpoint: model.endpoint,
    input_modalities: model.input_modalities,
    output_modalities: model.output_modalities,
    temperature: model.temperature,
    max_tokens: model.max_tokens,
    timeout: model.timeout,
    thinking: model.thinking,
  });
  const publicProvider = (provider) => ({
    id: provider.id,
    label: provider.label,
    base_url: provider.base_url,
    api_key_env: provider.api_key_env,
    endpoint: provider.endpoint,
    timeout: provider.timeout,
  });

  let models = (config.models || []).map((item) => ({
    id: item.id,
    label: item.label || item.model,
    provider: item.provider || "",
    model: item.model,
    base_url: item.base_url,
    api_key_env: item.api_key_env,
    endpoint: item.endpoint || "chat",
    input_modalities: [...(item.input_modalities || [])],
    output_modalities: [...(item.output_modalities || [])],
    temperature: Number(item.temperature ?? 0.7),
    max_tokens: Number(item.max_tokens ?? 800),
    timeout: Number(item.timeout ?? 30),
    thinking: item.thinking || "auto",
    has_api_key: Boolean(item.has_api_key),
  }));
  let providers = (config.providers || []).map((item) => ({
    id: item.id,
    label: item.label || item.id,
    base_url: item.base_url,
    api_key_env: item.api_key_env,
    endpoint: item.endpoint || "chat",
    timeout: Number(item.timeout ?? 30),
    has_api_key: Boolean(item.has_api_key),
  }));
  let tasks = { ...(config.tasks || {}) };
  let prompting = config.prompting || "instructions";
  let renderer = config.renderer;
  let activeModel = config.active_model;
  let selectedId = models.some((item) => item.id === activeModel) ? activeModel : models[0]?.id || "";
  const secrets = {};

  const providerOf = (model) => providers.find((item) => item.id === model.provider) || null;
  const resolved = (model) => {
    const provider = providerOf(model);
    return {
      base_url: provider ? provider.base_url : model.base_url,
      api_key_env: provider ? provider.api_key_env : model.api_key_env,
      endpoint: provider ? provider.endpoint : model.endpoint,
      timeout: provider ? provider.timeout : model.timeout,
    };
  };

  const content = document.createElement("div");
  content.className = "llm-config";
  content.innerHTML = `
    <aside class="llm-side">
      <div class="llm-mode" id="llm-mode"></div>
      <div class="llm-mode" id="llm-prompting"></div>
      <p class="llm-hint">指令式要求模型遵循要求并输出结构；续写式只给示例与锚点，模型从锚点处接着写。</p>
      <div class="llm-health" id="llm-health"></div>
      <div class="llm-warnings" id="llm-warnings"></div>

      <label class="field-label" for="llm-active">默认模型</label>
      <div class="select-wrap">
        <select id="llm-active"></select>
        <svg class="icon"><use href="#i-chevron"></use></svg>
      </div>

      <div class="llm-section-head">
        <span class="field-label">供应商</span>
        <button type="button" class="icon-btn" id="llm-add-provider" title="新增供应商">
          <svg class="icon"><use href="#i-plus"></use></svg>
        </button>
      </div>
      <div class="llm-providers" id="llm-providers"></div>

      <div class="llm-section-head">
        <span class="field-label">任务分配</span>
      </div>
      <div class="llm-tasks" id="llm-tasks"></div>
      <p class="llm-hint">留空表示跟随默认模型；同一供应商下的模型共用地址与密钥。</p>
      <p class="llm-hint">密钥写入项目根目录的 .env，不进入配置堆叠与版本库。</p>
    </aside>
    <section class="llm-main">
      <div class="llm-models" id="llm-models"></div>
      <button class="ghost-btn wide" id="llm-add" type="button">
        <svg class="icon"><use href="#i-plus"></use></svg>新增模型
      </button>
      <div class="llm-editor" id="llm-editor"></div>
    </section>
  `;

  const collectEditor = () => {
    const editor = content.querySelector("#llm-editor");
    if (editor.dataset.ready !== "1") return;
    const model = models.find((item) => item.id === selectedId);
    if (!model) return;
    model.label = editor.querySelector("#llm-label").value.trim();
    model.model = editor.querySelector("#llm-model").value.trim();
    model.provider = editor.querySelector("#llm-provider").value;
    model.base_url = editor.querySelector("#llm-base-url").value.trim();
    model.api_key_env = editor.querySelector("#llm-key-env").value.trim();
    model.endpoint = editor.querySelector("#llm-endpoint").value;
    model.temperature = Number(editor.querySelector("#llm-temperature").value);
    model.max_tokens = Number(editor.querySelector("#llm-max-tokens").value);
    model.timeout = Number(editor.querySelector("#llm-timeout").value);
    model.thinking = editor.querySelector("#llm-thinking").value;
    model.input_modalities = [...editor.querySelectorAll(".modality[data-group='input'].active")].map(
      (item) => item.dataset.modality,
    );
    model.output_modalities = [...editor.querySelectorAll(".modality[data-group='output'].active")].map(
      (item) => item.dataset.modality,
    );
    const key = editor.querySelector("#llm-key").value;
    if (key) {
      secrets[model.id] = key;
      model.has_api_key = true;
    }
  };

  const collectProviders = () => {
    const box = content.querySelector("#llm-providers");
    if (!box) return;
    box.querySelectorAll("[data-provider]").forEach((card) => {
      const provider = providers.find((item) => item.id === card.dataset.provider);
      if (!provider) return;
      provider.label = card.querySelector("[data-field='label']").value.trim();
      provider.base_url = card.querySelector("[data-field='base_url']").value.trim();
      provider.api_key_env = card.querySelector("[data-field='api_key_env']").value.trim();
      provider.endpoint = card.querySelector("[data-field='endpoint']").value;
      provider.timeout = Number(card.querySelector("[data-field='timeout']").value);
      const key = card.querySelector("[data-field='key']").value;
      if (key) {
        secrets[provider.api_key_env] = key;
        provider.has_api_key = true;
      }
    });
  };

  const collectTasks = () => {
    const box = content.querySelector("#llm-tasks");
    if (!box) return;
    box.querySelectorAll("select[data-task]").forEach((select) => {
      const task = select.dataset.task;
      if (select.value) {
        tasks[task] = select.value;
      } else {
        delete tasks[task];
      }
    });
  };

  const renderWarnings = () => {
    const box = content.querySelector("#llm-warnings");
    if (!box) return;
    const completion = models.some((model) => resolved(model).endpoint === "completion");
    const samples = (config.continuation?.demonstrations || []).length;
    const messages = [];
    if (completion && prompting !== "demonstration") {
      messages.push("补全接口没有指令通道，提示方式必须是续写式。");
    }
    if (prompting === "demonstration" && samples === 0) {
      messages.push("续写式提示至少需要一组示例，请在 llm.json 的 continuation.demonstrations 中填写。");
    }
    box.innerHTML = messages.map((item) => `<p class="llm-warning">${esc(item)}</p>`).join("");
  };

  const renderHealth = () => {
    const health = content.querySelector("#llm-health");
    if (!health) return;
    const renderer = state.status?.renderer || {};
    const stats = `本次会话：大模型 ${renderer.llm_scenes || 0} 场，模板 ${renderer.template_scenes || 0} 场，回退 ${renderer.fallbacks || 0} 次`;
    health.textContent = renderer.last_error ? `${stats}；最近错误：${renderer.last_error}` : stats;
    health.classList.toggle("error", Boolean(renderer.last_error));
  };

  const renderMode = () => {
    content.querySelector("#llm-mode").innerHTML = `
      <button type="button" data-mode="template" class="${renderer === "template" ? "active" : ""}">模板渲染</button>
      <button type="button" data-mode="llm" class="${renderer === "llm" ? "active" : ""}">大模型渲染</button>
    `;
    content.querySelectorAll("#llm-mode button").forEach((button) => {
      button.addEventListener("click", () => {
        renderer = button.dataset.mode;
        renderMode();
      });
    });
    content.querySelector("#llm-prompting").innerHTML = `
      <button type="button" data-prompting="instructions" class="${prompting === "instructions" ? "active" : ""}">指令式</button>
      <button type="button" data-prompting="demonstration" class="${prompting === "demonstration" ? "active" : ""}">续写式</button>
    `;
    content.querySelectorAll("#llm-prompting button").forEach((button) => {
      button.addEventListener("click", () => {
        prompting = button.dataset.prompting;
        renderMode();
        renderEditor();
        renderWarnings();
      });
    });
  };

  const renderProviders = () => {
    const box = content.querySelector("#llm-providers");
    box.innerHTML = providers.length
      ? providers
          .map(
            (provider) => `
          <details class="llm-provider" data-provider="${esc(provider.id)}">
            <summary>
              <b>${esc(provider.label || provider.id)}</b>
              <small>${esc(provider.endpoint === "completion" ? "补全" : "对话")}</small>
            </summary>
            <div class="state-form">
              <label>名称<input data-field="label" value="${esc(provider.label)}" maxlength="80" /></label>
              <label class="full">接口地址<input data-field="base_url" value="${esc(provider.base_url)}" /></label>
              <label>密钥环境变量<input data-field="api_key_env" value="${esc(provider.api_key_env)}" /></label>
              <label>密钥<input data-field="key" type="password" value="" placeholder="${provider.has_api_key ? "已设置" : "未设置"}" /></label>
              <label>接口
                <select data-field="endpoint">
                  <option value="chat" ${provider.endpoint === "chat" ? "selected" : ""}>对话</option>
                  <option value="completion" ${provider.endpoint === "completion" ? "selected" : ""}>补全</option>
                </select>
              </label>
              <label>超时（秒）<input data-field="timeout" type="number" min="1" max="600" step="1" value="${esc(provider.timeout)}" /></label>
            </div>
            <button type="button" class="ghost-btn danger wide" data-remove-provider>
              <svg class="icon"><use href="#i-trash"></use></svg>删除供应商
            </button>
          </details>`,
          )
          .join("")
      : `<p class="empty-copy">还没有供应商，模型可以直接填写接口地址。</p>`;
    box.querySelectorAll("[data-provider]").forEach((card) => {
      card.querySelector("[data-remove-provider]").addEventListener("click", () => {
        const provider = providers.find((item) => item.id === card.dataset.provider);
        if (!provider) return;
        const using = models.filter((model) => model.provider === provider.id);
        if (using.length) {
          toast(`还有 ${using.length} 个模型归属该供应商`, "error");
          return;
        }
        providers = providers.filter((item) => item.id !== provider.id);
        renderProviders();
      });
    });
  };

  const renderTasks = () => {
    const box = content.querySelector("#llm-tasks");
    box.innerHTML = taskOptions
      .map((task) => {
        const current = tasks[task.id] || "";
        return `<label class="llm-task"><span>${esc(task.label)}</span>
          <select data-task="${esc(task.id)}">
            <option value="">跟随默认</option>
            ${models
              .filter(textCapable)
              .map(
                (model) =>
                  `<option value="${esc(model.id)}" ${model.id === current ? "selected" : ""}>${esc(model.label || model.model)}</option>`,
              )
              .join("")}
          </select></label>`;
      })
      .join("");
  };

  const renderActive = () => {
    const select = content.querySelector("#llm-active");
    const capable = models.filter(textCapable);
    if (!capable.some((model) => model.id === activeModel)) {
      activeModel = capable[0]?.id || "";
    }
    select.innerHTML = capable.length
      ? capable
          .map(
            (model) =>
              `<option value="${esc(model.id)}" ${model.id === activeModel ? "selected" : ""}>${esc(model.label || model.model)}</option>`,
          )
        .join("")
      : `<option value="">没有支持文本输出的模型</option>`;
    select.disabled = !capable.length;
  };

  const renderModels = () => {
    const box = content.querySelector("#llm-models");
    box.innerHTML = models
      .map(
        (model) => `
          <button type="button" class="llm-model ${model.id === selectedId ? "active" : ""}" data-id="${esc(model.id)}">
            <b>${esc(model.label || model.model)}</b>
            <small>${esc(model.model)}</small>
            <span>${esc(providerOf(model)?.label || "独立")}</span>
          </button>
        `,
      )
      .join("");
    box.querySelectorAll(".llm-model").forEach((button) => {
      button.addEventListener("click", () => {
        collectEditor();
        selectedId = button.dataset.id;
        renderModels();
        renderEditor();
      });
    });
  };

  const renderEditor = () => {
    const editor = content.querySelector("#llm-editor");
    const model = models.find((item) => item.id === selectedId);
    if (!model) {
      editor.dataset.ready = "";
      editor.innerHTML = `<p class="empty-copy">还没有模型，点击上方新增。</p>`;
      return;
    }
    const connection = resolved(model);
    const inherit = Boolean(providerOf(model));
    const chips = (group) =>
      modalities
        .map((item) => {
          const active = model[`${group}_modalities`].includes(item.id);
          return `<button type="button" class="modality ${active ? "active" : ""}" data-group="${group}" data-modality="${item.id}">${esc(item.label)}</button>`;
        })
        .join("");
    editor.innerHTML = `
      <div class="llm-editor-head">
        <h3>${esc(model.label || model.model)}</h3>
        <span class="badge ${textCapable(model) ? "" : "muted"}">${textCapable(model) ? "可用于渲染" : "不支持文本输出"}</span>
      </div>
      <div class="state-form">
        <label>显示名称<input id="llm-label" maxlength="80" value="${esc(model.label)}" /></label>
        <label>模型名称<input id="llm-model" maxlength="128" value="${esc(model.model)}" /></label>
        <label>所属供应商
          <select id="llm-provider">
            <option value="">独立配置</option>
            ${providers
              .map(
                (provider) =>
                  `<option value="${esc(provider.id)}" ${provider.id === model.provider ? "selected" : ""}>${esc(provider.label || provider.id)}</option>`,
              )
              .join("")}
          </select>
        </label>
        <label>接口
          <select id="llm-endpoint" ${inherit ? "disabled" : ""}>
            <option value="chat" ${connection.endpoint === "chat" ? "selected" : ""}>对话</option>
            <option value="completion" ${connection.endpoint === "completion" ? "selected" : ""}>补全</option>
          </select>
        </label>
        <label class="full">接口地址<input id="llm-base-url" value="${esc(connection.base_url)}" ${inherit ? "disabled" : ""} /></label>
        <label>密钥环境变量<input id="llm-key-env" value="${esc(connection.api_key_env)}" ${inherit ? "disabled" : ""} /></label>
        <label>密钥<input id="llm-key" type="password" value="" placeholder="${model.has_api_key ? "已设置，留空表示不修改" : "未设置"}" /></label>
        <label>超时（秒）<input id="llm-timeout" type="number" min="1" max="600" step="1" value="${esc(connection.timeout)}" ${inherit ? "disabled" : ""} /></label>
        <div class="llm-field full">
          <span class="llm-field-label">输入类型</span>
          <div class="modality-row">${chips("input")}</div>
        </div>
        <div class="llm-field full">
          <span class="llm-field-label">输出类型</span>
          <div class="modality-row">${chips("output")}</div>
        </div>
        <label>温度<input id="llm-temperature" type="number" step="0.1" min="0" max="2" value="${esc(model.temperature)}" /></label>
        <label>最大输出 token<input id="llm-max-tokens" type="number" min="64" max="262144" step="1" value="${esc(model.max_tokens)}" /></label>
        <label>思考模式
          <select id="llm-thinking">
            <option value="auto" ${model.thinking === "auto" ? "selected" : ""}>跟随模型</option>
            <option value="enabled" ${model.thinking === "enabled" ? "selected" : ""}>开启思考</option>
            <option value="disabled" ${model.thinking === "disabled" ? "selected" : ""}>关闭思考</option>
          </select>
        </label>
      </div>
      <p class="llm-hint">${
        inherit
          ? `地址、密钥、接口与超时继承供应商「${esc(providerOf(model).label || providerOf(model).id)}」。`
          : "模型不归属供应商时，连接参数写在这里。"
      }</p>
      ${
        prompting === "demonstration"
          ? `<p class="llm-hint">续写式提示下诊断、虚拟读者、编辑评审、决策顾问与章节重写不可用。</p>`
          : ""
      }
      <div class="llm-editor-actions">
        <button type="button" class="ghost-btn" id="llm-test">
          <svg class="icon"><use href="#i-bolt"></use></svg>测试连接
        </button>
        <button type="button" class="ghost-btn danger" id="llm-remove">
          <svg class="icon"><use href="#i-trash"></use></svg>删除模型
        </button>
      </div>
      <div class="llm-result" id="llm-test-result" hidden></div>
    `;
    editor.dataset.ready = "1";

    editor.querySelectorAll(".modality").forEach((button) => {
      button.addEventListener("click", () => {
        button.classList.toggle("active");
        const selected = (group) =>
          [...editor.querySelectorAll(`.modality[data-group="${group}"].active`)].map(
            (item) => item.dataset.modality,
          );
        const capable = selected("input").includes("text") && selected("output").includes("text");
        const badge = editor.querySelector(".llm-editor-head .badge");
        badge.textContent = capable ? "可用于渲染" : "不支持文本输出";
        badge.classList.toggle("muted", !capable);
      });
    });

    editor.querySelector("#llm-provider").addEventListener("change", () => {
      collectProviders();
      collectEditor();
      renderModels();
      renderEditor();
      renderWarnings();
    });

    editor.querySelector("#llm-test").addEventListener("click", async () => {
      collectEditor();
      const resultBox = editor.querySelector("#llm-test-result");
      const key = editor.querySelector("#llm-key").value;
      resultBox.hidden = false;
      try {
        const candidate = { ...publicModel(model), ...resolved(model) };
        const result = await api.testLlm({ model: candidate, api_key: key || null });
        resultBox.className = `llm-result ${result.ok ? "ok" : "error"}`;
        resultBox.textContent = result.ok
          ? `连接正常 · ${result.latency_ms} ms · ${result.reply}`
          : `连接失败：${result.error}`;
      } catch (error) {
        resultBox.className = "llm-result error";
        resultBox.textContent = `连接失败：${error.message}`;
      }
    });

    editor.querySelector("#llm-remove").addEventListener("click", () => {
      if (models.length <= 1) {
        toast("至少保留一个模型", "error");
        return;
      }
      delete secrets[selectedId];
      models = models.filter((item) => item.id !== selectedId);
      Object.keys(tasks).forEach((task) => {
        if (tasks[task] === selectedId) delete tasks[task];
      });
      if (activeModel === selectedId) activeModel = models[0].id;
      selectedId = models[0].id;
      renderModels();
      renderActive();
      renderTasks();
      renderEditor();
    });
  };

  openModal({
    title: "模型管理",
    subtitle: "供应商统一管理地址与密钥，任务各自选择模型",
    content,
    size: "wide",
    actions: [
      { label: "关闭" },
      {
        label: "保存配置",
        kind: "primary",
        icon: "i-check",
        onClick: async () => {
          collectEditor();
          collectProviders();
          collectTasks();
          const model = models.find((item) => item.id === selectedId);
          if (model) {
            if (!model.label) throw new Error("显示名称不能为空");
            if (!model.model) throw new Error("模型名称不能为空");
            const connection = resolved(model);
            if (!connection.base_url) throw new Error("接口地址不能为空");
            if (!connection.api_key_env) throw new Error("密钥环境变量不能为空");
            if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(connection.api_key_env)) {
              throw new Error("密钥环境变量只能包含字母、数字与下划线，且不能以数字开头");
            }
            if (!(model.temperature >= 0 && model.temperature <= 2)) {
              throw new Error("温度必须在 0 到 2 之间");
            }
            if (!(connection.timeout > 0 && connection.timeout <= 300)) {
              throw new Error("超时必须在 0 到 300 秒之间");
            }
          }
          providers.forEach((provider) => {
            if (!provider.label) throw new Error("供应商名称不能为空");
            if (!provider.base_url) throw new Error(`供应商 ${provider.label} 的接口地址不能为空`);
            if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(provider.api_key_env)) {
              throw new Error(`供应商 ${provider.label} 的密钥环境变量不合法`);
            }
          });
          const saved = await api.saveLlmConfig({
            renderer,
            prompting,
            active_model: activeModel,
            providers: providers.map(publicProvider),
            models: models.map(publicModel),
            tasks,
            continuation: config.continuation,
            cache: config.cache,
            cache_dir: config.cache_dir,
            secrets,
          });
          toast(saved.renderer === "llm" ? "已启用大模型渲染" : "模型配置已保存", "success");
          await onSaved?.();
        },
      },
    ],
    onMount: (body) => {
      body.querySelector("#llm-active").addEventListener("change", (event) => {
        activeModel = event.target.value;
      });
      body.querySelector("#llm-add").addEventListener("click", () => {
        collectEditor();
        let sequence = models.length + 1;
        while (models.some((item) => item.id === `model_${sequence}`)) sequence += 1;
        const created = {
          id: `model_${sequence}`,
          label: `模型 ${sequence}`,
          provider: providers[0]?.id || "",
          base_url: providers[0]?.base_url || "https://api.openai.com/v1",
          model: "gpt-4o-mini",
          api_key_env: providers[0]?.api_key_env || "OPENAI_API_KEY",
          endpoint: providers[0]?.endpoint || "chat",
          input_modalities: ["text"],
          output_modalities: ["text"],
          temperature: 0.7,
          max_tokens: 800,
          timeout: providers[0]?.timeout || 30,
          thinking: "auto",
          has_api_key: false,
        };
        models.push(created);
        selectedId = created.id;
        renderModels();
        renderActive();
        renderTasks();
        renderEditor();
      });
      body.querySelector("#llm-add-provider").addEventListener("click", () => {
        collectProviders();
        let sequence = providers.length + 1;
        while (providers.some((item) => item.id === `provider_${sequence}`)) sequence += 1;
        providers.push({
          id: `provider_${sequence}`,
          label: `供应商 ${sequence}`,
          base_url: "https://api.openai.com/v1",
          api_key_env: "OPENAI_API_KEY",
          endpoint: "chat",
          timeout: 30,
          has_api_key: false,
        });
        renderProviders();
        renderModels();
        renderTasks();
        renderEditor();
      });
      renderMode();
      renderActive();
      renderProviders();
      renderTasks();
      renderModels();
      renderEditor();
      renderHealth();
      renderWarnings();
    },
  });
}


export async function openTuningEditor({ onSaved } = {}) {
  let config;
  try {
    config = await api.tuning();
  } catch (error) {
    toast(error.message, "error");
    return;
  }
  const content = document.createElement("div");
  content.className = "tuning-editor";
  content.innerHTML = `
    <div class="config-editor-toolbar">
      <span>tuning.json · 保存后立即生效</span>
      <div><button class="ghost-btn small" id="tuning-default" type="button">恢复默认</button></div>
    </div>
    <textarea id="tuning-content" spellcheck="false"></textarea>
  `;
  const textarea = content.querySelector("#tuning-content");
  textarea.value = JSON.stringify(config, null, 2);
  content.querySelector("#tuning-default").addEventListener("click", async () => {
    try {
      const defaults = await api.defaultTuning();
      textarea.value = JSON.stringify(defaults, null, 2);
    } catch (error) {
      toast(error.message, "error");
    }
  });
  openModal({
    title: "算法参数",
    subtitle: "行为树、评估、场景、重复控制与标定参数",
    content,
    size: "wide",
    actions: [
      { label: "关闭" },
      {
        label: "保存参数",
        kind: "primary",
        icon: "i-check",
        onClick: async () => {
          let parsed;
          try {
            parsed = JSON.parse(textarea.value);
          } catch {
            throw new Error("JSON 格式错误");
          }
          await api.saveTuning(parsed);
          toast("算法参数已保存并重载", "success");
          await onSaved?.();
        },
      },
    ],
  });
}

export function openConfigEditor({ onSaved } = {}) {
  const stackId = state.status?.stack_id;
  if (!stackId) {
    toast("请先选择配置堆叠", "error");
    return;
  }
  const content = document.createElement("div");
  content.className = "config-editor";
  content.innerHTML = `
    <div class="config-files" id="config-files"><p class="empty-copy">载入中…</p></div>
    <div class="config-editor-main">
      <div class="config-editor-toolbar">
        <span id="config-path">选择左侧文件</span>
        <div><button class="ghost-btn small" id="config-reload-file">恢复</button></div>
      </div>
      <textarea id="config-content" spellcheck="false" placeholder="选择一个 JSON 文件"></textarea>
    </div>
  `;
  openModal({
    title: "配置编辑器",
    subtitle: `${stackId} · 保存后立即校验并重载`,
    content,
    size: "wide",
    actions: [
      { label: "关闭" },
      {
        label: "保存配置",
        kind: "primary",
        icon: "i-check",
        onClick: async ({ body }) => {
          const path = body.querySelector("#config-path").dataset.path;
          if (!path) throw new Error("请先选择一个文件");
          const value = body.querySelector("#config-content").value;
          await api.saveConfig(stackId, path, value);
          toast("配置已保存并重载", "success");
          await onSaved?.();
        },
      },
    ],
    onMount: async (body) => {
      const filesBox = body.querySelector("#config-files");
      const pathLabel = body.querySelector("#config-path");
      const textarea = body.querySelector("#config-content");
      let currentPath = "";
      try {
        const data = await api.configFiles(stackId);
        filesBox.innerHTML = data.files
          .map(
            (file) =>
              `<button class="config-file" data-file="${esc(file)}"><svg class="icon"><use href="#i-file"></use></svg>${esc(file)}</button>`,
          )
          .join("");
        const loadFile = async (file) => {
          const loaded = await api.configFile(stackId, file);
          currentPath = file;
          pathLabel.textContent = file;
          pathLabel.dataset.path = file;
          textarea.value = loaded.content;
          filesBox.querySelectorAll(".config-file").forEach((button) => {
            button.classList.toggle("active", button.dataset.file === file);
          });
        };
        filesBox.querySelectorAll(".config-file").forEach((button) => {
          button.addEventListener("click", () => loadFile(button.dataset.file).catch((error) => toast(error.message, "error")));
        });
        if (data.files[0]) await loadFile(data.files[0]);
      } catch (error) {
        filesBox.innerHTML = `<p class="empty-copy">${esc(error.message)}</p>`;
      }
      body.querySelector("#config-reload-file").addEventListener("click", () => {
        if (currentPath) loadFile(currentPath).catch((error) => toast(error.message, "error"));
      });
    },
  });
}

export function openStyleAnalyzer({ onSaved } = {}) {
  const content = document.createElement("div");
  content.innerHTML = `
    <p style="margin:0 0 10px;color:var(--muted);font-size:11px;line-height:1.7">粘贴一段范文，分析句长、标点比例与对话密度，输出可写入 style_profiles.json 的参数。</p>
    <textarea id="style-sample" rows="8" style="width:100%;resize:vertical;padding:9px 10px;border-radius:9px;border:1px solid var(--line);background:rgba(255,255,255,.02);color:var(--text);outline:none" placeholder="粘贴范文…"></textarea>
    <pre id="style-result" class="synth-json" style="display:none"></pre>
  `;
  openModal({
    title: "风格分析师",
    subtitle: "本地规则分析 · 输出风格参数",
    content,
    size: "wide",
    actions: [
      { label: "关闭" },
      {
        label: "分析",
        icon: "i-spark",
        close: false,
        onClick: async ({ body }) => {
          const sample = body.querySelector("#style-sample").value.trim();
          if (sample.length < 20) throw new Error("范文太短");
          const result = await api.analyzeStyle(sample);
          const box = body.querySelector("#style-result");
          box.style.display = "block";
          box.textContent = JSON.stringify(result, null, 2);
        },
      },
    ],
  });
}

export function openConfigGenerator({ onSaved } = {}) {
  let generated = null;
  const content = document.createElement("div");
  content.innerHTML = `
    <p style="margin:0 0 10px;color:var(--muted);font-size:11px;line-height:1.7">写一句题材描述，生成包含世界、角色、目标、需求、记忆、动作、行为树、模板与词库的配置包骨架。写入前会按内置配置的规则校验。</p>
    <textarea id="config-pitch" rows="3" style="width:100%;resize:vertical;padding:9px 10px;border-radius:9px;border:1px solid var(--line);background:rgba(255,255,255,.02);color:var(--text);outline:none" placeholder="例如：雨夜、旧港、失踪的船医"></textarea>
    <div class="write-row" id="config-write-row" hidden>
      <label class="field-label" for="config-stack-name">堆叠名称</label>
      <div class="number-field"><input id="config-stack-name" maxlength="80" /></div>
    </div>
    <pre id="config-result" class="synth-json" style="display:none;max-height:320px"></pre>
  `;
  openModal({
    title: "模型配置生成",
    subtitle: "本地规则合成 · 输出配置包骨架",
    content,
    size: "wide",
    actions: [
      { label: "关闭" },
      {
        label: "生成预览",
        icon: "i-spark",
        close: false,
        onClick: async ({ body }) => {
          const description = body.querySelector("#config-pitch").value.trim();
          if (description.length < 4) throw new Error("题材描述太短");
          const result = await api.generateConfig(description);
          generated = result;
          const box = body.querySelector("#config-result");
          box.style.display = "block";
          box.textContent = JSON.stringify(result, null, 2);
          const row = body.querySelector("#config-write-row");
          row.hidden = false;
          body.querySelector("#config-stack-name").value = result.name;
        },
      },
      {
        label: "写入配置堆叠",
        kind: "primary",
        icon: "i-check",
        close: false,
        onClick: async ({ body, close }) => {
          if (!generated) throw new Error("请先生成预览");
          const description = body.querySelector("#config-pitch").value.trim();
          const name = body.querySelector("#config-stack-name").value.trim();
          const result = await api.writeGeneratedStack({ description, name });
          state.stacks = result.stacks;
          toast(`配置堆叠「${result.name}」已写入`, "success");
          close();
          await onSaved?.(result);
          openStackPicker({ onStarted: onSaved });
        },
      },
    ],
  });
}

export function openRenameDialog({ onSaved } = {}) {
  const current = state.status?.project?.title || "";
  const content = document.createElement("div");
  content.innerHTML = `
    <label class="field-label" for="rename-input">书稿标题</label>
    <div class="number-field"><input id="rename-input" maxlength="80" value="${esc(current)}" /></div>
  `;
  openModal({
    title: "重命名书稿",
    content,
    actions: [
      { label: "取消" },
      {
        label: "保存",
        kind: "primary",
        onClick: async () => {
          const title = $("#rename-input").value.trim();
          if (!title) throw new Error("标题不能为空");
          await api.renameProject(title);
          toast("书稿已重命名", "success");
          await onSaved?.();
        },
      },
    ],
  });
}

export function openShortcuts() {
  const rows = [
    ["Ctrl / ⌘ + Enter", "生成一章"],
    ["Ctrl / ⌘ + S", "保存正在编辑的章节或段落"],
    ["Ctrl / ⌘ + K", "打开命令面板"],
    ["双击正文段落", "单独编辑这一段"],
    ["Esc", "关闭弹窗、退出编辑或取消段落编辑"],
  ];
  openModal({
    title: "快捷键",
    content: `<div class="config-list">${rows
      .map(([key, label]) => `<div><span>${esc(label)}</span><b><kbd>${esc(key)}</kbd></b></div>`)
      .join("")}</div>`,
    size: "small",
  });
}

export function openCommandPalette({ commands = [] } = {}) {
  const content = document.createElement("div");
  content.innerHTML = `
    <input class="command-search" id="command-search" placeholder="搜索命令…" />
    <div class="command-list" id="command-list"></div>
  `;
  return openModal({
    title: "命令面板",
    content,
    size: "small",
    onMount: (body, close) => {
      const search = body.querySelector("#command-search");
      const list = body.querySelector("#command-list");
      const render = () => {
        const query = search.value.trim().toLowerCase();
        const filtered = commands.filter((command) => command.label.toLowerCase().includes(query));
        list.innerHTML = filtered
          .map(
            (command, index) => `
              <button class="command-item ${index === 0 ? "active" : ""}" data-index="${commands.indexOf(command)}">
                <svg class="icon"><use href="#${command.icon || "i-chevron"}"></use></svg>
                <span>${esc(command.label)}</span>
                ${command.hint ? `<kbd>${esc(command.hint)}</kbd>` : ""}
              </button>`,
          )
          .join("");
        list.querySelectorAll("[data-index]").forEach((button) => {
          button.addEventListener("click", () => {
            const command = commands[Number(button.dataset.index)];
            close();
            command.run();
          });
        });
      };
      render();
      search.addEventListener("input", render);
      search.addEventListener("keydown", (event) => {
        if (event.key === "Enter") list.querySelector("[data-index]")?.click();
      });
    },
  });
}

function splitList(value) {
  return String(value || "")
    .split(/[、,，\n]/)
    .map((item) => item.trim())
    .filter(Boolean);
}

export async function openAssets({ chapter, onSaved } = {}) {
  let assets = [];
  try {
    const data = await api.assets();
    assets = data.assets || [];
  } catch (error) {
    toast(error.message, "error");
    return;
  }
  const tasks = [
    { id: "cover", label: "封面", hint: "整本书一张，作为书封" },
    { id: "chapter", label: "章节题图", hint: "当前章一张，放在正文之前" },
    { id: "scene", label: "场景插图", hint: "按当前场景生成" },
  ];
  let task = "cover";
  let prompt = "";
  let busy = false;

  const content = document.createElement("div");
  content.className = "assets";
  content.innerHTML = `
    <aside class="assets-side">
      <div class="llm-mode" id="assets-tasks"></div>
      <label class="field-label" for="assets-prompt">附加要求</label>
      <textarea id="assets-prompt" class="assets-prompt" placeholder="留空表示只用引擎按章节状态拼出的提示词；填写后整句替换。"></textarea>
      <p class="llm-hint">提示词由引擎按书名、卷、阶段、地点与情绪拼出，措辞来自配图配置。图片按提示词缓存，同一提示词只生成一次。</p>
      ${
        chapter
          ? `<button class="ghost-btn wide" id="assets-illustrate" type="button">
              <svg class="icon"><use href="#i-spark"></use></svg>为第 ${chapter} 章插入插图
            </button>
            <p class="llm-hint">按场景的释放节拍与张力挑选位置，上限与是否启用由配图配置决定。</p>`
          : ""
      }
      <button class="ghost-btn wide" id="assets-generate" type="button">
        <svg class="icon"><use href="#i-spark"></use></svg>生成
      </button>
      <p class="llm-hint" id="assets-status"></p>
    </aside>
    <section class="assets-main">
      <div class="assets-grid" id="assets-grid"></div>
    </section>
  `;

  const renderTasks = () => {
    const box = content.querySelector("#assets-tasks");
    box.innerHTML = tasks
      .map(
        (item) =>
          `<button type="button" data-task="${item.id}" class="${item.id === task ? "active" : ""}" title="${esc(item.hint)}">${esc(item.label)}</button>`,
      )
      .join("");
    box.querySelectorAll("[data-task]").forEach((button) => {
      button.addEventListener("click", () => {
        task = button.dataset.task;
        renderTasks();
      });
    });
  };

  const renderGrid = () => {
    const grid = content.querySelector("#assets-grid");
    const rows = task ? assets.filter((item) => item.task === task) : assets;
    grid.innerHTML = rows.length
      ? rows
          .map(
            (item) => `
        <figure class="asset-card">
          <img src="${item.url}" alt="${esc(item.prompt)}" loading="lazy" />
          <figcaption>
            <b>${esc(item.task)}${item.chapter ? ` · 第 ${item.chapter} 章` : ""}</b>
            <span>${esc(item.prompt.slice(0, 48))}…</span>
            <small>${esc(item.model)} · ${esc(item.size)} · ${esc((item.created_at || "").slice(0, 16))}</small>
          </figcaption>
        </figure>`,
          )
          .join("")
      : `<p class="empty-copy">还没有${esc(tasks.find((item) => item.id === task)?.label || "配图")}，点击左侧生成。</p>`;
  };

  content.querySelector("#assets-generate").addEventListener("click", async () => {
    if (busy) return;
    busy = true;
    const status = content.querySelector("#assets-status");
    status.textContent = "生成中…";
    content.querySelector("#assets-generate").disabled = true;
    try {
      const created = await api.generateAsset({
        task,
        prompt: content.querySelector("#assets-prompt").value.trim(),
      });
      assets = [created, ...assets.filter((item) => item.asset_id !== created.asset_id)];
      status.textContent = `已生成 ${created.size} · ${created.model}`;
      renderGrid();
      await onSaved?.();
    } catch (error) {
      status.textContent = `生成失败：${error.message}`;
    } finally {
      busy = false;
      content.querySelector("#assets-generate").disabled = false;
    }
  });

  const illustrateButton = content.querySelector("#assets-illustrate");
  if (illustrateButton) {
    illustrateButton.addEventListener("click", async () => {
      if (busy) return;
      busy = true;
      const status = content.querySelector("#assets-status");
      status.textContent = "正在挑选位置并生成…";
      illustrateButton.disabled = true;
      try {
        const result = await api.illustrate(chapter);
        status.textContent = result.images.length ? `已插入 ${result.images.length} 张插图` : "本章没有可插图的位置";
        assets = [...result.images.map((item) => ({ ...item, task: "scene", size: "" })), ...assets];
        renderGrid();
        await onSaved?.();
      } catch (error) {
        status.textContent = `插图失败：${error.message}`;
      } finally {
        busy = false;
        illustrateButton.disabled = false;
      }
    });
  }

  openModal({
    title: "配图",
    subtitle: "提示词由引擎拼装，图片按提示词缓存",
    content,
    size: "wide",
    actions: [{ label: "关闭" }],
    onMount: () => {
      renderTasks();
      renderGrid();
    },
  });
}
