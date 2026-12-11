"""User-facing data integrity and local HTTP boundary checks."""
import io
import json
import sys
import zipfile
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import create_app


@pytest.fixture
def client(tmp_path):
    app = create_app({"TESTING": True, "DATA_DIR": str(tmp_path / "data"), "SYNC_PROCESSING": True})
    c = app.test_client()
    token = c.get("/api/state").get_json()["csrf_token"]
    c.environ_base["HTTP_X_WORKSPACE_TOKEN"] = token
    yield c
    app.extensions["processor"].shutdown(wait=True)


def package(client):
    response = client.post("/api/packages", json={"name": "中文资料包", "brand": "海尔", "category": "冰箱"})
    assert response.status_code == 201
    return response.get_json()["package"]["id"]


def upload(client, pid, name="说明.txt", data=b"hello", path=None):
    response = client.post(f"/api/packages/{pid}/files", data={"files": (io.BytesIO(data), name), "paths": json.dumps([path or name])}, content_type="multipart/form-data")
    return response


def png():
    stream = io.BytesIO()
    Image.new("RGB", (100, 80), "white").save(stream, format="PNG")
    return stream.getvalue()


def test_chinese_bootstrap_starts_empty(client):
    state = client.get("/api/state").get_json()
    assert state["packages"] == []
    assert state["stats"]["files"] == 0
    assert state["csrf_token"]


@pytest.mark.parametrize("ensure_ascii", [False, True])
def test_batch_unicode_paths_fit_supported_upload_contract(client, ensure_ascii):
    pid = package(client)
    folder = "/".join(["\U0001f4c1" * 48] * 20)
    paths = [folder + f"/{n}.txt" for n in range(200)]
    metadata = json.dumps(paths, ensure_ascii=ensure_ascii)
    assert len(metadata.encode("utf-8")) > 500_000
    response = client.post(
        f"/api/packages/{pid}/files",
        data={"files": [(io.BytesIO(b"fixture"), f"{n}.txt") for n in range(200)], "paths": metadata},
        content_type="multipart/form-data",
    )
    assert response.status_code == 201
    assert len(response.get_json()["assets"]) == 200


def test_oversized_xlsx_is_archived_without_openpyxl_loading(client, monkeypatch):
    import processing
    import openpyxl
    monkeypatch.setattr(processing, "OFFICE_MAX_MEMBER", 256, raising=False)
    def forbidden(*args, **kwargs):
        pytest.fail("oversized workbook must be rejected before openpyxl loads it")
    monkeypatch.setattr(openpyxl, "load_workbook", forbidden)
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("xl/sharedStrings.xml", "x" * 1024)
    result = upload(client, package(client), "资源.xlsx", stream.getvalue())
    detail = client.get("/api/assets/" + result.get_json()["assets"][0]["id"]).get_json()
    assert detail["asset"]["processing_status"] == "处理受限"
    assert client.get("/api/assets/" + detail["asset"]["id"] + "/original").data == stream.getvalue()


def test_pdf_pages_keep_identity_and_regions_across_reprocessing(client):
    import pymupdf
    with pymupdf.open() as doc:
        for number in (1, 2):
            page = doc.new_page()
            page.insert_text((40, 40), f"Design evidence page {number}. " * 6)
        original = doc.tobytes()
    aid = upload(client, package(client), "方案.pdf", original).get_json()["assets"][0]["id"]
    first = client.get(f"/api/assets/{aid}").get_json()
    assert len(first["pages"]) == 2
    regions = [{"id": "second-page", "page_id": first["pages"][1]["id"], "type": "rect", "label": "第二页", "x": .1, "y": .2, "width": .2, "height": .3}]
    assert client.put(f"/api/assets/{aid}/annotation", json={"revision": 0, "fields": {}, "regions": regions}).status_code == 200
    client.post(f"/api/assets/{aid}/reprocess")
    second = client.get(f"/api/assets/{aid}").get_json()
    assert [p["id"] for p in first["pages"]] == [p["id"] for p in second["pages"]]
    assert second["annotation"]["regions"] == regions


