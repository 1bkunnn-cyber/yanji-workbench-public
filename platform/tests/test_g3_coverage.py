"""V12: eight expected items, split packages, local evidence and re-review."""
from collections import Counter
from test_g2_flow import TASK, DELIVERY, pair


def test_coverage_is_by_dispatch_not_number_of_files(pair):
    a, b = pair
    a.create(questions=[f"事项 {i}" for i in range(8)])
    issued = a.issue(TASK)
    b.receive(issued)
    tids = [r["task_id"] for r in b.read()["tasks"]]
    assert Counter(r["state"] for r in a.read()["coverage"]) == {"unreturned": 8}
    ids = []
    for tid in tids[:7]:
        ids.append(b.change("records", 201, text="独立说明", task_ids=[tid])["record_id"])
    for selected in (ids[:5], ids[5:6], ids[6:]):
        path = b.issue(DELIVERY, record_ids=selected)
        rid = a.receive(path)["receipt_id"]
        if selected != ids[6:]:
            a.change("receipts", 201, receipt_id=rid)
        assert a.receive(path)["duplicate"]

    def mark(task, state, **fields):
        row = next(r for r in a.read()["coverage"] if r["task_id"] == task)
        a.change("coverage", package=issued.stem, task_id=task, receipt=row["receipts"][0],
                 state=state, note="已逐项比对", **fields)

    mark(tids[5], "missing")
    mark(tids[6], "conflict")
    assert Counter(r["state"] for r in a.read()["coverage"]) == {
        "accepted":5, "conflict":1, "missing":1, "unreturned":1}
    from uuid import uuid4
    copy = a.client.post("/api/v07/"+a.path+"assets", files={"file":("approved.txt", b"copy")},
                          data={"request_id":str(uuid4()), "approved_copy":"yes",
                                "snapshot_revision":str(a.read()["snapshot_revision"])})
    assert copy.status_code == 201
    mark(tids[5], "accepted", copy_id=copy.json()["asset_id"])
    final = a.read()
    assert Counter(r["state"] for r in final["coverage"]) == {"accepted":6, "conflict":1, "unreturned":1}
    assert not final["decisions"] and len(final["coverage_events"]) == 3
    assert all(not t["asset_ids"] for t in final["tasks"])
