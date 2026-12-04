from core.errors import DomainError
from domain import track_assets, travel_store
from domain.contracts import WitnessIn


def record(conn, order, body: WitnessIn, actor):
    if order["status"] != "planned" or body.track_code != order["track_code"]:
        raise DomainError(409, "Use the planned original chalk guide for all three witness points")
    band = conn.execute(
        "SELECT 1 FROM prediction_bands WHERE order_id=%s AND cycle=%s AND invalidated_at IS NULL",
        (order["id"], order["cycle"]),
    ).fetchone()
    if band is None:
        # 区间已因样本撤回失效，旧周期即使晚到也不能放行
        raise DomainError(409, "The prediction band for this cycle was withdrawn; await the recomputed cycle")
    lane = track_assets.track(conn, order["track_code"])
    within = all(abs(point.deviation_mm) <= lane["permitted_mm"] for point in body.points)
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO track_witnesses(order_id,cycle,checkpoint,deviation_mm,recorded_by) VALUES (%s,%s,%s,%s,%s)",
            [(order["id"], order["cycle"], p.checkpoint, p.deviation_mm, actor) for p in body.points],
        )
    conn.execute("UPDATE travel_orders SET status=%s WHERE id=%s",
                 ("witnessed" if within else "witness_hold", order["id"]))
    return travel_store.detail(conn, order["id"])
