def login(client, username="admin"):
    return client.post("/api/auth/login", json={"username": username, "password": "pw"})


def make_list(client, name="Einkaufsliste"):
    response = client.post("/api/shopping/lists", json={"name": name})
    assert response.status_code == 201
    return response.get_json()["list"]


def make_item(client, list_id, name, **extra):
    payload = {"list_id": list_id, "name": name, **extra}
    response = client.post("/api/shopping/items", json=payload)
    assert response.status_code == 201
    return response.get_json()


def test_shopping_requires_login(client):
    assert client.get("/api/shopping").status_code == 401
    assert client.post("/api/shopping/lists", json={"name": "X"}).status_code == 401


def test_viewer_can_read_but_not_write(client):
    login(client, "viewer")
    assert client.get("/api/shopping").status_code == 200
    assert client.post("/api/shopping/lists", json={"name": "X"}).status_code == 403
    assert (
        client.post("/api/shopping/items", json={"list_id": 1, "name": "X"}).status_code
        == 403
    )


def test_lists_crud_and_empty_lists_persist(client):
    login(client)
    first = make_list(client, "  Einkaufsliste  ")
    assert first["name"] == "Einkaufsliste"
    assert first["position"] == 0
    assert first["item_count"] == 0

    second = make_list(client, "Anschaffungen")
    assert second["position"] == 1

    # List names are unique case-insensitively.
    duplicate = client.post("/api/shopping/lists", json={"name": "einkaufsliste"})
    assert duplicate.status_code == 400
    assert "already exists" in duplicate.get_json()["error"]

    # Empty lists are part of the bundle.
    data = client.get("/api/shopping").get_json()
    assert [item["name"] for item in data["lists"]] == ["Einkaufsliste", "Anschaffungen"]

    renamed = client.put(
        f"/api/shopping/lists/{first['id']}", json={"name": "Wocheneinkauf"}
    )
    assert renamed.status_code == 200
    assert renamed.get_json()["list"]["name"] == "Wocheneinkauf"

    assert client.delete(f"/api/shopping/lists/{second['id']}").status_code == 200
    data = client.get("/api/shopping").get_json()
    assert [item["name"] for item in data["lists"]] == ["Wocheneinkauf"]


def test_list_order_is_persisted(client):
    login(client)
    first = make_list(client, "A")
    second = make_list(client, "B")
    third = make_list(client, "C")

    response = client.put(
        "/api/shopping/lists/order",
        json={"list_ids": [third["id"], first["id"]]},
    )
    assert response.status_code == 200
    assert [item["name"] for item in response.get_json()["lists"]] == ["C", "A", "B"]

    data = client.get("/api/shopping").get_json()
    assert [item["name"] for item in data["lists"]] == ["C", "A", "B"]
    assert [item["position"] for item in data["lists"]] == [0, 1, 2]

    # Unknown or duplicate ids are rejected without changing the order.
    assert (
        client.put(
            "/api/shopping/lists/order", json={"list_ids": [second["id"], second["id"]]}
        ).status_code
        == 400
    )
    assert (
        client.put("/api/shopping/lists/order", json={"list_ids": [999]}).status_code == 400
    )


def test_item_crud_templates_and_ordering(client):
    login(client)
    shopping_list = make_list(client)

    milk = make_item(
        client,
        shopping_list["id"],
        "Milch",
        quantity="2 l",
        is_regular=True,
    )
    assert milk["item"]["list_name"] == "Einkaufsliste"
    assert milk["item"]["is_regular"] is True
    assert milk["template"]["name"] == "Milch"

    # Case-insensitive deduplication: no second template.
    again = make_item(
        client, shopping_list["id"], "milch", is_regular=True
    )
    assert again["template"]["id"] == milk["template"]["id"]

    bread = make_item(client, shopping_list["id"], "Brot")
    assert bread["template"] is None

    data = client.get("/api/shopping").get_json()
    assert data["lists"][0]["item_count"] == 3
    assert data["lists"][0]["open_count"] == 3
    assert data["lists"][0]["template_count"] == 1
    assert [template["name"] for template in data["templates"]] == ["Milch"]

    # Complete an item: it stays in the bundle but is no longer open.
    done = client.put(
        f"/api/shopping/items/{bread['item']['id']}", json={"is_done": True}
    )
    assert done.status_code == 200
    assert done.get_json()["item"]["is_done"] is True
    assert client.get("/api/shopping").get_json()["lists"][0]["open_count"] == 2

    # Ordering is independent per list and includes the completed item.
    order = client.put(
        "/api/shopping/items/order",
        json={
            "list_id": shopping_list["id"],
            "item_ids": [bread["item"]["id"], milk["item"]["id"], again["item"]["id"]],
        },
    )
    assert order.status_code == 200
    assert [item["id"] for item in order.get_json()["items"]] == [
        bread["item"]["id"],
        milk["item"]["id"],
        again["item"]["id"],
    ]
    ordered = client.get("/api/shopping").get_json()["items"]
    assert [item["id"] for item in ordered] == [
        bread["item"]["id"],
        milk["item"]["id"],
        again["item"]["id"],
    ]

    # Deleting an item leaves its template alone.
    assert client.delete(f"/api/shopping/items/{milk['item']['id']}").status_code == 200
    templates = client.get("/api/shopping/templates").get_json()["items"]
    assert [template["name"] for template in templates] == ["Milch"]


