"""A client cannot attach preview coordinates to a different media family."""
from test_g2_flow import pair, TASK, DELIVERY


def test_reject_mismatched_citations_before_saving(pair):
    a, b = pair
    a.create()
    legacy = a.upload("manual.doc", b"opaque")
    text = a.upload("notes.MD", b"example")
    b.receive(a.issue(TASK))
    for locator in (
        dict(type="page", page=1),
        dict(type="text", start=0, end=1, rendition="utf8-v1"),
        dict(type="image", rect=[0, 0, 1, 1]),
        dict(type="sheet", sheet="CSV", range="B2"),
        dict(type="model", node="node-0", camera=[1]*16),
    ):
        b.change("records", 422, text="未保存", locations=[dict(asset_id=legacy, locator=locator)])
    assert not b.read()["records"] and not b.read()["evidence"]
    b.change("records", 201, text="整件与原文", locations=[
        dict(asset_id=legacy, locator=dict(type="file")),
        dict(asset_id=text, locator=dict(type="text", start=0, end=1, rendition="utf8-v1")),
    ])
    a.receive(b.issue(DELIVERY))
    evidence = a.read()["inbox"][0]["data"]["evidence"]
    assert {r["asset_id"]: r["locator"]["type"] for r in evidence} == {legacy:"file", text:"text"}
