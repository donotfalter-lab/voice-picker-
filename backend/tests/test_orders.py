def test_list_orders_returns_the_three_seeded_orders(client):
    response = client.get("/orders")
    assert response.status_code == 200
    orders = response.json()
    assert [o["order_number"] for o in orders] == ["ORD-1001", "ORD-1002", "ORD-1003"]
    assert [o["line_count"] for o in orders] == [4, 3, 4]


def test_unknown_order_id_returns_404(client):
    response = client.get("/orders/99999")
    assert response.status_code == 404
    assert response.json() == {"detail": "Order 99999 not found"}


def test_order_detail_lists_its_lines(client):
    response = client.get("/orders/1")
    assert response.status_code == 200
    lines = response.json()["lines"]
    assert [(l["sku"], l["quantity"]) for l in lines] == [
        ("10001", 2), ("10006", 8), ("10008", 3), ("10010", 6),
    ]


def test_unknown_location_returns_404(client):
    response = client.get("/locations/Z99-99-9")
    assert response.status_code == 404
    assert response.json() == {"detail": "Location Z99-99-9 not found"}
