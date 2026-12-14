"""Rule 3: next task in walking order, never revealing the check digit."""
import pytest

from app.picking import NotFound, PickError, next_task, start_order


def test_first_task_is_the_earliest_stop_on_the_walk(conn):
    start_order(conn, 1)  # ORD-1001: rice@1, napkins@2, mozzarella@14, fries@17
    nxt = next_task(conn, 1)
    assert nxt["picks_left"] == 4
    t = nxt["task"]
    assert (t["code"], t["aisle"], t["bay"], t["level"]) == ("A01-01-1", "A01", 1, 1)
    assert (t["sku"], t["name"], t["unit"], t["qty_requested"]) == ("10001", "Long grain rice 25 lb bag", "each", 2)


def test_next_task_moves_along_the_walk(conn):
    start_order(conn, 1)
    first = next_task(conn, 1)["task"]["task_id"]
    conn.execute("UPDATE pick_tasks SET status = 'picked', qty_picked = qty_requested WHERE id = %s", (first,))
    nxt = next_task(conn, 1)
    assert nxt["picks_left"] == 3
    assert nxt["task"]["code"] == "A01-02-1"  # napkins, stop 2


def test_no_pending_tasks_means_no_task(conn):
    start_order(conn, 1)
    conn.execute("UPDATE pick_tasks SET status = 'picked', qty_picked = qty_requested WHERE order_id = 1")
    assert next_task(conn, 1)["picks_left"] == 0
    assert next_task(conn, 1)["task"] is None


def test_order_must_be_started_first(conn):
    with pytest.raises(PickError, match="hasn't been started"):
        next_task(conn, 1)
    with pytest.raises(NotFound):
        next_task(conn, 999)


def test_route_never_returns_the_check_digit(client):
    client.post("/orders/1/start")
    response = client.get("/orders/1/next-task")
    assert response.status_code == 200
    assert "check_digit" not in response.text
    assert "482" not in response.text  # A01-01-1's check digit
    assert response.json()["task"]["code"] == "A01-01-1"
