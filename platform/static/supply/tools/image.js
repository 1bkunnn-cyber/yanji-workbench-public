/* V0.4 Image preview & annotation tool wrapping AnnotationCanvas cleanly. */
(function () {
  'use strict';
  const Y = window.YanjiSupply = window.YanjiSupply || {};
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  const tool = {
    key: 'image',
    canOpen(ctx) {
      return Boolean(ctx?.capabilities?.can_preview_image || (ctx?.detail?.pages?.length && ctx?.forceImage));
    },
    async mount(host, ctx, { onSelect, signal, onGeometrySaved }) {
      const pages = ctx.detail?.pages || [];
      let curPageId = ctx.pageId || pages[0]?.id || '';
      let regions = structuredClone(ctx.detail?.annotation?.regions || []);
      let relations = structuredClone(ctx.detail?.annotation?.relations || []);
      let revision = ctx.detail?.annotation?.revision ?? 0;
      let canvas = null;
      let disposed = false;
      let savedGeometry = JSON.stringify({ regions, relations });
      let saveQueue = Promise.resolve();

      function emitSelection(regionId) {
        canvasHost.dataset.selectedRegion = regionId || '';
        const reg = regions.find(r => r.id === regionId && r.page_id === curPageId);
        onSelect?.(reg ? {
          locator_kind: 'region',
          locator: { page_id: reg.page_id, region_id: reg.id, geometry: Object.fromEntries(['x', 'y', 'width', 'height', 'type', 'points'].filter(k => k in reg).map(k => [k, reg[k]])) },
          quote: reg.label || '圈画区域', extraction_method: 'manual_region',
        } : null);
      }

      function persistGeometry() {
        const pending = saveQueue.catch(() => {}).then(async () => {
          const snapshot = structuredClone({ regions, relations });
          const serialized = JSON.stringify(snapshot);
          if (serialized === savedGeometry) return;
          const res = await Y.api.saveGeometry(ctx.asset.id, { revision, ...snapshot });
          revision = res.annotation.revision;
          savedGeometry = serialized;
          if (ctx.detail) ctx.detail.annotation = res.annotation;
          if (!disposed && !signal?.aborted) updateGeometryStatus();
          if (!disposed && !signal?.aborted) await onGeometrySaved?.();
        });
        saveQueue = pending;
        return pending;
      }

      function updateGeometryStatus() {
        canvasHost.dataset.regionCount = String(regions.length);
        const status = host.querySelector('#v04GeometryStatus');
        if (status) status.textContent = JSON.stringify({ regions, relations }) === savedGeometry ? '几何已保存' : '几何未保存；保存专业记录时会一并保存';
      }

      const onAbort = () => { if (canvas) { canvas.destroy(); canvas = null; } };
      signal?.addEventListener('abort', onAbort, { once: true });

      host.innerHTML = `<div class="tools v04-img-tools">
        <button class="tool active" data-v04-tool="select">↖ 选择</button>
        <button class="tool" data-v04-tool="rect">□ 画框</button>
        <button class="tool" data-v04-tool="ellipse">◯ 椭圆</button>
        <button class="tool" data-v04-tool="polygon">⬠ 多边形</button>
        <button class="tool" data-v04-tool="pen">⌁ 自由线</button>
        <button class="tool" data-v04-tool="move">✥ 平移</button>
        <span class="tool-divider"></span>
        <button class="tool" data-v04-canvas="undo">↶</button>
        <button class="tool" data-v04-canvas="redo">↷</button>
        <button class="tool" data-v04-zoom="in">＋</button>
        <button class="tool" data-v04-zoom="out">－</button>
        <button class="tool" data-v04-canvas="fit">适应</button>
        <button class="tool" id="v04BindSelectedBtn" title="把选中区域绑定到当前右侧对象">绑定当前对象</button>
        <button class="tool" id="v04SaveGeomBtn">保存几何</button>
        <span id="v04GeometryStatus" class="muted" role="status">几何已保存</span>
        <select class="page-select" id="v04ImgPageSelect" aria-label="图像页码">${pages.map((p, i) => `<option value="${esc(p.id)}" ${p.id === curPageId ? 'selected' : ''}>${i + 1}. ${esc(p.label)}</option>`).join('')}</select>
      </div><div class="canvas-host" id="v04CanvasHost"></div>`;

      const pageObj = pages.find(p => p.id === curPageId) || pages[0];
      const canvasHost = host.querySelector('#v04CanvasHost');
      canvasHost.tabIndex = 0;
      canvasHost.setAttribute('aria-label', '图像圈画画布；Escape取消，Enter闭合，Ctrl+Z撤销');
      if (pageObj && typeof AnnotationCanvas !== 'undefined') {
        canvas = new AnnotationCanvas(
          canvasHost,
          nextPageRegions => {
            regions = [...regions.filter(r => r.page_id !== curPageId), ...nextPageRegions];
            updateGeometryStatus();
            emitSelection(canvas?.selected);
          },
          () => (ctx.objects || []).find(o => o.id === ctx.activeObjectId)?.name || '设计局部',
          emitSelection
        );
        await canvas.load(pageObj, regions.filter(r => r.page_id === pageObj.id), relations, ctx.detail?.comments || []);
        canvasHost.dataset.ready = '1';
        updateGeometryStatus();
      }
      if (signal?.aborted || disposed) { onAbort(); return { locate: async () => {}, dispose: () => {} }; }

      const onClick = async e => {
        const t = e.target.closest('[data-v04-tool]');
        if (t && canvas) {
          canvas.setTool(t.dataset.v04Tool);
          host.querySelectorAll('[data-v04-tool]').forEach(b => b.classList.toggle('active', b === t));
          return;
        }
        const c = e.target.closest('[data-v04-canvas]');
        if (c && canvas) { canvas[c.dataset.v04Canvas]?.(); return; }
        const z = e.target.closest('[data-v04-zoom]');
        if (z && canvas) { canvas.zoom(z.dataset.v04Zoom === 'in' ? 1.2 : 1 / 1.2); return; }
        if (e.target.id === 'v04SaveGeomBtn') {
          try {
            await persistGeometry();
            toast('画框几何已保存');
          } catch (err) { toast(err.message, true); }
        }
        if (e.target.id === 'v04BindSelectedBtn') {
          if (!ctx.activeObjectId) return toast('请先在右侧选择一个对象', true);
          if (!canvas?.selected) return toast('请先选中一个圈画区域', true);
          try {
            // Ensure geometry is persisted first before bind-region
            await persistGeometry();
            if (disposed || signal?.aborted) return;
            const bound = await Y.api.bindRegion(ctx.asset.id, { object_id: ctx.activeObjectId, region_id: canvas.selected, annotation_revision: revision });
            revision = bound.annotation.revision;
            regions = bound.annotation.regions;
            savedGeometry = JSON.stringify({ regions, relations });
            if (ctx.detail) ctx.detail.annotation = bound.annotation;
            if (disposed || signal?.aborted) return;
            updateGeometryStatus();
            emitSelection(canvas.selected);
            await onGeometrySaved?.();
            toast('已原子绑定区域到当前对象');
          } catch (err) { toast(err.message, true); }
        }
      };

      const onChange = async e => {
        if (e.target.id === 'v04ImgPageSelect' && canvas) {
          canvas.select(null);
          curPageId = e.target.value;
          const nextPg = pages.find(p => p.id === curPageId);
          if (nextPg) await canvas.load(nextPg, regions.filter(r => r.page_id === nextPg.id), relations, ctx.detail?.comments || []);
        }
      };

      const onPointerDown = () => canvasHost.focus({ preventScroll: true });
      const onKeyDown = e => {
        if (!canvas || disposed || !canvasHost.contains(e.target)) return;
        const key = e.key.toLowerCase();
        const ctrl = e.ctrlKey || e.metaKey;
        if (ctrl && key === 'z') canvas[e.shiftKey ? 'redo' : 'undo']();
        else if (ctrl && key === 'y') canvas.redo();
        else if (key === 'escape') canvas.cancelDrawing();
        else if (key === 'enter') canvas.finishPolygon();
        else if (key === 'delete' || key === 'backspace') canvas.removeSelected();
        else return;
        e.preventDefault();
        e.stopPropagation();
      };

      host.addEventListener('click', onClick);
      host.addEventListener('change', onChange);
      canvasHost.addEventListener('pointerdown', onPointerDown);
      canvasHost.addEventListener('keydown', onKeyDown);

      return {
        async prepareSelection(selection) {
          if (selection?.locator_kind !== 'region') return selection;
          const reg = regions.find(r => r.id === selection.locator?.region_id && r.page_id === selection.locator?.page_id);
          if (!reg) throw new Error('此区域已撤销或不存在，请重新选择依据');
          await persistGeometry();
          return { ...selection, locator: { ...selection.locator, geometry: Object.fromEntries(['x', 'y', 'width', 'height', 'type', 'points'].filter(k => k in reg).map(k => [k, reg[k]])) } };
        },
        async locate(locator) {
          if (locator?.page_id && locator.page_id !== curPageId && canvas) {
            curPageId = locator.page_id;
            const sel = host.querySelector('#v04ImgPageSelect');
            if (sel) sel.value = curPageId;
            const pg = pages.find(p => p.id === curPageId);
            if (pg) await canvas.load(pg, regions.filter(r => r.page_id === pg.id), relations, ctx.detail?.comments || []);
          }
          if (locator?.region_id && canvas) {
            canvas.select(locator.region_id);
            if (!canvas.selected) toast('历史依据对应的区域已不存在，请核对记录并重新定位', true);
          }
        },
        dispose() {
          disposed = true;
          signal?.removeEventListener('abort', onAbort);
          host.removeEventListener('click', onClick);
          host.removeEventListener('change', onChange);
          canvasHost.removeEventListener('pointerdown', onPointerDown);
          canvasHost.removeEventListener('keydown', onKeyDown);
          onAbort();
        },
      };
    },
  };

  Y.tools = Y.tools || {};
  Y.tools.image = tool;
})();
