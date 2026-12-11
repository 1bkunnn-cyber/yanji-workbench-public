'use strict';
const assert = require('node:assert/strict');

module.exports = function isolatedBase() {
  const base = process.env.TEST_BASE_URL || 'http://127.0.0.1:8891';
  const url = new URL(base);
  assert(url.hostname === '127.0.0.1' && ['8891', '8893', '8894'].includes(url.port), 'Browser regressions require an isolated loopback port: 8891, 8893 or 8894');
  return base;
};