def test_items_can_move_between_lists(client):
    login(client)
    first = make_list(client, "Einkaufsliste")
    second = make_list(client, "Anschaffungen")
    one = make_item(client, first["id"], "Milch")
    two = make_item(client, first["id"], "Brot")
    other = make_item(client, second["id"], "Fahrrad")

    moved = client.put(
        f"/api/shopping/items/{one['item']['id']}", json={"list_id": second["id"]}
    )
    assert moved.status_code == 200
    assert moved.get_json()["item"]["list_id"] == second["id"]
    assert moved.get_json()["item"]["position"] == 1

    data = client.get("/api/shopping").get_json()
    by_list = {item["id"]: item for item in data["lists"]}
    assert by_list[first["id"]]["item_count"] == 1
    assert by_list[second["id"]]["item_count"] == 2

    second_items = [item for item in data["items"] if item["list_id"] == second["id"]]
    assert [item["id"] for item in second_items] == [
        other["item"]["id"],
        one["item"]["id"],
    ]


def test_delete_list_cascades_items_and_templates(client):
    login(client)
    shopping_list = make_list(client)
    created = make_item(client, shopping_list["id"], "Milch", is_regular=True)
    assert created["template"] is not None

    assert client.delete(f"/api/shopping/lists/{shopping_list['id']}").status_code == 200
    data = client.get("/api/shopping").get_json()
    assert data == {"lists": [], "items": [], "templates": []}
    assert client.get("/api/shopping/templates").get_json()["items"] == []


def test_unknown_lists_and_items_are_rejected(client):
    login(client)
    shopping_list = make_list(client)
    item = make_item(client, shopping_list["id"], "Milch")

    assert (
        client.post(
            "/api/shopping/items", json={"list_id": 999, "name": "X"}
        ).status_code
        == 400
    )
    assert (
        client.put(
            f"/api/shopping/items/{item['item']['id']}", json={"list_id": 999}
        ).status_code
        == 400
    )
    assert client.put("/api/shopping/items/999", json={"is_done": True}).status_code == 404
    assert (
        client.put(
            "/api/shopping/items/order",
            json={"list_id": shopping_list["id"], "item_ids": [999]},
        ).status_code
        == 400
    )
    assert client.delete("/api/shopping/templates/999").status_code == 404
    assert client.delete("/api/shopping/lists/999").status_code == 404


def test_template_delete_keeps_existing_items(client):
    login(client)
    shopping_list = make_list(client)
    created = make_item(client, shopping_list["id"], "Milch", is_regular=True)

    assert (
        client.delete(f"/api/shopping/templates/{created['template']['id']}").status_code
        == 200
    )
    assert client.get("/api/shopping/templates").get_json()["items"] == []
    items = client.get("/api/shopping").get_json()["items"]
    assert [item["name"] for item in items] == ["Milch"]
    assert items[0]["is_regular"] is True


def test_shopping_seed_is_idempotent(app):
    from app.models import ShoppingItem, ShoppingList, ShoppingTemplate
    from app.seed import seed_shopping

    seed_shopping()
    seed_shopping()

    assert ShoppingList.query.count() == 2
    assert ShoppingItem.query.count() == 8
    assert ShoppingTemplate.query.count() == 7
    assert ShoppingItem.query.filter_by(is_done=True).count() == 2
