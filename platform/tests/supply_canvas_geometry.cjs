'use strict';
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: process.env.EDGE_PATH });
  const page = await browser.newPage();
  try {
    await page.goto(require('./isolated_base.cjs')());
    const result = await page.evaluate(async () => {
      const host = document.createElement('div'); host.style.cssText = 'position:fixed;inset:0;width:800px;height:600px;z-index:9999'; document.body.append(host);
      const cv = document.createElement('canvas'); cv.width = 800; cv.height = 600;
      const png = cv.toDataURL();
      const initial = [
        { id:'rect-old', page_id:'one', type:'rect', x:.1,y:.1,width:.2,height:.2, object_id:'object-old', fields:{ raw:'0',unit:'mm' } },
        { id:'ellipse-old', page_id:'one', type:'ellipse', x:.5,y:.4,width:.2,height:.2 },
        { id:'polygon-old', page_id:'one', type:'polygon', points:[.1,.1,.4,.1,.4,.4] },
      ];
      const canvas = new AnnotationCanvas(host, () => {}, () => '测试');
      await canvas.load({ id:'one',url:png },initial);
      canvas.select('rect-old');
      let shape = canvas.group.findOne('#rect-old');
      shape.fire('transformstart'); shape.scaleX(1.5); shape.scaleY(2); shape.fire('transformend');
      const changed = structuredClone(canvas.regions);
      canvas.undo(); const undone = structuredClone(canvas.regions);
      canvas.redo(); const redone = structuredClone(canvas.regions);
      canvas.zoom(1.2); canvas.group.position({x:30,y:50});
      const afterView = structuredClone(canvas.regions);
      canvas.select('polygon-old');
      const handle = canvas.group.findOne('.vertexhandle');
      handle.fire('dragstart'); handle.x(.2*canvas.width); handle.y(.2*canvas.height); handle.fire('dragmove'); handle.fire('dragend');
      const polygon = structuredClone(canvas.regions.find(r=>r.id==='polygon-old'));
      await canvas.load({id:'two',url:png},[]);
      await canvas.load({id:'one',url:png},redone);
      const sources = canvas.group.find('.source').length;
      const restored = structuredClone(canvas.regions); canvas.destroy(); host.remove();
      return {initial,changed,undone,redone,afterView,polygon,sources,restored};
    });
    assert.deepEqual(result.undone,result.initial);
    assert.deepEqual(result.changed,result.redone);
    assert.deepEqual(result.afterView,result.redone);
    assert.deepEqual(result.restored,result.redone);
    assert.equal(result.changed[0].width,.3);
    assert.equal(result.changed[0].height,.4);
    assert.equal(result.polygon.points[0],.2);
    assert.equal(result.sources,1);
    console.log(JSON.stringify({ok:true,checks:['Transformer normalized geometry','undo redo and metadata preservation','zoom pan invariance','polygon vertex edit','page reload keeps one source image']}));
  } finally { await browser.close(); }
})().catch(error=>{console.error(error);process.exitCode=1;});
