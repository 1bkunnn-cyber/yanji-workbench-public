/* Long documents must scroll inside the reader without shrinking or clipping their pages. */
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');

(async () => {
  const base = require('./isolated_base.cjs')();
  const output = process.env.VERIFY_DIR || path.resolve(__dirname, '../data/document-scroll-check');
  await fs.mkdir(output, { recursive: true });
  const browser = await chromium.launch({ headless: true, executablePath: process.env.EDGE_PATH, ignoreDefaultArgs: ['--hide-scrollbars'] });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errors = [];
  const failedRequests = [];
  page.on('requestfailed', request => failedRequests.push({ url: request.url(), failure: request.failure() }));
  page.on('pageerror', error => errors.push(error.message));
  page.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
  try {
    await page.goto(base, { waitUntil: 'networkidle' });
    await page.locator('.package-card', { hasText: '海尔多门冰箱设计资料' }).click();
    await page.locator('#fileSearch').fill('设计报告.pdf');
    await page.locator('[data-open-asset]').first().click();
    const reader = page.locator('#v04DocStream');
    await page.waitForFunction(() => document.querySelectorAll('#v04DocStream [data-doc-page]').length === 22, null, { timeout: 45000 });
    await page.waitForFunction(() => document.querySelectorAll('#v04DocStream [data-doc-page] canvas').length === 22, null, { timeout: 45000 });
    await page.waitForFunction(() => document.querySelector('#annotationPane')?.dataset.assetId === S.detail?.asset.id);

    for (const size of [{ width: 1440, height: 900 }, { width: 1280, height: 820 }]) {
      await page.setViewportSize(size);
      const metrics = await reader.evaluate(el => {
        const panel = el.closest('.preview-pane');
        const box = el.getBoundingClientRect();
        return {
          height: el.clientHeight, contentHeight: el.scrollHeight,
          overflowY: getComputedStyle(el).overflowY,
          scrollbarWidth: el.offsetWidth - el.clientWidth,
          width: el.clientWidth, contentWidth: el.scrollWidth,
          overflowX: getComputedStyle(el).overflowX,
          pageWidth: el.querySelector('[data-doc-page]').clientWidth,
          canvasWidth: el.querySelector('[data-doc-page] canvas')?.getBoundingClientRect().width || 0,
          bottom: box.bottom, panelBottom: panel.getBoundingClientRect().bottom,
          firstPageHeight: el.querySelector('[data-doc-page]').getBoundingClientRect().height,
          textLayersAligned: [...el.querySelectorAll('[data-doc-page]')].every(card => {
            const textLayer = card.querySelector('.textLayer');
            const pageCanvas = card.querySelector('canvas');
            if (!textLayer || !pageCanvas) return false;
            const layer = textLayer.getBoundingClientRect();
            const canvas = pageCanvas.getBoundingClientRect();
            return Math.abs(layer.top - canvas.top) < 1 && Math.abs(layer.left - canvas.left) < 1;
          }),
        };
      });
      console.log(JSON.stringify({ viewport: size, metrics }));
      await page.screenshot({ path: path.join(output, `document-${size.width}.png`), fullPage: true });
      assert(metrics.height > 150, 'The reader needs a usable viewport');
      assert(metrics.contentHeight > metrics.height + 100, 'Long document pages must overflow vertically instead of being compressed');
      assert(['auto', 'scroll'].includes(metrics.overflowY), 'Reader needs its own vertical scrollbar');
      assert(metrics.scrollbarWidth > 0, 'A visible scrollbar gutter must be available beside the document');
      if (metrics.canvasWidth > metrics.width) {
        assert(metrics.pageWidth >= metrics.canvasWidth, 'The page card must not clip the PDF horizontally');
        assert(metrics.contentWidth > metrics.width && ['auto', 'scroll'].includes(metrics.overflowX), 'Wide pages must have horizontal scrolling');
        const horizontal = await reader.evaluate(el => { el.scrollLeft = el.scrollWidth; return el.scrollLeft; });
        assert(horizontal > 0, 'The right edge of a wide page must be reachable');
      }
      assert(metrics.bottom <= metrics.panelBottom + 1, 'Reader must stay inside the preview panel');
      assert(metrics.textLayersAligned, 'Selectable text must stay on its own PDF page instead of covering the reader');

      await reader.hover();
      await page.mouse.wheel(0, 650);
      await page.waitForFunction(() => document.querySelector('#v04DocStream').scrollTop > 100);
      await page.locator('#v04DocPageSelect').selectOption('22');
      await page.waitForFunction(() => {
        const el = document.querySelector('#v04DocStream');
        const last = el.querySelector('[data-doc-page="22"]').getBoundingClientRect();
        const box = el.getBoundingClientRect();
        return last.top < box.bottom && last.bottom > box.top;
      });
      await page.locator('#v04DocPageSelect').selectOption('1');
      await page.waitForFunction(() => document.querySelector('#v04DocStream').scrollTop < 30);
    }
    assert.deepEqual(errors, []);
    console.log('PASS: long PDF scrolls by wheel and page navigation inside the reader at both viewports');
  } catch (error) {
    const diagnostic = await page.evaluate(() => ({ asset: S.detail?.asset?.filename, pages: S.detail?.pages?.length, hasPdf: S.detail?.has_pdf, cards: document.querySelectorAll('#v04DocStream [data-doc-page]').length, canvases: document.querySelectorAll('#v04DocStream canvas').length, toast: document.querySelector('#toast')?.textContent, reader: document.querySelector('#v04DocStream')?.innerText.slice(0, 1200) }));
    console.error(JSON.stringify({ diagnostic, errors, failedRequests }));
    await fs.writeFile(path.join(output, 'document-failure.html'), await page.content());
    await page.screenshot({ path: path.join(output, 'document-failure.png'), fullPage: true });
    throw error;
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
