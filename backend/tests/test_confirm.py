"""Rule 4: verify location + confirm a pick.

ORD-1001's first task is rice at A01-01-1 (check digit 482), qty 2, 40 on hand.
"""
import threading

import psycopg
import pytest
from psycopg.rows import dict_row

from app.picking import NotFound, PickError, confirm_pick, next_task, start_order, verify_location
from tests.conftest import TEST_DATABASE_URL

RICE_CHECK = 482


def rice_task(conn):
    start_order(conn, 1)
    return next_task(conn, 1)["task"]["task_id"]


def rice_on_hand(conn):
    return conn.execute(
        "SELECT quantity FROM inventory inv JOIN locations l ON l.id = inv.location_id WHERE l.code = 'A01-01-1'"
    ).fetchone()["quantity"]


def task_row(conn, task_id):
    return conn.execute("SELECT status, qty_picked, picked_at FROM pick_tasks WHERE id = %s", (task_id,)).fetchone()


def test_confirm_lowers_inventory_and_marks_the_task_picked(conn):
    t = rice_task(conn)
    result = confirm_pick(conn, t, RICE_CHECK, 2)
    assert (result.status, result.qty_picked, result.slot_quantity_left) == ("picked", 2, 38)
    assert rice_on_hand(conn) == 38
    row = task_row(conn, t)
    assert (row["status"], row["qty_picked"]) == ("picked", 2)
    assert row["picked_at"] is not None
    assert next_task(conn, 1)["task"]["code"] == "A01-02-1"  # on to napkins


@pytest.mark.parametrize(
    "check_digit, qty, message",
    [
        (111, 2, "Wrong check digit for A01-01-1"),
        (RICE_CHECK, 3, "Picked 3 but this pick is only for 2"),
        (RICE_CHECK, -1, "can't be negative"),
    ],
)
def test_picker_mistakes_are_rejected_and_change_nothing(conn, check_digit, qty, message):
    t = rice_task(conn)
    with pytest.raises(PickError, match=message):
        confirm_pick(conn, t, check_digit, qty)
    assert rice_on_hand(conn) == 40
    assert task_row(conn, t)["status"] == "pending"


def test_a_task_cannot_be_confirmed_twice(conn):
    t = rice_task(conn)
    confirm_pick(conn, t, RICE_CHECK, 2)
    with pytest.raises(PickError, match="already picked"):
        confirm_pick(conn, t, RICE_CHECK, 2)
    assert rice_on_hand(conn) == 38


def test_unknown_task(conn):
    with pytest.raises(NotFound, match="Pick task 999 not found"):
        confirm_pick(conn, 999, RICE_CHECK, 1)


def test_verify_location(conn):
    t = rice_task(conn)
    assert verify_location(conn, t, RICE_CHECK) is True
    assert verify_location(conn, t, 111) is False


def test_routes(client):
    client.post("/orders/1/start")
    t = client.get("/orders/1/next-task").json()["task"]["task_id"]

    assert client.post(f"/pick-tasks/{t}/verify-location", json={"check_digit": 111}).json() == {"ok": False}
    assert client.post(f"/pick-tasks/{t}/verify-location", json={"check_digit": RICE_CHECK}).json() == {"ok": True}

    bad = client.post(f"/pick-tasks/{t}/confirm", json={"check_digit": 111, "qty_picked": 2})
    assert bad.status_code == 400
    assert bad.json() == {"detail": "Wrong check digit for A01-01-1"}
    assert "482" not in bad.text  # the error never reveals the right digit

    ok = client.post(f"/pick-tasks/{t}/confirm", json={"check_digit": RICE_CHECK, "qty_picked": 2})
    assert ok.status_code == 200
    assert ok.json() == {
        "task_id": t, "status": "picked", "qty_picked": 2, "slot_quantity_left": 38,
        "short_by": 0, "line_short_by": 0, "drop_requested": False, "order_complete": False,
    }

    again = client.post(f"/pick-tasks/{t}/confirm", json={"check_digit": RICE_CHECK, "qty_picked": 2})
    assert again.status_code == 400
    assert client.post("/pick-tasks/999/confirm", json={"check_digit": 1, "qty_picked": 1}).status_code == 404


def test_double_tap_confirm_lowers_inventory_only_once(conn):
    """Two confirms for the same task at the same moment (e.g. a network
    retry). The task lock makes the second wait, then see 'picked' and fail."""
    t = rice_task(conn)
    conn.commit()

    results = []

    def confirm():
        with psycopg.connect(TEST_DATABASE_URL, row_factory=dict_row) as c:
            try:
                confirm_pick(c, t, RICE_CHECK, 2)
                results.append("ok")
            except PickError:
                results.append("rejected")

    threads = [threading.Thread(target=confirm) for _ in range(2)]
    for th in threads:
        th.start()
    for th in threads:
        th.join(timeout=5)

    assert sorted(results) == ["ok", "rejected"]
    assert rice_on_hand(conn) == 38  # 40 - 2, not 36
