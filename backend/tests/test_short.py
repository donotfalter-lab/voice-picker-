"""Rule 5: shorts. The picker takes what's there, the task is marked short,
the slot goes to 0, a drop is requested, and the picker moves on.

ORD-1001 walk: rice A01-01-1 (482), napkins A01-02-1 (317) task for 5 of 8
  (5 in slot, 40 in reserve), mozzarella C01-03-1 (924), fries F01-01-1 (871).
ORD-1002: chicken F01-02-1 (535) task for 2 of 4, nothing in reserve.
"""
import pytest

from app.picking import PickError, confirm_pick, next_task, start_order


def task_at(conn, order_id, code):
    return conn.execute(
        """
        SELECT t.id FROM pick_tasks t JOIN locations l ON l.id = t.location_id
        WHERE t.order_id = %s AND l.code = %s
        """,
        (order_id, code),
    ).fetchone()["id"]


def on_hand(conn, code):
    return conn.execute(
        "SELECT quantity FROM inventory inv JOIN locations l ON l.id = inv.location_id WHERE l.code = %s",
        (code,),
    ).fetchone()["quantity"]


def open_drops(conn):
    return conn.execute(
        """
        SELECT l.code, d.pick_task_id FROM drop_requests d
        JOIN locations l ON l.id = d.to_location_id
        WHERE d.status = 'open' ORDER BY d.id
        """
    ).fetchall()


def test_short_marks_task_zeroes_slot_and_requests_a_drop(conn):
    start_order(conn, 1)
    rice = task_at(conn, 1, "A01-01-1")  # wants 2, system says 40 there
    r = confirm_pick(conn, rice, 482, 1)  # picker only found 1
    assert (r.status, r.qty_picked, r.short_by, r.line_short_by) == ("short", 1, 1, 1)
    assert r.slot_quantity_left == 0 and on_hand(conn, "A01-01-1") == 0
    assert r.drop_requested is False  # rice has nothing in reserve
    status = conn.execute("SELECT status FROM pick_tasks WHERE id = %s", (rice,)).fetchone()["status"]
    assert status == "short"


def test_short_sends_the_picker_on_to_the_next_stop_not_another_slot(conn):
    start_order(conn, 1)
    napkins = task_at(conn, 1, "A01-02-1")  # 5 of 8 already promised; drop opened at start
    confirm_pick(conn, task_at(conn, 1, "A01-01-1"), 482, 2)
    r = confirm_pick(conn, napkins, 317, 3)  # picker found only 3 of the 5
    assert (r.status, r.short_by, r.line_short_by) == ("short", 2, 5)
    assert r.drop_requested is True
    assert on_hand(conn, "A01-02-1") == 0
    assert on_hand(conn, "A01-02-3") == 40  # reserve untouched: that's the driver's job
    # Exactly one open drop for the napkin slot (the one from allocation, reused).
    assert [d["code"] for d in open_drops(conn)] == ["A01-02-1"]
    # Next stop is mozzarella, never the reserve slot or a second napkin stop.
    nxt = next_task(conn, 1)
    assert nxt["task"]["code"] == "C01-03-1"
    assert nxt["picks_left"] == 2


def test_short_with_stock_in_reserve_opens_a_drop_linked_to_the_task(conn):
    start_order(conn, 1)
    fries = task_at(conn, 1, "F01-01-1")  # wants 6 of 20; 30 more in reserve
    r = confirm_pick(conn, fries, 871, 4)
    assert (r.status, r.short_by, r.drop_requested) == ("short", 2, True)
    napkins = task_at(conn, 1, "A01-02-1")
    assert [(d["code"], d["pick_task_id"]) for d in open_drops(conn)] == [
        ("A01-02-1", napkins),  # opened at start: slot couldn't cover the line
        ("F01-01-1", fries),    # opened by this short
    ]


def test_picking_zero_is_a_short(conn):
    start_order(conn, 2)
    chicken = task_at(conn, 2, "F01-02-1")  # 2 of 4 promised; nothing in reserve
    r = confirm_pick(conn, chicken, 535, 0)
    assert (r.status, r.qty_picked, r.line_short_by, r.drop_requested) == ("short", 0, 4, False)
    assert on_hand(conn, "F01-02-1") == 0


def test_short_still_needs_the_right_check_digit(conn):
    start_order(conn, 1)
    with pytest.raises(PickError, match="Wrong check digit"):
        confirm_pick(conn, task_at(conn, 1, "A01-01-1"), 111, 1)
    assert on_hand(conn, "A01-01-1") == 40


def test_short_through_the_route(client):
    client.post("/orders/1/start")
    t = client.get("/orders/1/next-task").json()["task"]["task_id"]
    r = client.post(f"/pick-tasks/{t}/confirm", json={"check_digit": 482, "qty_picked": 1})
    assert r.status_code == 200
    assert r.json() == {
        "task_id": t, "status": "short", "qty_picked": 1, "slot_quantity_left": 0,
        "short_by": 1, "line_short_by": 1, "drop_requested": False, "order_complete": False,
    }
