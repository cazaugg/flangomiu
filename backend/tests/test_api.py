import io
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime


def login(client, username="admin", password="pw"):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def png_bytes(color="#EE6C5A"):
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (24, 24), color).save(buffer, "PNG")
    buffer.seek(0)
    return buffer


def test_health(client):
    assert client.get("/api/health").status_code == 200


def test_write_requires_auth(client):
    assert client.post("/api/events", json={"title": "X"}).status_code == 401


def test_login_sets_persistent_cookie(client):
    cookie = login(client).headers.get("Set-Cookie", "")
    # A permanent session sets an expiry so the login survives browser
    # restarts for PERMANENT_SESSION_LIFETIME (default: 30 days).
    expires = [part for part in cookie.split(";") if part.strip().startswith("Expires=")][0]
    expiry = parsedate_to_datetime(expires.split("=", 1)[1].strip())
    assert timedelta(days=29) < expiry - datetime.now(timezone.utc) < timedelta(days=31)


def test_viewer_cannot_write(client):
    login(client, "viewer")
    assert client.post("/api/events", json={"title": "X"}).status_code == 403


def test_create_and_list_event(client):
    login(client)
    response = client.post("/api/events", json={"title": "Zoo", "kind": "event_excursion"})
    assert response.status_code == 201
    assert response.get_json()["event"]["kind"] == "event_excursion"
    items = client.get("/api/events?kind=events").get_json()["items"]
    assert [item["title"] for item in items] == ["Zoo"]


def test_task_completion_is_derived_from_time(client):
    login(client)
    client.post("/api/tasks", json={"title": "Alt", "stop": "2000-01-01T00:00:00"})
    client.post("/api/tasks", json={"title": "Neu", "stop": "2999-01-01T00:00:00"})
    items = client.get("/api/tasks?status=all").get_json()["items"]
    by_title = {item["title"]: item for item in items}
    assert by_title["Alt"]["is_done"] is True
    assert by_title["Neu"]["is_done"] is False

    open_items = client.get("/api/tasks?status=open").get_json()["items"]
    assert [item["title"] for item in open_items] == ["Neu"]


def test_private_tasks_are_visible_only_to_their_author(client):
    login(client, "admin")
    private = client.post("/api/tasks", json={"title": "Geheim", "private": True}).get_json()["task"]
    public = client.post("/api/tasks", json={"title": "Gemeinsam", "private": False}).get_json()["task"]
    assert private["private"] is True
    assert public["private"] is False

    # The author sees both; the read-only role and other writers do not see
    # the private one.
    titles = {item["title"] for item in client.get("/api/tasks").get_json()["items"]}
    assert titles == {"Geheim", "Gemeinsam"}

    for username in ("editor", "viewer"):
        login(client, username)
        titles = {item["title"] for item in client.get("/api/tasks").get_json()["items"]}
        assert "Geheim" not in titles
        assert "Gemeinsam" in titles

        # Private tasks are also hidden from the generic event endpoints.
        event_titles = {item["title"] for item in client.get("/api/events").get_json()["items"]}
        assert "Geheim" not in event_titles
        assert client.get(f"/api/events/{private['id']}").status_code == 404
        assert client.put(f"/api/events/{private['id']}", json={"title": "X"}).status_code in (403, 404)
        assert client.delete(f"/api/events/{private['id']}").status_code in (403, 404)

    login(client, "editor")
    assert client.put(f"/api/tasks/{private['id']}", json={"title": "X"}).status_code == 404
    assert client.delete(f"/api/tasks/{private['id']}").status_code == 404

    # Its author can still change it, including making it public.
    login(client, "admin")
    updated = client.put(f"/api/tasks/{private['id']}", json={"private": False}).get_json()["task"]
    assert updated["private"] is False
    login(client, "editor")
    titles = {item["title"] for item in client.get("/api/tasks").get_json()["items"]}
    assert "Geheim" in titles


def test_diary_generates_real_birthday_events(client):
    login(client)
    client.post("/api/people", json={"name": "Mia", "birthday": "2015-06-21"})
    items = client.get("/api/diary?year=2026").get_json()["items"]
    birthdays = [item for item in items if item["kind"] == "event_birthday"]
    assert len(birthdays) == 1
    assert birthdays[0]["title"] == "Geburtstag von Mia"
    assert birthdays[0]["start"][:10] == "2026-06-21"

    # Idempotent: a second call creates nothing new.
    again = client.get("/api/diary?year=2026").get_json()["items"]
    assert len([i for i in again if i["kind"] == "event_birthday"]) == 1


