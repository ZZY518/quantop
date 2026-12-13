<template>
  <div class="inst-page">
    <canvas ref="canvasEl" width="1080" height="1920"></canvas>
    <p class="hint" v-if="!renderMode">机构动向视频（1080×1920），净买入 / 净卖出双榜。</p>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";

type Item = {
  symbol: string;
  name: string;
  net: number;
  pct: number;
  concept: string;
  ratio: number | null;
  streak: number | null;
};

const canvasEl = ref<HTMLCanvasElement | null>(null);
const renderMode = ref(false);

const LIGHT = {
  bgTop: "#f6f8fb",
  bgBottom: "#e9eef6",
  ink: "#101828",
  sub: "#667085",
  line: "#d5dce6",
  up: "#d92d20",
  down: "#067647",
  buy: "#b42318",
  sell: "#027a48",
};

const DARK = {
  bgTop: "#0a1420",
  bgBottom: "#05080e",
  ink: "#f2f5fa",
  sub: "#8b9ab2",
  line: "rgba(140, 170, 210, 0.16)",
  up: "#ff6b5e",
  down: "#3ddc97",
  buy: "#ff5a4d",
  sell: "#34d399",
  gold: "#e8c37a",
};

let buyItems: Item[] = [];
let sellItems: Item[] = [];
let asOf = "";
let seconds = 20;
let styleMode: "dark" | "light" | "focus" = "dark";

function parseQuery(): void {
  const params = new URLSearchParams(window.location.search);
  renderMode.value = params.get("render") === "1";
  asOf = params.get("as_of") || "";
  seconds = Math.max(6, Math.min(90, Number(params.get("video_seconds") || 20)));
  const styleParam = params.get("style") || "dark";
  styleMode = styleParam === "light" ? "light" : styleParam === "focus" ? "focus" : "dark";

  const parse = (raw: string): Item[] =>
    raw
      .split(";")
      .map((chunk) => chunk.split("|"))
      .filter((parts) => parts.length >= 3)
      .map((parts) => ({
        symbol: parts[0],
        name: decodeURIComponent(parts[1]),
        net: Number(parts[2]) || 0,
        pct: Number(parts[3] ?? 0) || 0,
        concept: parts[4] ? decodeURIComponent(parts[4]) : "",
        ratio: parts[5] ? Number(parts[5]) : null,
        streak: parts[6] ? Number(parts[6]) : null,
      }));

  buyItems = parse(params.get("buy") || "");
  sellItems = parse(params.get("sell") || "");
}

function roundRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number): void {
  const radius = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + radius, y);
  ctx.lineTo(x + w - radius, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + radius);
  ctx.lineTo(x + w, y + h - radius);
  ctx.quadraticCurveTo(x + w, y + h, x + w - radius, y + h);
  ctx.lineTo(x + radius, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - radius);
  ctx.lineTo(x, y + radius);
  ctx.quadraticCurveTo(x, y, x + radius, y);
  ctx.closePath();
}

function easeOut(t: number): number {
  return 1 - Math.pow(1 - Math.min(1, Math.max(0, t)), 3);
}

