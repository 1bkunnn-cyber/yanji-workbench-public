"""Intersect local grant, task ceiling and the selected outgoing material tier."""
from g2_domain import RECEIPT, require

LEVELS = ("internal", "knowledge", "copy", "original")


def permits(ceiling, requested):
    return (ceiling in LEVELS and requested in LEVELS[1:]
            and LEVELS.index(requested) <= LEVELS.index(ceiling))


def outgoing(doc, body, user):
    require(doc["project"]["nature"] in ("real", "synthetic"), "SCOPE", "请先确认资料来源和交付许可")
    mode = body.get("mode", "original")
    require(all(permits(cap, mode) for cap in (
        user.policy.get("mode", "original"), doc.get("invite_mode", "original"))),
        "SCOPE", "本次交付超过本机授权或任务范围")
    if mode == "knowledge":
        require(not body["asset_ids"] and not body["annotation_ids"], "SCOPE",
                "仅知识交付请取消附件与参数，另写不依赖定位的独立说明")
    return dict(body, mode=mode)


def check(mode, data):
    if mode == "copy":
        require(all(a["form"] == "copy" and a["included"] for a in data["assets"]),
                "SCOPE", "仅可交付已标为核准副本的资料，不能引用未核准的原件")
    if mode == "knowledge":
        require(not any(data.get(k) for k in ("assets", "positions", "candidates", "annotations",
                    "evidence", "rows", "objects", "source_checks", "bindings")),
                "SCOPE", "该项依赖原件或位置，不能无损降级，请单独整理可交付说明")


def enforce(doc, body, manifest, data):
    mode = body["mode"]
    check(mode, data)
    manifest["grant"]["mode"] = mode


def incoming(user, manifest, data):
    mode = manifest["grant"]["mode"]
    ceiling = user.policy.get("mode", "original")
    require(ceiling != "internal", "SCOPE")
    if manifest["contract"] != RECEIPT:
        require(data["project"]["nature"] in ("real", "synthetic"), "SCOPE", "来件资料来源未确认")
        require(permits(ceiling, mode), "SCOPE")
        check(mode, data)
