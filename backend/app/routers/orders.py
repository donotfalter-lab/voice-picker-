from fastapi import APIRouter, HTTPException

from app.db import get_conn
from app.schemas import OrderDetail, OrderSummary

router = APIRouter(prefix="/orders", tags=["orders"])


@router.get("", response_model=list[OrderSummary])
def list_orders():
    """Every order with its status and how many lines it has."""
    # LEFT JOIN explained: pair each order with its order_lines rows, then
    # GROUP BY order so COUNT(ol.id) counts that order's lines. LEFT (not
    # inner) JOIN keeps an order that has no lines yet; it shows 0 instead of
    # disappearing. COUNT(ol.id) skips the NULL that row gets, so 0 is right.
    sql = """
        SELECT o.id, o.order_number, o.customer, o.status, o.created_at,
               COUNT(ol.id) AS line_count
        FROM orders o
        LEFT JOIN order_lines ol ON ol.order_id = o.id
        GROUP BY o.id
        ORDER BY o.id
    """
    with get_conn() as conn:
        return conn.execute(sql).fetchall()


@router.get(
    "/{order_id}",
    response_model=OrderDetail,
    responses={404: {"description": "Order not found"}},
)
def get_order(order_id: int):
    """One order plus its lines."""
    with get_conn() as conn:
        order = conn.execute(
            "SELECT id, order_number, customer, status, created_at FROM orders WHERE id = %s",
            (order_id,),
        ).fetchone()
        if order is None:
            raise HTTPException(status_code=404, detail=f"Order {order_id} not found")

        # JOIN explained: order_lines only stores item_id; joining items on
        # that id brings in the sku and name for each line.
        order["lines"] = conn.execute(
            """
            SELECT ol.id AS line_id, i.sku, i.name, ol.quantity
            FROM order_lines ol
            JOIN items i ON i.id = ol.item_id
            WHERE ol.order_id = %s
            ORDER BY ol.id
            """,
            (order_id,),
        ).fetchall()
    return order
