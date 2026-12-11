'use strict';
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const { toLabelU, fromLabelU } = require('../scripts/labelu_adapter.cjs');
(async () => {
  const root = process.env.OSS_PROTOTYPE_DIR; assert(root);
  const browser = await chromium.launch({ headless: true, executablePath: process.env.EDGE_PATH });
  const page = await browser.newPage({ viewport: { width: 1000, height: 800 } });
  try {
    await page.setContent('<div id="canvas" style="width:800px;height:600px"></div>');
    await page.addScriptTag({ path: path.join(root, 'index.umd.js') });
    const original = [
      { id: 'old-rect', page_id: 'old-page', object_id: 'old-object', type: 'rect', x: .1, y: .2, width: .3, height: .4, fields: { unit: 'mm', raw: '0' }, label: '旧部件' },
      { id: 'old-polygon', page_id: 'old-page', type: 'polygon', points: [.1,.1,.5,.1,.5,.5], evidence_id: 'old-evidence' },
    ];
    const snapshot = toLabelU(original, 800, 600);
    const result = await page.evaluate(async snapshot => {
      const cv = document.createElement('canvas'); cv.width = 800; cv.height = 600;
      cv.getContext('2d').fillRect(0, 0, 800, 600);
      window.annotator = new LabelUImage.Annotator({ container: document.querySelector('#canvas'), width: 800, height: 600, image: { url: cv.toDataURL(), rotate: 0 }, rect: {}, polygon: {} });
      await annotator.loadImage(cv.toDataURL());
      annotator.loadData('rect', snapshot.data.rect); annotator.loadData('polygon', snapshot.data.polygon);
      const exported = annotator.export();
      annotator.selectAnnotation('rect', 'old-rect'); annotator.switch('rect');
      return exported;
    }, snapshot);
    assert.deepEqual(fromLabelU(result.data, snapshot), original);
    assert.throws(() => toLabelU([{ type: 'ellipse' }], 800, 600), /Lossless/);
    await page.keyboard.press('Escape');
    await page.screenshot({ path: path.join(root, 'labelu-roundtrip.png') });
    await page.evaluate(() => annotator.destroy());
    const report = { version: '1.5.2', passed: true, roundtrip: ['rect', 'polygon'], unsupported: ['ellipse'], preserves: ['id', 'page_id', 'object_id', 'fields', 'evidence_id'], bundle_bytes: (await fs.stat(path.join(root, 'index.umd.js'))).size, decision: 'retain Konva; ellipse fails compatibility gate; no measured task-time benefit yet' };
    await fs.writeFile(path.join(root, 'labelu-report.json'), JSON.stringify(report, null, 2));
    console.log(JSON.stringify(report));
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
