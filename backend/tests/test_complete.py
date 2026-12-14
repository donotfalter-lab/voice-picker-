"""Rule 6: the order completes when no pending picks are left."""
import threading

import psycopg
from psycopg.rows import dict_row

from app.picking import confirm_pick, next_task, start_order
from tests.conftest import TEST_DATABASE_URL

CHECK = {"A01-01-1": 482, "A01-02-1": 317, "C01-03-1": 924, "F01-01-1": 871}


def order_status(conn, order_id):
    return conn.execute("SELECT status FROM orders WHERE id = %s", (order_id,)).fetchone()["status"]


def test_order_stays_picking_until_the_last_pick_then_completes(conn):
    start_order(conn, 1)
    results = []
    while (nxt := next_task(conn, 1))["task"]:
        t = nxt["task"]
        results.append(confirm_pick(conn, t["task_id"], CHECK[t["code"]], t["qty_requested"]))
        if nxt["picks_left"] > 1:
            assert order_status(conn, 1) == "picking"
    assert [r.order_complete for r in results] == [False, False, False, True]
    assert order_status(conn, 1) == "complete"


def test_a_short_on_the_last_pick_still_completes_the_order(conn):
    start_order(conn, 1)
    while (nxt := next_task(conn, 1))["picks_left"] > 1:
        t = nxt["task"]
        confirm_pick(conn, t["task_id"], CHECK[t["code"]], t["qty_requested"])
    last = next_task(conn, 1)["task"]  # fries, wants 6
    r = confirm_pick(conn, last["task_id"], CHECK[last["code"]], 2)
    assert (r.status, r.order_complete) == ("short", True)
    assert order_status(conn, 1) == "complete"


def test_order_with_nothing_to_pick_completes_on_start(conn):
    start_order(conn, 2)  # ORD-1002 takes both chicken cases
    order_id = conn.execute(
        "INSERT INTO orders (order_number, customer) VALUES ('ORD-9002', 'Test') RETURNING id"
    ).fetchone()["id"]
    conn.execute(
        "INSERT INTO order_lines (order_id, item_id, quantity) SELECT %s, id, 3 FROM items WHERE sku = '10011'",
        (order_id,),
    )
    started = start_order(conn, order_id)
    assert started.status == "complete"
    assert started.lines[0].short_by == 3
    assert order_status(conn, order_id) == "complete"


def test_last_two_picks_confirmed_at_the_same_moment_still_complete_the_order(conn):
    start_order(conn, 1)
    for _ in range(2):  # pick rice and napkins first
        t = next_task(conn, 1)["task"]
        confirm_pick(conn, t["task_id"], CHECK[t["code"]], t["qty_requested"])
    remaining = conn.execute(
        """
        SELECT t.id, t.qty_requested, l.code FROM pick_tasks t
        JOIN locations l ON l.id = t.location_id
        WHERE t.order_id = 1 AND t.status = 'pending'
        """
    ).fetchall()
    conn.commit()
    assert len(remaining) == 2

    def confirm(task):
        with psycopg.connect(TEST_DATABASE_URL, row_factory=dict_row) as c:
            confirm_pick(c, task["id"], CHECK[task["code"]], task["qty_requested"])

    threads = [threading.Thread(target=confirm, args=(t,)) for t in remaining]
    for th in threads:
        th.start()
    for th in threads:
        th.join(timeout=5)

    assert order_status(conn, 1) == "complete"


def test_full_walk_through_the_api(client):
    assert client.post("/orders/1/start").json()["status"] == "picking"
    while (nxt := client.get("/orders/1/next-task").json())["task"]:
        t = nxt["task"]
        assert "check_digit" not in t
        assert client.post(f"/pick-tasks/{t['task_id']}/verify-location",
                           json={"check_digit": CHECK[t["code"]]}).json() == {"ok": True}
        r = client.post(f"/pick-tasks/{t['task_id']}/confirm",
                        json={"check_digit": CHECK[t["code"]], "qty_picked": t["qty_requested"]})
        assert r.status_code == 200
        assert r.json()["order_complete"] == (nxt["picks_left"] == 1)
    assert client.get("/orders/1").json()["status"] == "complete"
