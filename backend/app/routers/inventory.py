from fastapi import APIRouter

from app.db import get_conn
from app.schemas import InventoryRow

router = APIRouter(prefix="/inventory", tags=["inventory"])


@router.get("", response_model=list[InventoryRow])
def list_inventory():
    """Every stocked slot (pick and reserve), in walking order."""
    # JOIN explained: each inventory row holds a location_id and an item_id.
    # Joining locations brings in the slot's code/zone/check digit, and
    # joining items brings in the sku/name. Sorted by pick_sequence so it
    # reads like the walk; reserve slots have no pick_sequence (NULL) and
    # Postgres puts NULLs last when sorting ascending, so reserve comes last.
    sql = """
        SELECT l.code, l.zone, l.slot_type, l.check_digit, l.pick_sequence,
               i.sku, i.name, inv.quantity
        FROM inventory inv
        JOIN locations l ON l.id = inv.location_id
        JOIN items i     ON i.id = inv.item_id
        ORDER BY l.pick_sequence, l.code
    """
    with get_conn() as conn:
        return conn.execute(sql).fetchall()