function drawLight(progress: number): void {
  const canvas = canvasEl.value;
  const ctx = canvas?.getContext("2d");
  if (!canvas || !ctx) return;

  const bg = ctx.createLinearGradient(0, 0, 0, 1920);
  bg.addColorStop(0, LIGHT.bgTop);
  bg.addColorStop(1, LIGHT.bgBottom);
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, 1080, 1920);

  const top = ctx.createLinearGradient(0, 0, 1080, 0);
  top.addColorStop(0, "rgba(180, 35, 24, 0.10)");
  top.addColorStop(1, "rgba(2, 122, 72, 0.10)");
  ctx.fillStyle = top;
  ctx.fillRect(0, 0, 1080, 320);

  ctx.globalAlpha = easeOut(progress / 0.08);
  ctx.fillStyle = LIGHT.ink;
  ctx.font = '800 84px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText("机构动向", 76, 200);
  ctx.fillStyle = LIGHT.sub;
  ctx.font = '500 32px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText(`龙虎榜机构专用席位${asOf ? ` · ${asOf}` : ""}`, 80, 258);
  ctx.globalAlpha = 1;

  const columnTop = 340;
  const colWidth = 460;
  const listTop = columnTop + 46;
  const available = 1700 - listTop;
  const maxRows = Math.max(1, Math.max(buyItems.length, sellItems.length));
  const rowHeight = Math.min(190, available / maxRows);

  const drawColumn = (items: Item[], x: number, title: string, accent: string) => {
    ctx.fillStyle = accent;
    ctx.font = '800 40px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText(`${title} TOP${items.length}`, x + 4, columnTop);
    ctx.fillStyle = LIGHT.line;
    ctx.fillRect(x + 4, columnTop + 18, colWidth - 8, 2);

    items.forEach((item, index) => {
      const appear = easeOut((progress - 0.12 - index * 0.09) / 0.07);
      if (appear <= 0) return;
      const offset = Math.max(0, (available - items.length * rowHeight) / 2);
      const rowTop = listTop + offset + index * rowHeight;

      ctx.save();
      ctx.globalAlpha = appear;
      ctx.translate((1 - appear) * 40, 0);
      ctx.fillStyle = "#ffffff";
      roundRect(ctx, x, rowTop, colWidth - 8, rowHeight - 16, 20);
      ctx.fill();
      ctx.strokeStyle = LIGHT.line;
      ctx.lineWidth = 1.5;
      ctx.stroke();
      ctx.fillStyle = accent;
      roundRect(ctx, x, rowTop, 8, rowHeight - 16, 4);
      ctx.fill();

      ctx.fillStyle = accent;
      ctx.font = '800 34px "Microsoft YaHei", Arial, sans-serif';
      ctx.fillText(String(index + 1), x + 26, rowTop + 56);
      ctx.fillStyle = LIGHT.ink;
      ctx.font = '700 40px "Microsoft YaHei", Arial, sans-serif';
      ctx.fillText(item.name, x + 62, rowTop + 56);

      if (item.concept) {
        const nameWidth = ctx.measureText(item.name).width;
        const chipX = x + 62 + nameWidth + 10;
        ctx.font = '600 20px "Microsoft YaHei", Arial, sans-serif';
        const chipWidth = ctx.measureText(item.concept).width + 18;
        if (chipX + chipWidth < x + colWidth - 150) {
          ctx.fillStyle = "rgba(180, 35, 24, 0.08)";
          roundRect(ctx, chipX, rowTop + 26, chipWidth, 26, 13);
          ctx.fill();
          ctx.fillStyle = accent;
          ctx.fillText(item.concept, chipX + 9, rowTop + 45);
        }
      }
      ctx.fillStyle = LIGHT.sub;
      ctx.font = '500 22px "Microsoft YaHei", Arial, sans-serif';
      ctx.fillText(item.symbol, x + 62, rowTop + 88);

      ctx.fillStyle = accent;
      ctx.font = '800 40px "Microsoft YaHei", Arial, sans-serif';
      ctx.textAlign = "right";
      ctx.fillText(`${item.net > 0 ? "+" : ""}${item.net.toFixed(2)}亿`, x + colWidth - 34, rowTop + 56);
      ctx.fillStyle = item.pct >= 0 ? LIGHT.up : LIGHT.down;
      ctx.font = '700 26px "Microsoft YaHei", Arial, sans-serif';
      ctx.fillText(`${item.pct >= 0 ? "+" : ""}${item.pct.toFixed(2)}%`, x + colWidth - 34, rowTop + 90);
      ctx.textAlign = "left";
      ctx.restore();
    });
  };

  drawColumn(buyItems, 60, "净买入", LIGHT.buy);
  drawColumn(sellItems, 560, "净卖出", LIGHT.sell);

  if (progress > 0.88) {
    ctx.globalAlpha = easeOut((progress - 0.88) / 0.08);
    ctx.fillStyle = LIGHT.sub;
    ctx.font = '500 26px "Microsoft YaHei", Arial, sans-serif';
    ctx.textAlign = "center";
    ctx.fillText("机构席位来自龙虎榜公开披露 · 历史数据不构成投资建议", 540, 1800);
    ctx.textAlign = "left";
    ctx.globalAlpha = 1;
  }
}

