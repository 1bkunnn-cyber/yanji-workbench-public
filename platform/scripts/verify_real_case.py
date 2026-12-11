"""Read-only source inputs, fresh isolated database, real-case import-to-delivery verification.

Run from platform with --output pointing to a NEW directory outside any live data root.
Records written by this harness are explicitly technical acceptance fixtures, not engineer decisions.
"""
from __future__ import annotations
import argparse
import hashlib
import io
import json
from pathlib import Path
import sys
import time
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import create_app
from delivery_validation import validate_delivery


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    source, output = args.source.resolve(), args.output.resolve()
    live = Path(__file__).resolve().parents[1] / 'data'
    if output.exists() or output == live or live in output.parents or source == output or source in output.parents:
        raise ValueError('Output must be a NEW isolated directory, outside source and live data')
    output.mkdir(parents=True)
    files = sorted(p for p in source.rglob('*') if p.is_file())
    before = {p.relative_to(source).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    report = {'source_count': len(files), 'source_sha256': before, 'assets': [], 'checks': [], 'timings': {}}
    app = create_app({'TESTING': True, 'DATA_DIR': str(output / 'data'), 'SYNC_PROCESSING': True,
                      'ENABLE_SUPPLY_V04': True, 'ENABLE_OCR': True, 'ENABLE_OFFICE_CONVERT': True})
    (output/'data'/'verification-isolated.json').write_text(json.dumps({'purpose': 'real-case-verification', 'source': str(source)}), encoding='utf-8')
    client = app.test_client()
    client.environ_base['HTTP_X_WORKSPACE_TOKEN'] = client.get('/api/state').get_json()['csrf_token']
    def request(method, url, **kwargs):
        response = getattr(client, method)(url, **kwargs)
        assert response.status_code < 300, (method, url, response.status_code, response.get_json())
        return response.get_json()
    try:
        pid = request('post', '/api/packages', json={'name': '真实六门案例全链技术验收（隔离）', 'category': '冰箱', 'source': str(source)})['package']['id']
        report['package_id'] = pid
        started = time.perf_counter()
        for index, p in enumerate(files):
            rel = p.relative_to(source).as_posix()
            t = time.perf_counter()
            with p.open('rb') as stream:
                asset = request('post', f'/api/packages/{pid}/files', data={'files': (stream, p.name), 'paths': json.dumps([rel])}, content_type='multipart/form-data')['assets'][0]
            detail = request('get', f'/api/assets/{asset["id"]}')
            assert asset['sha256'] == before[rel]
            report['assets'].append({'id': asset['id'], 'path': rel, 'status': detail['asset']['processing_status'], 'message': detail['asset']['processing_message'], 'pages': len(detail['pages']), 'text_chars': len(detail['asset'].get('text', '')), 'seconds': round(time.perf_counter()-t, 3)})
            print(f'{index+1}/{len(files)} {p.name}: {report["assets"][-1]["status"]}', flush=True)
        report['timings']['import_seconds'] = round(time.perf_counter()-started, 3)
        assets = request('get', f'/api/packages/{pid}')['assets']
        assert len(assets) == len(files)
        for asset in assets:
            detail = request('get', f'/api/assets/{asset["id"]}')
            readable = bool(detail['pages'] or detail['asset'].get('text') or detail.get('model_meta', {}).get('objects'))
            request('patch', f'/api/v04/assets/{asset["id"]}/progress', json={'revision': 0, 'inventory': 'checked', 'readability': 'readable' if readable else 'unreadable', 'professional': 'in_progress', 'note': '自动化技术清点；不代表工程师专业核实'})
        progress = request('get', f'/api/v04/packages/{pid}/progress')
        assert progress['counts']['total'] == len(files)
        assert progress['counts']['inventory_checked'] == len(files)
        assert progress['counts']['professional_confirmed'] == 0
        report['progress'] = progress['counts']
        by_name = {a['filename']: a for a in assets}
        # Exercise ZIP deduplication using the same original relative paths.
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, 'w') as z:
            for p in files[:2]: z.write(p, p.relative_to(source).as_posix())
        archive.seek(0)
        duplicate = request('post', f'/api/packages/{pid}/upload-zip', data={'file': (archive, 'case-subset.zip')}, content_type='multipart/form-data')
        assert duplicate['reused'] == 2
        assert len(request('get', f'/api/packages/{pid}')['assets']) == len(files)
        report['checks'].append('file/folder-relative-path intake and ZIP duplicate reuse, originals hashes')
        obj = request('post', f'/api/v04/packages/{pid}/objects', json={'name': '六门冰箱整机（技术验收对象）', 'type_key': 'product'})['object']
        oid = obj['id']
        report['object_id'] = oid
        image = by_name['方案2-正视图.jpg']
        detail = request('get', f'/api/assets/{image["id"]}')
        page = detail['pages'][0]
        annotation = request('put', f'/api/v04/assets/{image["id"]}/annotation', json={'revision': detail['annotation']['revision'], 'regions': [{'id': 'real-case-region', 'page_id': page['id'], 'type': 'rect', 'x': .15, 'y': .1, 'width': .65, 'height': .8, 'label': '整机定位（技术验收）'}]})['annotation']
        region = request('post', f'/api/v04/assets/{image["id"]}/bind-region', json={'object_id': oid, 'region_id': 'real-case-region', 'annotation_revision': annotation['revision']})['evidence']
        document = by_name['海尔多门冰箱-设计输入.pptx']
        doc_detail = request('get', f'/api/assets/{document["id"]}')
        quote = doc_detail['asset'].get('text', '').strip()[:160]
        assert quote, 'Real design input must have extracted native text or an explicit readability defect'
        text_ev = request('post', f'/api/v04/packages/{pid}/evidence', json={'asset_id': document['id'], 'object_id': oid, 'locator_kind': 'text', 'locator': {}, 'quote': quote, 'extraction_method': 'extracted_text'})['evidence']
        pdf = request('get', f'/api/assets/{by_name["设计报告.pdf"]["id"]}')
        assert len(pdf['pages']) == 22
        pdf_ev = request('post', f'/api/v04/packages/{pid}/evidence', json={'asset_id': pdf['asset']['id'], 'object_id': oid, 'locator_kind': 'file', 'locator': {'page_id': pdf['pages'][-1]['id'], 'page': 22}, 'quote': '原报告第22页页图（技术回查，不声明原文摘录）', 'extraction_method': 'manual_page'})['evidence']
        model = request('get', f'/api/assets/{by_name["冰箱单独模型.blend"]["id"]}')
        assert model['model_meta'].get('web_3d') is False
        model_ev = request('post', f'/api/v04/packages/{pid}/evidence', json={'asset_id': model['asset']['id'], 'object_id': oid, 'locator_kind': 'model_view', 'locator': {'model_format': 'blend'}, 'quote': '原模型元数据回查（不声明原生交互预览）', 'extraction_method': 'model_metadata'})['evidence']
        ev_ids = [e['id'] for e in [region, text_ev, pdf_ev, model_ev]]
        relation = request('post', f'/api/v04/packages/{pid}/relations', json={'from_asset_id': document['id'], 'to_asset_id': pdf['asset']['id'], 'object_id': oid, 'relation_kind': 'related', 'evidence_ids': [text_ev['id']], 'note': '技术验收关联，业务对应关系待人工核对'})['relation']
        assert relation['review_state'] == 'unreviewed'
        records = []
        for kind in ['requirement', 'property', 'design_intent', 'expert_judgement', 'user_feedback', 'manufacturing_constraint', 'engineering_verification', 'review_finding']:
            content = {'summary': quote, 'explanation': '自动化技术验收夹具；不作为工程师或用户实际结论', 'note': '仅验证既有字段往返', 'params': [{'name': '技术验收参数', 'value': '0', 'unit': 'mm', 'condition': '构造值，用于交付字段保真验证'}]}
            record = request('post', f'/api/v04/packages/{pid}/records', json={'object_id': oid, 'record_kind': kind, 'source_kind': 'engineer', 'certainty': '技术验收', 'applicability': {'condition': '自动化测试，不作为工程结论'}, 'content': content, 'evidence_ids': ev_ids})['record']
            assert record['review_state'] == 'unreviewed'
            records.append(record)
        old = records[0]
        revised = request('patch', f'/api/v04/records/{old["id"]}', json={'revision': old['revision'], 'content': {**old['content'], 'note': '技术验收更正'}, 'correction_reason': '测试历史保留'})['record']
        history = request('get', f'/api/v04/records/{old["id"]}/history')['history']
        assert history
        candidates = []
        for asset in [document, image]:
            candidates += request('post', f'/api/v04/assets/{asset["id"]}/extract-candidates', json={})['created']
        report['candidate_count'] = len(candidates)
        for i, cand in enumerate(candidates[:4]):
            decision = ['accepted', 'accepted', 'rejected', 'deferred'][i]
            payload = {'revision': cand['revision'], 'decision': decision, 'request_id': f'real-case-{i}'}
            if i == 1: payload['record_patch'] = {'content': {'note': '技术验收：修改采纳'}, 'object_id': oid}
            result = request('post', f'/api/v04/candidates/{cand["id"]}/resolve', json=payload)
            replay = request('post', f'/api/v04/candidates/{cand["id"]}/resolve', json=payload)
            assert replay['candidate']['accepted_record_id'] == result['candidate']['accepted_record_id']
        report['checks'].append('real image region + native text + scanned PDF page + blend metadata evidence, 8 record kinds, revision history')
        report['real_candidate_decisions_executed'] = min(len(candidates), 4)
        def export(label, originals, selected=None):
            t = time.perf_counter()
            preview = request('post', f'/api/v04/packages/{pid}/export-preview', json={'scope': 'selected' if selected else 'all', 'asset_ids': selected or [], 'originals': originals, 'dependency_mode': 'include'})
            built = request('post', f'/api/v04/packages/{pid}/export', json={'preview_id': preview['preview_id'], 'snapshot_revision': preview['snapshot_revision']})
            response = client.get(built['download_url']); assert response.status_code == 200
            path = output / (label+'.zip'); path.write_bytes(response.data)
            validation = validate_delivery(path); assert validation['valid'], validation
            with zipfile.ZipFile(path) as z:
                delivered = [json.loads(line) for line in z.read('records.jsonl').decode().splitlines()]
                by_id = {r['id']: r for r in delivered}
                assert by_id[old['id']]['content'] == revised['content']
                assert by_id[old['id']]['applicability'] == revised['applicability']
                assert z.read('record_history.jsonl').strip()
                assert set(ev_ids) <= {json.loads(line)['id'] for line in z.read('evidence.jsonl').decode().splitlines()}
            report['timings'][label+'_seconds'] = round(time.perf_counter()-t, 3)
            report[label] = {'bytes': path.stat().st_size, 'validation': validation, 'preview': preview}
        export('delivery-all', True)
        export('delivery-subset', False, [image['id']])
        legacy = client.get(f'/api/packages/{pid}/export?originals=0'); assert legacy.status_code == 200
        with zipfile.ZipFile(io.BytesIO(legacy.data)) as z:
            assert 'manifest.json' in z.namelist()
        report['checks'].append('all/subset exports validated with dependency closure, raw fields + units + conditions + evidence + history preserved; legacy ZIP readable')
        after = {p.relative_to(source).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
        assert before == after
        report['source_unchanged'] = True
        report['result'] = 'passed'
    finally:
        app.extensions['processor'].shutdown(wait=True)
        (output/'real-case-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'result': report['result'], 'output': str(output), 'source_files':len(files), 'timings':report['timings']}, ensure_ascii=False), flush=True)

if __name__ == '__main__': main()
