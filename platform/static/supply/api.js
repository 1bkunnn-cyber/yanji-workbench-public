/* V0.4 Supply API client mounted on window.YanjiSupply. */
(function () {
  'use strict';
  const Y = window.YanjiSupply = window.YanjiSupply || {};

  async function request(path, options = {}) {
    const method = options.method || 'GET';
    const headers = { ...(options.headers || {}) };
    if (method !== 'GET') {
      const token = options.token ?? (typeof S !== 'undefined' ? S.token : '');
      headers['X-Workspace-Token'] = token;
    }
    let body = options.body;
    if (body && !(body instanceof FormData)) {
      headers['Content-Type'] = 'application/json';
      body = JSON.stringify(body);
    }
    const resp = await fetch('/api/v04/' + path.replace(/^\/+/, ''), {
      ...options,
      method,
      headers,
      body,
      signal: options.signal,
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      const err = new Error(data.error || `请求失败 (${resp.status})`);
      err.status = resp.status;
      throw err;
    }
    return data;
  }

  Y.api = {
    request,
    listObjects: (pid, q = '', includeArchived = false, opts = {}) =>
      request(`packages/${pid}/objects?q=${encodeURIComponent(q)}&include_archived=${includeArchived ? '1' : '0'}`, opts),
    createObject: (pid, body) => request(`packages/${pid}/objects`, { method: 'POST', body }),
    patchObject: (oid, body) => request(`objects/${oid}`, { method: 'PATCH', body }),
    archiveObject: (oid, revision) => request(`objects/${oid}`, { method: 'DELETE', body: { revision } }),
    listEvidence: (pid, params = {}, opts = {}) =>
      request(`packages/${pid}/evidence?` + new URLSearchParams(params).toString(), opts),
    createEvidence: (pid, body) => request(`packages/${pid}/evidence`, { method: 'POST', body }),
    patchEvidence: (eid, body) => request(`evidence/${eid}`, { method: 'PATCH', body }),
    listRecords: (pid, params = {}, opts = {}) =>
      request(`packages/${pid}/records?` + new URLSearchParams(params).toString(), opts),
    createRecord: (pid, body) => request(`packages/${pid}/records`, { method: 'POST', body }),
    patchRecord: (rid, body) => request(`records/${rid}`, { method: 'PATCH', body }),
    recordHistory: (rid) => request(`records/${rid}/history`),
    listRelations: (pid) => request(`packages/${pid}/relations`),
    createRelation: (pid, body) => request(`packages/${pid}/relations`, { method: 'POST', body }),
    patchRelation: (rid, body) => request(`relations/${rid}`, { method: 'PATCH', body }),
    getProgress: (aid, opts = {}) => request(`assets/${aid}/progress`, opts),
    getPackageProgress: (pid) => request(`packages/${pid}/progress`),
    listExports: (pid) => request(`packages/${pid}/exports`),
    compareExports: (pid, before, after) => request(`packages/${pid}/export-diff?` + new URLSearchParams({ before, after }).toString()),
    patchProgress: (aid, body) => request(`assets/${aid}/progress`, { method: 'PATCH', body }),
    archiveRecord: (rid, revision) => request(`records/${rid}`, { method: 'DELETE', body: { revision } }),
    saveGeometry: (aid, body) => request(`assets/${aid}/annotation`, { method: 'PUT', body }),
    bindRegion: (aid, body) => request(`assets/${aid}/bind-region`, { method: 'POST', body }),
    listCandidates: (pid, params = {}, opts = {}) =>
      request(`packages/${pid}/candidates?` + new URLSearchParams(params).toString(), opts),
    resolveCandidate: (cid, body) => request(`candidates/${cid}/resolve`, { method: 'POST', body }),
    extractCandidates: (aid) => request(`assets/${aid}/extract-candidates`, { method: 'POST', body: {} }),
    getIssues: (pid, includeHistory = false, opts = {}) =>
      request(`packages/${pid}/issues?include_history=${includeHistory ? '1' : '0'}`, opts),
    getContext: (pid, assetId = '', explicitRole = '', objectTypeKey = '', opts = {}) => {
      const qs = new URLSearchParams();
      if (assetId) qs.set('asset_id', assetId);
      if (explicitRole) qs.set('explicit_role', explicitRole);
      if (objectTypeKey) qs.set('object_type_key', objectTypeKey);
      return request(`packages/${pid}/context?` + qs.toString(), opts);
    },
    patchAssetContext: (aid, body) => request(`assets/${aid}/context`, { method: 'PATCH', body }),
    listFields: (pid, includeArchived = false, opts = {}) =>
      request(`packages/${pid}/fields?include_archived=${includeArchived ? '1' : '0'}`, opts),
    createField: (pid, body) => request(`packages/${pid}/fields`, { method: 'POST', body }),
    patchField: (fid, body) => request(`fields/${fid}`, { method: 'PATCH', body }),
    archiveField: (fid, revision) => request(`fields/${fid}`, { method: 'DELETE', body: { revision } }),
    getProfiles: (pid, opts = {}) => request(`packages/${pid}/profiles`, opts),
    patchProfiles: (pid, body) => request(`packages/${pid}/profiles`, { method: 'PATCH', body }),
    previewMigration: (targetAid, sourceAid) =>
      request(`assets/${targetAid}/migration-preview`, { method: 'POST', body: { source_asset_id: sourceAid } }),
    applyMigration: (targetAid, body) =>
      request(`assets/${targetAid}/migration-apply`, { method: 'POST', body }),
    previewExport: (pid, body) =>
      request(`packages/${pid}/export-preview`, { method: 'POST', body }),
    buildExport: (pid, previewId, snapshotRevision) =>
      request(`packages/${pid}/export`, { method: 'POST', body: { preview_id: previewId, snapshot_revision: snapshotRevision } }),
    tableBatchCandidates: (aid, body) =>
      request(`assets/${aid}/table-batch-candidates`, { method: 'POST', body }),
    batchResolveCandidates: (pid, body) =>
      request(`packages/${pid}/candidates/batch-resolve`, { method: 'POST', body }),
    listObjectRelations: (pid, opts = {}) =>
      request(`packages/${pid}/object-relations`, opts),
    createObjectRelation: (pid, body) =>
      request(`packages/${pid}/object-relations`, { method: 'POST', body }),
    patchObjectRelation: (rid, body) =>
      request(`object-relations/${rid}`, { method: 'PATCH', body }),
    getLlmConfig: (opts = {}) => request('llm/config', opts),
    patchLlmConfig: (body) => request('llm/config', { method: 'PATCH', body }),
    testLlmConnection: (body = {}) => request('llm/test', { method: 'POST', body }),
    extractLlmCandidates: (aid) => request(`assets/${aid}/extract-llm`, { method: 'POST', body: {} }),
    compareResearchZips: (formData) => request('research/compare-zips', { method: 'POST', body: formData }),
    mergeResearchZips: async (formData) => {
      const token = typeof S !== 'undefined' ? S.token : '';
      const resp = await fetch('/api/v04/research/merge-zips', {
        method: 'POST',
        headers: { 'X-Workspace-Token': token },
        body: formData,
      });
      if (!resp.ok) {
        const data = await resp.json().catch(() => ({}));
        throw new Error(data.error || `合并导出失败 (${resp.status})`);
      }
      return { blob: await resp.blob(), summary: JSON.parse(resp.headers.get('X-Merge-Summary') || '{}') };
    },
  };
})();
