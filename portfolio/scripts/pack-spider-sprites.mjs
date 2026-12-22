// Packs the 25 rendered 288x384 transparent Blender PNGs into crisp 4x Retina
// RGBA WebP assets for SpiderScrollbar:
//   - src/assets/spider/spider-down.webp  (144x192)
//   - src/assets/spider/spider-crawl.webp (864x768, 6x4 grid of 24 seamless frames)
// Usage (from portfolio/): node scripts/pack-spider-sprites.mjs
import { chromium } from 'playwright-core';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const portfolioDir = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const exportDir = path.resolve(portfolioDir, '..', 'blender', 'renders', 'export');
const outDir = path.join(portfolioDir, 'src', 'assets', 'spider');
fs.mkdirSync(outDir, { recursive: true });

const FRAME_W = 144;
const FRAME_H = 192;
const FRAMES = 24;
const COLS = 6;
const ROWS = 4;

const toDataUrl = (filePath) =>
  'data:image/png;base64,' + fs.readFileSync(filePath).toString('base64');

const downDataUrl = toDataUrl(path.join(exportDir, 'down.png'));
const crawlDataUrls = Array.from({ length: FRAMES }, (_, i) =>
  toDataUrl(path.join(exportDir, `crawl_${String(i + 1).padStart(2, '0')}.png`)),
);

const executablePath =
  process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe';

const browser = await chromium.launch({ executablePath });
const page = await browser.newPage();

const packed = await page.evaluate(
  async ({ downDataUrl, crawlDataUrls, FRAME_W, FRAME_H, FRAMES, COLS, ROWS }) => {
    const loadImg = async (src) => {
      const img = new Image();
      img.src = src;
      await img.decode();
      return img;
    };

    const downImg = await loadImg(downDataUrl);
    const downCanvas = document.createElement('canvas');
    downCanvas.width = FRAME_W;
    downCanvas.height = FRAME_H;
    const dCtx = downCanvas.getContext('2d');
    dCtx.imageSmoothingEnabled = true;
    dCtx.imageSmoothingQuality = 'high';
    dCtx.drawImage(downImg, 0, 0, FRAME_W, FRAME_H);
    const downWebp = downCanvas.toDataURL('image/webp', 0.92);

    const crawlCanvas = document.createElement('canvas');
    crawlCanvas.width = FRAME_W * COLS;
    crawlCanvas.height = FRAME_H * ROWS;
    const cCtx = crawlCanvas.getContext('2d');
    cCtx.imageSmoothingEnabled = true;
    cCtx.imageSmoothingQuality = 'high';

    for (let i = 0; i < FRAMES; i++) {
      const col = i % COLS;
      const row = Math.floor(i / COLS);
      const frameImg = await loadImg(crawlDataUrls[i]);
      cCtx.drawImage(frameImg, col * FRAME_W, row * FRAME_H, FRAME_W, FRAME_H);
    }
    const crawlWebp = crawlCanvas.toDataURL('image/webp', 0.90);

    const downAlpha = dCtx.getImageData(0, 0, 1, 1).data[3];
    return { downWebp, crawlWebp, downAlpha };
  },
  { downDataUrl, crawlDataUrls, FRAME_W, FRAME_H, FRAMES, COLS, ROWS },
);

const writeBase64 = (outPath, dataUrl) => {
  const buf = Buffer.from(dataUrl.split(',')[1], 'base64');
  fs.writeFileSync(outPath, buf);
  return buf.length;
};

const downBytes = writeBase64(path.join(outDir, 'spider-down.webp'), packed.downWebp);
const crawlBytes = writeBase64(path.join(outDir, 'spider-crawl.webp'), packed.crawlWebp);

console.log(`spider-down.webp:  ${(downBytes / 1024).toFixed(1)} KB (${FRAME_W}x${FRAME_H}, corner alpha=${packed.downAlpha})`);
console.log(`spider-crawl.webp: ${(crawlBytes / 1024).toFixed(1)} KB (${FRAME_W * COLS}x${FRAME_H * ROWS}, ${FRAMES} frames in ${COLS}x${ROWS})`);
await browser.close();
