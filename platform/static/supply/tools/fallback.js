/* V0.4 Fallback / media / archive tool: honest capability notice without fake precision. */
(function () {
  'use strict';
  const Y = window.YanjiSupply = window.YanjiSupply || {};
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  const tool = {
    key: 'fallback',
    canOpen() { return true; },
    async mount(host, ctx, { onSelect }) {
      const a = ctx.asset || {};
      const caps = ctx.capabilities || {};
      const srcUrl = `/api/assets/${a.id}/original`;
      let mediaHtml = '';
      if (caps.can_play_media && caps.media_type === 'audio') {
        mediaHtml = `<audio controls src="${srcUrl}" style="width:100%;max-width:480px;margin:12px 0"></audio><p class="muted">音频文件支持基础试听与文件级说明；当前版本不提供语音自动转写或毫秒级时段标注。</p>`;
      } else if (caps.can_play_media && caps.media_type === 'video') {
        mediaHtml = `<video controls src="${srcUrl}" style="width:100%;max-height:360px;margin:12px 0"></video><p class="muted">视频支持基础播放；关键帧截图可通过 Ctrl+V 粘贴补页后圈画。</p>`;
      }
      host.innerHTML = `<div class="preview-placeholder" style="padding:28px;text-align:left;max-width:680px;margin:auto">
        <div class="v04-cap-badge">${caps.can_play_media ? '媒体试听 + 归档' : '仅原件归档（暂不支持原生排版预览）'}</div>
        <h3 style="margin:10px 0 6px">${esc(a.filename)}</h3>
        <p class="muted">${esc(a.processing_message || '当前格式无原生局部定位视图；原件已完整哈希保留，可下载原件或粘贴截图补页。')}</p>
        ${mediaHtml}
        <div class="actions" style="margin-top:12px">
          <a class="button small" href="${srcUrl}" download>↓ 下载原件</a>
          <label class="button small" for="snapshotFileInput">＋ 上传截图补页</label>
          <button type="button" class="button small" id="v04CiteFileBtn">📎 引用整份文件为依据</button>
        </div>
      </div>`;

      const onClick = e => {
        if (e.target.id === 'v04CiteFileBtn') {
          onSelect?.({ locator_kind: 'file', locator: { asset_id: a.id, relative_path: a.relative_path }, quote: `整份文件：${a.filename}`, extraction_method: 'file_archive' });
          toast('已选中整份文件作为出处依据');
        }
      };
      host.addEventListener('click', onClick);
      return {
        async locate() {},
        dispose() { host.removeEventListener('click', onClick); },
      };
    },
  };

  Y.tools = Y.tools || {};
  Y.tools.fallback = tool;
})();
