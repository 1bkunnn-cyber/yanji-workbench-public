"""M2 T07 tests: task profile resolution, neutral generic fallback, package field scope, and archive preservation."""
from __future__ import annotations

import io
import json

import pytest

from app import create_app
from task_profiles import resolve_task_profile


@pytest.fixture
def v04_client(tmp_path):
    app = create_app({"TESTING": True, "DATA_DIR": str(tmp_path / "data"), "SYNC_PROCESSING": True, "ENABLE_SUPPLY_V04": True})
    c = app.test_client()
    c.environ_base["HTTP_X_WORKSPACE_TOKEN"] = c.get("/api/state").get_json()["csrf_token"]
    yield c
    app.extensions["processor"].shutdown(wait=True)


def _upload(c, pid, name, data=b"hello"):
    r = c.post(f"/api/packages/{pid}/files", data={"files": (io.BytesIO(data), name), "paths": json.dumps([name])}, content_type="multipart/form-data")
    assert r.status_code == 201
    return r.get_json()["assets"][0]["id"]


def test_neutral_profile_for_generic_or_non_fridge_and_role_priority(v04_client):
    c = v04_client
    p_gen = c.post("/api/packages", json={"name": "通用CMF资源包", "brand": "", "category": "通用资源"}).get_json()["package"]["id"]
    p_non = c.post("/api/packages", json={"name": "洗衣机参考包", "brand": "示例品牌", "category": "洗衣机"}).get_json()["package"]["id"]
    from conftest import png

    img_gen = _upload(c, p_gen, "swatch.png", png())
    img_non = _upload(c, p_non, "washer.png", png())

    ctx_gen = c.get(f"/api/v04/packages/{p_gen}/context?asset_id={img_gen}").get_json()
    assert ctx_gen["profile"]["uses_fridge_preset"] is False
    assert "door_state" not in ctx_gen["profile"]["field_keys"]

    ctx_non = c.get(f"/api/v04/packages/{p_non}/context?asset_id={img_non}").get_json()
    assert ctx_non["profile"]["uses_fridge_preset"] is False

    # Priority: explicit_role > confirmed_role > suggested_role
    res_role = c.patch(f"/api/v04/assets/{img_gen}/context", json={"revision": 0, "role": "review_finding"})
    assert res_role.status_code == 200
    assert res_role.get_json()["profile"]["profile_key"] == "review_finding"
    ctx_explicit = c.get(f"/api/v04/packages/{p_gen}/context?asset_id={img_gen}&explicit_role=cmf_table").get_json()
    assert ctx_explicit["profile"]["profile_key"] == "cmf_table"

    # Generic/non-fridge object in a fridge package also suppresses fridge fields
    prof = resolve_task_profile({"category": "冰箱", "suggested_role": "render_image", "object_type_key": "non_fridge"})
    assert prof["uses_fridge_preset"] is False
    assert "view" not in prof["field_keys"]


def test_package_scoped_fields_immediate_option_and_archive_preserves_values(v04_client):
    c = v04_client
    p1 = c.post("/api/packages", json={"name": "包A", "category": "冰箱"}).get_json()["package"]["id"]
    p2 = c.post("/api/packages", json={"name": "包B", "category": "冰箱"}).get_json()["package"]["id"]

    # Extend built-in material field inside Package A only with VIP真空绝热板
    patched = c.patch("/api/v04/fields/builtin_material", json={"revision": 1, "package_id": p1, "add_option": "VIP真空绝热板"})
    assert patched.status_code == 200
    assert "VIP真空绝热板" in patched.get_json()["field"]["options"]

    p1_fields = {f["key"]: f for f in c.get(f"/api/v04/packages/{p1}/fields").get_json()["fields"]}
    p2_fields = {f["key"]: f for f in c.get(f"/api/v04/packages/{p2}/fields").get_json()["fields"]}
    assert "VIP真空绝热板" in p1_fields["material"]["options"]
    assert "VIP真空绝热板" not in p2_fields["material"]["options"]

    # Create custom package field with bad type -> 400 error preserves nothing invalid; good creation succeeds
    bad = c.post(f"/api/v04/packages/{p1}/fields", json={"key": "coat_weight", "label": "镀层克重", "value_type": "bad_type"})
    assert bad.status_code == 400
    custom = c.post(f"/api/v04/packages/{p1}/fields", json={"key": "coat_weight", "label": "镀层克重", "value_type": "number_unit", "unit_options": ["g/m2"]}).get_json()["field"]

    # Record uses custom field value; archiving the field definition does NOT delete existing record value
    rec = c.post(f"/api/v04/packages/{p1}/records", json={"record_kind": "property", "content": {"coat_weight": "18 g/m2"}}).get_json()["record"]
    arch = c.delete(f"/api/v04/fields/{custom['id']}", json={"revision": custom["revision"]})
    assert arch.status_code == 200
    assert arch.get_json()["field"]["archived"] == 1
    assert c.get(f"/api/v04/packages/{p1}/records").get_json()["records"][0]["content"]["coat_weight"] == "18 g/m2"
