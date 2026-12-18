"""F04 staged returns and ten contributions, with no original material."""
from contextlib import closing
import hashlib
import sqlite3

from test_g2_flow import Side, TASK, DELIVERY, RECEIPT, pair
from g2_admin import demo_multi, provision, read_card, authorize, add_peer, load_identity


def test_independent_40_35_25_late_and_duplicate(tmp_path):
    demo_multi(tmp_path)
    studio = tmp_path/"studio"
    third = tmp_path/"third"
    key = provision(third, "enterprise", "工程师丙")
    public = read_card(studio/"public.json")
    authorize(third, studio/"public.json", hashlib.sha256(bytes.fromhex(public["public"])).hexdigest())
    add_peer(studio, third/"public.json", key)
    a = Side(studio)
    a.create("blind", ["记录独立判定"])
    aid = a.upload(data=b"item,mm\n"+b"P,123\n"*100)
    start = 2
    returns = []
    for name, count in (("enterprise", 40), ("enterprise2", 35), ("third", 25)):
        b = Side(tmp_path/name)
        actor = load_identity(b.root).actor
        b.receive(a.issue(TASK, recipient_id=actor))
        snapshot = b.read()
        assert not snapshot["records"] and not snapshot["annotations"] and not snapshot["history"]
        task = snapshot["tasks"][0]["task_id"]
        rows = [dict(asset_id=aid, locator=dict(type="sheet", sheet="CSV", range=f"B{i}"),
                     task_id=task, field="厚度", raw="123", value="123", unit="mm", action="entered")
                for i in range(start, start+count)]
        start += count
        plan = b.change("annotations/preview", rows=rows)
        b.change("annotations", 201, preview_id=plan["preview_id"], group_no=1)
        returns.append((b, actor, count, b.issue(DELIVERY, asset_ids=[])))
    expected = 0
    for b, actor, count, packet in returns[::-1]:
        response = a.receive(packet)
        rid = response["receipt_id"]
        assert len(a.read()["comparison"]) == expected
        a.change("receipts", 201, receipt_id=rid)
        assert a.receive(packet)["duplicate"]
        b.receive(a.issue(RECEIPT, receipt_id=rid))
        expected += count
        result = a.read()["comparison"]
        assert len(result) == expected
        assert sum(row["sender"] == actor for row in result) == count
    assert expected == 100
    assert len({e["locator"]["range"] for r in a.read()["inbox"] for e in r["data"]["evidence"]}) == 100


def test_ten_explanations_two_files_restart_no_implicit_check(pair):
    a, b = pair
    a.create(questions=["设计", "工艺", "参考"])
    files = [a.upload(f"{n}.txt", ("材料说明"*10+str(n)).encode()) for n in range(2)]
    b.receive(a.issue(TASK))
    tasks = [row["task_id"] for row in b.read()["tasks"]]
    for index in range(10):
        if index == 5:
            b = Side(b.root)
            b.pid = a.pid
        b.change("records", 201, text=f"第{index}处", task_ids=tasks[:2], reference_ids=tasks[2:],
                 locations=[dict(asset_id=files[index%2], locator=dict(type="text", start=index,
                                 end=index+1, rendition="utf8-v1"))])
    data = b.read()
    assert len(data["records"]) == len(data["evidence"]) == 10 and len(data["answer_spans"]) == 20
    assert not data["decisions"]
    result = a.receive(b.issue(DELIVERY, task_ids=tasks[:2], asset_ids=[]))
    a.change("receipts", 201, receipt_id=result["receipt_id"])
    assert len(a.read()["comparison"]) == 10
    assert all(not r["reference_ids"] for r in a.read()["inbox"][0]["data"]["records"])
    with closing(sqlite3.connect(b.root/"g2.sqlite")) as db:
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
