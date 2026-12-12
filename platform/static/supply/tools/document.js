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
      let pdfTextReady = false;
      let pdfSession = null;
      let scale = 1.25;
      const adapter = Y.documentAdapter;
      const pages = ctx.detail?.pages || [];
      const hasPdf = Boolean(ctx.capabilities?.has_pdf_stream && ctx.detail?.document_pdf_url && typeof pdfjsLib !== 'undefined');
      const isOcr = Boolean(ctx.capabilities?.has_ocr_text);
      const extractionMethod = hasPdf ? 'pdf_text' : (isOcr ? 'ocr' : (ctx.asset?.kind === '文本' ? 'plain_text' : 'extracted_text'));

      host.innerHTML = `<div class="doc-reader-bar">
        <span class="doc-badge">${hasPdf ? 'PDF连贯阅览 (可选中正文)' : (ctx.asset?.kind === '文本' ? '纯文本阅览' : '文档页图阅览')}</span>
        ${isOcr ? '<span class="v04-ocr-warn">含OCR识别文本，仅作摘录线索</span>' : ''}
        ${pages.length ? `<select id="v04DocPageSelect" aria-label="文档页码">${pages.map((p, i) => `<option value="${i + 1}">${i + 1}. ${esc(p.label)}</option>`).join('')}</select>` : ''}
        <div class="doc-bar-right">${hasPdf ? '<button type="button" class="button small" data-doc-zoom="out" aria-label="缩小文档">－</button><span id="v04DocScale">125%</span><button type="button" class="button small" data-doc-zoom="in" aria-label="放大文档">＋</button>' : ''}${pages.length ? `<button type="button" class="button small" id="v04EnterAnnotateBtn">✎ 圈画当前页</button>` : ''}</div>
      </div>
      <div id="v04ExcerptBar" class="excerpt-bar" hidden></div>
      <div id="v04DocStream" class="doc-reader-stream ${ctx.asset?.kind === '文本' ? 'text-preview' : ''}">${ctx.asset?.kind === '文本' ? `<pre class="text-preview" style="margin:0">${esc(ctx.asset?.text || '暂无文本')}</pre>` : (!hasPdf && pages.length ? pages.map((p, i) => `<article class="doc-page-card" data-doc-page="${i + 1}"><header><span>第 ${i + 1} 页 · ${esc(p.label)}</span></header><img src="${p.url}" alt="${esc(p.label)}" loading="lazy">${ctx.asset?.text ? '' : ''}</article>`).join('') + (ctx.asset?.text ? `<section class="doc-page-card"><header><span>提取正文对照（${isOcr ? 'OCR' : 'XML/文本'}）</span></header><pre class="text-preview" style="max-height:none">${esc(ctx.asset.text)}</pre></section>` : '') : `<div class="preview-placeholder"><p>${esc(ctx.asset?.processing_message || '正在加载文档...')}</p></div>`)}</div>`;

      const streamEl = host.querySelector('#v04DocStream');
      const barEl = host.querySelector('#v04ExcerptBar');
      function reservePageImageSpace() {
        // Lazy images must reserve their real aspect ratio before a page jump.
        for (const image of streamEl.querySelectorAll('[data-doc-page] > img')) {
          const page = pages[Number(image.closest('[data-doc-page]').dataset.docPage) - 1];
          if (page?.width > 0 && page?.height > 0) {
            image.width = page.width;
            image.height = page.height;
          }
        }
      }
      reservePageImageSpace();
      function jumpToPage(number) {
        const card = streamEl.querySelector(`[data-doc-page="${number}"]`);
        if (!card) return;
        streamEl.scrollTop += card.getBoundingClientRect().top - streamEl.getBoundingClientRect().top;
      }

      if (hasPdf && streamEl) {
        pdfjsLib.GlobalWorkerOptions.workerSrc = '/static/vendor/pdfjs/pdf.worker.min.js';
        try {
          pdfSession = new adapter.PdfSession(pdfjsLib, ctx.detail.document_pdf_url, streamEl, signal);
          try {
            await pdfSession.render(scale);
          } catch (error) {
            // Retry only a failed initial transport, never a cancelled tool or a page render.
            if (disposed || signal?.aborted || error?.status || streamEl.querySelector('canvas') ||
                !/fetch|network|load failed/i.test(error?.message || '')) throw error;
            pdfSession.destroy();
            host.querySelector('.doc-badge').textContent = '正在重新读取原文…';
            await new Promise(resolve => setTimeout(resolve, 150));
            if (disposed || signal?.aborted) return;
            const retry = new URL(ctx.detail.document_pdf_url, location.href);
            retry.searchParams.set('retry', '1');
            pdfSession = new adapter.PdfSession(pdfjsLib, retry.href, streamEl, signal);
            await pdfSession.render(scale);
            host.querySelector('.doc-badge').textContent = 'PDF连贯阅览 (可选中正文)';
          }
          pdfTextReady = !disposed && !signal?.aborted;
          if (pdfTextReady && !streamEl.querySelector('.textLayer span')) host.querySelector('.doc-badge').textContent = 'PDF页图阅览（无原生正文）';
        } catch (_err) {
          if (!disposed && !signal?.aborted) {
            host.querySelector('.doc-badge').textContent = pages.length ? '文档页图阅览（PDF正文暂不可用）' : 'PDF暂不可读';
            barEl.hidden = false;
            barEl.innerHTML = '<span data-pdf-fallback>PDF正文加载失败；原件保留。页图可继续查看或圈画，不提供原文划选。</span>';
            streamEl.innerHTML = pages.length
              ? pages.map((p, i) => `<article class="doc-page-card" data-doc-page="${i + 1}"><header><span>第 ${i + 1} 页</span></header><img src="${p.url}" alt="${esc(p.label)}" loading="lazy"></article>`).join('')
              : '<p class="muted">可下载原件核对，或补充可读页图后继续整理。</p>';
            reservePageImageSpace();
          }
        }
      }

      const onMouseUp = e => {
        if (disposed || e.target.closest?.('#v04ExcerptBar')) return;
        const sel = window.getSelection();
        const txt = sel?.toString().trim();
        const anchor = sel?.anchorNode ? (sel.anchorNode.nodeType === 3 ? sel.anchorNode.parentElement : sel.anchorNode) : null;
        const focus = sel?.focusNode ? (sel.focusNode.nodeType === 3 ? sel.focusNode.parentElement : sel.focusNode) : null;
        if (hasPdf && !pdfTextReady) return;
        const anchorLayer = anchor?.closest?.('.textLayer');
        const focusLayer = focus?.closest?.('.textLayer');
        if (!txt || txt.length < 2 || !anchor?.closest?.('#v04DocStream') || !focus?.closest?.('#v04DocStream') || (hasPdf && (!anchorLayer || anchorLayer !== focusLayer))) {
          lastQuote = null;
          barEl.hidden = true;
          return;
        }
        const card = anchor.closest?.('[data-doc-page]');
        const pageNum = card ? Number(card.dataset.docPage) : 1;
        const textRoot = hasPdf ? anchorLayer : streamEl.querySelector('pre');
        let textAnchor = null;
        if (textRoot && sel.rangeCount) {
          const range = sel.getRangeAt(0);
          const prefix = range.cloneRange(); prefix.selectNodeContents(textRoot); prefix.setEnd(range.startContainer, range.startOffset);
          const start = prefix.toString().length;
          textAnchor = adapter.describe(textRoot.textContent, start, start + Math.min(range.toString().length, 600), ctx.asset?.sha256 || '');
        }
        lastQuote = { quote: txt.slice(0, 600), page: pageNum, textAnchor, extraction_method: extractionMethod };
        barEl.hidden = false;
        barEl.innerHTML = `<span>已划选 ${txt.length} 字 (第${pageNum}页)：</span><button type="button" class="button small primary" data-doc-excerpt="select">带入当前记录定位</button>`;
      };

      const onClick = async e => {
        const zoom = e.target.closest?.('[data-doc-zoom]');
        if (zoom && pdfSession && pdfTextReady) {
          const page = Number(host.querySelector('#v04DocPageSelect')?.value || 1);
          lastQuote = null; barEl.hidden = true; window.getSelection()?.removeAllRanges();
          pdfTextReady = false;
          host.querySelectorAll('[data-doc-zoom]').forEach(button => { button.disabled = true; });
          try {
            scale = Math.max(.5, Math.min(2, scale + (zoom.dataset.docZoom === 'in' ? .25 : -.25)));
            await pdfSession.render(scale);
            if (!disposed && !signal?.aborted) {
              host.querySelector('#v04DocScale').textContent = `${Math.round(scale * 100)}%`;
              pdfTextReady = true; jumpToPage(page);
            }
          } catch (_err) { if (!disposed && !signal?.aborted) toast('缩放失败，请重新打开原文核对', true); }
          finally { if (!disposed) host.querySelectorAll('[data-doc-zoom]').forEach(button => { button.disabled = false; }); }
          return;
        }
        if (e.target.closest?.('[data-doc-excerpt="select"]') && lastQuote) {
          onSelect?.({
            locator_kind: 'text',
            locator: { page_id: pages[lastQuote.page - 1]?.id || '', page: lastQuote.page, ...(lastQuote.textAnchor ? { text_anchor: lastQuote.textAnchor } : {}) },
            quote: lastQuote.quote,
            extraction_method: lastQuote.extraction_method,
          });
          barEl.hidden = true;
          lastQuote = null;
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
          lastQuote = null; barEl.hidden = true;
          jumpToPage(e.target.value);
        }
      };
      let scrollFrame = null;
      const onScroll = () => {
        if (scrollFrame !== null) return;
        scrollFrame = requestAnimationFrame(() => {
          scrollFrame = null;
          if (disposed || signal?.aborted) return;
          const top = streamEl.getBoundingClientRect().top + Math.min(80, streamEl.clientHeight / 4);
          const card = [...streamEl.querySelectorAll('[data-doc-page]')].find(card => {
            const rect = card.getBoundingClientRect(); return rect.top <= top && rect.bottom > top;
          });
          const select = host.querySelector('#v04DocPageSelect');
          if (card && select) select.value = card.dataset.docPage;
        });
      };

      document.addEventListener('mouseup', onMouseUp);
      streamEl.addEventListener('scroll', onScroll, { passive: true });
      host.addEventListener('click', onClick);
      host.addEventListener('change', onChange);

      return {
        async locate(locator) {
          const pNum = locator?.page || (locator?.page_id ? pages.findIndex(p => p.id === locator.page_id) + 1 : 1);
          if (pNum > 0) {
            const sel = host.querySelector('#v04DocPageSelect');
            if (sel) sel.value = String(pNum);
            jumpToPage(pNum);
            if (locator?.text_anchor) {
              const root = hasPdf ? streamEl.querySelector(`[data-doc-page="${pNum}"] .textLayer`) : streamEl.querySelector('pre');
              const match = root && adapter.resolve(root.textContent, locator.text_anchor, ctx.asset?.sha256 || '');
              const range = match && adapter.textRange(root, match.start, match.end);
              if (!range) {
                onSelect?.(null);
                toast('原文定位已失效或有歧义，请重新选择依据并核实', true);
              } else {
                const selection = window.getSelection(); selection.removeAllRanges(); selection.addRange(range);
              }
            }
          }
        },
        dispose() {
          disposed = true;
          pdfSession?.destroy();
          if (scrollFrame !== null) cancelAnimationFrame(scrollFrame);
          streamEl.removeEventListener('scroll', onScroll);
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