def test_diary_years_reports_covers(client):
    login(client)
    event = client.post(
        "/api/events",
        json={"title": "Ferien", "kind": "event_vacation", "start": "2025-07-12T00:00:00"},
    ).get_json()["event"]
    client.post(
        f"/api/events/{event['id']}/pictures",
        data={"files": [(png_bytes(), "strand.png")]},
        content_type="multipart/form-data",
    )
    years = client.get("/api/diary/years").get_json()["items"]
    assert any(entry["cover"] for entry in years)


def test_event_images_upload_caption_reorder_delete(client):
    login(client)
    event = client.post("/api/events", json={"title": "Zoo"}).get_json()["event"]

    uploaded = client.post(
        f"/api/events/{event['id']}/pictures",
        data={"files": [(png_bytes(), "a.png"), (png_bytes("#6E9B6B"), "b.png")]},
        content_type="multipart/form-data",
    )
    assert uploaded.status_code == 201
    pictures = uploaded.get_json()["event"]["pictures"]
    assert len(pictures) == 2

    first_id = pictures[0]["id"]
    caption = client.patch(f"/api/pictures/{first_id}", json={"description": "Am Eingang"})
    assert caption.get_json()["picture"]["description"] == "Am Eingang"

    client.put(
        f"/api/events/{event['id']}/pictures/order",
        json={"picture_ids": [pictures[1]["id"], first_id]},
    )
    reordered = client.get(f"/api/events/{event['id']}").get_json()["event"]["pictures"]
    assert [p["id"] for p in reordered] == [pictures[1]["id"], first_id]

    client.delete(f"/api/events/{event['id']}/pictures/{first_id}")
    remaining = client.get(f"/api/events/{event['id']}").get_json()["event"]["pictures"]
    assert [p["id"] for p in remaining] == [pictures[1]["id"]]


def test_delete_person_removes_birthday_events(client):
    login(client)
    person = client.post("/api/people", json={"name": "Anna", "birthday": "1990-01-05"}).get_json()["person"]
    assert client.get("/api/diary?year=2026").get_json()["items"]
    client.delete(f"/api/people/{person['id']}")
    remaining = [i for i in client.get("/api/diary?year=2026").get_json()["items"] if i["kind"] == "event_birthday"]
    assert remaining == []


def test_pin_requires_text_or_image(client):
    login(client)
    response = client.post(
        "/api/pins",
        data={"author": "Nur ein Name"},
        content_type="multipart/form-data",
    )
    assert response.status_code == 400


def test_pin_tags_people_and_permissions(app, client):
    login(client)
    anna = client.post("/api/people", json={"name": "Anna"}).get_json()["person"]
    mia = client.post("/api/people", json={"name": "Mia"}).get_json()["person"]
    created = client.post(
        "/api/pins",
        data={
            "text": "Wo wir sind, ist vorne.",
            "author": "Lukas",
            "tags": "Zitat, Familie, zitat",
            "people_ids": f"{anna['id']},{mia['id']}",
        },
        content_type="multipart/form-data",
    )
    assert created.status_code == 201
    pin = created.get_json()["pin"]
    assert [person["name"] for person in pin["people"]] == ["Anna", "Mia"]
    assert [tag["name"] for tag in pin["tags"]] == ["Familie", "Zitat"]

    login(client, "editor")
    other = client.post(
        "/api/pins",
        data={"text": "Auch ein Zitat", "tags": "familie"},
        content_type="multipart/form-data",
    ).get_json()["pin"]
    assert [tag["name"] for tag in other["tags"]] == ["Familie"]

    # Every writer may change any pin; there is no owner restriction.
    edited = client.put(
        f"/api/pins/{pin['id']}",
        data={"text": "Vom Editor geändert"},
        content_type="multipart/form-data",
    )
    assert edited.status_code == 200
    assert edited.get_json()["pin"]["text"] == "Vom Editor geändert"
    assert [person["name"] for person in edited.get_json()["pin"]["people"]] == ["Anna", "Mia"]

    login(client, "viewer")
    assert client.get("/api/pins").status_code == 200
    assert (
        client.post(
            "/api/pins",
            data={"text": "Nur Lesen"},
            content_type="multipart/form-data",
        ).status_code
        == 403
    )

    login(client)
    updated = client.put(
        f"/api/pins/{pin['id']}",
        data={"text": "Wo wir sind, ist vorne!", "tags": "Erinnerung", "people_ids": ""},
        content_type="multipart/form-data",
    ).get_json()["pin"]
    assert updated["text"] == "Wo wir sind, ist vorne!"
    assert updated["people"] == []
    assert [tag["name"] for tag in updated["tags"]] == ["Erinnerung"]

    with app.app_context():
        from app.models import Tag

        assert Tag.query.filter_by(name="Zitat").first() is None
        assert Tag.query.filter_by(name="Familie").first() is not None

    login(client, "editor")
    assert client.delete(f"/api/pins/{pin['id']}").status_code == 200


