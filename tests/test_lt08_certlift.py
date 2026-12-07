# -*- coding: utf-8 -*-
"""LT08 · 齐套抬证 · 争用 / 两形态。

甲：缺边整笔撤销。乙：抬证心愿落影子草稿并经旁路账册物化证匣意图，
主签章零改；齐套后物流改绑三裁齐套读引用；空匣意图只读历史轨。
禁止正式与影子匣并读。

争用：两名抬证员抢同卷只留一笔。
"""
import pathlib
import sys
import threading

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def _cert(**kw):
    from services import certs_svc
    payload = dict(cert_no="CERT-L", drum_no="DRUM-L", grade="18", status="草稿", note="draft")
    payload.update(kw)
    return certs_svc.create_item(payload, "dispatcher")


def test_form_a_missing_edge_voids_whole_lift(store):
    """甲：缺边整笔撤销，不留半笔。"""
    from services import certs_svc
    c = _cert()
    res = certs_svc.lift_cert(c["id"], "DRUM-L", actor="dispatcher", session="s1", form="甲")
    assert res["ok"] is False
    assert res["voided"] is True
    assert certs_svc.lift_ledger(c["id"]) == []


def test_form_b_shadow_draft_materialized_via_side_ledger(store):
    """乙：抬证心愿落影子草稿，旁路账册物化证匣意图，主签章零改。"""
    from services import certs_svc
    c = _cert()
    before = certs_svc.get_item(c["id"])
    res = certs_svc.lift_cert(c["id"], "DRUM-L", actor="dispatcher", session="s1", form="乙")
    assert res["ok"] is True
    assert res["form"] == "乙"
    shadow = res["shadow"]
    assert shadow["state"] == "pending"
    assert shadow["box_ref"]  # 旁路账册物化证匣意图

    after = certs_svc.get_item(c["id"])
    # 主签章零改
    assert after["status"] == before["status"]
    assert after["updated_at"] == before["updated_at"]
    assert after["note"] == before["note"]


def test_form_b_materializes_after_complete_edges(store):
    """乙齐套后物流改绑三裁齐套读引用。"""
    from services import certs_svc
    c = _cert(status="正式")
    certs_svc.lift_cert(c["id"], "DRUM-L", actor="dispatcher", session="s1", form="乙")
    certs_svc.record_edges(
        c["id"],
        {"ref": "DRUM-L", "chrome_slot": "4.1", "pickle_slot": "3.2", "dry_slot": "11.5"},
        "dispatcher",
    )
    res = certs_svc.materialize_shadow(c["id"], "DRUM-L", actor="dispatcher", session="s1")
    assert res["state"] == "materialized"
    assert res["logistics"]["bound_ref"] == "DRUM-L"
    assert res["logistics"]["reads"] == "三裁齐套"


def test_empty_box_intent_is_history_only(store):
    """空匣意图只读历史轨，不得当正式读。"""
    from services import certs_svc
    c = _cert()
    certs_svc.lift_cert(c["id"], "DRUM-L", actor="dispatcher", session="s1", form="乙")
    res = certs_svc.materialize_shadow(c["id"], "DRUM-L", actor="dispatcher", session="s1")
    assert res["state"] == "empty"
    assert res["history_only"] is True


def test_forbid_formal_and_shadow_co_read(store):
    """禁止正式与影子匣并读。"""
    from services import certs_svc
    c = _cert(status="正式")
    certs_svc.record_edges(
        c["id"],
        {"ref": "DRUM-L", "chrome_slot": "4.1", "pickle_slot": "3.2", "dry_slot": "11.5"},
        "dispatcher",
    )
    certs_svc.lift_cert(c["id"], "DRUM-L", actor="dispatcher", session="s1", form="乙")
    view = certs_svc.read_cert(c["id"], mode="both")
    assert view["error"] is not None
    assert view["formal"] is None and view["shadow"] is None


def test_concurrent_lift_same_roll_single_entry(store):
    """争用失败测：双终端抢同卷抬证只留一笔。"""
    from services import certs_svc
    c = _cert()
    results = []

    def worker(tag):
        try:
            results.append(certs_svc.lift_cert(c["id"], "DRUM-L", actor="dispatcher", session=tag, form="乙"))
        except Exception as e:  # noqa: BLE001
            results.append({"error": str(e)})

    threads = [threading.Thread(target=worker, args=(f"s{i}",)) for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    ok = [r for r in results if r.get("ok")]
    assert len(ok) == 1
    assert len(certs_svc.lift_ledger(c["id"])) == 1
