from core.errors import DomainError


def order(conn, item, *, lock=False):
    sql = "SELECT * FROM travel_orders WHERE id=%s"
    if lock:
        sql += " FOR UPDATE"
    row = conn.execute(sql, (item,)).fetchone()
    if row is None:
        raise DomainError(404, "Alignment run not found")
    return row


def detail(conn, item):
    row = order(conn, item)
    bands = conn.execute(
        "SELECT * FROM prediction_bands WHERE order_id=%s ORDER BY cycle", (item,)
    ).fetchall()
    for band in bands:
        band["samples"] = conn.execute(
            "SELECT s.reference,w.withdrawn_at IS NOT NULL AS withdrawn,"
            "w.withdrawn_at AS withdrawn_at,w.reason AS withdrawal_reason "
            "FROM prediction_band_samples s "
            "LEFT JOIN sample_withdrawals w ON w.reference=s.reference "
            "WHERE s.order_id=%s AND s.cycle=%s ORDER BY s.reference",
            (item, band["cycle"]),
        ).fetchall()
    row["bands"] = bands
    row["witnesses"] = conn.execute(
        "SELECT * FROM track_witnesses WHERE order_id=%s ORDER BY cycle,checkpoint", (item,)
    ).fetchall()
    row["recenters"] = conn.execute(
        "SELECT * FROM frame_recenters WHERE order_id=%s ORDER BY cycle", (item,)
    ).fetchall()
    card = conn.execute("SELECT * FROM frame_tracking_cards WHERE order_id=%s", (item,)).fetchone()
    if card is not None:
        # 已签凭证固化当时引用的区间与样本，样本事后撤回也不改动凭证
        card["signed_band"] = conn.execute(
            "SELECT * FROM prediction_bands WHERE order_id=%s AND cycle=%s",
            (item, card["cycle"]),
        ).fetchone()
        card["signed_samples"] = conn.execute(
            "SELECT s.reference,w.withdrawn_at IS NOT NULL AS withdrawn,"
            "w.withdrawn_at AS withdrawn_at,w.reason AS withdrawal_reason "
            "FROM prediction_band_samples s "
            "LEFT JOIN sample_withdrawals w ON w.reference=s.reference "
            "WHERE s.order_id=%s AND s.cycle=%s ORDER BY s.reference",
            (item, card["cycle"]),
        ).fetchall()
    row["signed_card"] = card
    return row
