export const $ = (selector, root = document) => root.querySelector(selector);
export const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

export const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[char]);

export const fmtNumber = (value) => new Intl.NumberFormat("zh-CN").format(Number(value || 0));

export const fmtDate = (value) => {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
};

export const debounce = (fn, delay = 250) => {
  let timer = null;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), delay);
  };
};

export const paragraphsOf = (text) =>
  String(text || "")
    .split(/\n\s*\n/)
    .map((item) => item.trim())
    .filter(Boolean);

export const roleLabel = (role) =>
  ({
    protagonist: "主角",
    ally: "盟友",
    rival: "对手",
    antagonist: "反派",
    mentor: "长者",
    npc: "角色",
  })[role] || "角色";

export const phaseLabel = (phase) =>
  ({
    idle: "未启动",
    ready: "就绪",
    generating: "生成中",
    error: "错误",
  })[phase] || phase;

export const goalStateLabel = (state) =>
  ({
    latent: "潜伏",
    active: "激活",
    dominant: "主导",
    constraining: "约束",
    dormant: "搁置",
    completed: "达成",
  })[state] || state;

export const sceneStatusLabel = (status) =>
  ({
    planned: "计划中",
    running: "进行中",
    completed: "已完成",
    aborted: "中止",
  })[status] || status;

export const needKindLabel = (kind) =>
  ({
    physiological: "生理",
    safety: "安全",
    social: "社交",
    esteem: "尊严",
    psychological: "心理",
  })[kind] || kind;

export const memoryTypeLabel = (type) =>
  ({
    episodic: "情景",
    hearsay: "转述",
    inferred: "推断",
    origin: "来源",
  })[type] || type;

export const actionCategoryLabel = (category) =>
  ({
    combat: "战斗",
    fire_weapon: "武力",
    social: "社交",
    dialogue: "对话",
    verbal_confrontation: "对峙",
    investigation: "调查",
    surveillance: "跟踪",
    movement: "移动",
    rest: "休整",
    stealth: "潜行",
    preparation: "整备",
  })[category] || category;

export const scoreLabel = (key) =>
  ({
    tension: "紧张感",
    coherence: "连贯性",
    variety: "多样性",
    motivation: "动机",
  })[key] || key;

export const riskLabel = (signal) =>
  ({
    action_overused: "动作重复使用",
    category_overused: "类别集中",
    phrase_repetition: "短语重复",
    template_reuse: "模板重复使用",
    action_type_overused: "动作类型集中",
    repetitive_phrasing: "句式重复",
    goal_drift: "目标漂移",
  })[signal] || signal;

export const guidanceLabel = (type) =>
  ({
    reduce_repetition: "降低重复",
    increase_description_density: "增加描写",
    slow_down_dialogue: "放慢对话",
  })[type] || type;
