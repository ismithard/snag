// Renders the Snag app icon (navy ground, kraft swing tag, white string) to every PNG size the PWA needs.
import { mkdirSync, writeFileSync } from "node:fs";
import sharp from "sharp";

const out = new URL("../public/icons/", import.meta.url);
mkdirSync(out, { recursive: true });

// 1024 artboard. `inset` shrinks the art for maskable icons (safe zone = inner 80%).
const icon = (inset = 1, transparent = false) => `
<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 1024 1024">
  ${transparent ? "" : '<rect width="1024" height="1024" fill="#1B2230"/>'}
  <g transform="translate(512 512) scale(${inset}) translate(-512 -512)">
    <path d="M300 170 C 330 300, 380 380, 452 430" fill="none" stroke="#F1F2EE" stroke-width="22" stroke-linecap="round"/>
    <g transform="rotate(32 452 430)">
      <mask id="m"><rect x="0" y="0" width="1024" height="1024" fill="#fff"/><circle cx="452" cy="430" r="34" fill="#000"/></mask>
      <path d="M492 300 H840 a28 28 0 0 1 28 28 V532 a28 28 0 0 1 -28 28 H492 L392 486 V374 Z"
            fill="#CDA765" mask="url(#m)"/>
      <path d="M560 400 H800 M560 460 H730" stroke="#4A3517" stroke-width="26" stroke-linecap="round" opacity="0.55"/>
    </g>
  </g>
</svg>`;

const badge = `
<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 1024 1024">
  <g transform="rotate(32 452 430)">
    <mask id="m"><rect width="1024" height="1024" fill="#fff"/><circle cx="452" cy="430" r="40" fill="#000"/></mask>
    <path d="M492 300 H840 a28 28 0 0 1 28 28 V532 a28 28 0 0 1 -28 28 H492 L392 486 V374 Z" fill="#fff" mask="url(#m)"/>
  </g>
</svg>`;

const jobs = [
  ["apple-touch-icon.png", 180, icon(1)],
  ["icon-192.png", 192, icon(1)],
  ["icon-512.png", 512, icon(1)],
  ["icon-maskable-512.png", 512, icon(0.78)],
  ["badge-96.png", 96, badge],
];
for (const [name, size, svg] of jobs) {
  const buf = await sharp(Buffer.from(svg)).resize(size, size).png().toBuffer();
  writeFileSync(new URL(name, out), buf);
  console.log("wrote", name);
}
writeFileSync(new URL("icon.svg", out), icon(1));