def test_pin_image_upload_replace_remove_and_delete(app, client):
    login(client)
    pin = client.post(
        "/api/pins",
        data={"text": "Bild-Pin", "file": (png_bytes(), "pin.png")},
        content_type="multipart/form-data",
    ).get_json()["pin"]
    assert pin["image"] is not None
    picture_id = pin["image"]["id"]
    assert client.get(f"/api/pictures/{picture_id}/file").status_code == 200

    # An invalid update must not remove the existing image file.
    invalid = client.put(
        f"/api/pins/{pin['id']}",
        data={"text": "", "remove_image": "1"},
        content_type="multipart/form-data",
    )
    assert invalid.status_code == 400
    assert client.get(f"/api/pictures/{picture_id}/file").status_code == 200

    replacement = client.put(
        f"/api/pins/{pin['id']}",
        data={"text": "Neues Bild", "file": (png_bytes("#6E9B6B"), "neu.png")},
        content_type="multipart/form-data",
    ).get_json()["pin"]
    assert replacement["image"]["id"] != picture_id
    assert client.get(f"/api/pictures/{picture_id}/file").status_code == 404
    new_picture_id = replacement["image"]["id"]

    removed = client.put(
        f"/api/pins/{pin['id']}",
        data={"text": "Ohne Bild", "remove_image": "1"},
        content_type="multipart/form-data",
    ).get_json()["pin"]
    assert removed["image"] is None
    assert client.get(f"/api/pictures/{new_picture_id}/file").status_code == 404

    with_image = client.put(
        f"/api/pins/{pin['id']}",
        data={"text": "Wieder mit Bild", "file": (png_bytes(), "zurueck.png")},
        content_type="multipart/form-data",
    ).get_json()["pin"]
    last_picture_id = with_image["image"]["id"]
    assert client.delete(f"/api/pins/{pin['id']}").status_code == 200
    assert client.get(f"/api/pictures/{last_picture_id}/file").status_code == 404
    assert client.get("/api/pins").get_json()["items"] == []


def test_people_crud(client):
    login(client)
    created = client.post("/api/people", json={"name": "Anna"}).get_json()["person"]
    client.put(f"/api/people/{created['id']}", json={"name": "Anna M."})
    items = client.get("/api/people").get_json()["items"]
    by_id = {item["id"]: item for item in items}
    assert by_id[created["id"]]["name"] == "Anna M."
    assert client.delete(f"/api/people/{created['id']}").status_code == 200
    names = [item["name"] for item in client.get("/api/people").get_json()["items"]]
    assert "Anna M." not in names


def test_people_requires_login(client):
    assert client.get("/api/people").status_code == 401
    login(client, "viewer")
    assert client.get("/api/people").status_code == 200


