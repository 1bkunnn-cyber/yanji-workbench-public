/* V0.4 3D & Blender structure tool: searchable full object/material inventory + snapshot capture. */
(function () {
  'use strict';
  const Y = window.YanjiSupply = window.YanjiSupply || {};
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  const tool = {
    key: 'model',
    canOpen(ctx) {
      return Boolean(ctx?.capabilities?.can_web_3d || ctx?.capabilities?.has_model_structure || ctx?.asset?.kind === '模型');
    },
    async mount(host, ctx, { onSelect, signal }) {
      let disposed = false;
      let viewer = null;
      let modelReady = false;
      let snapshotPending = false;
      let q = '';
      let selectedMember = '';
      const meta = ctx.detail?.model_meta || {};
      const objs = meta.objects || [];
      const mats = meta.materials || [];

      const render = () => {
        if (disposed || signal?.aborted) return;
        if (viewer) { try { viewer.Destroy(); } catch (_err) {} viewer = null; }
        modelReady = false;
        const ql = q.trim().toLowerCase();
        const fObjs = ql ? objs.filter(o => o.toLowerCase().includes(ql)) : objs;
        const fMats = ql ? mats.filter(m => m.toLowerCase().includes(ql)) : mats;

        host.innerHTML = `<div class="model-panel" style="padding:12px">
          <div class="model-head"><div><strong>三维工程模型 · ${esc((meta.format || 'CAD/3D').toUpperCase())}</strong><small>${meta.version ? 'Blender ' + esc(meta.version) : ''} · 对象 ${meta.mesh_object_count ?? objs.length} 个 · 材质 ${mats.length} 种</small></div>
            <div class="model-actions">${meta.web_3d ? '<button class="button small primary" id="v04Snap3DBtn">📷 拍当前视角为可圈画页</button>' : ''}<label class="button small" for="snapshotFileInput">＋ 上传截图补页</label></div>
          </div>
          <p class="v04-model-disclaimer">提示：此处“材质命名”为三维软件内部渲染槽名称，不直接等同于量产材料牌号结论，请结合BOM表核实。</p>
          ${meta.web_3d ? '<p id="v04ModelStatus" role="status">正在加载模型；加载完成后可拍摄当前视角。</p>' : ''}
          ${meta.web_3d ? '<div class="viewer3d-host" id="v04Viewer3DHost" style="height:340px"></div>' : `<div class="v04-model-search-bar"><input id="v04ModelSearch" class="search-input" placeholder="搜索模型内全部对象或材质名称…" value="${esc(q)}"><small class="muted">匹配 ${fObjs.length} 个对象 / ${fMats.length} 个材质</small></div>
            <div class="model-lists"><div><b>全部对象 (${fObjs.length} / ${objs.length})</b><div class="chip-grid" style="max-height:280px;overflow:auto">${fObjs.map(o => `<button type="button" class="chip-btn" data-v04-model-pick="object:${esc(o)}">${esc(o)}</button>`).join('') || '<span class="muted">无匹配对象</span>'}</div></div>
            <div><b>渲染材质槽 (${fMats.length} / ${mats.length})</b><div class="chip-grid" style="max-height:280px;overflow:auto">${fMats.map(m => `<button type="button" class="chip-btn" data-v04-model-pick="material:${esc(m)}">${esc(m)}</button>`).join('') || '<span class="muted">无匹配材质</span>'}</div></div></div>`}
        </div>`;

        const snap = host.querySelector('#v04Snap3DBtn');
        if (snap) snap.disabled = true;
        const setStatus = (message, ready = false) => {
          if (disposed || signal?.aborted) return;
          modelReady = ready;
          host.querySelector('#v04ModelStatus').textContent = message;
          if (snap) snap.disabled = !ready;
        };
        if (meta.web_3d && meta.model_url && typeof OV !== 'undefined') {
          const vHost = host.querySelector('#v04Viewer3DHost');
          if (vHost) {
            try {
              viewer = new OV.EmbeddedViewer(vHost, {
                backgroundColor: new OV.RGBAColor(244, 246, 244, 255), defaultColor: new OV.RGBColor(180, 195, 190),
                onModelLoaded: () => setStatus('模型已加载；拖动旋转，滚轮缩放，右键拖动平移。', true),
                onModelLoadFailed: () => setStatus('模型加载失败；原件保留，可上传截图补页后继续整理。'),
              });
              viewer.LoadModelFromUrlList([meta.model_url]);
            } catch (_err) { setStatus('三维查看器不可用；原件保留，可上传截图补页。'); }
          }
        } else if (meta.web_3d) setStatus('三维查看器或模型地址不可用；可上传截图补页。');
      };

      render();

      function selectMember(kind, val) {
        selectedMember = `${kind}:${val}`;
        host.querySelectorAll('[data-v04-model-pick]').forEach(b => b.classList.toggle('active', b.dataset.v04ModelPick === selectedMember));
        onSelect?.({ locator_kind: 'model_view', locator: { model_format: meta.format || 'model', member_kind: kind, member_name: val }, quote: `模型${kind === 'object' ? '部件' : '材质槽'}：${val}`, extraction_method: 'model_metadata' });
      }

      const onInput = e => {
        if (e.target.id === 'v04ModelSearch') { q = e.target.value; render(); host.querySelector('#v04ModelSearch')?.focus(); }
      };
      const onClick = async e => {
        const pick = e.target.closest('[data-v04-model-pick]');
        if (pick) {
          const [kind, val] = pick.dataset.v04ModelPick.split(/:(.+)/);
          selectMember(kind, val);
          toast(`已引用模型${kind === 'object' ? '部件' : '材质槽'}「${val}」作为线索`);
        }
        if (e.target.id === 'v04Snap3DBtn') {
          if (!modelReady || snapshotPending || disposed || signal?.aborted) return;
          const cv = host.querySelector('#v04Viewer3DHost canvas');
          if (!cv) return toast('请等待三维画面加载完成后截图', true);
          const button = e.target;
          snapshotPending = true;
          button.disabled = true;
          try {
            const image = viewer.GetViewer().GetImageAsDataUrl(cv.width, cv.height, false);
            const res = await api(`assets/${ctx.asset.id}/pages/snapshot`, { method: 'POST', body: { image_data_url: image, label: '三维视角截图', source_origin: '3d_snapshot' } });
            if (disposed || signal?.aborted) return;
            if (ctx.detail) ctx.detail.pages = res.pages;
            onSelect?.({ locator_kind: 'model_view', locator: { page_id: res.page.id, source_origin: '3d_snapshot' }, quote: '三维视角截图页', extraction_method: '3d_snapshot' });
            toast('已拍摄当前三维视角为可圈画页');
          } catch (err) { if (!disposed) toast(err.message, true); }
          finally { snapshotPending = false; if (!disposed && !signal?.aborted) button.disabled = !modelReady; }
        }
      };

      host.addEventListener('input', onInput);
      host.addEventListener('click', onClick);

      return {
        async locate(locator) {
          const name = locator?.member_name;
          const kind = locator?.member_kind;
          if (!name) return;
          if (!(kind === 'object' ? objs : mats).includes(name)) return toast('原模型成员已不存在，请重新核对来源', true);
          q = name;
          render();
          selectMember(kind, name);
        },
        dispose() {
          disposed = true;
          host.removeEventListener('input', onInput);
          host.removeEventListener('click', onClick);
          if (viewer) { try { viewer.Destroy(); } catch (_err) {} viewer = null; }
        },
      };
    },
  };

  Y.tools = Y.tools || {};
  Y.tools.model = tool;
})();