function drawDark(progress: number): void {
  const canvas = canvasEl.value;
  const ctx = canvas?.getContext("2d");
  if (!canvas || !ctx) return;

  // 背景
  const bg = ctx.createLinearGradient(0, 0, 0, 1920);
  bg.addColorStop(0, DARK.bgTop);
  bg.addColorStop(1, DARK.bgBottom);
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, 1080, 1920);

  const glow = ctx.createRadialGradient(280, 120, 40, 280, 120, 760);
  glow.addColorStop(0, "rgba(232, 195, 122, 0.16)");
  glow.addColorStop(1, "rgba(232, 195, 122, 0)");
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, 1080, 900);

  ctx.strokeStyle = "rgba(140, 175, 220, 0.05)";
  ctx.lineWidth = 1;
  for (let x = 60; x < 1080; x += 60) {
    ctx.beginPath();
    ctx.moveTo(x, 0);
    ctx.lineTo(x, 1920);
    ctx.stroke();
  }

  // 头部
  ctx.globalAlpha = easeOut(progress / 0.08);
  ctx.fillStyle = DARK.sub;
  ctx.font = '700 24px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText("I N S T I T U T I O N A L   F L O W", 76, 128);
  ctx.fillStyle = DARK.ink;
  ctx.font = '800 92px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText("机构动向", 74, 232);
  ctx.fillStyle = DARK.gold;
  ctx.fillRect(76, 262, 120, 4);
  ctx.fillStyle = DARK.sub;
  ctx.font = '500 30px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText(`龙虎榜机构专用席位${asOf ? ` · ${asOf}` : ""}`, 76, 320);

  // 右上角合计，补掉右半边的空
  const buySum = buyItems.reduce((sum, item) => sum + item.net, 0);
  const sellSum = sellItems.reduce((sum, item) => sum + item.net, 0);
  ctx.textAlign = "right";
  ctx.fillStyle = DARK.sub;
  ctx.font = '500 24px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText("合计买入", 1002, 176);
  ctx.fillStyle = DARK.buy;
  ctx.font = '800 40px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText(`+${buySum.toFixed(2)}亿`, 1002, 222);
  ctx.fillStyle = DARK.sub;
  ctx.font = '500 24px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText("合计卖出", 1002, 268);
  ctx.fillStyle = DARK.sell;
  ctx.font = '800 40px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText(`${sellSum.toFixed(2)}亿`, 1002, 314);
  ctx.textAlign = "left";
  ctx.globalAlpha = 1;

  const bodyTop = 380;
  const bodyBottom = 1730;
  const sectionHeaderH = 62;
  const sectionGap = 34;
  const rowsTotal = Math.max(1, buyItems.length + sellItems.length);
  const rowHeight = Math.max(84, Math.min(132, (bodyBottom - bodyTop - sectionHeaderH * 2 - sectionGap) / rowsTotal));
  const cardX = 64;
  const cardWidth = 952;
  const maxNet = Math.max(0.01, ...buyItems.map((i) => Math.abs(i.net)), ...sellItems.map((i) => Math.abs(i.net)));

  let cursor = bodyTop;
  let order = 0;
  const totalRows = buyItems.length + sellItems.length;

  const drawSection = (items: Item[], title: string, accent: string, sign: 1 | -1) => {
    const headAppear = easeOut((progress - 0.1 - (order / Math.max(1, totalRows)) * 0.7) / 0.05);
    ctx.globalAlpha = Math.max(0.15, headAppear);
    ctx.fillStyle = accent;
    ctx.font = '800 38px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText(title, cardX + 2, cursor + 40);
    ctx.fillStyle = DARK.sub;
    ctx.font = '600 26px "Microsoft YaHei", Arial, sans-serif';
    ctx.textAlign = "right";
    ctx.fillText(`${items.length} 只`, cardX + cardWidth, cursor + 38);
    ctx.textAlign = "left";
    ctx.fillStyle = DARK.line;
    ctx.fillRect(cardX, cursor + 52, cardWidth, 1.5);
    ctx.globalAlpha = 1;
    cursor += sectionHeaderH;

    items.forEach((item, index) => {
      const threshold = 0.1 + (order / Math.max(1, totalRows)) * 0.7;
      order += 1;
      const appear = easeOut((progress - threshold) / 0.06);
      if (appear <= 0) {
        cursor += rowHeight;
        return;
      }
      const rowTop = cursor;
      const centerY = rowTop + rowHeight / 2;
      const flash = Math.max(0, 1 - Math.max(0, progress - threshold) / 0.05);

      ctx.save();
      ctx.globalAlpha = appear;
      ctx.translate((1 - appear) * 48, 0);

      // 卡片
      ctx.fillStyle = "rgba(22, 34, 52, 0.78)";
      roundRect(ctx, cardX, rowTop, cardWidth, rowHeight - 14, 22);
      ctx.fill();
      ctx.strokeStyle = flash > 0 ? `rgba(255,255,255,${0.22 * flash})` : DARK.line;
      ctx.lineWidth = 1.6;
      ctx.stroke();

      // 左侧强度条
      const strength = Math.min(1, Math.abs(item.net) / maxNet);
      ctx.fillStyle = accent;
      ctx.globalAlpha = appear * 0.85;
      roundRect(ctx, cardX + 2, rowTop + 12, 6, (rowHeight - 14) * strength * 0.9, 3);
      ctx.fill();
      ctx.globalAlpha = appear;

      // 名次
      ctx.fillStyle = accent;
      ctx.font = '800 30px "Microsoft YaHei", Arial, sans-serif';
      ctx.fillText(String(index + 1).padStart(2, "0"), cardX + 30, centerY + 10);

      // 名称 / 代码
      const nameSize = rowHeight > 110 ? 44 : 38;
      ctx.fillStyle = DARK.ink;
      ctx.font = `800 ${nameSize}px "Microsoft YaHei", Arial, sans-serif`;
      ctx.fillText(item.name, cardX + 96, centerY + (rowHeight > 100 ? -4 : 10));

      // 名称后的概念标签
      if (item.concept) {
        const nameWidth = ctx.measureText(item.name).width;
        const chipX = cardX + 96 + nameWidth + 14;
        ctx.font = '600 22px "Microsoft YaHei", Arial, sans-serif';
        const chipWidth = ctx.measureText(item.concept).width + 22;
        if (chipX + chipWidth < cardX + cardWidth - 300) {
          ctx.fillStyle = "rgba(232, 195, 122, 0.14)";
          roundRect(ctx, chipX, centerY - (rowHeight > 100 ? 34 : 22), chipWidth, 30, 15);
          ctx.fill();
          ctx.strokeStyle = "rgba(232, 195, 122, 0.35)";
          ctx.lineWidth = 1;
          ctx.stroke();
          ctx.fillStyle = DARK.gold;
          ctx.fillText(item.concept, chipX + 11, centerY - (rowHeight > 100 ? 13 : 1));
        }
      }

      if (rowHeight > 96) {
        ctx.fillStyle = DARK.sub;
        ctx.font = '500 22px "Microsoft YaHei", Arial, sans-serif';
        ctx.fillText(item.symbol || "", cardX + 96, centerY + 26);
      }

      // 净额
      ctx.fillStyle = accent;
      ctx.font = `800 ${rowHeight > 110 ? 46 : 40}px "Microsoft YaHei", Arial, sans-serif`;
      ctx.textAlign = "right";
      ctx.fillText(`${sign > 0 ? "+" : ""}${item.net.toFixed(2)}亿`, cardX + cardWidth - 36, centerY + (rowHeight > 100 ? -6 : 8));

      // 涨幅
      ctx.fillStyle = item.pct >= 0 ? DARK.up : DARK.down;
      ctx.font = '700 24px "Microsoft YaHei", Arial, sans-serif';
      ctx.fillText(`收盘 ${item.pct >= 0 ? "+" : ""}${item.pct.toFixed(2)}%`, cardX + cardWidth - 36, centerY + 24);
      ctx.textAlign = "left";

      ctx.restore();
      cursor += rowHeight;
    });
  };

  drawSection(buyItems, "机构净买入", DARK.buy, 1);
  cursor += sectionGap;
  drawSection(sellItems, "机构净卖出", DARK.sell, -1);

  if (progress > 0.86) {
    ctx.globalAlpha = easeOut((progress - 0.86) / 0.08);
    ctx.fillStyle = DARK.sub;
    ctx.font = '500 24px "Microsoft YaHei", Arial, sans-serif';
    ctx.textAlign = "center";
    ctx.fillText("机构席位来自龙虎榜公开披露 · 历史数据不构成投资建议", 540, 1804);
    ctx.textAlign = "left";
    ctx.globalAlpha = 1;
  }
}


