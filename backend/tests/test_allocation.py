"""Rule 1: allocation. Seed order lines used (from db/seed.sql):
  line 1  ORD-1001 rice      2  (40 in pick slot A01-01-1)
  line 2  ORD-1001 napkins   8  (5 in pick slot A01-02-1, 40 in reserve A01-02-3)
  line 7  ORD-1002 chicken   4  (2 in pick slot F01-02-1, nothing in reserve)
"""
from app.picking import allocate_line


def slot_code(conn, task_id):
    return conn.execute(
        "SELECT l.code FROM pick_tasks t JOIN locations l ON l.id = t.location_id WHERE t.id = %s",
        (task_id,),
    ).fetchone()["code"]


def test_line_in_stock_gets_one_task_for_the_full_quantity(conn):
    a = allocate_line(conn, 1)
    assert (a.qty_allocated, a.short_by, a.drop_request_id) == (2, 0, None)
    assert slot_code(conn, a.pick_task_id) == "A01-01-1"


def test_pick_slot_too_small_asks_for_what_is_there_and_requests_a_drop(conn):
    a = allocate_line(conn, 2)
    assert (a.qty_allocated, a.short_by) == (5, 3)
    assert slot_code(conn, a.pick_task_id) == "A01-02-1"  # never the reserve slot
    drop = conn.execute(
        "SELECT l.code, d.status FROM drop_requests d JOIN locations l ON l.id = d.to_location_id WHERE d.id = %s",
        (a.drop_request_id,),
    ).fetchone()
    assert drop == {"code": "A01-02-1", "status": "open"}


def test_nothing_in_reserve_means_short_with_no_drop(conn):
    a = allocate_line(conn, 7)
    assert (a.qty_allocated, a.short_by, a.drop_request_id) == (2, 2, None)


def test_available_subtracts_cases_already_promised_to_pending_tasks(conn):
    first = allocate_line(conn, 2)  # claims all 5 napkins in the pick slot
    # A second order wants 3 napkins too.
    line_id = conn.execute(
        """
        INSERT INTO order_lines (order_id, item_id, quantity)
        SELECT 3, id, 3 FROM items WHERE sku = '10006'
        RETURNING id
        """
    ).fetchone()["id"]
    second = allocate_line(conn, line_id)
    assert (second.qty_allocated, second.pick_task_id) == (0, None)
    assert second.short_by == 3
    # Same open drop for the slot is reused, not duplicated.
    assert second.drop_request_id == first.drop_request_id
    assert conn.execute("SELECT count(*) AS n FROM drop_requests").fetchone()["n"] == 1
