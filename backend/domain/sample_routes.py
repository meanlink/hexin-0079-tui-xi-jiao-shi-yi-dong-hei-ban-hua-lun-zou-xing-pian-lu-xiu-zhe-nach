from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from core.errors import DomainError
from domain import track_assets, withdrawals
from domain.contracts import WithdrawIn

router = APIRouter(prefix="/travel-examples", tags=["Simulation samples and withdrawals"])


@router.get("")
def list_samples(_user=Depends(allow())):
    with transaction() as conn:
        return conn.execute(
            "SELECT e.reference,e.caster_pair,e.track_code,e.speed,e.trim_setting,e.deviation_mm,"
            "e.calibration,w.withdrawn_at IS NOT NULL AS withdrawn,w.reason AS withdrawal_reason "
            "FROM travel_examples e LEFT JOIN sample_withdrawals w ON w.reference=e.reference "
            "ORDER BY e.reference"
        ).fetchall()


@router.get("/withdrawals/{reference}")
def withdrawal_detail(reference: str, _user=Depends(allow())):
    with transaction() as conn:
        row = track_assets.withdrawal(conn, reference)
        if row is None:
            raise DomainError(404, "No withdrawal recorded for this sample")
        return row


@router.get("/{reference}")
def sample_detail(reference: str, _user=Depends(allow())):
    with transaction() as conn:
        row = conn.execute(
            "SELECT e.*,w.withdrawn_at IS NOT NULL AS withdrawn,w.reason AS withdrawal_reason "
            "FROM travel_examples e LEFT JOIN sample_withdrawals w ON w.reference=e.reference "
            "WHERE e.reference=%s",
            (reference,),
        ).fetchone()
        if row is None:
            raise DomainError(404, "Simulation sample not found")
        return row


@router.post("/{reference}/withdrawal", status_code=201)
def withdraw(reference: str, body: WithdrawIn, user=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return withdrawals.withdraw(conn, reference, body.reason, user["id"])
