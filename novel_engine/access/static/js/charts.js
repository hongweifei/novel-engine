import { esc, scoreLabel } from "./utils.js";

export function intensityChart(container, { chapters = [], target = 50 } = {}) {
  if (!container) return;
  const width = 340;
  const height = 120;
  const padX = 14;
  const padY = 14;
  const plotWidth = width - padX * 2;
  const plotHeight = height - padY * 2;
  const x = (index) => padX + (chapters.length <= 1 ? plotWidth / 2 : (index / (chapters.length - 1)) * plotWidth);
  const y = (value) => padY + (1 - Math.max(0, Math.min(100, value)) / 100) * plotHeight;
  const points = chapters.map((chapter, index) => `${x(index)},${y(chapter.intensity)}`).join(" ");
  const area = `${padX},${height - padY} ${points} ${width - padX},${height - padY}`;
  container.innerHTML = `
    <svg class="pacing-svg" viewBox="0 0 ${width} ${height}" role="img" aria-label="章节强度曲线">
      <defs>
        <linearGradient id="intensity-fill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="var(--accent)" stop-opacity="0.28" />
          <stop offset="100%" stop-color="var(--accent)" stop-opacity="0" />
        </linearGradient>
      </defs>
      ${[0, 25, 50, 75, 100]
        .map((value) => `<line x1="${padX}" y1="${y(value)}" x2="${width - padX}" y2="${y(value)}" class="chart-grid" />`)
        .join("")}
      <line x1="${padX}" y1="${y(target)}" x2="${width - padX}" y2="${y(target)}" class="chart-target" />
      ${chapters.length ? `<polygon points="${area}" fill="url(#intensity-fill)" />` : ""}
      ${chapters.length ? `<polyline points="${points}" class="chart-line" />` : ""}
      ${chapters
        .map(
          (chapter, index) =>
            `<circle cx="${x(index)}" cy="${y(chapter.intensity)}" r="3.2" class="chart-actual-dot" data-title="第${chapter.number}章 · ${chapter.intensity}" />`,
        )
        .join("")}
      <text x="${padX}" y="${height - 2}" class="chart-label">第1章</text>
      <text x="${width - padX}" y="${height - 2}" text-anchor="end" class="chart-label">第${chapters.length || 1}章</text>
    </svg>
  `;
}

export function radarChart(container, scores = {}) {
  if (!container) return;
  const keys = ["tension", "coherence", "variety", "motivation"];
  const center = 92;
  const radius = 58;
  const angle = (index) => (Math.PI * 2 * index) / keys.length - Math.PI / 2;
  const point = (index, ratio) => {
    const value = Math.max(0, Math.min(1, ratio));
    return [center + Math.cos(angle(index)) * radius * value, center + Math.sin(angle(index)) * radius * value];
  };
  const ring = (ratio) =>
    keys
      .map((_, index) => point(index, ratio).map((value) => value.toFixed(1)).join(","))
      .join(" ");
  const values = keys.map((key) => Number(scores[key]?.value ?? scores[key] ?? 0));
  const shape = keys
    .map((_, index) => point(index, values[index] / 100).map((value) => value.toFixed(1)).join(","))
    .join(" ");
  const labels = keys
    .map((key, index) => {
      const [x, y] = point(index, 1.22);
      return `<text x="${x.toFixed(1)}" y="${y.toFixed(1)}" text-anchor="middle" class="radar-label">${esc(scoreLabel(key))}</text>`;
    })
    .join("");
  const dots = keys
    .map((_, index) => {
      const [x, y] = point(index, values[index] / 100);
      return `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="2.8" class="radar-dot" />`;
    })
    .join("");
  container.innerHTML = `
    <svg class="radar-svg" viewBox="0 0 184 184" role="img" aria-label="质量评估雷达图">
      ${[0.25, 0.5, 0.75, 1].map((ratio) => `<polygon points="${ring(ratio)}" class="radar-ring" />`).join("")}
      ${keys
        .map((_, index) => {
          const [x, y] = point(index, 1);
          return `<line x1="${center}" y1="${center}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}" class="radar-axis" />`;
        })
        .join("")}
      <polygon points="${shape}" class="radar-shape" />
      ${dots}
      ${labels}
    </svg>
  `;
}

export function scoreBars(container, scores = {}) {
  if (!container) return;
  container.innerHTML = Object.entries(scores)
    .map(([key, value]) => {
      const numeric = Number(value?.value ?? value ?? 0);
      return `
        <div class="score-row">
          <span>${esc(scoreLabel(key))}</span>
          <div class="score-track"><i style="width:${Math.max(0, Math.min(100, numeric))}%"></i></div>
          <b>${numeric}</b>
        </div>`;
    })
    .join("");
}
