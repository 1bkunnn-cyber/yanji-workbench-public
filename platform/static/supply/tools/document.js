/* V0.4 Document reading tool with page sync, honest OCR/text indicator, and reliable excerpt capture. */
(function () {
  'use strict';
  const Y = window.YanjiSupply = window.YanjiSupply || {};
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  const tool = {
    key: 'document',
    canOpen(ctx) {
      return Boolean(ctx?.capabilities?.can_read_document && !ctx?.forceImage);
    },
    async mount(host, ctx, { onSelect, signal }) {
      let disposed = false;
      let lastQuote = null;
      const pages = ctx.detail?.pages || [];
      const hasPdf = Boolean(ctx.capabilities?.has_pdf_stream && ctx.detail?.document_pdf_url && typeof pdfjsLib !== 'undefined');
      const isOcr = Boolean(ctx.capabilities?.has_ocr_text);
      const extractionMethod = hasPdf ? 'pdf_text' : (isOcr ? 'ocr' : (ctx.asset?.kind === '文本' ? 'plain_text' : 'extracted_text'));

      host.innerHTML = `<div class="doc-reader-bar">
        <span class="doc-badge">${hasPdf ? 'PDF连贯阅览 (可选中正文)' : (ctx.asset?.kind === '文本' ? '纯文本阅览' : '文档页图阅览')}</span>
        ${isOcr ? '<span class="v04-ocr-warn">含OCR识别文本，仅作摘录线索</span>' : ''}
        ${pages.length ? `<select id="v04DocPageSelect">${pages.map((p, i) => `<option value="${i + 1}">${i + 1}. ${esc(p.label)}</option>`).join('')}</select>` : ''}
        <div class="doc-bar-right">${pages.length ? `<button type="button" class="button small" id="v04EnterAnnotateBtn">✎ 圈画当前页</button>` : ''}</div>
      </div>
      <div id="v04ExcerptBar" class="excerpt-bar" hidden></div>
      <div id="v04DocStream" class="doc-reader-stream ${ctx.asset?.kind === '文本' ? 'text-preview' : ''}">${ctx.asset?.kind === '文本' ? `<pre class="text-preview" style="margin:0">${esc(ctx.asset?.text || '暂无文本')}</pre>` : (!hasPdf && pages.length ? pages.map((p, i) => `<article class="doc-page-card" data-doc-page="${i + 1}"><header><span>第 ${i + 1} 页 · ${esc(p.label)}</span></header><img src="${p.url}" alt="${esc(p.label)}" loading="lazy">${ctx.asset?.text ? '' : ''}</article>`).join('') + (ctx.asset?.text ? `<section class="doc-page-card"><header><span>提取正文对照（${isOcr ? 'OCR' : 'XML/文本'}）</span></header><pre class="text-preview" style="max-height:none">${esc(ctx.asset.text)}</pre></section>` : '') : `<div class="preview-placeholder"><p>${esc(ctx.asset?.processing_message || '正在加载文档...')}</p></div>`)}</div>`;

      const streamEl = host.querySelector('#v04DocStream');
      const barEl = host.querySelector('#v04ExcerptBar');

      if (hasPdf && streamEl) {
        pdfjsLib.GlobalWorkerOptions.workerSrc = '/static/vendor/pdfjs/pdf.worker.min.js';
        try {
          const doc = await pdfjsLib.getDocument(ctx.detail.document_pdf_url).promise;
          if (!disposed && !signal?.aborted) {
            streamEl.innerHTML = '';
            const count = Math.min(doc.numPages, 40);
            for (let n = 1; n <= count; n++) {
              if (disposed || signal?.aborted) break;
              const page = await doc.getPage(n);
              const vp = page.getViewport({ scale: 1.25 });
              const card = document.createElement('article');
              card.className = 'doc-page-card';
              card.dataset.docPage = String(n);
              card.innerHTML = `<header><span>第 ${n} 页 / 共 ${doc.numPages} 页</span></header><div class="pdf-page-stage pdf-page-box" style="--scale-factor:${vp.scale};width:${vp.width}px;height:${vp.height}px"><canvas width="${vp.width}" height="${vp.height}"></canvas><div class="textLayer" style="width:${vp.width}px;height:${vp.height}px"></div></div>`;
              streamEl.appendChild(card);
              const cctx = card.querySelector('canvas').getContext('2d');
              await page.render({ canvasContext: cctx, viewport: vp }).promise;
              if (disposed || signal?.aborted) break;
              const tc = await page.getTextContent();
              await pdfjsLib.renderTextLayer({ textContentSource: tc, container: card.querySelector('.textLayer'), viewport: vp, textDivs: [] }).promise;
            }
          }
        } catch (_err) {
          if (!disposed && !signal?.aborted && pages.length) {
            streamEl.innerHTML = pages.map((p, i) => `<article class="doc-page-card" data-doc-page="${i + 1}"><header><span>第 ${i + 1} 页</span></header><img src="${p.url}" loading="lazy"></article>`).join('');
          }
        }
      }

      const onMouseUp = e => {
        if (disposed || e.target.closest?.('#v04ExcerptBar')) return;
        const sel = window.getSelection();
        const txt = sel?.toString().trim();
        const anchor = sel?.anchorNode ? (sel.anchorNode.nodeType === 3 ? sel.anchorNode.parentElement : sel.anchorNode) : null;
        if (!txt || txt.length < 2 || !anchor?.closest?.('#v04DocStream')) { barEl.hidden = true; return; }
        const card = anchor.closest?.('[data-doc-page]');
        const pageNum = card ? Number(card.dataset.docPage) : 1;
        lastQuote = { quote: txt.slice(0, 600), page: pageNum, extraction_method: extractionMethod };
        barEl.hidden = false;
        barEl.innerHTML = `<span>已划选 ${txt.length} 字 (第${pageNum}页)：</span><button type="button" class="button small primary" data-doc-excerpt="select">带入当前记录定位</button>`;
      };

      const onClick = e => {
        if (e.target.closest?.('[data-doc-excerpt="select"]') && lastQuote) {
          onSelect?.({
            locator_kind: 'text',
            locator: { page_id: pages[lastQuote.page - 1]?.id || '', page: lastQuote.page },
            quote: lastQuote.quote,
            extraction_method: lastQuote.extraction_method,
          });
          barEl.hidden = true;
          window.getSelection?.()?.removeAllRanges?.();
          toast('已锁定文本定位与引文，可在右侧保存为专业记录');
          return;
        }
        if (e.target.id === 'v04EnterAnnotateBtn') {
          const pNum = Number(host.querySelector('#v04DocPageSelect')?.value || 1);
          const pid = pages[pNum - 1]?.id || pages[0]?.id;
          host.dispatchEvent(new CustomEvent('yanji:request-image-mode', { bubbles: true, detail: { pageId: pid } }));
        }
      };

      const onChange = e => {
        if (e.target.id === 'v04DocPageSelect') {
          const card = host.querySelector(`[data-doc-page="${e.target.value}"]`);
          card?.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
      };

      document.addEventListener('mouseup', onMouseUp);
      host.addEventListener('click', onClick);
      host.addEventListener('change', onChange);

      return {
        async locate(locator) {
          const pNum = locator?.page || (locator?.page_id ? pages.findIndex(p => p.id === locator.page_id) + 1 : 1);
          if (pNum > 0) {
            const sel = host.querySelector('#v04DocPageSelect');
            if (sel) sel.value = String(pNum);
            host.querySelector(`[data-doc-page="${pNum}"]`)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
          }
        },
        dispose() {
          disposed = true;
          document.removeEventListener('mouseup', onMouseUp);
          host.removeEventListener('click', onClick);
          host.removeEventListener('change', onChange);
        },
      };
    },
  };

  Y.tools = Y.tools || {};
  Y.tools.document = tool;
})();
