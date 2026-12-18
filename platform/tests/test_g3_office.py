"""Passive OOXML fixtures for the optional local PDF adapter."""
import sys
import time
from pathlib import Path
from zipfile import ZipFile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import g3_office as office


def sample(folder, ext=".docx", extra=""):
    path = folder / "raw"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    part, kind = office._TYPES[ext]
    target = "http://schemas.openxmlformats.org/package/2006/relationships"
    with ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", f"""<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
        <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
        <Default Extension="xml" ContentType="application/xml"/>
        <Override PartName="/{part}" ContentType="application/vnd.openxmlformats-officedocument.{kind}.main+xml"/>
        <Override PartName="/ppt/slides/slide1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>
        </Types>""")
        z.writestr("_rels/.rels", f"""<Relationships xmlns="{target}">
        <Relationship Id="rId1" Type="{rel}/officeDocument" Target="{part}"/>{extra}</Relationships>""")
        if ext == ".docx":
            z.writestr(part, """<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
            <w:body><w:p><w:r><w:t>隔板位置 12mm</w:t></w:r></w:p></w:body></w:document>""")
        else:
            ns = "http://schemas.openxmlformats.org/presentationml/2006/main"
            z.writestr(part, f"""<p:presentation xmlns:p="{ns}" xmlns:r="{rel}">
            <p:sldIdLst><p:sldId id="256" r:id="rId1"/></p:sldIdLst>
            <p:sldSz cx="9144000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>""")
            z.writestr("ppt/_rels/presentation.xml.rels", f"""<Relationships xmlns="{target}">
            <Relationship Id="rId1" Type="{rel}/slide" Target="slides/slide1.xml"/></Relationships>""")
            z.writestr("ppt/slides/slide1.xml", f'<p:sld xmlns:p="{ns}"><p:cSld><p:spTree/></p:cSld></p:sld>')
    return path


@pytest.mark.parametrize("ext", [".docx", ".pptx"])
def test_native_conversion(tmp_path, ext):
    try:
        office.executable()
    except office.Problem:
        pytest.skip("LibreOffice unavailable")
    path = sample(tmp_path, ext)
    original = path.read_bytes()
    with office.preview(path, "工程资料"+ext, tmp_path) as pdf:
        a = pdf.read_bytes()
    assert not pdf.exists() and a.startswith(b"%PDF-")
    time.sleep(1.1)
    with office.preview(path, "工程资料"+ext, tmp_path) as pdf:
        b = pdf.read_bytes()
    assert original == path.read_bytes()
    assert list(tmp_path.iterdir()) == [path]
    assert a[int(a.split(b"startxref")[-1].split()[0]):].startswith(b"xref")
    assert a == b


@pytest.mark.parametrize("extra", [
    '<Relationship Type="link" TargetMode="External" Target="image.png"/>',
    '<Relationship Type="oleObject" Target="item.bin"/>',
    '<Relationship Type="link" Target="https://example.invalid/"/>',
    '<Relationship Type="link" Target="%2F%2Fexample.invalid/"/>',
])
def test_reject_active_document(tmp_path, monkeypatch, extra):
    path = sample(tmp_path, extra=extra)
    monkeypatch.setattr(office, "executable", lambda: path)
    monkeypatch.setattr(office, "_convert", lambda *_: pytest.fail("Converter must not run"))
    with pytest.raises(office.Problem, match="无宏"):
        with office.preview(path, "示例.docx", tmp_path):
            pytest.fail("Invalid document was rendered")
    assert list(tmp_path.iterdir()) == [path]


def test_bounds_and_cleanup(tmp_path, monkeypatch):
    source = sample(tmp_path)
    monkeypatch.setattr(office, "executable", lambda: source)
    monkeypatch.setattr(office, "_convert", lambda *_: pytest.fail("Converter must not run"))
    monkeypatch.setattr(office, "MAX_INPUT", 32)
    for label, code in (("x.docm", "UNSUPPORTED"), ("x.docx", "LIMIT")):
        with pytest.raises(office.Problem) as err:
            with office.preview(source, label, tmp_path):
                pytest.fail("Unapproved input")
        assert err.value.code == code
    assert list(tmp_path.iterdir()) == [source]
