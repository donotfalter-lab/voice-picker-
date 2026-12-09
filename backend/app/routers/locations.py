from fastapi import APIRouter, HTTPException

from app.db import get_conn
from app.schemas import LocationDetail

router = APIRouter(prefix="/locations", tags=["locations"])


@router.get(
    "/{code}",
    response_model=LocationDetail,
    responses={404: {"description": "Location not found"}},
)
def get_location(code: str):
    """One slot: where it is, which item it's assigned to, and what's in it."""
    code = code.upper()  # accept a01-02-1 as well as A01-02-1
    with get_conn() as conn:
        # LEFT JOIN explained: a pick slot is assigned to one item
        # (locations.item_id); join items to get that item's sku. LEFT so open
        # slots and reserve slots (item_id NULL) still come back, with
        # assigned_sku NULL.
        location = conn.execute(
            """
            SELECT l.code, l.zone, l.aisle, l.bay, l.level, l.slot_type,
                   l.check_digit, l.pick_sequence, i.sku AS assigned_sku
            FROM locations l
            LEFT JOIN items i ON i.id = l.item_id
            WHERE l.code = %s
            """,
            (code,),
        ).fetchone()
        if location is None:
            raise HTTPException(status_code=404, detail=f"Location {code} not found")

        # JOIN explained: inventory rows in this slot, joined to items for
        # sku/name, and to locations so we can filter by the slot's code.
        location["contents"] = conn.execute(
            """
            SELECT i.sku, i.name, i.unit, inv.quantity
            FROM inventory inv
            JOIN items i     ON i.id = inv.item_id
            JOIN locations l ON l.id = inv.location_id
            WHERE l.code = %s
            ORDER BY i.sku
            """,
            (code,),
        ).fetchall()
    return location
