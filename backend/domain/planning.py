from domain import conformal, track_assets, travel_store


def withdrawn(conn, reference):
    return conn.execute(
        "SELECT 1 FROM sample_withdrawals WHERE reference=%s", (reference,)
    ).fetchone() is not None


def plan(conn, item, cycle):
    order = travel_store.order(conn, item, lock=True)
    # 撤回或改档会把走行单推进到新周期，旧计算任务即使晚到也不得发布区间。
    # sample_hold 是撤回后等待重算的状态，仅当前周期的重算任务可以消费它。
    if order["status"] not in ("queued", "sample_hold") or order["cycle"] != cycle:
        return {"state": order["status"], "processed": False}
    frame = track_assets.frame(conn, order["frame_code"])
    track = track_assets.track(conn, order["track_code"])
    data = track_assets.history(conn)
    scope = [row for row in data
             if row["caster_pair"] == frame["caster_pair"] and row["track_code"] == track["code"]]
    if len(scope) < 15 or not min(row["speed"] for row in scope) <= order["speed"] \
            <= max(row["speed"] for row in scope):
        return hold(conn, item, "Requested speed lies outside the calibrated caster and track envelope")
    try:
        model = conformal.fit(scope, {**frame, **track, **order})
    except ValueError as error:
        # 撤回后训练或校准样本不足，继续停签等待补充样本
        return hold(conn, item, str(error))
    # 拟合完成与区间发布之间再查一次撤回：撤回先生效就拦下这份区间
    if any(withdrawn(conn, ref) for ref in model["references"]):
        return hold(conn, item, "A fitted sample was withdrawn before the band could be published")
    bounds = (model["lower"], model["upper"])
    state = "planned" if max(map(abs, bounds)) <= track["permitted_mm"] else "model_hold"
    conn.execute(
        "INSERT INTO prediction_bands(order_id,cycle,center_mm,lower_mm,upper_mm,reference_digest) "
        "VALUES (%s,%s,%s,%s,%s,%s)",
        (item, cycle, model["center"], *bounds, model["digest"]),
    )
    conn.executemany(
        "INSERT INTO prediction_band_samples(order_id,cycle,reference) VALUES (%s,%s,%s)",
        [(item, cycle, ref) for ref in model["references"]],
    )
    conn.execute("UPDATE travel_orders SET status=%s WHERE id=%s", (state, item))
    return {"state": state, "method": "Split conformal Ridge", "limit_mm": track["permitted_mm"],
            "cycle": cycle, **model}


def hold(conn, item, reason):
    conn.execute("UPDATE travel_orders SET status='model_hold' WHERE id=%s", (item,))
    return {"state": "model_hold", "reason": reason}
