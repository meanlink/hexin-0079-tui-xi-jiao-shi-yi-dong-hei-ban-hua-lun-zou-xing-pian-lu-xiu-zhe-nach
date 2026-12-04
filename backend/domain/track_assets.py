from core.errors import DomainError


def frame(conn,code):
    row=conn.execute("SELECT b.*,p.tread,p.spacing_cm FROM board_frames b JOIN caster_pairs p ON p.code=b.caster_pair "
                     "WHERE b.code=%s",(code,)).fetchone()
    if row is None:
        raise DomainError(404,"Synthetic blackboard frame not found")
    return row


def track(conn,code):
    row=conn.execute("SELECT * FROM chalk_tracks WHERE code=%s",(code,)).fetchone()
    if row is None:
        raise DomainError(404,"Chalk guide track not found")
    return row


def history(conn):
    return conn.execute(
        "SELECT e.*,p.tread,p.spacing_cm,t.grade_milli FROM travel_examples e "
        "JOIN caster_pairs p ON p.code=e.caster_pair "
        "JOIN chalk_tracks t ON t.code=e.track_code "
        "WHERE NOT EXISTS (SELECT 1 FROM sample_withdrawals w WHERE w.reference=e.reference) "
        "ORDER BY e.reference",
    ).fetchall()


def withdrawal(conn, reference):
    return conn.execute(
        "SELECT w.reference,w.reason,w.withdrawn_by,w.withdrawn_at,u.username AS withdrawn_by_name "
        "FROM sample_withdrawals w JOIN users u ON u.id=w.withdrawn_by WHERE w.reference=%s",
        (reference,),
    ).fetchone()
