'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { describe, resolve } = require('../static/supply/document_adapter.js');
test('quote position and context survive deterministic offsets without guessing', () => {
  const text = '工艺条件甲：厚度0mm；工艺条件乙：厚度0mm。';
  const start = text.lastIndexOf('厚度');
  const anchor = describe(text, start, start + 5, 'version1');
  assert.deepEqual(resolve(text, anchor, 'version1'), { start, end: start + 5 });
  assert.equal(resolve(text, anchor, 'version2'), null);
  assert.equal(resolve(text.replace('0mm。', '1mm。'), anchor, 'version1'), null);
});
test('ambiguous repeated quotes and OCR changes never silently choose a match', () => {
  assert.equal(resolve('重复句。重复句。', { exact: '重复句。' }), null);
  assert.equal(resolve('厚度Omm', { exact: '厚度0mm', start: 0 }), null);
  assert.equal(resolve('新文档', { exact: '原文', start: 0 }), null);
});