/** 抖音强化版：开头一个钩子，正文带「占成交比 / 连续上榜」，结尾给结论 */
function drawFocus(progress: number): void {
  const canvas = canvasEl.value;
  const ctx = canvas?.getContext("2d");
  if (!canvas || !ctx) return;

  const bg = ctx.createLinearGradient(0, 0, 0, 1920);
  bg.addColorStop(0, "#101827");
  bg.addColorStop(1, "#05080e");
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, 1080, 1920);

  const glow = ctx.createRadialGradient(540, 420, 40, 540, 420, 720);
  glow.addColorStop(0, "rgba(232, 195, 122, 0.14)");
  glow.addColorStop(1, "rgba(232, 195, 122, 0)");
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, 1080, 1200);

  const buySum = buyItems.reduce((sum, item) => sum + item.net, 0);
  const sellSum = sellItems.reduce((sum, item) => sum + item.net, 0);
  const topBuy = buyItems[0];

  // 开场钩子：0 ~ 14%
  const hookIn = easeOut(progress / 0.05);
  const hookOut = 1 - easeOut((progress - 0.11) / 0.04);
  const hookAlpha = Math.max(0, Math.min(hookIn, hookOut));
  if (hookAlpha > 0.01) {
    ctx.save();
    ctx.globalAlpha = hookAlpha;
    ctx.textAlign = "center";
    ctx.fillStyle = DARK.gold;
    ctx.font = '700 34px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText("机 构 今 日 净 买 入", 540, 620);

    ctx.fillStyle = DARK.buy;
    ctx.font = '800 150px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText(`${buySum.toFixed(2)}亿`, 540, 790);

    if (topBuy) {
      ctx.fillStyle = DARK.ink;
      ctx.font = '700 40px "Microsoft YaHei", Arial, sans-serif';
      ctx.fillText(`最大单只 ${topBuy.name} +${topBuy.net.toFixed(2)}亿`, 540, 880);
    }
    ctx.fillStyle = DARK.sub;
    ctx.font = '500 28px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText(`同时净卖出 ${Math.abs(sellSum).toFixed(2)}亿${asOf ? ` · ${asOf}` : ""}`, 540, 936);
    ctx.textAlign = "left";
    ctx.restore();
  }

  // 正文：14% 之后展开
  const bodyP = Math.min(1, Math.max(0, (progress - 0.12) / 0.72));
  const bodyAlpha = easeOut((progress - 0.12) / 0.05);
  const bodyTop = 210;
  const bodyBottom = 1660;
  const sectionHeaderH = 64;
  const gap = 30;
  const rowsTotal = Math.max(1, buyItems.length + sellItems.length);
  const rowHeight = Math.max(88, Math.min(136, (bodyBottom - bodyTop - sectionHeaderH * 2 - gap) / rowsTotal));
  const cardX = 64;
  const cardWidth = 952;
  const maxNet = Math.max(0.01, ...buyItems.map((i) => Math.abs(i.net)), ...sellItems.map((i) => Math.abs(i.net)));
  const totalRows = buyItems.length + sellItems.length;

  let cursor = bodyTop;
  let order = 0;

  const section = (items: Item[], title: string, accent: string) => {
    if (bodyAlpha <= 0.01) return;
    ctx.save();
    ctx.globalAlpha = bodyAlpha;
    ctx.fillStyle = accent;
    ctx.font = '800 36px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText(title, cardX + 2, cursor + 42);
    ctx.fillStyle = DARK.sub;
    ctx.font = '600 24px "Microsoft YaHei", Arial, sans-serif';
    ctx.textAlign = "right";
    ctx.fillText(`${items.length} 只`, cardX + cardWidth, cursor + 40);
    ctx.textAlign = "left";
    ctx.fillStyle = DARK.line;
    ctx.fillRect(cardX, cursor + 54, cardWidth, 1.5);
    ctx.restore();
    cursor += sectionHeaderH;

    items.forEach((item, index) => {
      const threshold = (order / Math.max(1, totalRows)) * 0.68;
      order += 1;
      const appear = easeOut((bodyP - threshold) / 0.07) * bodyAlpha;
      if (appear <= 0.01) {
        cursor += rowHeight;
        return;
      }
      const rowTop = cursor;
      const centerY = rowTop + rowHeight / 2;

      ctx.save();
      ctx.globalAlpha = appear;
      ctx.translate((1 - appear) * 40, 0);

      ctx.fillStyle = "rgba(22, 34, 52, 0.82)";
      roundRect(ctx, cardX, rowTop, cardWidth, rowHeight - 14, 20);
      ctx.fill();
      ctx.strokeStyle = DARK.line;
      ctx.lineWidth = 1.5;
      ctx.stroke();

      const strength = Math.min(1, Math.abs(item.net) / maxNet);
      ctx.fillStyle = accent;
      roundRect(ctx, cardX + 2, rowTop + 12, 6, (rowHeight - 14) * strength * 0.85, 3);
      ctx.fill();

      ctx.fillStyle = accent;
      ctx.font = '800 28px "Microsoft YaHei", Arial, sans-serif';
      ctx.fillText(String(index + 1).padStart(2, "0"), cardX + 28, centerY + 8);

      ctx.fillStyle = DARK.ink;
      ctx.font = '800 40px "Microsoft YaHei", Arial, sans-serif';
      ctx.fillText(item.name, cardX + 92, centerY - 6);

      // 概念标签
      if (item.concept) {
        const nameWidth = ctx.measureText(item.name).width;
        const chipX = cardX + 92 + nameWidth + 12;
        ctx.font = '600 21px "Microsoft YaHei", Arial, sans-serif';
        const chipWidth = ctx.measureText(item.concept).width + 20;
        if (chipX + chipWidth < cardX + cardWidth - 300) {
          ctx.fillStyle = "rgba(232, 195, 122, 0.14)";
          roundRect(ctx, chipX, centerY - 32, chipWidth, 28, 14);
          ctx.fill();
          ctx.fillStyle = DARK.gold;
          ctx.fillText(item.concept, chipX + 10, centerY - 12);
        }
      }

      // 占成交比 / 连续上榜
      const metaParts: string[] = [];
      if (item.ratio !== null) metaParts.push(`占成交 ${Math.abs(item.ratio).toFixed(1)}%`);
      if (item.streak && item.streak > 1) metaParts.push(`连续 ${item.streak} 天上榜`);
      if (metaParts.length) {
        ctx.fillStyle = DARK.sub;
        ctx.font = '500 23px "Microsoft YaHei", Arial, sans-serif';
        ctx.fillText(metaParts.join(" · "), cardX + 92, centerY + 28);
      }

      ctx.fillStyle = accent;
      ctx.font = '800 42px "Microsoft YaHei", Arial, sans-serif';
      ctx.textAlign = "right";
      ctx.fillText(`${item.net > 0 ? "+" : ""}${item.net.toFixed(2)}亿`, cardX + cardWidth - 34, centerY - 2);
      ctx.fillStyle = item.pct >= 0 ? DARK.up : DARK.down;
      ctx.font = '700 24px "Microsoft YaHei", Arial, sans-serif';
      ctx.fillText(`收盘 ${item.pct >= 0 ? "+" : ""}${item.pct.toFixed(2)}%`, cardX + cardWidth - 34, centerY + 28);
      ctx.textAlign = "left";

      ctx.restore();
      cursor += rowHeight;
    });
  };

  section(buyItems, "机构净买入", DARK.buy);
  cursor += gap;
  section(sellItems, "机构净卖出", DARK.sell);

  // 结论
  if (progress > 0.84) {
    ctx.globalAlpha = easeOut((progress - 0.84) / 0.06);
    ctx.textAlign = "center";
    ctx.fillStyle = DARK.gold;
    ctx.font = '700 34px "Microsoft YaHei", Arial, sans-serif';
    const verdict = buySum + sellSum >= 0 ? "机构合计净流入" : "机构合计净流出";
    ctx.fillText(`${verdict} ${Math.abs(buySum + sellSum).toFixed(2)} 亿`, 540, 1760);
    ctx.fillStyle = DARK.sub;
    ctx.font = '500 22px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText("龙虎榜机构专用席位 · 历史数据不构成投资建议", 540, 1812);
    ctx.textAlign = "left";
    ctx.globalAlpha = 1;
  }
}

function setupRenderer(): void {
  const canvas = canvasEl.value;
  if (!canvas) return;
  const paint = (progress: number) => {
    if (styleMode === "light") drawLight(progress);
    else if (styleMode === "focus") drawFocus(progress);
    else drawDark(progress);
  };
  paint(0);
  window.__renderVideoFrame = (frameIndex: number, totalFrames: number) => {
    const total = Math.max(1, totalFrames);
    paint(Math.min(1, Math.max(0, frameIndex / (total - 1))));
    return canvas.toDataURL("image/png");
  };
  window.__videoRendererReady = true;
}

declare global {
  interface Window {
    __renderVideoFrame?: (frameIndex: number, totalFrames: number) => string;
    __videoRendererReady?: boolean;
  }
}

onMounted(() => {
  parseQuery();
  setupRenderer();
  if (renderMode.value) document.body.style.margin = "0";
  void seconds;
});
</script>

<style scoped>
.inst-page {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  padding: 16px;
}

canvas {
  width: min(360px, 90vw);
  height: auto;
  border-radius: 16px;
  box-shadow: 0 12px 30px rgba(15, 23, 42, 0.2);
}

.hint {
  color: #64748b;
  font-size: 13px;
}
</style>
