async function request(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || `请求失败（${response.status}）`);
  }
  const type = response.headers.get("content-type") || "";
  return type.includes("application/json") ? response.json() : response.text();
}

const post = (data) => ({ method: "POST", body: JSON.stringify(data) });
const patch = (data) => ({ method: "PATCH", body: JSON.stringify(data) });
const put = (data) => ({ method: "PUT", body: JSON.stringify(data) });

export const api = {
  health: () => request("/api/health"),
  status: () => request("/api/status"),
  stacks: () => request("/api/stacks"),
  stack: (id) => request(`/api/stacks/${encodeURIComponent(id)}`),
  start: (data) => request("/api/engine/start", post(data)),
  generate: (count = 1) => request("/api/engine/generate", post({ count })),
  generateSync: () => request("/api/engine/generate-sync", { method: "POST" }),
  stop: () => request("/api/engine/stop", { method: "POST" }),
  intervene: (text) => request("/api/engine/intervene", post({ text })),
  setInteractive: (enabled) => request("/api/engine/interactive", post({ enabled })),
  resolveChoice: (actionId) => request("/api/engine/choice", post({ action_id: actionId })),
  style: (style) => request("/api/engine/style", post({ style })),
  reload: () => request("/api/engine/reload", { method: "POST" }),
  checkpoint: () => request("/api/engine/checkpoint", { method: "POST" }),
  blackboard: () => request("/api/blackboard"),
  setCharacter: (data) => request("/api/blackboard/character", patch(data)),
  setFlag: (data) => request("/api/blackboard/flag", patch(data)),
  setGoal: (data) => request("/api/blackboard/goal", patch(data)),
  addMemory: (data) => request("/api/memory", post(data)),
  chapters: () => request("/api/chapters"),
  chapter: (number) => request(`/api/chapters/${number}`),
  updateChapter: (number, text) => request(`/api/chapters/${number}`, put({ text })),
  critiques: () => request("/api/critiques"),
  critique: (chapterNumber) => request("/api/critiques", post({ chapter_number: chapterNumber })),
  renameProject: (title) => request("/api/project", patch({ title })),
  configFiles: (stackId) => request(`/api/config/files?stack_id=${encodeURIComponent(stackId)}`),
  configFile: (stackId, path) =>
    request(`/api/config/file?stack_id=${encodeURIComponent(stackId)}&path=${encodeURIComponent(path)}`),
  saveConfig: (stackId, path, content) =>
    request("/api/config/file", put({ stack_id: stackId, path, content })),
  aiStatus: () => request("/api/ai/status"),
  tuning: () => request("/api/tuning"),
  defaultTuning: () => request("/api/tuning/default"),
  saveTuning: (data) => request("/api/tuning", put(data)),
  tuningLog: () => request("/api/tuning/log"),
  llmConfig: () => request("/api/llm/config"),
  saveLlmConfig: (data) => request("/api/llm/config", put(data)),
  testLlm: (data) => request("/api/llm/test", post(data)),
  assets: (params = {}) => {
    const query = new URLSearchParams(params).toString();
    return request(`/api/assets${query ? `?${query}` : ""}`);
  },
  generateAsset: (data) => request("/api/assets/generate", post(data)),
  illustrate: (number) => request(`/api/chapters/${number}/illustrate`, post({})),
  analyzeStyle: (sampleText) => request("/api/ai/analyze-style", post({ sample_text: sampleText })),
  generateConfig: (description) => request("/api/ai/generate-config", post({ description })),
  writeGeneratedStack: (data) => request("/api/ai/write-config", post(data)),
  exportUrl: (format = "md") => `/api/export?format=${encodeURIComponent(format)}`,
};

export function connect(onEvent, onStatus) {
  let socket = null;
  let closed = false;
  let retry = 0;

  const open = () => {
    const protocol = location.protocol === "https:" ? "wss" : "ws";
    socket = new WebSocket(`${protocol}://${location.host}/ws`);
    socket.addEventListener("open", () => {
      retry = 0;
      onStatus?.(true);
    });
    socket.addEventListener("message", (event) => {
      try {
        onEvent?.(JSON.parse(event.data));
      } catch {
        // 忽略解析失败的事件，等待下一条完整消息。
      }
    });
    socket.addEventListener("close", () => {
      onStatus?.(false);
      if (closed) return;
      retry += 1;
      setTimeout(open, Math.min(5000, 500 * retry));
    });
    socket.addEventListener("error", () => socket?.close());
  };

  open();
  return () => {
    closed = true;
    socket?.close();
  };
}
