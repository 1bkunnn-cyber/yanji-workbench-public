/* Isolated OSS-03 experiment. Not imported by product pages. */
'use strict';
function toLabelU(regions, width, height) {
  const data = { rect: [], polygon: [], line: [] };
  const originals = structuredClone(regions);
  for (const [order, region] of regions.entries()) {
    const common = { id: region.id, order, visible: !region.hidden };
    if (region.type === 'rect') data.rect.push({ ...common, x: region.x * width, y: region.y * height, width: region.width * width, height: region.height * height });
    else if (['polygon', 'pen'].includes(region.type)) data[region.type === 'polygon' ? 'polygon' : 'line'].push({ ...common, type: 'line', points: region.points.filter((_, i) => i % 2 === 0).map((x, i) => ({ id: `${region.id}-p${i}`, x: x * width, y: region.points[i * 2 + 1] * height })) });
    else throw new Error(`Lossless conversion unavailable for ${region.type}`);
  }
  return { data, originals, width, height };
}
function fromLabelU(data, snapshot) {
  return snapshot.originals.map(region => {
    const tool = region.type === 'rect' ? 'rect' : region.type === 'polygon' ? 'polygon' : 'line';
    const item = data[tool]?.find(item => item.id === region.id);
    if (!item) throw new Error(`Original region missing: ${region.id}`);
    if (tool === 'rect') return { ...region, x: item.x / snapshot.width, y: item.y / snapshot.height, width: item.width / snapshot.width, height: item.height / snapshot.height };
    return { ...region, points: item.points.flatMap(point => [point.x / snapshot.width, point.y / snapshot.height]) };
  });
}
module.exports = { toLabelU, fromLabelU };
