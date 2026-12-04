from core.errors import DomainError
from core.jobs import enqueue
from domain import track_assets

MAX_CYCLE = 20


def _enqueue_recalc(conn, item, cycle):
    job = enqueue(conn, "calibrate_chalk_alignment", {"order_id": item, "cycle": cycle})
    conn.execute("UPDATE travel_orders SET job_id=%s WHERE id=%s", (job["id"], item))
    return job["id"]


def _requeue(conn, item, reason):
    """推进到新周期、置样本停签并排队用剩余样本重算。"""
    order = conn.execute(
        "SELECT * FROM travel_orders WHERE id=%s FOR UPDATE", (item,)
    ).fetchone()
    if order is None or order["status"] == "signed":
        return None
    if order["cycle"] >= MAX_CYCLE:
        raise DomainError(409, "Cycle limit reached; the run cannot be recomputed automatically")
    cycle = order["cycle"] + 1
    conn.execute(
        "UPDATE travel_orders SET cycle=%s,status='sample_hold' WHERE id=%s", (cycle, item)
    )
    job_id = _enqueue_recalc(conn, item, cycle)
    return {"order_id": item, "cycle": cycle, "job_id": job_id}


def withdraw(conn, reference, reason, actor):
    sample = conn.execute(
        "SELECT e.*,w.withdrawn_at IS NOT NULL AS already_withdrawn "
        "FROM travel_examples e LEFT JOIN sample_withdrawals w ON w.reference=e.reference "
        "WHERE e.reference=%s FOR UPDATE OF e",
        (reference,),
    ).fetchone()
    if sample is None:
        raise DomainError(404, "Simulation sample not found")
    if sample["already_withdrawn"]:
        raise DomainError(409, "Simulation sample has already been withdrawn")

    conn.execute(
        "INSERT INTO sample_withdrawals(reference,reason,withdrawn_by) VALUES (%s,%s,%s)",
        (reference, reason, actor),
    )

    # 所有引用该样本的区间立即失效；区间行保留，已签凭证仍可追溯当时的区间与样本
    affected_bands = conn.execute(
        "SELECT DISTINCT order_id, cycle FROM prediction_band_samples WHERE reference=%s",
        (reference,),
    ).fetchall()
    for band in affected_bands:
        conn.execute(
            "UPDATE prediction_bands SET invalidated_at=now(), invalidated_reason=%s "
            "WHERE order_id=%s AND cycle=%s AND invalidated_at IS NULL",
            (reason, band["order_id"], band["cycle"]),
        )

    requeued = []
    handled = set()

    # 用过撤回样本的未签走行单：立即停签并用剩余样本重算；已签走行单不动
    for band in affected_bands:
        item = band["order_id"]
        if item in handled:
            continue
        outcome = _requeue(conn, item, reason)
        if outcome is not None:
            requeued.append(outcome)
        handled.add(item)

    # 撤回与计算任务并发时，任务可能尚未落区间：同轮对同轨道的排队走行单也要重算，
    # 保证晚到的旧任务即使发布区间，也不会放行一条用过撤回样本的走行单
    queued = conn.execute(
        "SELECT o.id FROM travel_orders o JOIN board_frames f ON f.code=o.frame_code "
        "WHERE o.status='queued' AND f.caster_pair=%s AND o.track_code=%s FOR UPDATE OF o",
        (sample["caster_pair"], sample["track_code"]),
    ).fetchall()
    for row in queued:
        if row["id"] in handled:
            continue
        outcome = _requeue(conn, row["id"], reason)
        if outcome is not None:
            requeued.append(outcome)
        handled.add(row["id"])

    signed_retained = 0
    if affected_bands:
        affected_ids = [band["order_id"] for band in affected_bands]
        signed_retained = conn.execute(
            "SELECT count(*) AS n FROM travel_orders WHERE id = ANY(%s) AND status='signed'",
            (affected_ids,),
        ).fetchone()["n"]

    return {
        "withdrawal": track_assets.withdrawal(conn, reference),
        "invalidated_bands": len(affected_bands),
        "requeued_orders": requeued,
        "signed_orders_retained": signed_retained,
    }