@pytest.mark.parametrize("extension,member,xml", [
    (".docx", "word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>门板采用预涂钢板</w:t></w:r></w:p></w:body></w:document>'),
    (".pptx", "ppt/slides/slide1.xml", '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:p><a:r><a:t>门板采用预涂钢板</a:t></a:r></a:p></p:sld>'),
])
def test_office_xml_and_embedded_image_candidates(client, extension, member, xml):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr(member, xml)
        archive.writestr(("word" if extension == ".docx" else "ppt") + "/media/image1.png", png())
    aid = upload(client, package(client), "材料说明" + extension, stream.getvalue()).get_json()["assets"][0]["id"]
    detail = client.get(f"/api/assets/{aid}").get_json()
    assert len(detail["pages"]) == 1
    assert "非完整页面" in detail["pages"][0]["locator"]
    assert detail["suggestions"]["material"]["value"] == "预涂钢板"


def test_xlsx_text_prefill(client):
    import openpyxl
    workbook = openpyxl.Workbook()
    workbook.active.append(["门板", "预涂钢板", "哑光"])
    stream = io.BytesIO()
    workbook.save(stream)
    workbook.close()
    aid = upload(client, package(client), "材料表.xlsx", stream.getvalue()).get_json()["assets"][0]["id"]
    detail = client.get(f"/api/assets/{aid}").get_json()
    assert "预涂钢板" in detail["asset"]["text"]
    assert detail["suggestions"]["material"]["value"] == "预涂钢板"


def test_unknown_file_is_preserved_and_downloaded_as_attachment(client):
    pid = package(client)
    response = upload(client, pid, "模型.custom", b"original bytes")
    assert response.status_code == 201
    asset = response.get_json()["assets"][0]
    original = client.get(f"/api/assets/{asset['id']}/original")
    assert original.data == b"original bytes"
    assert "attachment" in original.headers["Content-Disposition"]
    assert original.headers["X-Content-Type-Options"] == "nosniff"
    detail = client.get(f"/api/assets/{asset['id']}").get_json()
    assert detail["asset"]["processing_status"] == "已归档"


@pytest.mark.parametrize("path", ["../outside.txt", "a/../../outside.txt", "C:/secret.txt", "/outside.txt", "..\\outside.txt"])
def test_upload_rejects_escaping_paths(client, path):
    assert upload(client, package(client), path=path).status_code == 400


def test_repeat_upload_reuses_record_but_different_content_keeps_both(client):
    pid = package(client)
    a = upload(client, pid).get_json()["assets"][0]
    b = upload(client, pid).get_json()["assets"][0]
    c = upload(client, pid, data=b"new version").get_json()["assets"][0]
    assert a["id"] == b["id"]
    assert c["id"] != a["id"]
    assert client.get(f"/api/packages/{pid}").get_json()["package"]["file_count"] == 2


def test_human_fields_and_subjective_reason_survive_reprocessing(client):
    pid = package(client)
    aid = upload(client, pid, data="门板采用预涂钢板，表面哑光。".encode()).get_json()["assets"][0]["id"]
    before = client.get(f"/api/assets/{aid}").get_json()
    assert "预涂钢板" in before["asset"]["text"]
    assert before["suggestions"]["material"]["value"] == "预涂钢板"
    payload = {"revision": 0, "fields": {"part": "左门板", "material": "待核实", "semantics": ["精致"], "intent": "体现克制感", "reason": "门体分割简洁", "judgement_source": "本人补充/判断"}, "regions": [], "checked": False}
    assert client.put(f"/api/assets/{aid}/annotation", json=payload).status_code == 200
    assert client.post(f"/api/assets/{aid}/reprocess", json={}).status_code == 202
    after = client.get(f"/api/assets/{aid}").get_json()
    assert after["annotation"]["fields"]["material"] == "待核实"
    assert after["annotation"]["fields"]["semantics"] == ["精致"]
    assert after["annotation"]["fields"]["reason"] == "门体分割简洁"
    assert after["annotation"]["revision"] == 1
    assert after["annotation"]["checked"] is False


def test_revision_conflict_does_not_overwrite(client):
    aid = upload(client, package(client)).get_json()["assets"][0]["id"]
    payload = {"revision": 0, "fields": {"description": "first"}, "regions": []}
    assert client.put(f"/api/assets/{aid}/annotation", json=payload).status_code == 200
    payload["fields"]["description"] = "second"
    assert client.put(f"/api/assets/{aid}/annotation", json=payload).status_code == 409
    assert client.get(f"/api/assets/{aid}").get_json()["annotation"]["fields"]["description"] == "first"


def test_regions_are_bound_to_real_page_and_normalized(client):
    aid = upload(client, package(client), "门板.png", png()).get_json()["assets"][0]["id"]
    detail = client.get(f"/api/assets/{aid}").get_json()
    page_id = detail["pages"][0]["id"]
    region = {"id": "r1", "page_id": page_id, "type": "rect", "x": .1, "y": .2, "width": .4, "height": .3, "label": "门板"}
    response = client.put(f"/api/assets/{aid}/annotation", json={"revision": 0, "fields": {}, "regions": [region]})
    assert response.status_code == 200
    assert client.get(f"/api/assets/{aid}").get_json()["annotation"]["regions"][0] == region
    region["page_id"] = "unknown-page"
    assert client.put(f"/api/assets/{aid}/annotation", json={"revision": 1, "fields": {}, "regions": [region]}).status_code == 400
    region["page_id"] = page_id
    region["width"] = 2
    assert client.put(f"/api/assets/{aid}/annotation", json={"revision": 1, "fields": {}, "regions": [region]}).status_code == 400


def test_export_has_traceable_original_and_draft_annotation(client):
    pid = package(client)
    aid = upload(client, pid, data="中文原文".encode(), path="输入/说明.txt").get_json()["assets"][0]["id"]
    client.put(f"/api/assets/{aid}/annotation", json={"revision": 0, "fields": {"intent": "温暖"}, "regions": [], "checked": False})
    response = client.get(f"/api/packages/{pid}/export?originals=1")
    assert response.status_code == 200
    with zipfile.ZipFile(io.BytesIO(response.data)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        records = [json.loads(line) for line in archive.read("records.jsonl").decode().splitlines()]
        assert manifest["schema_version"] == "0.3"
        assert len(records) == 1 and records[0]["id"] == aid
        assert records[0]["annotation"]["checked"] is False
        assert records[0]["annotation"]["fields"]["intent"] == "温暖"
        assert "storage_path" not in records[0]
        assert archive.read(records[0]["original_in_archive"]) == "中文原文".encode()
        assert all(not name.startswith(("/", "../")) for name in archive.namelist())


def test_cross_site_write_and_missing_token_are_rejected(client):
    assert client.post("/api/packages", json={"name": "bad"}, headers={"Origin": "https://evil.invalid"}).status_code == 403
    client.environ_base.pop("HTTP_X_WORKSPACE_TOKEN")
    assert client.post("/api/packages", json={"name": "bad"}).status_code == 403


def test_incomplete_package_can_submit_and_receive(client):
    pid = package(client)
    upload(client, pid, "未识别.foo")
    r = client.patch(f"/api/packages/{pid}", json={"status": "已提交", "missing": "后续补充评审资料"})
    assert r.status_code == 200
    assert r.get_json()["package"]["status"] == "已提交"
    r = client.patch(f"/api/packages/{pid}", json={"status": "已接收"})
    assert r.get_json()["package"]["missing"] == "后续补充评审资料"


def test_active_upload_is_never_served_inline(client):
    aid = upload(client, package(client), "test.html", b"<script>alert(1)</script>").get_json()["assets"][0]["id"]
    response = client.get(f"/api/assets/{aid}/original")
    assert "attachment" in response.headers["Content-Disposition"]
    assert "sandbox" in response.headers["Content-Security-Policy"]


def test_export_carries_fixed_preview_for_saved_geometry(client):
    pid = package(client)
    aid = upload(client, pid, "图.png", png()).get_json()["assets"][0]["id"]
    page_id = client.get(f"/api/assets/{aid}").get_json()["pages"][0]["id"]
    region = {"id": "r1", "page_id": page_id, "type": "rect", "x": .1, "y": .1, "width": .2, "height": .2, "label": "部件"}
    client.put(f"/api/assets/{aid}/annotation", json={"revision": 0, "fields": {}, "regions": [region]})
    exported = client.get(f"/api/packages/{pid}/export?originals=0")
    with zipfile.ZipFile(io.BytesIO(exported.data)) as archive:
        record = json.loads(archive.read("records.jsonl").decode().strip())
        preview = record["pages"][0]
        assert preview["preview_in_archive"] in archive.namelist()
        assert archive.read(preview["preview_in_archive"]).startswith(b"\xff\xd8")


def test_export_refuses_changed_source_bytes(client):
    pid = package(client)
    aid = upload(client, pid).get_json()["assets"][0]["id"]
    store = client.application.extensions["store"]
    Path(store.asset(aid)["storage_path"]).write_bytes(b"changed outside application")
    response = client.get(f"/api/packages/{pid}/export?originals=1")
    assert response.status_code == 400


def test_region_tags_attributes_and_new_shapes_roundtrip(client):
    pid = package(client)
    aid = upload(client, pid, "多部件.png", png()).get_json()["assets"][0]["id"]
    page_id = client.get(f"/api/assets/{aid}").get_json()["pages"][0]["id"]
    regions = [
        {"id": "ellipse", "page_id": page_id, "type": "ellipse", "label": "把手", "x": .1, "y": .2, "width": .3, "height": .4, "tags": ["精致"], "color": "#3366aa", "hidden": False, "fields": {"material": "铝型材", "reason": "圆角收边"}},
        {"id": "polygon", "page_id": page_id, "type": "polygon", "label": "门板", "points": [.1, .1, .7, .1, .5, .8], "tags": ["哑光"], "fields": {"material": "预涂钢板"}},
    ]
    saved = client.put(f"/api/assets/{aid}/annotation", json={"revision": 0, "fields": {"tags": ["方案A", "待核实"]}, "regions": regions})
    assert saved.status_code == 200
    detail = client.get(f"/api/assets/{aid}").get_json()
    assert detail["annotation"]["regions"] == regions
    listing = client.get(f"/api/packages/{pid}").get_json()["assets"][0]
    assert listing["tags"] == ["方案A", "待核实"]
    assert listing["region_count"] == 2 and listing["thumbnail_url"]
    with zipfile.ZipFile(io.BytesIO(client.get(f"/api/packages/{pid}/export?originals=0").data)) as archive:
        record = json.loads(archive.read("records.jsonl").decode())
        assert record["annotation"]["regions"] == regions


@pytest.mark.parametrize("patch", [{"points": [.1, .2]}, {"points": [.1, .2, 2, .4, .5, .6]}, {"color": "red;evil"}, {"tags": ["x" * 61]}, {"hidden": "false"}])
def test_invalid_polygon_or_region_metadata_rejected(client, patch):
    aid = upload(client, package(client), "图.png", png()).get_json()["assets"][0]["id"]
    page_id = client.get(f"/api/assets/{aid}").get_json()["pages"][0]["id"]
    region = {"id": "r", "page_id": page_id, "type": "polygon", "label": "部件", "points": [.1, .1, .7, .1, .5, .8], **patch}
    assert client.put(f"/api/assets/{aid}/annotation", json={"revision": 0, "regions": [region]}).status_code == 400


def test_package_tag_catalog_keeps_annotation_when_definition_removed(client):
    pid = package(client)
    response = client.post(f"/api/packages/{pid}/tags", json={"name": "定制标签", "group": "材料", "color": "#3366aa"})
    assert response.status_code == 201
    definition = response.get_json()["tag"]
    assert any(t["name"] == "定制标签" for t in client.get(f"/api/packages/{pid}/tags").get_json()["tags"])
    aid = upload(client, pid).get_json()["assets"][0]["id"]
    client.put(f"/api/assets/{aid}/annotation", json={"revision": 0, "fields": {"tags": ["定制标签"]}})
    assert client.delete(f"/api/packages/{pid}/tags/{definition['id']}").status_code == 200
    assert client.get(f"/api/assets/{aid}").get_json()["annotation"]["fields"]["tags"] == ["定制标签"]


def test_batch_tags_are_atomic_preserve_fields_and_reject_foreign_asset(client):
    pid = package(client)
    a = upload(client, pid, "a.txt").get_json()["assets"][0]["id"]
    b = upload(client, pid, "b.txt").get_json()["assets"][0]["id"]
    client.put(f"/api/assets/{a}/annotation", json={"revision": 0, "fields": {"intent": "保留专业意图", "tags": ["原有"]}, "checked": True})
    payload = {"items": [{"id": a, "revision": 1}, {"id": b, "revision": 0}], "add_tags": ["待核实"], "stage": "评审记录"}
    assert client.post(f"/api/packages/{pid}/batch-annotate", json=payload).status_code == 200
    after = client.get(f"/api/assets/{a}").get_json()["annotation"]
    assert after["fields"] == {"intent": "保留专业意图", "tags": ["原有", "待核实"], "stage": "评审记录"}
    assert after["checked"] is True
    assert client.post(f"/api/packages/{pid}/batch-annotate", json={"items": [{"id": a, "revision": 2}], "reset_checked": True}).status_code == 200
    assert client.get(f"/api/assets/{a}").get_json()["annotation"]["checked"] is False
    assert client.post(f"/api/packages/{pid}/batch-annotate", json={"items": [{"id": a, "revision": 3}], "add_tags": ["已保存标签"]}).status_code == 200
    assert client.post(f"/api/packages/{pid}/batch-annotate", json=payload).status_code == 409
    assert client.get(f"/api/assets/{b}").get_json()["annotation"]["revision"] == 1
    foreign = upload(client, package(client)).get_json()["assets"][0]["id"]
    payload["items"] = [{"id": b, "revision": 1}, {"id": foreign, "revision": 0}]
    assert client.post(f"/api/packages/{pid}/batch-annotate", json=payload).status_code == 400
    assert client.get(f"/api/assets/{b}").get_json()["annotation"]["revision"] == 1


def test_templates_reserve_other_categories_and_enable_fridge(client):
    res = client.get("/api/templates")
    assert res.status_code == 200
    templates = {t["category"]: t for t in res.get_json()["templates"]}
    assert templates["冰箱"]["enabled"] is True
    assert "views" in templates["冰箱"]["config"]
    assert templates["洗衣机"]["enabled"] is False
    assert templates["空调"]["enabled"] is False


def test_zip_unpack_and_path_traversal_rejection(client):
    pid = package(client)
    good = io.BytesIO()
    with zipfile.ZipFile(good, "w") as z:
        z.writestr("1、设计输入/任务书.txt", "门板采用预涂钢板".encode("utf-8"))
        z.writestr("未知图/草图.png", png())
    res = client.post(f"/api/packages/{pid}/upload-zip", data={"file": (io.BytesIO(good.getvalue()), "pack.zip")}, content_type="multipart/form-data")
    assert res.status_code == 201
    assets = res.get_json()["assets"]
    assert len(assets) == 2
    assert any(a["relative_path"] == "1、设计输入/任务书.txt" for a in assets)

    bad = io.BytesIO()
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("../escape.txt", b"evil")
    bad_res = client.post(f"/api/packages/{pid}/upload-zip", data={"file": (io.BytesIO(bad.getvalue()), "bad.zip")}, content_type="multipart/form-data")
    assert bad_res.status_code == 400


def test_snapshot_page_survives_reprocess_and_xlsx_table_data(client):
    import openpyxl
    pid = package(client)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "CMF表"
    ws.append(["部件", "材料", "工艺"])
    ws.append(["门板", "预涂钢板", "竖向拉丝"])
    stream = io.BytesIO()
    wb.save(stream)
    wb.close()
    aid = upload(client, pid, "cmf.xlsx", stream.getvalue()).get_json()["assets"][0]["id"]
    detail = client.get(f"/api/assets/{aid}").get_json()
    assert detail["table_data"][0]["name"] == "CMF表"
    assert detail["table_data"][0]["rows"][0] == ["门板", "预涂钢板", "竖向拉丝"]

    import base64
    b64 = base64.b64encode(png()).decode()
    snap = client.post(f"/api/assets/{aid}/pages/snapshot", json={"image_data_url": f"data:image/png;base64,{b64}", "label": "补充截图", "source_origin": "user_paste"})
    assert snap.status_code == 201
    page_id = snap.get_json()["page"]["id"]
    assert snap.get_json()["page"]["source_origin"] == "user_paste"
    client.post(f"/api/assets/{aid}/reprocess", json={})
    after = client.get(f"/api/assets/{aid}").get_json()
    assert any(p["id"] == page_id and p["source_origin"] == "user_paste" for p in after["pages"])


def test_kansei_eval_relations_comments_and_export_v03(client):
    pid = package(client)
    aid = upload(client, pid, "效果图.png", png()).get_json()["assets"][0]["id"]
    page_id = client.get(f"/api/assets/{aid}").get_json()["pages"][0]["id"]
    regions = [
        {"id": "r1", "page_id": page_id, "type": "rect", "x": .1, "y": .1, "width": .3, "height": .3, "label": "门板",
         "kansei_eval": {"polarity": "加分亮点", "tags": ["科技感", "克制"], "explanation": "竖向拉丝消除割裂感", "perspective": "工程师自评"}},
        {"id": "r2", "page_id": page_id, "type": "rect", "x": .5, "y": .2, "width": .2, "height": .2, "label": "把手"},
    ]
    relations = [{"id": "rel1", "from_region_id": "r1", "to_region_id": "r2", "relation_type": "包含部件"}]
    saved = client.put(f"/api/assets/{aid}/annotation", json={"revision": 0, "fields": {"view": "正视", "door_state": "关门"}, "regions": regions, "relations": relations})
    assert saved.status_code == 200
    assert saved.get_json()["annotation"]["relations"] == relations

    bad_rel = [{"id": "rel2", "from_region_id": "r1", "to_region_id": "missing", "relation_type": "包含部件"}]
    assert client.put(f"/api/assets/{aid}/annotation", json={"revision": 1, "fields": {}, "regions": regions, "relations": bad_rel}).status_code == 400

    c1 = client.post(f"/api/assets/{aid}/comments", json={"content": "这里为什么显高端？", "comment_kind": "疑问留话", "page_id": page_id, "region_id": "r1", "anchor_x": .2, "anchor_y": .2})
    assert c1.status_code == 201
    cid = c1.get_json()["comment"]["id"]
    c2 = client.post(f"/api/assets/{aid}/comments", json={"content": "竖向拉丝配暗色面板", "comment_kind": "评审回复", "parent_id": cid})
    assert c2.status_code == 201
    assert client.patch(f"/api/comments/{cid}", json={"status": "resolved"}).get_json()["comment"]["status"] == "resolved"

    exported = client.get(f"/api/packages/{pid}/export?originals=0")
    with zipfile.ZipFile(io.BytesIO(exported.data)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["schema_version"] == "0.3"
        assert manifest["comment_count"] == 2
        comments_lines = [json.loads(l) for l in archive.read("comments.jsonl").decode().splitlines() if l.strip()]
        assert len(comments_lines) == 2
        rec = json.loads(archive.read("records.jsonl").decode().splitlines()[0])
        assert rec["annotation"]["relations"] == relations
        assert rec["annotation"]["regions"][0]["kansei_eval"]["polarity"] == "加分亮点"


def test_blend_model_inspection_and_web3d_route(client):
    import struct, processing
    pid = package(client)
    # Invalid blend degrades gracefully without error
    aid = upload(client, pid, "test.blend", b"not-a-real-blend").get_json()["assets"][0]["id"]
    detail = client.get(f"/api/assets/{aid}").get_json()
    assert detail["model_meta"]["format"] == "blend"
    assert detail["asset"]["processing_status"] == "已整理"

    glb_aid = upload(client, pid, "fridge.glb", b"glTF\x02\x00\x00\x00").get_json()["assets"][0]["id"]
    glb_detail = client.get(f"/api/assets/{glb_aid}").get_json()
    assert glb_detail["model_meta"]["web_3d"] is True
    assert client.get(glb_detail["model_meta"]["model_url"]).status_code == 200
    assert client.get(f"/api/assets/{aid}/model/test.blend").status_code == 400


def test_blend_full_stream_limit_and_pdf_serving(client):
    import zstandard as zstd, processing, struct

    assert processing.BLEND_MAX_BYTES >= 256_000_000
    # Synthetic zstd-compressed BLEND exceeding the old 32MB limit (with zero-filled DNA1/END block after >33MB)
    buf = bytearray(b"BLENDER-v305")
    buf.extend(b"ME\x00\x00" + struct.pack("<I", 34_000_000) + b"\x00" * 16 + b"\x00" * 34_000_000)
    # Append valid small OB block at offset > 34MB to ensure parser reads past 32MB
    name_payload = b"\x00" * 100
    buf.extend(b"ENDB" + struct.pack("<I", 0) + b"\x00" * 16)
    compressed = zstd.ZstdCompressor(level=1).compress(bytes(buf))
    raw_stream, stream_bytes = processing._read_blend_stream(io.BytesIO(compressed))
    assert stream_bytes > 33_000_000
    assert raw_stream.endswith(b"ENDB" + struct.pack("<I", 0) + b"\x00" * 16)

    pid = package(client)
    pdf_aid = upload(client, pid, "manual.pdf", b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF").get_json()["assets"][0]["id"]
    pdf_resp = client.get(f"/api/assets/{pdf_aid}/document-pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.mimetype == "application/pdf"


def test_table_header_row_objects_params_and_comment_tombstone(client):
    import openpyxl

    pid = package(client)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "CMF清单"
    ws.append(["某某冰箱项目BOM汇总表（拟制：工号01）"])
    ws.append(["部件名称", "材料", "表面工艺"])
    ws.append(["上冷藏门", "微晶玻璃", "高光镀膜"])
    stream = io.BytesIO()
    wb.save(stream)
    wb.close()

    aid = upload(client, pid, "bom.xlsx", stream.getvalue()).get_json()["assets"][0]["id"]
    before = client.get(f"/api/assets/{aid}").get_json()
    assert before["table_data"][0]["header_row"] == 0
    assert before["table_data"][0]["rows"][0][0] == "部件名称"

    patched = client.patch(f"/api/assets/{aid}/table-header", json={"header_row": 1})
    assert patched.status_code == 200
    sheet = patched.get_json()["table_data"][0]
    assert sheet["header_row"] == 1
    assert sheet["headers"] == ["部件名称", "材料", "表面工艺"]
    assert sheet["preamble_rows"][0][0].startswith("某某冰箱项目BOM")
    assert sheet["rows"] == [["上冷藏门", "微晶玻璃", "高光镀膜"]]

    img_aid = upload(client, pid, "panel.png", png()).get_json()["assets"][0]["id"]
    page_id = client.get(f"/api/assets/{img_aid}").get_json()["pages"][0]["id"]
    objects = [
        {
            "id": "obj1",
            "name": "主控面板总成",
            "parent_id": "",
            "certainty": "展示设定",
            "materials": ["微晶玻璃"],
            "processes": ["丝印", "钢化"],
            "params": [{"name": "壁厚", "value": "3.2", "unit": "mm", "certainty": "参考值"}],
            "evidence_refs": [{"asset_id": aid, "locator": "sheet:CMF清单 row:1"}],
        }
    ]
    regions = [{"id": "r1", "page_id": page_id, "type": "rect", "x": 0.2, "y": 0.2, "width": 0.4, "height": 0.4, "label": "面板框", "object_id": "obj1"}]
    res = client.put(f"/api/assets/{img_aid}/annotation", json={"revision": 0, "fields": {"part": "门板"}, "objects": objects, "regions": regions})
    assert res.status_code == 200
    assert res.get_json()["annotation"]["objects"][0]["processes"] == ["丝印", "钢化"]

    c_res = client.post(f"/api/assets/{img_aid}/comments", json={"content": "此处R角需确认", "comment_kind": "待补备忘", "page_id": page_id, "region_id": "r1"})
    assert c_res.status_code == 201
    cid = c_res.get_json()["comment"]["id"]

    # Deleting r1 converts comment into a non-losing tombstone with fallback pin coordinates
    r2 = [{"id": "r2", "page_id": page_id, "type": "rect", "x": 0.6, "y": 0.6, "width": 0.2, "height": 0.2, "label": "新把手"}]
    assert client.put(f"/api/assets/{img_aid}/annotation", json={"revision": 1, "fields": {"part": "门板"}, "objects": objects, "regions": r2}).status_code == 200
    tomb = client.get(f"/api/assets/{img_aid}/comments").get_json()["comments"][0]
    assert tomb["anchor_status"] == "region_deleted"
    assert tomb["deleted_region_label"] == "面板框"
    assert abs(tomb["anchor_x"] - 0.4) < 0.01

    rebound = client.patch(f"/api/comments/{cid}", json={"region_id": "r2"})
    assert rebound.status_code == 200
    assert rebound.get_json()["comment"]["anchor_status"] == "active"
    assert rebound.get_json()["comment"]["region_id"] == "r2"


def test_version_lineage_migrate_templates_export_scope_and_issues(client):
    pid = package(client)
    v1_res = upload(client, pid, "design.png", png())
    v1_id = v1_res.get_json()["assets"][0]["id"]
    p1 = client.get(f"/api/assets/{v1_id}").get_json()["pages"][0]["id"]
    client.put(
        f"/api/assets/{v1_id}/annotation",
        json={
            "revision": 0,
            "fields": {"part": "门体", "tags": ["方案参考"]},
            "objects": [{"id": "o1", "name": "冰吧门", "certainty": "待核实"}],
            "regions": [{"id": "r1", "page_id": p1, "type": "rect", "x": 0.1, "y": 0.1, "width": 0.3, "height": 0.3, "label": "门区"}],
        },
    )

    # Same path + different bytes -> V2 becomes current
    v2_bytes = bytearray(png())
    v2_bytes.extend(b"\x00\x01v2")
    v2_id = upload(client, pid, "design.png", bytes(v2_bytes)).get_json()["assets"][0]["id"]
    assert v2_id != v1_id
    v2_detail = client.get(f"/api/assets/{v2_id}").get_json()
    assert v2_detail["asset"]["version_number"] == 2
    assert v2_detail["asset"]["is_current_version"] == 1
    assert len(v2_detail["versions"]) == 2
    assert client.get(f"/api/assets/{v1_id}").get_json()["asset"]["is_current_version"] == 0

    migrated = client.post(f"/api/assets/{v2_id}/migrate-annotation", json={"source_asset_id": v1_id})
    assert migrated.status_code == 200
    assert migrated.get_json()["annotation"]["objects"][0]["name"] == "冰吧门"
    assert migrated.get_json()["annotation"]["checked"] is False

    client.patch(f"/api/assets/{v1_id}/version-active", json={})
    assert client.get(f"/api/assets/{v1_id}").get_json()["asset"]["is_current_version"] == 1
    assert client.get(f"/api/assets/{v2_id}").get_json()["asset"]["is_current_version"] == 0

    # Adaptive templates
    tpl_ok = client.patch("/api/templates/冰箱", json={"group": "processes", "action": "add", "value": "PVD镀膜"})
    assert tpl_ok.status_code == 200
    assert "PVD镀膜" in tpl_ok.get_json()["template"]["config"]["processes"]
    assert client.patch("/api/templates/洗衣机", json={"group": "processes", "action": "add", "value": "禁止"}).status_code == 400

    # Scoped export preview & filtered export
    preview = client.get(f"/api/packages/{pid}/export-preview?current_only=1")
    assert preview.status_code == 200
    assert preview.get_json()["selected_files"] == 1
    scoped_zip = client.get(f"/api/packages/{pid}/export?originals=0&current_only=1")
    with zipfile.ZipFile(io.BytesIO(scoped_zip.data)) as z:
        manifest = json.loads(z.read("manifest.json"))
        assert manifest["file_count"] == 1

    # Issues aggregator
    issues = client.get(f"/api/issues?package_id={pid}").get_json()
    assert any(item["object_name"] == "冰吧门" for item in issues["pending_objects"])
