# -*- coding: utf-8 -*-
"""LT08 · 甲形态 · 草稿证三裁边 / 页眉假绿。

复现：草稿证三裁缺一格，页眉徽已绿；偷抬（update_status→已签发）静默成功。
期望：缺边即不成正式，写满三裁边（同事务）才进外发集合。
"""
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def mk_cert(**kw):
    from services import certs_svc
    payload = dict(cert_no="CERT-A", drum_no="DRUM-A", grade="18", status="草稿", note="draft")
    payload.update(kw)
    return certs_svc.create_item(payload, "dispatcher")


def seed_sources(ref="DRUM-A"):
    from services import dries_svc, drums_svc, pickles_svc
    drums_svc.create_item({"drum_no": ref, "hide_lot": "HIDE-A", "chrome_pct": "4.1"}, "dispatcher")
    pickles_svc.create_item({"pickle_no": "PICK-A", "hide_lot": ref, "ph": "3.2"}, "dispatcher")
    dries_svc.create_item({"dry_no": "DRY-A", "drum_no": ref, "moisture_pct": "11.5"}, "dispatcher")


def test_draft_cannot_be_sneak_lifted_to_issued(store):
    """缺裁草稿偷抬：必须被拒，且草稿状态不被解。"""
    from services import certs_svc
    c = mk_cert(status="草稿")
    with pytest.raises(ValueError):
        certs_svc.update_status(c["id"], "已签发", "dispatcher")
    assert certs_svc.get_item(c["id"])["status"] == "草稿"


def test_outbound_only_when_all_three_edges_written(store):
    """缺一格不进外发集合；写满三裁边（一次事务）才入集合。"""
    from services import certs_svc
    c = mk_cert()
    certs_svc.record_edges(
        c["id"], {"ref": "DRUM-A", "chrome_slot": "4.1", "pickle_slot": "3.2"}, "dispatcher"
    )
    st = certs_svc.edge_status(c["id"])
    assert st["complete"] is False
    assert st["outbound"] is False
    assert "dry_slot" in st["missing"]

    certs_svc.record_edges(
        c["id"],
        {"ref": "DRUM-A", "chrome_slot": "4.1", "pickle_slot": "3.2", "dry_slot": "11.5"},
        "dispatcher",
    )
    st = certs_svc.edge_status(c["id"])
    assert st["complete"] is True
    assert st["outbound"] is True
    assert st["missing"] == []


def test_header_green_but_chrome_slot_empty_is_not_issued(store):
    """失败测甲：页眉已绿（status=已签发），铬摘要槽仍空 → 不得成正式。"""
    from services import certs_svc
    c = mk_cert(status="已签发")
    certs_svc.record_edges(
        c["id"],
        {"ref": "DRUM-A", "chrome_slot": "", "pickle_slot": "3.2", "dry_slot": "11.5"},
        "dispatcher",
    )
    badge = certs_svc.cert_badge(c["id"])
    assert badge["issued"] is False
    assert badge["outbound_badge"] is False
    assert badge["logistics"] is False
    assert badge["verify_no"] is None
    assert "chrome_slot" in badge["missing"]

    # 正式证不涨：签发列表里不得出现这张缺裁证。
    assert certs_svc.issue_list() == []

    # 缺边写签章详情 / 裁边核查附页齐拦。
    ap = certs_svc.edge_appendix(c["id"])
    assert ap["ok"] is False
    assert any(("铬滴定摘要边" in x) or ("chrome_slot" in str(x)) for x in ap["blocks"])


def test_policy_settings_block(store):
    """核验策略设置齐拦。"""
    from services import certs_svc
    p = certs_svc.verification_policy()
    assert p["require_edges"] == 3
    assert p["outbound_requires_complete"] is True
    assert p["draft_cannot_issue"] is True
    assert p["issue_requires_official"] is True
    assert p["forbid_draft_alias"] is True


def test_cross_table_double_write_audit(store):
    """三裁边凭证跨表双写联查账实。"""
    from services import certs_svc
    seed_sources("DRUM-A")
    c = mk_cert()
    certs_svc.record_edges(
        c["id"],
        {"ref": "DRUM-A", "chrome_slot": "4.1", "pickle_slot": "3.2", "dry_slot": "11.5"},
        "dispatcher",
    )
    cc = certs_svc.cross_check(c["id"])
    assert cc["chrome_slot"]["source_match"] is True
    assert cc["pickle_slot"]["source_match"] is True
    assert cc["dry_slot"]["source_match"] is True
    assert cc["chrome_slot"]["source"] == "tan_drum"
    assert cc["pickle_slot"]["source"] == "pickle_bath"
    assert cc["dry_slot"]["source"] == "dry_set"
    assert certs_svc.edge_appendix(c["id"])["ok"] is True


def test_tangate_readiness_red_for_incomplete_cert(store):
    """鞣革总闸第三枚假绿：缺裁草稿件不得让总闸 certs 检查变绿。"""
    from services import tan_gate
    c = mk_cert()
    snap = tan_gate.snapshot("DRUM-A")
    checks = snap["readiness"]["checks"]
    cert_check = next(ch for ch in checks if ch["title"] == "certs")
    assert cert_check["ok"] is False
    assert str(c["id"]) in cert_check["detail"]
