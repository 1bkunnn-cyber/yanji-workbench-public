'use strict';
const { chromium } = require('playwright');
const assert = require('node:assert/strict');

(async () => {
  const base = require('./isolated_base.cjs')();
  const browser = await chromium.launch({ headless: true, executablePath: process.env.EDGE_PATH });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  try {
    await page.goto(base);
    await page.locator('[data-action="new-package"]').first().click();
    await page.locator('#packageForm [name="name"]').fill('合成三维集成回归');
    await page.locator('#packageForm button[type="submit"]').click();
    await page.locator('.workspace').waitFor();
    const upload = async (name, content) => {
      const response = page.waitForResponse(r => r.url().endsWith('/files') && r.request().method() === 'POST');
      await page.locator('#fileInput').setInputFiles({ name, mimeType: 'application/octet-stream', buffer: Buffer.from(content) });
      assert.equal((await response).status(), 201);
      await page.waitForFunction(name => !S.uploading && S.assets.some(a => a.filename === name && !['等待处理', '处理中'].includes(a.processing_status)), name);
      await page.locator('#fileSearch').fill(name);
      await page.locator('[data-open-asset]').first().click();
      await page.locator('#v04ModelStatus').waitFor();
    };
    const stl = 'solid sample\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex 10 0 0\nvertex 0 10 0\nendloop\nendfacet\nendsolid sample';
    await upload('triangle.stl', stl);
    await page.waitForFunction(() => document.querySelector('#v04ModelStatus')?.textContent.includes('模型已加载'));
    assert(await page.locator('#v04Snap3DBtn').isEnabled());
    const snapshot = page.waitForResponse(r => r.url().endsWith('/pages/snapshot') && r.request().method() === 'POST');
    await page.locator('#v04Snap3DBtn').click();
    const response = await snapshot;
    assert.equal(response.status(), 201);
    const saved = await response.json();
    assert.equal(saved.page.source_origin, '3d_snapshot');
    assert(saved.page.id);
    await page.locator('.v04-selection-banner').waitFor();
    assert(await page.locator('#v04Snap3DBtn').isEnabled());
    const formats = {
      'triangle.obj': 'v 0 0 0\nv 10 0 0\nv 0 10 0\nf 1 2 3\n',
      'triangle.off': 'OFF\n3 1 0\n0 0 0\n10 0 0\n0 10 0\n3 0 1 2\n',
      'triangle.ply': 'ply\nformat ascii 1.0\nelement vertex 3\nproperty float x\nproperty float y\nproperty float z\nelement face 1\nproperty list uchar int vertex_indices\nend_header\n0 0 0\n10 0 0\n0 10 0\n3 0 1 2\n',
    };
    for (const [name, content] of Object.entries(formats)) {
      await upload(name, content);
      await page.waitForFunction(() => document.querySelector('#v04ModelStatus')?.textContent.includes('模型已加载'));
      assert(await page.locator('#v04Snap3DBtn').isEnabled(), name);
    }
    await upload('broken.stl', 'not a valid model');
    await page.waitForFunction(() => document.querySelector('#v04ModelStatus')?.textContent.includes('模型加载失败'));
    assert(await page.locator('#v04Snap3DBtn').isDisabled());
    assert.match(await page.locator('#v04ModelStatus').innerText(), /上传截图补页/);
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({ ok: true, checks: ['STL/OBJ/OFF/PLY load callbacks', 'viewer screenshot persisted with source', 'invalid model fallback'] }));
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
