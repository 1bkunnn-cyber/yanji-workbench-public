"""OSS-06 isolated Docling adapter; not part of the product parsing path.
Use the pinned prototype environment. Model downloads are opt-in; documents stay local.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import time
import traceback


def adapt(document):
    pages = {}
    for number, page in document.pages.items():
        pages[int(number)] = {'page': int(number), 'width': page.size.width, 'height': page.size.height, 'text': [], 'regions': [], 'tables': []}
    for item, _level in document.iterate_items():
        for provenance in getattr(item, 'prov', []):
            target = pages.get(provenance.page_no)
            if target is None: raise ValueError('Parser provenance refers to a missing page')
            box = provenance.bbox.to_top_left_origin(target['height'])
            region = {'x': box.l / target['width'], 'y': box.t / target['height'], 'width': (box.r-box.l) / target['width'], 'height': (box.b-box.t) / target['height'], 'source_ref': item.self_ref}
            target['regions'].append(region)
            if hasattr(item, 'text'): target['text'].append({'quote': item.text, 'extraction_method': 'docling_ocr_or_native', 'locator': {'page': target['page'], 'geometry': region}})
            if str(getattr(item, 'label', '')) == 'table': target['tables'].append(item.model_dump(mode='json'))
    return list(pages.values())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--allow-model-download', action='store_true')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    os.environ['HF_HOME'] = str(args.output/'hf-cache')
    os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
    os.environ['USE_TF'] = '0'; os.environ['USE_FLAX'] = '0'
    if not args.allow_model_download:
        os.environ['HF_HUB_OFFLINE'] = '1'
        import socket
        def no_network(*_args, **_kwargs):
            raise OSError('Network disabled for offline parser verification')
        socket.create_connection = no_network
        socket.socket.connect = no_network
    source = args.source.resolve()
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    result = {'parser': 'docling', 'version': '2.64.0', 'source': str(source), 'sha256': before, 'passed': False, 'model_download_enabled': args.allow_model_download}
    start = time.perf_counter()
    try:
        from docling.document_converter import DocumentConverter, PdfFormatOption
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions, RapidOcrOptions
        artifacts = args.output/'artifacts'
        options = PdfPipelineOptions(do_ocr=True, do_table_structure=False, enable_remote_services=False,
                                     artifacts_path=artifacts if artifacts.exists() else None,
                                     ocr_options=RapidOcrOptions(backend='onnxruntime', lang=['ch', 'en']))
        converter = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)})
        conversion = converter.convert(source)
        document = conversion.document
        pages = adapt(document)
        result.update(passed=True, page_count=len(pages), text_chars=sum(len(text['quote']) for page in pages for text in page['text']), region_count=sum(len(page['regions']) for page in pages), table_count=sum(len(page['tables']) for page in pages))
        (args.output/'docling-output.json').write_text(json.dumps({'pages': pages}, ensure_ascii=False, indent=2), encoding='utf-8')
        (args.output/'docling-native.json').write_text(json.dumps(document.export_to_dict(), ensure_ascii=False), encoding='utf-8')
    except Exception as error:
        result.update(error_type=type(error).__name__, error=str(error))
        (args.output/'docling-error.log').write_text(traceback.format_exc(), encoding='utf-8')
    result['seconds'] = round(time.perf_counter()-start, 3)
    result['source_unchanged'] = hashlib.sha256(source.read_bytes()).hexdigest() == before
    result['prototype_bytes'] = sum(p.stat().st_size for p in args.output.rglob('*') if p.is_file())
    (args.output/'docling-report.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False), flush=True)
    return 0 if result['passed'] else 1

if __name__ == '__main__': raise SystemExit(main())
