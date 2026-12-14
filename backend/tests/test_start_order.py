"""Rule 2: starting an order (order lock + slot/inventory locks)."""
import threading
import time

import psycopg
import pytest
from psycopg.rows import dict_row

from app.picking import NotFound, PickError, start_order
from tests.conftest import TEST_DATABASE_URL


def connect():
    return psycopg.connect(TEST_DATABASE_URL, row_factory=dict_row)


def make_order(order_number, sku, qty):
    """Create and COMMIT an order so other connections can see it."""
    with connect() as c:
        order_id = c.execute(
            "INSERT INTO orders (order_number, customer) VALUES (%s, 'Test Customer') RETURNING id",
            (order_number,),
        ).fetchone()["id"]
        c.execute(
            "INSERT INTO order_lines (order_id, item_id, quantity) SELECT %s, id, %s FROM items WHERE sku = %s",
            (order_id, qty, sku),
        )
    return order_id


def napkins_promised(c):
    # JOIN explained: pending tasks joined to items so we can filter by sku.
    return c.execute(
        """
        SELECT COALESCE(SUM(t.qty_requested), 0) AS n
        FROM pick_tasks t JOIN items i ON i.id = t.item_id
        WHERE i.sku = '10006' AND t.status = 'pending'
        """
    ).fetchone()["n"]


def test_start_creates_tasks_and_sets_order_to_picking(conn):
    started = start_order(conn, 1)  # ORD-1001
    assert started.status == "picking"
    assert [(a.sku, a.qty_allocated, a.short_by) for a in started.lines] == [
        ("10001", 2, 0), ("10006", 5, 3), ("10008", 3, 0), ("10010", 6, 0),
    ]
    assert conn.execute("SELECT status FROM orders WHERE id = 1").fetchone()["status"] == "picking"
    assert conn.execute("SELECT count(*) AS n FROM pick_tasks WHERE order_id = 1").fetchone()["n"] == 4


def test_only_open_orders_can_be_started(conn):
    start_order(conn, 1)
    with pytest.raises(PickError, match="ORD-1001 is already picking"):
        start_order(conn, 1)


def test_unknown_order_cannot_be_started(conn):
    with pytest.raises(NotFound, match="Order 999 not found"):
        start_order(conn, 999)


def test_start_route_status_codes(client):
    assert client.post("/orders/1/start").status_code == 200
    second = client.post("/orders/1/start")
    assert second.status_code == 400
    assert second.json() == {"detail": "Order ORD-1001 is already picking; only open orders can be started"}
    assert client.post("/orders/999/start").status_code == 404


def test_two_orders_started_at_the_same_moment_never_overallocate(fresh_warehouse):
    """ORD-1001 wants 8 napkins, a new order wants 5; only 5 are in the pick slot.

    A starts ORD-1001 but hasn't committed. B starts the other order and must
    WAIT on the slot lock. When A commits, B sees A's 5 promised and gets 0.
    Without the locks both would read "5 free" and 10 would be promised.
    """
    other = make_order("ORD-9001", "10006", 5)

    a = connect()
    start_order(a, 1)  # holds the locks, not committed yet

    b_result = {}

    def start_b():
        with connect() as b:
            b_result["started"] = start_order(b, other)

    thread = threading.Thread(target=start_b)
    thread.start()
    time.sleep(0.5)
    assert thread.is_alive(), "B should be blocked waiting for A's lock"

    a.commit()
    a.close()
    thread.join(timeout=5)
    assert not thread.is_alive()

    b_line = b_result["started"].lines[0]
    assert (b_line.qty_allocated, b_line.short_by) == (0, 5)
    with connect() as c:
        assert napkins_promised(c) == 5  # never more than the slot holds
