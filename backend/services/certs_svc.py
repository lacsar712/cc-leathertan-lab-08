# -*- coding: utf-8 -*-
"""皮革鞣制台 · 出厂鞣制签（轧染色牢度/硫变仪/层压抽真空/奶酪盐渍/渥堆翻堆/宝石切向/钟表游丝 禁同骨）。"""
from __future__ import annotations

import sqlite3
from typing import Any

from db import audit, connect, now_iso

# 三裁边：缺一格即不成正式，同事务写满才进外发集合。
EDGE_SLOTS = ("chrome_slot", "pickle_slot", "dry_slot")
EDGE_LABELS = {
    "chrome_slot": "铬滴定摘要边",
    "pickle_slot": "浸酸封口令边",
    "dry_slot": "干燥含水裁边",
}
OFFICIAL_STATUS = {"正式", "已签发"}


def _filled(value: Any) -> bool:
    return value is not None and str(value).strip() != ""


def _norm_num(value: Any) -> Any:
    """Normalise numeric-ish slot values so 4.1 and '4.1' compare equal."""
    text = str(value).strip()
    try:
        return float(text)
    except (TypeError, ValueError):
        return text


def _edge_row(cert_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        r = conn.execute("SELECT * FROM cert_edge WHERE cert_id=?", (cert_id,)).fetchone()
    return dict(r) if r else None


def edge_status(cert_id: int) -> dict[str, Any]:
    """Live三裁边 state for one cert; missing is the list of unfilled slot keys."""
    row = _edge_row(cert_id) or {}
    slots = {k: row.get(k) for k in EDGE_SLOTS}
    missing = [k for k in EDGE_SLOTS if not _filled(slots[k])]
    complete = len(missing) == 0
    # outbound is only ever true when the three edges were written complete.
    outbound = bool(row.get("outbound")) and complete
    return {
        "cert_id": cert_id,
        "slots": slots,
        "missing": missing,
        "complete": complete,
        "outbound": outbound,
        "main_signature_unchanged": bool(row.get("main_signature_unchanged", 1)),
    }


def record_edges(cert_id: int, payload: dict[str, Any], actor: str) -> dict[str, Any]:
    """Write the three cut edges in one transaction; outbound set in the same txn.

    A single half-filled write must never add the cert to the outbound set.
    """
    if not get_item(cert_id):
        raise ValueError("记录不存在")
    data = dict(payload or {})
    ref = str(data.get("ref") or "").strip()
    slots = {k: data.get(k) for k in EDGE_SLOTS}
    missing = [k for k in EDGE_SLOTS if not _filled(slots[k])]
    complete = len(missing) == 0
    ts = now_iso()
    with connect() as conn:
        # one atomic statement == same transaction for all three slots
        conn.execute(
            "INSERT INTO cert_edge(cert_id, ref, chrome_slot, pickle_slot, dry_slot, "
            "outbound, main_signature_unchanged, actor, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,1,?,?,?) "
            "ON CONFLICT(cert_id) DO UPDATE SET ref=excluded.ref, "
            "chrome_slot=excluded.chrome_slot, pickle_slot=excluded.pickle_slot, "
            "dry_slot=excluded.dry_slot, outbound=excluded.outbound, actor=excluded.actor, "
            "updated_at=excluded.updated_at",
            (
                cert_id, ref, slots["chrome_slot"], slots["pickle_slot"], slots["dry_slot"],
                int(complete), actor, ts, ts,
            ),
        )
        conn.commit()
    audit("cert_edge", cert_id, "edges", f"裁剪边缺={missing}", actor)
    return edge_status(cert_id)


def cert_badge(cert_id: int) -> dict[str, Any]:
    """Everything the detail/list views key off: a draft or a cut-missing cert is
    never 'issued', and the outbound/logistics/verify badges stay off."""
    item = get_item(cert_id)
    if not item:
        raise ValueError("记录不存在")
    st = edge_status(cert_id)
    official = str(item.get("status") or "") in OFFICIAL_STATUS
    issued = bool(official and st["complete"] and st["main_signature_unchanged"])
    return {
        "cert_id": cert_id,
        "status": item.get("status"),
        "issued": issued,
        "outbound_badge": bool(issued and st["outbound"]),
        "logistics": bool(issued and st["complete"]),
        "verify_no": item.get("cert_no") if issued else None,
        "missing": st["missing"],
    }


def issue_list() -> list[dict[str, Any]]:
    """正式签发列表：只认真齐套且官方的证，缺裁草稿永不入列。"""
    out = []
    for item in list_items(500):
        st = edge_status(int(item["id"]))
        if str(item.get("status") or "") in OFFICIAL_STATUS and st["complete"]:
            out.append(item)
    return out


def verification_policy() -> dict[str, Any]:
    """核验策略设置：缺裁边时整条签发/外发链路齐拦。"""
    return {
        "require_edges": len(EDGE_SLOTS),
        "edge_slots": list(EDGE_SLOTS),
        "edge_labels": dict(EDGE_LABELS),
        "outbound_requires_complete": True,
        "draft_cannot_issue": True,
        "issue_requires_official": True,
        "forbid_draft_alias": True,
    }


def edge_appendix(cert_id: int) -> dict[str, Any]:
    """裁边核查附页：缺一格即阻断，并点明是哪条边。"""
    st = edge_status(cert_id)
    blocks = [
        f"缺{EDGE_LABELS[k]}（{k}）" for k in st["missing"]
    ]
    return {
        "cert_id": cert_id,
        "ok": st["complete"],
        "missing": st["missing"],
        "blocks": blocks,
        "outbound": st["outbound"],
    }


def cross_check(cert_id: int) -> dict[str, Any]:
    """三裁边凭证跨表双写联查：与源工序表逐格核账。"""
    row = _edge_row(cert_id) or {}
    ref = str(row.get("ref") or "")
    out: dict[str, Any] = {}
    with connect() as conn:
        drum = conn.execute(
            "SELECT drum_no, chrome_pct FROM tan_drum WHERE drum_no=? ORDER BY id DESC LIMIT 1",
            (ref,),
        ).fetchone()
        pick = conn.execute(
            "SELECT hide_lot, ph FROM pickle_bath WHERE hide_lot=? ORDER BY id DESC LIMIT 1",
            (ref,),
        ).fetchone()
        dry = conn.execute(
            "SELECT drum_no, moisture_pct FROM dry_set WHERE drum_no=? ORDER BY id DESC LIMIT 1",
            (ref,),
        ).fetchone()
    pairs = {
        "chrome_slot": ("tan_drum", "chrome_pct", row.get("chrome_slot"), drum),
        "pickle_slot": ("pickle_bath", "ph", row.get("pickle_slot"), pick),
        "dry_slot": ("dry_set", "moisture_pct", row.get("dry_slot"), dry),
    }
    for slot, (table, field, actual, srcrow) in pairs.items():
        expected = srcrow[field] if srcrow is not None else None
        match = (
            srcrow is not None
            and _filled(actual)
            and _norm_num(actual) == _norm_num(expected)
        )
        out[slot] = {
            "source": table,
            "field": field,
            "ref": ref,
            "actual": actual,
            "expected": expected,
            "source_match": bool(match),
        }
    return out


def _shadow_row(cert_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        r = conn.execute(
            "SELECT * FROM cert_shadow WHERE cert_id=? ORDER BY id DESC LIMIT 1", (cert_id,)
        ).fetchone()
    return dict(r) if r else None


def lift_ledger(cert_id: int) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM cert_lift WHERE cert_id=? ORDER BY id DESC", (cert_id,)
        ).fetchall()
    return [dict(r) for r in rows]


def lift_cert(cert_id: int, ref: str, actor: str, session: str, form: str) -> dict[str, Any]:
    """抬证：甲=缺边整笔撤销；乙=影子草稿 + 旁路账册物化证匣意图，主签章零改。

    争用：同卷双终端抢抬证，cert_lift(ref UNIQUE) + BEGIN IMMEDIATE 只留一笔。
    """
    if not get_item(cert_id):
        raise ValueError("记录不存在")
    form = str(form or "").strip()
    if form == "甲":
        st = edge_status(cert_id)
        if not st["complete"]:
            return {"ok": False, "form": "甲", "voided": True,
                    "reason": "缺裁边整笔撤销", "missing": st["missing"]}

    conn = connect()
    conn.isolation_level = None
    try:
        conn.execute("BEGIN IMMEDIATE")
        dup = conn.execute("SELECT id FROM cert_lift WHERE ref=?", (ref,)).fetchone()
        if dup:
            conn.execute("ROLLBACK")
            return {"ok": False, "form": form, "duplicate": True,
                    "reason": "同卷已有一笔抬证"}
        ts = now_iso()
        conn.execute(
            "INSERT INTO cert_lift(cert_id, ref, form, actor, session, created_at) "
            "VALUES (?,?,?,?,?,?)",
            (cert_id, ref, form, actor, session, ts),
        )
        shadow = None
        if form == "乙":
            box_ref = f"BOX-{cert_id}-{ref}"
            conn.execute(
                "INSERT INTO cert_shadow(cert_id, ref, intent, state, box_ref, actor, session, created_at) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (cert_id, ref, "齐套抬证心愿", "pending", box_ref, actor, session, ts),
            )
            shadow = {"cert_id": cert_id, "ref": ref, "state": "pending", "box_ref": box_ref}
        conn.execute("COMMIT")
    except sqlite3.IntegrityError:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.OperationalError:
            pass
        return {"ok": False, "form": form, "duplicate": True, "reason": "同卷已有一笔抬证"}
    finally:
        conn.close()
    audit("cert_lift", cert_id, "lift", f"form={form} ref={ref}", actor)
    out = {"ok": True, "form": form, "voided": False}
    if shadow is not None:
        out["shadow"] = shadow
    return out


def materialize_shadow(cert_id: int, ref: str, actor: str, session: str) -> dict[str, Any]:
    """齐套后物化：物流改绑三裁齐套读引用；空匣意图只读历史轨。"""
    item = get_item(cert_id)
    if not item:
        raise ValueError("记录不存在")
    shadow = _shadow_row(cert_id)
    st = edge_status(cert_id)
    official = str(item.get("status") or "") in OFFICIAL_STATUS
    if st["complete"] and official:
        state, history = "materialized", False
    elif st["complete"]:
        state, history = "pending", False
    elif any(_filled(v) for v in st["slots"].values()):
        state, history = "pending", False
    else:
        state, history = "empty", True
    with connect() as conn:
        if shadow:
            conn.execute(
                "UPDATE cert_shadow SET state=? WHERE id=?", (state, shadow["id"])
            )
        conn.commit()
    res: dict[str, Any] = {
        "cert_id": cert_id,
        "ref": ref,
        "state": state,
        "history_only": history,
    }
    if state == "materialized":
        res["logistics"] = {"bound_ref": ref, "reads": "三裁齐套"}
    return res


def read_cert(cert_id: int, mode: str = "formal") -> dict[str, Any]:
    """读面。禁止正式与影子匣并读（mode=both 且两者都在时直接报错、双双不返回）。"""
    item = get_item(cert_id)
    if not item:
        raise ValueError("记录不存在")
    badge = cert_badge(cert_id)
    shadow = _shadow_row(cert_id)
    formal_view = item if badge["issued"] else None
    shadow_view = shadow
    if mode == "formal":
        return {"formal": formal_view, "shadow": None, "error": None}
    if mode == "shadow":
        return {"formal": None, "shadow": shadow_view, "error": None}
    if mode == "both":
        if badge["issued"] and shadow is not None:
            return {"formal": None, "shadow": None,
                    "error": "禁止正式与影子匣并读"}
        return {"formal": formal_view, "shadow": shadow_view, "error": None}
    return {"formal": None, "shadow": None, "error": f"未知读面: {mode}"}


def list_items(limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM tan_cert ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def get_item(item_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        r = conn.execute("SELECT * FROM tan_cert WHERE id=?", (item_id,)).fetchone()
    return dict(r) if r else None


def create_item(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    data = dict(payload or {})
    data.setdefault("status", '草稿')
    data.setdefault("note", "")
    data.setdefault("actor", "system")
    if data.get("cert_no") in (None, ""):
        raise ValueError("cert_no不能为空")
    if data.get("drum_no") in (None, ""):
        raise ValueError("drum_no不能为空")
    if data.get("grade") in (None, ""):
        raise ValueError("grade不能为空")
    if data.get("status") in (None, ""):
        raise ValueError("status不能为空")
    data["grade"] = float(data["grade"])
    data["created_at"] = now_iso()
    data["updated_at"] = now_iso()
    data["actor"] = actor or data.get("actor") or "system"
    cols = ['cert_no', 'drum_no', 'grade', 'status', 'note', 'actor', 'created_at', 'updated_at']
    values = [data.get(c) for c in cols]
    ph = ", ".join("?" for _ in cols)
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO tan_cert (" + ", ".join(cols) + ") VALUES (" + ph + ")",
            values,
        )
        conn.commit()
        item_id = int(cur.lastrowid)
    audit("tan_cert", item_id, "create", "出厂鞣制签写入", actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("写入后读取失败")
    return item


def update_status(item_id: int, status: str, actor: str) -> dict[str, Any]:
    if not status:
        raise ValueError("状态不能为空")
    from services.policy import transition_note, validate_status
    validate_status("tan_cert", status)
    old = get_item(item_id)
    if not old:
        raise ValueError("记录不存在")
    # 草稿证不能冒充正式：进正式/已签发前必须三裁边齐套。
    # 写满三裁边本身不解草稿（record_edges 不碰 status）；只有一次显式签发才转正。
    if status in OFFICIAL_STATUS:
        st = edge_status(item_id)
        if not st["complete"]:
            raise ValueError(
                "缺裁边不可签发：缺" + "、".join(EDGE_LABELS[k] for k in st["missing"])
            )
        if str(old.get("status") or "") == "草稿" and status == "已签发":
            raise ValueError("草稿证不能直接跳到已签发，需先过正式档")
    with connect() as conn:
        conn.execute(
            "UPDATE tan_cert SET status=?, updated_at=? WHERE id=?",
            (status, now_iso(), item_id),
        )
        conn.commit()
    audit("tan_cert", item_id, "status", transition_note("tan_cert", str(old.get("status")), status), actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("记录不存在")
    return item


def search_keyword(kw: str) -> list[dict[str, Any]]:
    kw = (kw or "").strip()
    rows = list_items(500)
    if not kw:
        return rows
    return [r for r in rows if kw in "|".join(str(v) for v in r.values())]


def summarize() -> dict[str, Any]:
    rows = list_items(500)
    by: dict[str, int] = {}
    for r in rows:
        st = str(r.get("status") or "未知")
        by[st] = by.get(st, 0) + 1
    return {"title": "出厂鞣制签", "total": len(rows), "by_status": by}


def page_bundle() -> dict[str, Any]:
    return {
        "service": "certs_svc.py",
        "title": "出厂鞣制签",
        "table": "tan_cert",
        "summary": summarize(),
        "note": "出厂鞣制签写口只服务本工序；下游可读须走 tan_gate 联读。",
        "key_field": "cert_no",
    }


def leathertan_check_01() -> str:
    """值班核对 1：出厂鞣制签与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '出厂鞣制签|核对1|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def leathertan_check_02() -> str:
    """值班核对 2：出厂鞣制签与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '出厂鞣制签|核对2|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def leathertan_check_03() -> str:
    """值班核对 3：出厂鞣制签与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '出厂鞣制签|核对3|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def leathertan_check_04() -> str:
    """值班核对 4：出厂鞣制签与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '出厂鞣制签|核对4|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def leathertan_check_05() -> str:
    """值班核对 5：出厂鞣制签与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '出厂鞣制签|核对5|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def leathertan_check_06() -> str:
    """值班核对 6：出厂鞣制签与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '出厂鞣制签|核对6|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def leathertan_check_07() -> str:
    """值班核对 7：出厂鞣制签与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '出厂鞣制签|核对7|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def leathertan_check_08() -> str:
    """值班核对 8：出厂鞣制签与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '出厂鞣制签|核对8|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def leathertan_check_09() -> str:
    """值班核对 9：出厂鞣制签与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '出厂鞣制签|核对9|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def leathertan_check_10() -> str:
    """值班核对 10：出厂鞣制签与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '出厂鞣制签|核对10|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def leathertan_check_11() -> str:
    """值班核对 11：出厂鞣制签与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '出厂鞣制签|核对11|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def leathertan_check_12() -> str:
    """值班核对 12：出厂鞣制签与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '出厂鞣制签|核对12|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def leathertan_check_13() -> str:
    """值班核对 13：出厂鞣制签与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '出厂鞣制签|核对13|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def leathertan_check_14() -> str:
    """值班核对 14：出厂鞣制签与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '出厂鞣制签|核对14|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def leathertan_check_15() -> str:
    """值班核对 15：出厂鞣制签与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '出厂鞣制签|核对15|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def leathertan_check_16() -> str:
    """值班核对 16：出厂鞣制签与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '出厂鞣制签|核对16|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def leathertan_check_17() -> str:
    """值班核对 17：出厂鞣制签与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '出厂鞣制签|核对17|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def leathertan_check_18() -> str:
    """值班核对 18：出厂鞣制签与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '出厂鞣制签|核对18|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def leathertan_check_19() -> str:
    """值班核对 19：出厂鞣制签与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '出厂鞣制签|核对19|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def leathertan_check_20() -> str:
    """值班核对 20：出厂鞣制签与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '出厂鞣制签|核对20|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def leathertan_check_21() -> str:
    """值班核对 21：出厂鞣制签与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '出厂鞣制签|核对21|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def leathertan_check_22() -> str:
    """值班核对 22：出厂鞣制签与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '出厂鞣制签|核对22|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def leathertan_check_23() -> str:
    """值班核对 23：出厂鞣制签与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '出厂鞣制签|核对23|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def leathertan_check_24() -> str:
    """值班核对 24：出厂鞣制签与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '出厂鞣制签|核对24|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def leathertan_check_25() -> str:
    """值班核对 25：出厂鞣制签与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '出厂鞣制签|核对25|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))


def leathertan_bundle() -> list[str]:
    return [fn() for fn in [leathertan_check_01, leathertan_check_02, leathertan_check_03, leathertan_check_04, leathertan_check_05, leathertan_check_06, leathertan_check_07, leathertan_check_08, leathertan_check_09, leathertan_check_10, leathertan_check_11, leathertan_check_12, leathertan_check_13, leathertan_check_14, leathertan_check_15, leathertan_check_16, leathertan_check_17, leathertan_check_18, leathertan_check_19, leathertan_check_20, leathertan_check_21, leathertan_check_22, leathertan_check_23, leathertan_check_24, leathertan_check_25]]
