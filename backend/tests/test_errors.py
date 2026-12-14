"""Rule 7: picker mistakes come back as 400 with a clear message, and change
nothing. ORD-1001's first task is rice at A01-01-1 (check 482), qty 2."""
import pytest


@pytest.fixture
def rice(client):
    client.post("/orders/1/start")
    return client.get("/orders/1/next-task").json()["task"]["task_id"]


def rice_on_hand(client):
    return client.get("/locations/A01-01-1").json()["contents"][0]["quantity"]


def confirm(client, task_id, check_digit, qty):
    return client.post(f"/pick-tasks/{task_id}/confirm", json={"check_digit": check_digit, "qty_picked": qty})


def test_wrong_check_digit(client, rice):
    r = confirm(client, rice, 111, 2)
    assert (r.status_code, r.json()) == (400, {"detail": "Wrong check digit for A01-01-1"})
    assert rice_on_hand(client) == 40


def test_quantity_too_high(client, rice):
    r = confirm(client, rice, 482, 5)
    assert (r.status_code, r.json()) == (400, {"detail": "Picked 5 but this pick is only for 2"})
    assert rice_on_hand(client) == 40


def test_task_already_picked(client, rice):
    assert confirm(client, rice, 482, 2).status_code == 200
    r = confirm(client, rice, 482, 2)
    assert (r.status_code, r.json()) == (400, {"detail": f"Task {rice} at A01-01-1 is already picked"})
    assert rice_on_hand(client) == 38  # lowered once, not twice


def test_errors_are_documented_on_docs(client):
    spec = client.get("/openapi.json").json()
    responses = spec["paths"]["/pick-tasks/{task_id}/confirm"]["post"]["responses"]
    assert {"200", "400", "404"} <= responses.keys()
