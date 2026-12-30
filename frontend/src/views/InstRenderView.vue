<template>
  <div class="inst-page">
    <canvas ref="canvasEl" width="1080" height="1920"></canvas>
    <p class="hint" v-if="!renderMode">机构动向视频（1080×1920），净买入 / 净卖出双榜。</p>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { THEMES } from "@/lib/sectorFundVideo";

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
let styleMode: "dark" | "light" | "focus" = "light";

function parseQuery(): void {
  const params = new URLSearchParams(window.location.search);
  renderMode.value = params.get("render") === "1";
  asOf = params.get("as_of") || "";
  seconds = Math.max(6, Math.min(90, Number(params.get("video_seconds") || 10)));
  const styleParam = params.get("style") || "light";
  styleMode = styleParam === "focus" ? "focus" : styleParam === "dark" ? "dark" : "light";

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

function hexAlpha(hex: string, alpha: number): string {
  const value = parseInt(hex.replace("#", ""), 16);
  return `rgba(${(value >> 16) & 255}, ${(value >> 8) & 255}, ${value & 255}, ${alpha})`;
}

/**
 * 默认浅色版：保留机构动向原来的版式（左侧大标题 + 右侧买卖合计、上下两组纵向排行卡片），
 * 只参考板块资金视频的色调：蓝白渐变、深海蓝文字、红涨绿跌、白色面板与细网格。
 */
function drawLight(progress: number): void {
  const canvas = canvasEl.value;
  const ctx = canvas?.getContext("2d");
  if (!canvas || !ctx) return;

  const theme = THEMES.light;
  const font = '"Microsoft YaHei", "PingFang SC", "Helvetica Neue", Arial, sans-serif';
  const W = 1080;
  const H = 1920;
  const ink = theme.text;
  const sub = theme.muted;

  // 板块资金同款浅色底：蓝白渐变 + 顶部柔光 + 极淡网格 + 暗角
  const bg = ctx.createLinearGradient(0, 0, 0, H);
  bg.addColorStop(0, theme.bgTop);
  bg.addColorStop(0.55, theme.bgMid);
  bg.addColorStop(1, theme.bgBottom);
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, W, H);
  const glow = ctx.createRadialGradient(W * 0.5, -120, 60, W * 0.5, -120, 900);
  glow.addColorStop(0, "rgba(64,140,255,0.10)");
  glow.addColorStop(1, "rgba(64,140,255,0)");
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, W, 700);
  // 买入侧一抹极淡的暖光、卖出侧一抹青绿光，给浅色底增加空气感但不抢数据。
  const warmGlow = ctx.createRadialGradient(170, 440, 20, 170, 440, 560);
  warmGlow.addColorStop(0, "rgba(240,120,82,0.075)");
  warmGlow.addColorStop(1, "rgba(240,120,82,0)");
  ctx.fillStyle = warmGlow;
  ctx.fillRect(0, 0, 800, 1040);
  const coolGlow = ctx.createRadialGradient(930, 1190, 20, 930, 1190, 540);
  coolGlow.addColorStop(0, "rgba(36,155,132,0.065)");
  coolGlow.addColorStop(1, "rgba(36,155,132,0)");
  ctx.fillStyle = coolGlow;
  ctx.fillRect(360, 700, 720, 1000);
  ctx.save();
  ctx.strokeStyle = "rgba(20,33,61,0.04)";
  ctx.lineWidth = 1;
  for (let x = 0; x <= W; x += 60) {
    ctx.beginPath();
    ctx.moveTo(x, 0);
    ctx.lineTo(x, H);
    ctx.stroke();
  }
  for (let y = 0; y <= H; y += 60) {
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(W, y);
    ctx.stroke();
  }
  ctx.restore();
  const vignette = ctx.createRadialGradient(W / 2, H / 2, H * 0.35, W / 2, H / 2, H * 0.78);
  vignette.addColorStop(0, "rgba(0,0,0,0)");
  vignette.addColorStop(1, "rgba(15,23,42,0.10)");
  ctx.fillStyle = vignette;
  ctx.fillRect(0, 0, W, H);

  // 原版大标题：左标题 + 右侧合计买卖；仅在颜色上换成浅色调
  ctx.save();
  ctx.globalAlpha = easeOut(progress / 0.08);
  ctx.textAlign = "left";
  ctx.fillStyle = sub;
  ctx.font = `700 24px ${font}`;
  ctx.fillText("I N S T I T U T I O N A L   F L O W", 76, 128);
  ctx.fillStyle = ink;
  ctx.font = `800 92px ${font}`;
  ctx.fillText("机构动向", 74, 232);
  const underline = ctx.createLinearGradient(76, 0, 222, 0);
  underline.addColorStop(0, theme.inflow[0]);
  underline.addColorStop(1, theme.inflow[1]);
  ctx.save();
  ctx.shadowColor = hexAlpha(theme.inflow[0], 0.28);
  ctx.shadowBlur = 12;
  ctx.shadowOffsetY = 3;
  roundRect(ctx, 76, 262, 146, 5, 2.5);
  ctx.fillStyle = underline;
  ctx.fill();
  ctx.restore();
  ctx.fillStyle = sub;
  ctx.font = `500 30px ${font}`;
  ctx.fillText(`龙虎榜机构专用席位${asOf ? ` · ${asOf}` : ""}`, 76, 320);

  const buySum = buyItems.reduce((sum, item) => sum + item.net, 0);
  const sellSum = sellItems.reduce((sum, item) => sum + item.net, 0);
  const drawTotal = (y: number, label: string, value: string, accent: string) => {
    const x = 800;
    const w = 216;
    const h = 90;
    const fill = ctx.createLinearGradient(x, y, x + w, y);
    fill.addColorStop(0, hexAlpha(accent, 0.105));
    fill.addColorStop(0.55, "rgba(255,255,255,0.72)");
    fill.addColorStop(1, "rgba(255,255,255,0.36)");
    ctx.save();
    ctx.shadowColor = hexAlpha(accent, 0.12);
    ctx.shadowBlur = 22;
    ctx.shadowOffsetY = 8;
    roundRect(ctx, x, y, w, h, 22);
    ctx.fillStyle = fill;
    ctx.fill();
    ctx.restore();
    roundRect(ctx, x, y, w, h, 22);
    ctx.strokeStyle = hexAlpha(accent, 0.20);
    ctx.lineWidth = 1.5;
    ctx.stroke();
    ctx.fillStyle = accent;
    roundRect(ctx, x + 16, y + 25, 4, h - 50, 2);
    ctx.fill();
    ctx.textAlign = "right";
    ctx.fillStyle = sub;
    ctx.font = `600 23px ${font}`;
    ctx.fillText(label, x + w - 20, y + 31);
    ctx.fillStyle = accent;
    ctx.font = `800 39px ${font}`;
    ctx.fillText(value, x + w - 20, y + 75);
  };
  drawTotal(139, "合计买入", `${buySum >= 0 ? "+" : ""}${buySum.toFixed(2)}亿`, theme.inflow[0]);
  drawTotal(238, "合计卖出", `${sellSum >= 0 ? "+" : ""}${sellSum.toFixed(2)}亿`, theme.outflow[0]);
  ctx.textAlign = "left";
  ctx.restore();

  // 原版结构完全保留：上下两个分组，每只股票一张横向圆角卡片。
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
    const secondary = sign > 0 ? theme.inflow[1] : theme.outflow[1];
    const headAppear = easeOut((progress - 0.1 - (order / Math.max(1, totalRows)) * 0.7) / 0.05);
    ctx.globalAlpha = Math.max(0.15, headAppear);
    ctx.textAlign = "left";
    ctx.fillStyle = accent;
    ctx.font = `800 38px ${font}`;
    ctx.fillText(title, cardX + 2, cursor + 40);
    ctx.font = `700 23px ${font}`;
    const countText = `${items.length} 只`;
    const countWidth = ctx.measureText(countText).width + 30;
    roundRect(ctx, cardX + cardWidth - countWidth, cursor + 8, countWidth, 38, 19);
    ctx.fillStyle = hexAlpha(accent, 0.10);
    ctx.fill();
    ctx.fillStyle = accent;
    ctx.textAlign = "center";
    ctx.fillText(countText, cardX + cardWidth - countWidth / 2, cursor + 35);
    ctx.textAlign = "left";
    const divider = ctx.createLinearGradient(cardX, 0, cardX + cardWidth, 0);
    divider.addColorStop(0, hexAlpha(accent, 0.52));
    divider.addColorStop(0.28, hexAlpha(ink, 0.12));
    divider.addColorStop(1, hexAlpha(ink, 0.035));
    ctx.fillStyle = divider;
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

      // 精修卡片：极淡方向色渐变 + 同色系柔光阴影 + 顶部高光
      const cardHeight = rowHeight - 14;
      const cardGradient = ctx.createLinearGradient(cardX, rowTop, cardX + cardWidth, rowTop);
      if (sign > 0) {
        cardGradient.addColorStop(0, "rgba(255,246,241,0.98)");
        cardGradient.addColorStop(0.5, "rgba(255,255,255,0.96)");
        cardGradient.addColorStop(1, "rgba(255,255,255,0.88)");
      } else {
        cardGradient.addColorStop(0, "rgba(241,251,247,0.98)");
        cardGradient.addColorStop(0.5, "rgba(255,255,255,0.96)");
        cardGradient.addColorStop(1, "rgba(255,255,255,0.88)");
      }
      ctx.save();
      ctx.shadowColor = hexAlpha(accent, 0.14);
      ctx.shadowBlur = 25;
      ctx.shadowOffsetY = 8;
      roundRect(ctx, cardX, rowTop, cardWidth, cardHeight, 22);
      ctx.fillStyle = cardGradient;
      ctx.fill();
      ctx.restore();
      if (flash > 0) {
        roundRect(ctx, cardX, rowTop, cardWidth, cardHeight, 22);
        ctx.fillStyle = hexAlpha(accent, 0.12 * flash);
        ctx.fill();
      }
      ctx.save();
      roundRect(ctx, cardX, rowTop, cardWidth, cardHeight, 22);
      ctx.clip();
      const sheen = ctx.createLinearGradient(0, rowTop, 0, rowTop + cardHeight);
      sheen.addColorStop(0, "rgba(255,255,255,0.70)");
      sheen.addColorStop(0.42, "rgba(255,255,255,0)");
      ctx.fillStyle = sheen;
      ctx.fillRect(cardX, rowTop, cardWidth, cardHeight);
      ctx.restore();
      roundRect(ctx, cardX, rowTop, cardWidth, cardHeight, 22);
      ctx.strokeStyle = hexAlpha(accent, 0.20);
      ctx.lineWidth = 1.5;
      ctx.stroke();

      // 左侧强度条：底层极淡轨道 + 自下而上的红橙/绿青渐变光条
      const strength = Math.min(1, Math.abs(item.net) / maxNet);
      const barX = cardX + 15;
      const trackTop = rowTop + 20;
      const trackH = Math.max(8, cardHeight - 40);
      ctx.fillStyle = hexAlpha(accent, 0.10);
      roundRect(ctx, barX, trackTop, 6, trackH, 3);
      ctx.fill();
      const activeH = Math.max(8, trackH * Math.max(0.12, strength));
      const barGradient = ctx.createLinearGradient(0, trackTop + trackH - activeH, 0, trackTop + trackH);
      barGradient.addColorStop(0, accent);
      barGradient.addColorStop(1, secondary);
      ctx.save();
      ctx.shadowColor = hexAlpha(accent, 0.38);
      ctx.shadowBlur = 12;
      roundRect(ctx, barX, trackTop + trackH - activeH, 6, activeH, 3);
      ctx.fillStyle = barGradient;
      ctx.fill();
      ctx.restore();

      // 名次：浅色圆角名次牌，榜首略强化
      const rankSize = rowHeight > 110 ? 48 : 44;
      const rankX = cardX + 32;
      const rankY = centerY - rankSize / 2;
      ctx.save();
      if (index === 0) {
        ctx.shadowColor = hexAlpha(accent, 0.25);
        ctx.shadowBlur = 14;
        ctx.shadowOffsetY = 3;
      }
      roundRect(ctx, rankX, rankY, rankSize, rankSize, 14);
      ctx.fillStyle = hexAlpha(accent, index === 0 ? 0.17 : 0.085);
      ctx.fill();
      ctx.restore();
      roundRect(ctx, rankX, rankY, rankSize, rankSize, 14);
      ctx.strokeStyle = hexAlpha(accent, index === 0 ? 0.44 : 0.22);
      ctx.lineWidth = 1.2;
      ctx.stroke();
      ctx.fillStyle = accent;
      ctx.font = `800 ${rowHeight > 110 ? 24 : 22}px ${font}`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(String(index + 1).padStart(2, "0"), rankX + rankSize / 2, centerY + 0.5);
      ctx.textBaseline = "alphabetic";
      ctx.textAlign = "left";

      // 名称 / 代码
      const nameSize = rowHeight > 110 ? 44 : 38;
      ctx.fillStyle = ink;
      ctx.font = `800 ${nameSize}px ${font}`;
      ctx.fillText(item.name, cardX + 96, centerY + (rowHeight > 100 ? -4 : 10));

      // 概念标签：用板块资金的轻量色彩胶囊替代原来的金色
      if (item.concept) {
        const nameWidth = ctx.measureText(item.name).width;
        const chipX = cardX + 96 + nameWidth + 14;
        ctx.font = `600 22px ${font}`;
        const chipWidth = ctx.measureText(item.concept).width + 38;
        if (chipX + chipWidth < cardX + cardWidth - 300) {
          roundRect(ctx, chipX, centerY - (rowHeight > 100 ? 34 : 22), chipWidth, 30, 15);
          ctx.fillStyle = hexAlpha(accent, 0.085);
          ctx.fill();
          ctx.strokeStyle = hexAlpha(accent, 0.22);
          ctx.lineWidth = 1;
          ctx.stroke();
          ctx.beginPath();
          ctx.arc(chipX + 15, centerY - (rowHeight > 100 ? 19 : 7), 3, 0, Math.PI * 2);
          ctx.fillStyle = accent;
          ctx.fill();
          ctx.fillText(item.concept, chipX + 25, centerY - (rowHeight > 100 ? 13 : 1));
        }
      }

      if (rowHeight > 96) {
        ctx.fillStyle = sub;
        ctx.font = `500 22px ${font}`;
        ctx.fillText(item.symbol || "", cardX + 96, centerY + 26);
      }

      // 净额
      const amountGradient = ctx.createLinearGradient(cardX + cardWidth - 300, 0, cardX + cardWidth - 36, 0);
      amountGradient.addColorStop(0, accent);
      amountGradient.addColorStop(1, sign > 0 ? "#a82419" : "#006f52");
      ctx.fillStyle = amountGradient;
      ctx.font = `800 ${rowHeight > 110 ? 46 : 40}px ${font}`;
      ctx.textAlign = "right";
      ctx.fillText(`${sign > 0 ? "+" : ""}${item.net.toFixed(2)}亿`, cardX + cardWidth - 36, centerY + (rowHeight > 100 ? -6 : 8));

      // 涨幅：红涨绿跌，与板块资金浅色主题一致
      ctx.fillStyle = item.pct >= 0 ? theme.inflow[0] : theme.outflow[0];
      ctx.font = `700 24px ${font}`;
      ctx.fillText(`收盘 ${item.pct >= 0 ? "+" : ""}${item.pct.toFixed(2)}%`, cardX + cardWidth - 36, centerY + 24);
      ctx.textAlign = "left";
      ctx.restore();
      cursor += rowHeight;
    });
  };

  drawSection(buyItems, "机构净买入", theme.inflow[0], 1);
  cursor += sectionGap;
  drawSection(sellItems, "机构净卖出", theme.outflow[0], -1);

  if (progress > 0.86) {
    ctx.globalAlpha = easeOut((progress - 0.86) / 0.08);
    ctx.fillStyle = sub;
    ctx.font = `500 24px ${font}`;
    ctx.textAlign = "center";
    ctx.fillText("机构席位来自龙虎榜公开披露 · 历史数据不构成投资建议", 540, 1804);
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
