# -*- coding: utf-8 -*-
"""LT08 · 乙形态 · 干燥车挂靠灯假绿。

复现：干燥车挂靠灯把空裁证标成可装车绿。
期望：挂靠灯只认三裁齐套；空裁/缺裁 → 不可装车。
"""
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def _cert(**kw):
    from services import certs_svc
    payload = dict(cert_no="CERT-B", drum_no="DRUM-B", grade="18", status="草稿", note="draft")
    payload.update(kw)
    return certs_svc.create_item(payload, "dispatcher")


def test_truck_dock_light_red_for_empty_cert(store):
    """失败测乙：空裁证不得被挂靠灯标绿。"""
    from services import dries_svc
    c = _cert()  # 无任何裁边
    light = dries_svc.truck_dock_light(cert_id=c["id"], ref="DRUM-B")
    assert light["can_load"] is False
    assert light["green"] is False
    assert light["reason"]


def test_truck_dock_light_red_for_half_edges(store):
    """缺一格仍不可装车。"""
    from services import certs_svc, dries_svc
    c = _cert()
    certs_svc.record_edges(c["id"], {"ref": "DRUM-B", "chrome_slot": "4.1", "pickle_slot": ""}, "dispatcher")
    light = dries_svc.truck_dock_light(cert_id=c["id"], ref="DRUM-B")
    assert light["can_load"] is False
    assert light["green"] is False


def test_truck_dock_light_green_only_when_complete(store):
    """三裁齐套 + 正式 → 可装车绿。"""
    from services import certs_svc, dries_svc
    c = _cert(status="正式")
    certs_svc.record_edges(
        c["id"],
        {"ref": "DRUM-B", "chrome_slot": "4.1", "pickle_slot": "3.2", "dry_slot": "11.5"},
        "dispatcher",
    )
    light = dries_svc.truck_dock_light(cert_id=c["id"], ref="DRUM-B")
    assert light["can_load"] is True
    assert light["green"] is True


def test_truck_dock_board_lists_fake_green_as_red(store):
    """干燥挂靠区整板：含空裁证时不得出现绿。"""
    from services import dries_svc
    from services import certs_svc
    c = _cert()
    board = dries_svc.truck_dock_board()
    row = next(r for r in board["rows"] if r["cert_id"] == c["id"])
    assert row["green"] is False
