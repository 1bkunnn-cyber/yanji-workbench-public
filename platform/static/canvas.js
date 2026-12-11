/* Konva-backed normalized geometry, polygon vertex editing, relation links, and comment pins. */
window.AnnotationCanvas = class AnnotationCanvas {
  constructor(host, onChange, getLabel, onSelect = () => {}, callbacks = {}) {
    Object.assign(this, {
      host, onChange, getLabel, onSelect,
      onConnect: callbacks.onConnect || (() => {}),
      onPinDrop: callbacks.onPinDrop || (() => {}),
      onPinClick: callbacks.onPinClick || (() => {}),
      tool: 'select', regions: [], relations: [], comments: [],
      history: [], future: [], selected: null, linkStart: null,
      showLabels: true, labelMode: 'compact', showResolvedPins: false
    });
    this.stage = new Konva.Stage({ container: host, width: host.clientWidth, height: host.clientHeight || 520 });
    this.layer = new Konva.Layer();
    this.group = new Konva.Group();
    this.stage.add(this.layer);
    this.layer.add(this.group);
    this.transformer = new Konva.Transformer({
      rotateEnabled: false, flipEnabled: false, keepRatio: false, padding: 3,
      anchorSize: 8, borderStroke: '#198679', anchorStroke: '#198679', anchorFill: '#fff'
    });
    this.group.add(this.transformer);
    this.stage.on('mousedown touchstart', e => this.start(e));
    this.stage.on('mousemove touchmove', () => this.move());
    this.stage.on('mouseup touchend', () => this.end());
    this.stage.on('dblclick dbltap', e => {
      if (this.tool === 'polygon') { e.evt.preventDefault(); this.finishPolygon(); }
    });
    this.stage.on('wheel', e => { e.evt.preventDefault(); this.zoom(e.evt.deltaY > 0 ? 0.9 : 1.1); });
    this.release = () => { if (this.drawing) this.end(); };
    window.addEventListener('mouseup', this.release);
    this.resizeObserver = new ResizeObserver(() => {
      this.stage.size({ width: host.clientWidth, height: host.clientHeight || 520 });
      if (this.image) this.fit();
    });
    this.resizeObserver.observe(host);
  }

  async load(page, regions, relations = [], comments = []) {
    const version = this.loadVersion = (this.loadVersion || 0) + 1;
    this.loading = true;
    this.cancelDrawing();
    const im = new Image();
    const ready = new Promise((resolve, reject) => { im.onload = resolve; im.onerror = reject; });
    im.src = page.url;
    try { await ready; }
    catch (error) { if (version === this.loadVersion) this.loading = false; throw error; }
    if (this.destroyed || version !== this.loadVersion) return;
    this.page = page;
    this.regions = structuredClone(regions || []);
    this.relations = structuredClone(relations || []);
    this.comments = structuredClone(comments || []);
    this.history = [];
    this.future = [];
    this.linkStart = null;
    this.loading = false;
    this.image?.destroy();
    this.width = im.naturalWidth;
    this.height = im.naturalHeight;
    this.image = new Konva.Image({ image: im, width: this.width, height: this.height, name: 'source' });
    this.group.add(this.image);
    this.image.moveToBottom();
    this.fit();
    this.render();
  }

  destroy() {
    this.destroyed = true;
    this.resizeObserver.disconnect();
    window.removeEventListener('mouseup', this.release);
    this.stage.destroy();
  }

  setTool(tool) {
    this.cancelDrawing();
    this.linkStart = null;
    this.tool = tool;
    this.group.draggable(tool === 'move');
    this.host.style.cursor = tool === 'move' ? 'grab' : tool === 'select' ? 'default' : 'crosshair';
    this.render();
  }

  setRelations(relations) {
    this.relations = structuredClone(relations || []);
    this.render();
  }

  setComments(comments, showResolvedPins = this.showResolvedPins) {
    this.comments = structuredClone(comments || []);
    this.showResolvedPins = !!showResolvedPins;
    this.render();
  }

  cycleLabelMode() {
    this.labelMode = this.labelMode === 'compact' ? 'full' : this.labelMode === 'full' ? 'hidden' : 'compact';
    this.showLabels = this.labelMode !== 'hidden';
    this.render();
    return this.labelMode;
  }

  fit() {
    if (!this.image) return;
    const s = Math.max(0.01, Math.min((this.stage.width() - 48) / this.width, (this.stage.height() - 48) / this.height));
    this.setScale(s);
  }

  actualSize() { this.setScale(1); }

  setScale(s) {
    if (!this.image) return;
    this.group.scale({ x: s, y: s });
    this.group.position({ x: (this.stage.width() - this.width * s) / 2, y: (this.stage.height() - this.height * s) / 2 });
    this.render();
  }

  zoom(factor) {
    if (!this.image) return;
    const old = this.group.scaleX();
    const next = Math.max(0.03, Math.min(8, old * factor));
    const center = { x: this.stage.width() / 2, y: this.stage.height() / 2 };
    const p = { x: (center.x - this.group.x()) / old, y: (center.y - this.group.y()) / old };
    this.group.scale({ x: next, y: next });
    this.group.position({ x: center.x - p.x * next, y: center.y - p.y * next });
    this.render();
  }

  point() {
    const p = this.group.getRelativePointerPosition();
    return { x: Math.max(0, Math.min(this.width, p.x)), y: Math.max(0, Math.min(this.height, p.y)) };
  }

  checkpoint() {
    this.history.push(structuredClone(this.regions));
    if (this.history.length > 60) this.history.shift();
    this.future = [];
  }

  notify() { this.onChange(structuredClone(this.regions)); }

  select(id) {
    this.selected = this.regions.some(r => r.id === id) ? id : null;
    this.render();
    this.onSelect?.(this.selected);
  }

  undo() {
    if (!this.history.length) return;
    this.cancelDrawing();
    this.future.push(structuredClone(this.regions));
    this.regions = this.history.pop();
    if (!this.regions.some(r => r.id === this.selected)) this.selected = null;
    this.render();
    this.notify();
    this.onSelect?.(this.selected);
  }

  redo() {
    if (!this.future.length) return;
    this.cancelDrawing();
    this.history.push(structuredClone(this.regions));
    this.regions = this.future.pop();
    if (!this.regions.some(r => r.id === this.selected)) this.selected = null;
    this.render();
    this.notify();
    this.onSelect?.(this.selected);
  }

  removeSelected() { if (this.selected) this.removeRegion(this.selected); }

  removeRegion(id) {
    if (!this.regions.some(r => r.id === id)) return;
    this.checkpoint();
    this.regions = this.regions.filter(r => r.id !== id);
    if (this.selected === id) this.selected = null;
    this.render();
    this.notify();
    this.onSelect?.(this.selected);
  }

  patchRegion(id, changes) {
    const r = this.regions.find(r => r.id === id);
    if (!r || Object.entries(changes).every(([k, v]) => JSON.stringify(r[k]) === JSON.stringify(v))) return;
    this.checkpoint();
    Object.assign(r, structuredClone(changes));
    this.render();
    this.notify();
  }

  movePolygonVertex(id, index, nx, ny) {
    const r = this.regions.find(r => r.id === id && r.type === 'polygon');
    if (!r || index < 0 || index * 2 + 1 >= r.points.length) return;
    r.points[index * 2] = Math.max(0, Math.min(1, nx));
    r.points[index * 2 + 1] = Math.max(0, Math.min(1, ny));
  }

  insertPolygonVertex(id, afterIndex, nx, ny) {
    const r = this.regions.find(r => r.id === id && r.type === 'polygon');
    if (!r || r.points.length >= 4000) return;
    this.checkpoint();
    const pos = Math.max(0, Math.min(r.points.length / 2, afterIndex + 1)) * 2;
    r.points.splice(pos, 0, Math.max(0, Math.min(1, nx)), Math.max(0, Math.min(1, ny)));
    this.render();
    this.notify();
  }

  removePolygonVertex(id, index) {
    const r = this.regions.find(r => r.id === id && r.type === 'polygon');
    if (!r || r.points.length <= 6 || index < 0 || index * 2 + 1 >= r.points.length) return;
    this.checkpoint();
    r.points.splice(index * 2, 2);
    this.render();
    this.notify();
  }

  regionBounds(r) {
    if (['rect', 'ellipse'].includes(r.type)) return { x: r.x, y: r.y, width: r.width, height: r.height };
    const xs = r.points.filter((_, i) => i % 2 === 0);
    const ys = r.points.filter((_, i) => i % 2 === 1);
    const minX = Math.min(...xs), maxX = Math.max(...xs), minY = Math.min(...ys), maxY = Math.max(...ys);
    return { x: minX, y: minY, width: Math.max(0.01, maxX - minX), height: Math.max(0.01, maxY - minY) };
  }

  regionCenter(r) {
    const b = this.regionBounds(r);
    return { x: b.x + b.width / 2, y: b.y + b.height / 2 };
  }

  renameSelected(label) { if (this.selected) this.patchRegion(this.selected, { label }); }
  toggleVisibility(id) { const r = this.regions.find(r => r.id === id); if (r) this.patchRegion(id, { hidden: !r.hidden }); }

  toggleAll() {
    if (!this.regions.length) return;
    this.checkpoint();
    const hide = this.regions.some(r => !r.hidden);
    this.regions.forEach(r => r.hidden = hide);
    this.render();
    this.notify();
  }

  duplicateSelected() {
    const original = this.regions.find(r => r.id === this.selected);
    if (!original) return;
    this.checkpoint();
    const r = structuredClone(original);
    r.id = crypto.randomUUID();
    r.hidden = false;
    if (['rect', 'ellipse'].includes(r.type)) {
      r.x = Math.min(1 - r.width, Math.max(0, r.x + 0.02));
      r.y = Math.min(1 - r.height, Math.max(0, r.y + 0.02));
    } else {
      const xs = r.points.filter((_, i) => i % 2 === 0), ys = r.points.filter((_, i) => i % 2);
      const dx = Math.min(0.02, 1 - Math.max(...xs)), dy = Math.min(0.02, 1 - Math.max(...ys));
      r.points = r.points.map((v, i) => v + (i % 2 ? dy : dx));
    }
    this.regions.push(r);
    this.selected = r.id;
    this.render();
    this.notify();
    this.onSelect?.(r.id);
  }

  cancelDrawing() {
    if (this.temp) this.temp.destroy();
    this.temp = null;
    this.drawing = null;
    this.polygon = null;
    this.layer?.batchDraw();
  }

  start(e) {
    if (!this.image || this.loading || (e.evt.button !== undefined && e.evt.button !== 0)) return;
    if (this.tool === 'select') {
      if (e.target === this.image || e.target === this.stage) this.select(null);
      return;
    }
    if (this.tool === 'link') {
      if (e.target === this.image || e.target === this.stage) { this.linkStart = null; this.render(); }
      return;
    }
    if (this.tool === 'pin') {
      const p = this.point();
      const hitId = e.target?.name?.() === 'annotation' ? e.target.id() : '';
      this.onPinDrop(p.x / this.width, p.y / this.height, hitId);
      return;
    }
    if (!['rect', 'ellipse', 'pen', 'polygon'].includes(this.tool)) return;
    const p = this.point(), s = this.group.scaleX();
    if (this.tool === 'polygon') {
      if (e.evt.detail > 1) return;
      if (!this.polygon) {
        this.polygon = [];
        this.temp = new Konva.Line({ points: [], stroke: '#198679', strokeWidth: 2 / s, fill: '#19867918', closed: false, listening: false });
        this.group.add(this.temp);
      }
      this.polygon.push(p.x, p.y);
      this.temp.points(this.polygon);
      this.layer.batchDraw();
      return;
    }
    this.drawing = { type: this.tool, start: p, points: [p.x, p.y] };
    const common = { stroke: '#d19b4f', strokeWidth: 2 / s, fill: '#d19b4f18', listening: false };
    this.temp = this.tool === 'rect'
      ? new Konva.Rect({ ...common, x: p.x, y: p.y, width: 0, height: 0 })
      : this.tool === 'ellipse'
        ? new Konva.Ellipse({ ...common, x: p.x, y: p.y, radiusX: 0, radiusY: 0 })
        : new Konva.Line({ ...common, fill: undefined, points: [p.x, p.y], lineCap: 'round', lineJoin: 'round' });
    this.group.add(this.temp);
  }

  move() {
    const p = this.image ? this.point() : null;
    if (!p) return;
    if (this.polygon) { this.temp.points([...this.polygon, p.x, p.y]); this.layer.batchDraw(); return; }
    if (!this.drawing) return;
    const d = this.drawing;
    if (d.type === 'rect') this.temp.setAttrs({ x: Math.min(d.start.x, p.x), y: Math.min(d.start.y, p.y), width: Math.abs(p.x - d.start.x), height: Math.abs(p.y - d.start.y) });
    else if (d.type === 'ellipse') this.temp.setAttrs({ x: (d.start.x + p.x) / 2, y: (d.start.y + p.y) / 2, radiusX: Math.abs(p.x - d.start.x) / 2, radiusY: Math.abs(p.y - d.start.y) / 2 });
    else if (d.points.length < 4000) { d.points.push(p.x, p.y); this.temp.points(d.points); }
    this.layer.batchDraw();
  }

  newRegion(type) {
    const value = this.getLabel();
    const metadata = typeof value === 'object' ? value : { label: value };
    return { id: crypto.randomUUID(), page_id: this.page.id, type, label: metadata.label || '设计细节', tags: metadata.tags || [], color: metadata.color || '#198679', fields: {} };
  }

  commit(r) {
    this.checkpoint();
    this.regions.push(r);
    this.cancelDrawing();
    this.selected = r.id;
    this.render();
    this.notify();
    this.onSelect?.(r.id);
  }

  end() {
    if (!this.drawing) return;
    const d = this.drawing, r = this.newRegion(d.type), a = this.temp.attrs;
    if (['rect', 'ellipse'].includes(d.type)) {
      const w = d.type === 'rect' ? a.width : a.radiusX * 2, h = d.type === 'rect' ? a.height : a.radiusY * 2;
      if (w * this.group.scaleX() < 6 || h * this.group.scaleY() < 6) { this.cancelDrawing(); return; }
      Object.assign(r, {
        x: (d.type === 'rect' ? a.x : a.x - a.radiusX) / this.width,
        y: (d.type === 'rect' ? a.y : a.y - a.radiusY) / this.height,
        width: w / this.width,
        height: h / this.height
      });
    } else {
      if (d.points.length < 4) { this.cancelDrawing(); return; }
      r.points = d.points.map((v, i) => v / (i % 2 ? this.height : this.width));
    }
    this.commit(r);
  }

  finishPolygon() {
    if (!this.polygon || this.polygon.length < 6) return;
    const r = this.newRegion('polygon');
    r.points = this.polygon.map((v, i) => v / (i % 2 ? this.height : this.width));
    this.commit(r);
  }

  render() {
    if (!this.image) return;
    this.group.find('.annotation,.regionlabel,.vertexhandle,.relationlink,.commentpin').forEach(n => n.destroy());
    this.transformer.nodes([]);
    const s = this.group.scaleX();
    const visibleById = new Map();

    let regionIdx = 0;
    for (const r of this.regions) {
      if (r.hidden) continue;
      regionIdx++;
      visibleById.set(r.id, r);
      const color = r.color || '#198679', box = ['rect', 'ellipse'].includes(r.type);
      const isSelected = r.id === this.selected || r.id === this.linkStart;
      const common = { stroke: r.id === this.linkStart ? '#d97706' : color, strokeWidth: (isSelected ? 3 : 1.8) / s, name: 'annotation', id: r.id, draggable: this.tool === 'select' && box };
      let shape;
      if (r.type === 'rect') shape = new Konva.Rect({ ...common, x: r.x * this.width, y: r.y * this.height, width: r.width * this.width, height: r.height * this.height, fill: color + '12' });
      else if (r.type === 'ellipse') shape = new Konva.Ellipse({ ...common, x: (r.x + r.width / 2) * this.width, y: (r.y + r.height / 2) * this.height, radiusX: r.width * this.width / 2, radiusY: r.height * this.height / 2, fill: color + '12' });
      else shape = new Konva.Line({ ...common, points: r.points.map((v, i) => v * (i % 2 ? this.height : this.width)), closed: r.type === 'polygon', fill: r.type === 'polygon' ? color + '12' : undefined, lineCap: 'round', lineJoin: 'round', draggable: false });
      this.group.add(shape);

      if (this.showLabels && this.labelMode !== 'hidden') {
        const b = this.regionBounds(r);
        const polarityBadge = r.kansei_eval?.polarity === '加分亮点' ? '👍 ' : r.kansei_eval?.polarity === '扣分痛点' ? '⚠ ' : '';
        const deduped = [];
        if (r.label) deduped.push(r.label);
        for (const t of (r.tags || [])) { if (t && !deduped.includes(t)) deduped.push(t); }
        const fullText = polarityBadge + deduped.join(' · ');
        const text = (this.labelMode === 'compact' && !isSelected) ? `#${regionIdx}` : fullText;
        const label = new Konva.Label({ x: b.x * this.width, y: Math.max(0, b.y * this.height - 22 / s), name: 'regionlabel', listening: false });
        label.add(new Konva.Tag({ fill: color, cornerRadius: 3 / s, opacity: (this.labelMode === 'compact' && !isSelected) ? 0.85 : 1 }));
        label.add(new Konva.Text({ text, fontSize: 11 / s, padding: 3 / s, fill: 'white', fontFamily: 'Microsoft YaHei' }));
        this.group.add(label);
      }

      shape.on('click tap', ev => {
        if (this.tool === 'link') {
          ev.cancelBubble = true;
          if (!this.linkStart) { this.linkStart = r.id; this.render(); }
          else if (this.linkStart !== r.id) { const from = this.linkStart; this.linkStart = null; this.onConnect(from, r.id); this.render(); }
          else { this.linkStart = null; this.render(); }
          return;
        }
        if (this.tool === 'pin') {
          ev.cancelBubble = true;
          const p = this.point();
          this.onPinDrop(p.x / this.width, p.y / this.height, r.id);
          return;
        }
        if (this.tool !== 'select') return;
        ev.cancelBubble = true;
        this.select(r.id);
      });

      shape.on('dblclick dbltap', ev => {
        if (this.tool !== 'select' || r.type !== 'polygon' || r.id !== this.selected) return;
        ev.cancelBubble = true;
        const p = this.point(), nx = p.x / this.width, ny = p.y / this.height;
        let bestIdx = 0, bestDist = Infinity;
        const count = r.points.length / 2;
        for (let i = 0; i < count; i++) {
          const j = (i + 1) % count;
          const x1 = r.points[i * 2], y1 = r.points[i * 2 + 1], x2 = r.points[j * 2], y2 = r.points[j * 2 + 1];
          const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
          const d = Math.hypot(nx - mx, ny - my);
          if (d < bestDist) { bestDist = d; bestIdx = i; }
        }
        this.insertPolygonVertex(r.id, bestIdx, nx, ny);
      });

      shape.on('dragstart transformstart', () => this.checkpoint());
      shape.on('dragend transformend', () => {
        const w = Math.max(0.001, Math.min(1, Math.abs(shape.width() * shape.scaleX()) / this.width));
        const h = Math.max(0.001, Math.min(1, Math.abs(shape.height() * shape.scaleY()) / this.height));
        Object.assign(r, {
          x: Math.max(0, Math.min(1 - w, (shape.x() - (r.type === 'ellipse' ? w * this.width / 2 : 0)) / this.width)),
          y: Math.max(0, Math.min(1 - h, (shape.y() - (r.type === 'ellipse' ? h * this.height / 2 : 0)) / this.height)),
          width: w, height: h
        });
        this.render();
        this.notify();
        this.onSelect?.(r.id);
      });

      if (r.id === this.selected && box && this.tool === 'select') this.transformer.nodes([shape]);

      if (r.id === this.selected && r.type === 'polygon' && this.tool === 'select') {
        for (let i = 0; i < r.points.length / 2; i++) {
          const idx = i;
          const handle = new Konva.Circle({
            x: r.points[idx * 2] * this.width,
            y: r.points[idx * 2 + 1] * this.height,
            radius: 5.5 / s,
            fill: '#ffffff',
            stroke: color,
            strokeWidth: 2 / s,
            draggable: true,
            name: 'vertexhandle',
            dragBoundFunc: pos => {
              const gx = this.group.x(), gy = this.group.y();
              return {
                x: Math.max(gx, Math.min(gx + this.width * s, pos.x)),
                y: Math.max(gy, Math.min(gy + this.height * s, pos.y))
              };
            }
          });
          handle.on('dragstart', () => this.checkpoint());
          handle.on('dragmove', () => {
            this.movePolygonVertex(r.id, idx, handle.x() / this.width, handle.y() / this.height);
            shape.points(r.points.map((v, k) => v * (k % 2 ? this.height : this.width)));
          });
          handle.on('dragend', () => { this.render(); this.notify(); });
          handle.on('contextmenu', ev => {
            ev.evt.preventDefault();
            ev.cancelBubble = true;
            this.removePolygonVertex(r.id, idx);
          });
          this.group.add(handle);
        }
      }
    }

    for (const rel of this.relations) {
      const from = visibleById.get(rel.from_region_id), to = visibleById.get(rel.to_region_id);
      if (!from || !to) continue;
      const c1 = this.regionCenter(from), c2 = this.regionCenter(to);
      const x1 = c1.x * this.width, y1 = c1.y * this.height, x2 = c2.x * this.width, y2 = c2.y * this.height;
      const arrow = new Konva.Arrow({
        points: [x1, y1, x2, y2], stroke: '#b65b29', fill: '#b65b29',
        strokeWidth: 2 / s, pointerLength: 8 / s, pointerWidth: 7 / s, dash: [6 / s, 4 / s],
        name: 'relationlink', listening: false
      });
      this.group.add(arrow);
      if (this.showLabels) {
        const tagLabel = new Konva.Label({ x: (x1 + x2) / 2, y: (y1 + y2) / 2, name: 'relationlink', listening: false });
        tagLabel.add(new Konva.Tag({ fill: '#b65b29', cornerRadius: 3 / s }));
        tagLabel.add(new Konva.Text({ text: rel.relation_type, fontSize: 10 / s, padding: 3 / s, fill: '#fff', fontFamily: 'Microsoft YaHei' }));
        this.group.add(tagLabel);
      }
    }

    let pinNum = 0;
    for (const c of this.comments) {
      if (c.parent_id) continue;
      if (c.status === 'resolved' && !this.showResolvedPins) continue;
      if (c.page_id && c.page_id !== this.page?.id) continue;
      let px = c.anchor_x, py = c.anchor_y;
      if ((px === null || px === undefined) && c.region_id && visibleById.has(c.region_id)) {
        const b = this.regionBounds(visibleById.get(c.region_id));
        px = b.x + b.width; py = b.y;
      }
      if (px === null || px === undefined || py === null || py === undefined) continue;
      pinNum++;
      const pin = new Konva.Group({ x: px * this.width, y: py * this.height, name: 'commentpin' });
      const bg = c.status === 'resolved' ? '#6b8c79' : c.anchor_status === 'region_deleted' ? '#d97706' : c.comment_kind === '疑问留话' ? '#c85a32' : '#1f6fb2';
      pin.add(new Konva.Circle({ radius: 10 / s, fill: bg, stroke: '#fff', strokeWidth: 2 / s }));
      pin.add(new Konva.Text({ text: String(pinNum), fontSize: 10 / s, fill: '#fff', width: 20 / s, height: 20 / s, offsetX: 10 / s, offsetY: 5 / s, align: 'center', fontStyle: 'bold' }));
      pin.on('click tap', ev => { ev.cancelBubble = true; this.onPinClick(c.id); });
      this.group.add(pin);
    }

    this.transformer.moveToTop();
    this.layer.batchDraw();
  }

  download() {
    const link = document.createElement('a');
    this.transformer.nodes([]);
    this.layer.draw();
    link.href = this.stage.toDataURL({ pixelRatio: 2 });
    link.download = '圈画说明.png';
    link.click();
    this.render();
  }
};