def test_account_lifecycle(client):
    login(client)
    person = client.post("/api/people", json={"name": "Mia"}).get_json()["person"]
    assert person["account"] is None

    created = client.post(
        f"/api/people/{person['id']}/account",
        json={"username": "mia", "password": "geheim123", "role": "read"},
    )
    assert created.status_code == 201
    assert created.get_json()["person"]["account"] == {"username": "mia", "role": "read"}

    # The new account can log in and is read-only.
    assert client.post(
        "/api/auth/login", json={"username": "mia", "password": "geheim123"}
    ).status_code == 200
    assert client.post("/api/events", json={"title": "X"}).status_code == 403

    # Promote to write access.
    login(client)
    updated = client.put(f"/api/people/{person['id']}/account", json={"role": "write"})
    assert updated.status_code == 200
    assert updated.get_json()["person"]["account"]["role"] == "write"
    login(client, "mia")
    assert client.post("/api/events", json={"title": "X"}).status_code == 201

    # Admin password reset.
    login(client)
    assert (
        client.put(
            f"/api/people/{person['id']}/account/password", json={"password": "neuespasswort"}
        ).status_code
        == 200
    )
    assert client.post(
        "/api/auth/login", json={"username": "mia", "password": "geheim123"}
    ).status_code == 401
    assert client.post(
        "/api/auth/login", json={"username": "mia", "password": "neuespasswort"}
    ).status_code == 200

    # Remove the login again: the person stays, the account is gone.
    login(client)
    removed = client.delete(f"/api/people/{person['id']}/account")
    assert removed.status_code == 200
    assert removed.get_json()["person"]["account"] is None
    items = client.get("/api/people").get_json()["items"]
    assert any(item["id"] == person["id"] for item in items)
    assert client.post(
        "/api/auth/login", json={"username": "mia", "password": "neuespasswort"}
    ).status_code == 401


def test_account_management_requires_admin(client):
    # Write users create "no login" people only.
    login(client, "editor")
    person = client.post("/api/people", json={"name": "Nur Person"}).get_json()["person"]
    assert person["account"] is None
    assert (
        client.post(
            f"/api/people/{person['id']}/account",
            json={"username": "np", "password": "geheim123", "role": "write"},
        ).status_code
        == 403
    )

    # Read users can neither create people nor manage accounts.
    login(client, "viewer")
    assert client.post("/api/people", json={"name": "Nope"}).status_code == 403
    assert (
        client.post(
            f"/api/people/{person['id']}/account",
            json={"username": "np", "password": "geheim123", "role": "write"},
        ).status_code
        == 403
    )


def test_account_validation(client):
    login(client)
    person = client.post("/api/people", json={"name": "Mia"}).get_json()["person"]
    url = f"/api/people/{person['id']}/account"

    assert (
        client.post(url, json={"username": "", "password": "geheim123", "role": "read"}).status_code
        == 400
    )
    assert (
        client.post(url, json={"username": "mia", "password": "kurz", "role": "read"}).status_code
        == 400
    )
    assert (
        client.post(url, json={"username": "mia", "password": "geheim123", "role": "chef"}).status_code
        == 400
    )
    # Usernames must be unique.
    assert (
        client.post(url, json={"username": "editor", "password": "geheim123", "role": "read"}).status_code
        == 400
    )
    # Unknown person.
    assert (
        client.post(
            "/api/people/9999/account",
            json={"username": "mia", "password": "geheim123", "role": "read"},
        ).status_code
        == 404
    )


def test_lockout_protection(client):
    login(client)
    me = client.get("/api/auth/me").get_json()["user"]
    admin_id = me["id"]
    account_url = f"/api/people/{admin_id}/account"

    # Nobody may demote or remove their own login, or delete their own person.
    assert client.put(account_url, json={"role": "read"}).status_code == 400
    assert client.delete(account_url).status_code == 400
    assert client.delete(f"/api/people/{admin_id}").status_code == 400

    # A second admin exists: demoting the first one is allowed now.
    helper = client.post("/api/people", json={"name": "Zweit"}).get_json()["person"]
    assert (
        client.post(
            f"/api/people/{helper['id']}/account",
            json={"username": "zweit", "password": "geheim123", "role": "admin"},
        ).status_code
        == 201
    )
    login(client, "zweit", password="geheim123")
    assert client.put(account_url, json={"role": "write"}).status_code == 200

    # The last admin must stay an admin.
    assert client.put(f"/api/people/{helper['id']}/account", json={"role": "read"}).status_code == 400
    assert client.delete(f"/api/people/{helper['id']}/account").status_code == 400
    assert client.delete(f"/api/people/{helper['id']}").status_code == 400


def test_write_user_cannot_delete_person_with_login(client):
    login(client)
    person = client.post("/api/people", json={"name": "Mia"}).get_json()["person"]
    client.post(
        f"/api/people/{person['id']}/account",
        json={"username": "mia", "password": "geheim123", "role": "write"},
    )
    login(client, "editor")
    assert client.delete(f"/api/people/{person['id']}").status_code == 403
    login(client)
    assert client.delete(f"/api/people/{person['id']}").status_code == 200


