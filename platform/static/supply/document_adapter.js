/* PDF.js lifecycle and conservative quote anchors. No upstream source code copied.
 * Anchoring follows the position + exact quote + context approach documented by Hypothesis.
 */
(function (root) {
  'use strict';
  function describe(text, start, end, sha256 = '') {
    return { start, end, exact: text.slice(start, end), prefix: text.slice(Math.max(0, start - 32), start), suffix: text.slice(end, end + 32), sha256 };
  }
  function resolve(text, anchor, sha256 = '') {
    if (!anchor?.exact || (anchor.sha256 && anchor.sha256 !== sha256)) return null;
    const matches = start => text.slice(start, start + anchor.exact.length) === anchor.exact &&
      (!anchor.prefix || text.slice(Math.max(0, start - anchor.prefix.length), start) === anchor.prefix) &&
      (!anchor.suffix || text.slice(start + anchor.exact.length, start + anchor.exact.length + anchor.suffix.length) === anchor.suffix);
    // A stored position is valid only if the quote and context still agree.
    if (Number.isInteger(anchor.start) && anchor.start >= 0 && matches(anchor.start)) return { start: anchor.start, end: anchor.start + anchor.exact.length };
    const hits = [];
    for (let pos = text.indexOf(anchor.exact); pos >= 0; pos = text.indexOf(anchor.exact, pos + 1)) {
      if (matches(pos)) hits.push(pos);
      if (hits.length > 1) return null;
    }
    return hits.length === 1 ? { start: hits[0], end: hits[0] + anchor.exact.length } : null;
  }
  function textRange(element, start, end) {
    const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
    let offset = 0, node, first, last;
    while ((node = walker.nextNode())) {
      const next = offset + node.length;
      if (!first && start >= offset && start < next) first = [node, start - offset];
      if (end > offset && end <= next) { last = [node, end - offset]; break; }
      offset = next;
    }
    if (!first || !last) return null;
    const range = document.createRange(); range.setStart(...first); range.setEnd(...last); return range;
  }
  class PdfSession {
    constructor(lib, url, stream, signal) {
      this.lib = lib; this.stream = stream; this.closed = false; this.tasks = new Set(); this.textReads = new Set();
      // All documents are loopback files. Use one streaming response rather than
      // simultaneous full + range reads, which reproduced invalid HTTP framing
      // in the Windows browser acceptance run. The original bytes stay intact.
      this.loading = lib.getDocument({ url, disableRange: true });
      this.ready = this.loading.promise;
      this.abort = () => this.destroy(); this.signal = signal;
      signal?.addEventListener('abort', this.abort, { once: true });
    }
    async render(scale) {
      const doc = await this.ready;
      if (this.closed) return;
      this.stream.replaceChildren();
      for (let n = 1; n <= Math.min(doc.numPages, 40); n++) {
        if (this.closed) return;
        const page = await doc.getPage(n);
        if (this.closed) return;
        const vp = page.getViewport({ scale });
        const card = document.createElement('article'); card.className = 'doc-page-card'; card.dataset.docPage = String(n);
        card.innerHTML = `<header><span>第 ${n} 页 / 共 ${doc.numPages} 页</span></header><div class="pdf-page-stage pdf-page-box" style="--scale-factor:${vp.scale};width:${vp.width}px;height:${vp.height}px"><canvas width="${Math.ceil(vp.width)}" height="${Math.ceil(vp.height)}"></canvas><div class="textLayer" style="width:${vp.width}px;height:${vp.height}px"></div></div>`;
        this.stream.appendChild(card);
        const drawing = page.render({ canvasContext: card.querySelector('canvas').getContext('2d'), viewport: vp });
        this.tasks.add(drawing);
        try { await drawing.promise; } finally { this.tasks.delete(drawing); }
        if (this.closed) return;
        // PDF.js 3.x consumes a worker ReadableStream here. Terminating the worker
        // mid-read can leave its internal pump rejected outside the caller's promise.
        const read = page.getTextContent(); this.textReads.add(read);
        let content;
        try { content = await read; } finally { this.textReads.delete(read); }
        if (this.closed) return;
        const text = this.lib.renderTextLayer({ textContentSource: content, container: card.querySelector('.textLayer'), viewport: vp, textDivs: [] });
        this.tasks.add(text);
        try { await text.promise; } finally { this.tasks.delete(text); }
      }
    }
    destroy() {
      if (this.closed) return;
      this.closed = true;
      this.signal?.removeEventListener('abort', this.abort);
      for (const task of this.tasks) task.cancel?.();
      this.tasks.clear();
      // Let initialization settle before terminating the 3.x worker: otherwise
      // its asynchronous network failure handler can throw after termination.
      Promise.resolve(this.ready).catch(() => {}).then(() => Promise.allSettled([...this.textReads]))
        .then(() => this.loading.destroy()).catch(() => {});
    }
  }
  const adapter = { describe, resolve, textRange, PdfSession };
  if (typeof module !== 'undefined' && module.exports) module.exports = adapter;
  else (root.YanjiSupply = root.YanjiSupply || {}).documentAdapter = adapter;
})(typeof window === 'undefined' ? globalThis : window);
