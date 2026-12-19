"""本地单页 Docling Fast。stdin PNG，stdout 一份 UTF-8 JSON。"""
import io
import json
import os
from pathlib import Path
import sys

ENGINE = 'Docling 2.48.0 · TableFormer Fast · RapidOCR 3.10.1'
MODELS = Path(__file__).resolve().parent / 'engines/docling/models'


def offline(event, args):
    if event in ('socket.connect', 'socket.getaddrinfo', 'socket.sendto'):
        raise PermissionError('仅允许本地模型')


def convert(raw):
    from PIL import Image
    if len(raw) > 32 * 1024**2 or not raw.startswith(b'\x89PNG\r\n\x1a\n'):
        raise ValueError('仅接受单张不超过 32 MiB 的 PNG')
    with Image.open(io.BytesIO(raw)) as image:
        if image.width * image.height > 24000000 or image.n_frames != 1:
            raise ValueError('仅接受单帧且不超过 2400 万像素的 PNG')
        image.verify()

    from docling.backend.pypdfium2_backend import PyPdfiumDocumentBackend
    from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions
    from docling.datamodel.base_models import InputFormat, DocumentStream, ConversionStatus
    from docling.datamodel.pipeline_options import PdfPipelineOptions, RapidOcrOptions, TableFormerMode
    from docling.document_converter import DocumentConverter, ImageFormatOption

    opts = PdfPipelineOptions(
        generate_parsed_pages=True, do_ocr=True, do_table_structure=True, enable_remote_services=False,
        artifacts_path=MODELS, ocr_options=RapidOcrOptions(force_full_page_ocr=True),
        accelerator_options=AcceleratorOptions(num_threads=3, device=AcceleratorDevice.CPU))
    opts.table_structure_options.mode = TableFormerMode.FAST
    fmt = ImageFormatOption(backend=PyPdfiumDocumentBackend, pipeline_options=opts)
    conv = DocumentConverter(allowed_formats=[InputFormat.IMAGE], format_options={InputFormat.IMAGE: fmt})
    result = conv.convert(DocumentStream(name='page.png', stream=io.BytesIO(raw)))
    if result.status != ConversionStatus.SUCCESS or len(result.pages) != 1:
        raise RuntimeError('页面转换未完成')
    page = result.pages[0]
    w, h = page.size.width, page.size.height
    lines = []
    for cell in page.cells:
        box = cell.rect.to_bounding_box().to_top_left_origin(page_height=h)
        coords = [box.l/w, box.t/h, box.r/w, box.b/h]
        x, y, u, v = [min(1., max(0., n)) for n in coords]
        if cell.text.strip() and x < u and y < v:
            lines.append(dict(text=cell.text, box=[x, y, u, v]))
    tables = [[[c.text for c in row] for row in t.data.grid] for t in result.document.tables]
    return dict(lines=lines, tables=tables, engine=ENGINE)


if __name__ == '__main__':
    os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1',
                      HF_HUB_DISABLE_TELEMETRY='1', OMP_NUM_THREADS='3')
    sys.addaudithook(offline)
    # 保留协议输出通道，第三方库及本地原生模块的日志全部转到 stderr。
    channel = os.dup(1)
    os.dup2(2, 1)
    code = 0
    try:
        payload = convert(sys.stdin.buffer.read(32 * 1024**2 + 1))
    except Exception as exc:
        code = 1
        payload = dict(error=f'{type(exc).__name__}: {exc}', lines=[], tables=[], engine=ENGINE)
    with os.fdopen(channel, 'wb') as out:
        out.write(json.dumps(payload, ensure_ascii=False, allow_nan=False).encode('utf8'))
    sys.exit(code)