def test_delete_blocked_when_person_has_content(client):
    login(client)
    person = client.post("/api/people", json={"name": "Mia"}).get_json()["person"]
    event = client.post(
        "/api/events", json={"title": "Zoo", "people_ids": [person["id"]]}
    ).get_json()["event"]

    blocked = client.delete(f"/api/people/{person['id']}")
    assert blocked.status_code == 409

    # Nothing was altered: person, event and participation survive.
    items = client.get("/api/people").get_json()["items"]
    assert any(item["id"] == person["id"] and item["has_content"] for item in items)
    stored = client.get(f"/api/events/{event['id']}").get_json()["event"]
    assert stored["title"] == "Zoo"
    assert [p["id"] for p in stored["people"]] == [person["id"]]


def test_delete_blocked_when_birthday_has_photo(client):
    login(client)
    person = client.post("/api/people", json={"name": "Mia", "birthday": "2015-06-21"}).get_json()["person"]
    items = client.get("/api/diary?year=2026").get_json()["items"]
    birthday = next(item for item in items if item["kind"] == "event_birthday")
    assert birthday["picture_count"] == 0

    # An empty auto-generated birthday does not block deletion...
    assert client.delete(f"/api/people/{person['id']}").status_code == 200

    # ...but one carrying photos is protected content.
    person = client.post("/api/people", json={"name": "Mia", "birthday": "2015-06-21"}).get_json()["person"]
    client.get("/api/diary?year=2026")
    items = client.get("/api/diary?year=2026").get_json()["items"]
    birthday = next(item for item in items if item["kind"] == "event_birthday")
    client.post(
        f"/api/events/{birthday['id']}/pictures",
        data={"files": [(png_bytes(), "fest.png")]},
        content_type="multipart/form-data",
    )
    assert client.delete(f"/api/people/{person['id']}").status_code == 409
    items = client.get("/api/diary?year=2026").get_json()["items"]
    assert any(item["kind"] == "event_birthday" and item["picture_count"] > 0 for item in items)


def test_delete_person_removes_pin_assignments(client):
    login(client)
    person = client.post("/api/people", json={"name": "Mia"}).get_json()["person"]
    client.post(
        f"/api/people/{person['id']}/account",
        json={"username": "mia", "password": "geheim123", "role": "write"},
    )
    login(client, "mia", password="geheim123")
    client.post(
        "/api/pins",
        data={"text": "Mein Zitat", "people_ids": str(person["id"])},
        content_type="multipart/form-data",
    )

    login(client)
    pins = client.get("/api/pins").get_json()["items"]
    assert [item["name"] for item in pins[0]["people"]] == ["Mia"]
    # Assignments are labels, not content: the pin survives the deletion.
    assert client.delete(f"/api/people/{person['id']}").status_code == 200
    pins = client.get("/api/pins").get_json()["items"]
    assert pins[0]["people"] == []


def test_people_list_reports_has_content(client):
    login(client)
    person = client.post("/api/people", json={"name": "Mia"}).get_json()["person"]
    items = client.get("/api/people").get_json()["items"]
    entry = next(item for item in items if item["id"] == person["id"])
    assert entry["has_content"] is False

    client.post("/api/events", json={"title": "Zoo", "people_ids": [person["id"]]})
    items = client.get("/api/people").get_json()["items"]
    entry = next(item for item in items if item["id"] == person["id"])
    assert entry["has_content"] is True


def test_change_own_password(client):
    login(client, "editor")
    wrong = client.put(
        "/api/auth/password", json={"current_password": "nope", "new_password": "neuespasswort"}
    )
    assert wrong.status_code == 403
    short = client.put(
        "/api/auth/password", json={"current_password": "pw", "new_password": "kurz"}
    )
    assert short.status_code == 400

    ok = client.put(
        "/api/auth/password", json={"current_password": "pw", "new_password": "neuespasswort"}
    )
    assert ok.status_code == 200
    assert client.post("/api/auth/login", json={"username": "editor", "password": "pw"}).status_code == 401
    assert (
        client.post("/api/auth/login", json={"username": "editor", "password": "neuespasswort"}).status_code
        == 200
    )


def test_me_reports_role(client):
    login(client, "viewer")
    user = client.get("/api/auth/me").get_json()["user"]
    assert user["role"] == "read"
    assert user["name"] == "Viewer"
    login(client)
    assert client.get("/api/auth/me").get_json()["user"]["role"] == "admin"
