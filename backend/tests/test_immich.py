import os
import uuid
from datetime import date, datetime, time, timezone

import pytest
import requests

from app import config as app_config
from app import immich
from app.extensions import db
from app.models import Picture

UUID_1 = "11111111-1111-1111-1111-111111111111"
UUID_2 = "22222222-2222-2222-2222-222222222222"
UUID_3 = "33333333-3333-3333-3333-333333333333"


def login(client, username="admin", password="pw"):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def enable_immich(app):
    app.config["IMMICH_URL"] = "http://immich.test"
    app.config["IMMICH_API_KEY"] = "secret-key"


class FakeResponse:
    def __init__(self, payload=None, status_code=200):
        self.payload = payload
        self.status_code = status_code
        self.closed = False

    def json(self):
        return self.payload

    def close(self):
        self.closed = True


class FakeUpstream:
    def __init__(self, content=b"\xff\xd8\xff\xd9", content_type="image/jpeg"):
        self.status_code = 200
        self.headers = {"Content-Type": content_type, "Content-Length": str(len(content))}
        self.content = content
        self.closed = False

    def iter_content(self, chunk_size=1):
        for index in range(0, len(self.content), chunk_size):
            yield self.content[index : index + chunk_size]

    def close(self):
        self.closed = True


def fake_asset(asset_id, name="strand.jpg", asset_type="IMAGE"):
    return {"id": asset_id, "type": asset_type, "originalFileName": name}


def count_pictures(app):
    with app.app_context():
        return Picture.query.count()


def test_immich_url_and_key_config(monkeypatch, tmp_path):
    monkeypatch.setenv("IMMICH_URL", "https://photos.example.com/api/")
    monkeypatch.setenv("IMMICH_API_KEY", "plain-key")
    monkeypatch.delenv("IMMICH_API_KEY_FILE", raising=False)
    assert app_config._immich_url() == "https://photos.example.com"
    assert app_config._immich_api_key() == "plain-key"

    # A bare hostname defaults to https://; an explicit scheme is kept.
    monkeypatch.setenv("IMMICH_URL", "photos.example.com")
    assert app_config._immich_url() == "https://photos.example.com"
    monkeypatch.setenv("IMMICH_URL", "http://photos.example.com/")
    assert app_config._immich_url() == "http://photos.example.com"

    key_file = tmp_path / "immich_key_test"
    key_file.write_text("file-key\n", encoding="utf-8")
    monkeypatch.setenv("IMMICH_API_KEY_FILE", str(key_file))
    assert app_config._immich_api_key() == "file-key"


def test_immich_disabled_by_default(app, client):
    assert client.get("/api/auth/me").get_json()["immich"] == {"enabled": False}
    login(client)
    assert client.post("/api/auth/login", json={"username": "admin", "password": "pw"}).get_json()[
        "immich"
    ] == {"enabled": False}
    assert client.get("/api/immich/assets").status_code == 503
    assert client.post("/api/pictures/immich", json={"asset_ids": [UUID_1]}).status_code == 503
    event = client.post("/api/events", json={"title": "Ferien"}).get_json()["event"]
    assert (
        client.post(
            f"/api/events/{event['id']}/pictures/immich", json={"asset_ids": [UUID_1]}
        ).status_code
        == 503
    )


def test_immich_flag_enabled(app, client):
    enable_immich(app)
    assert client.get("/api/auth/me").get_json()["immich"] == {"enabled": True}


def test_immich_asset_listing_timeline_and_search(app, client, monkeypatch):
    enable_immich(app)
    login(client)
    calls = []

    def fake_request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        if url.endswith("/api/search/metadata"):
            return FakeResponse(
                {
                    "assets": {
                        "items": [
                            fake_asset(UUID_1, "a.jpg"),
                            fake_asset(UUID_2, "clip.mp4", asset_type="VIDEO"),
                            {"id": "not-a-uuid", "type": "IMAGE", "originalFileName": "x.jpg"},
                        ],
                        "nextPage": "2",
                    }
                }
            )
        if url.endswith("/api/search/smart"):
            # Older Immich versions return the page object without the wrapper.
            return FakeResponse(
                {"items": [fake_asset(UUID_3, "b.jpg")], "nextPage": None}
            )
        raise AssertionError(url)

    monkeypatch.setattr(immich.requests, "request", fake_request)

    timeline = client.get("/api/immich/assets")
    assert timeline.status_code == 200
    body = timeline.get_json()
    assert body["hasMore"] is True
    assert body["items"] == [
        {"id": UUID_1, "name": "a.jpg", "takenAt": ""}
    ]
    method, url, kwargs = calls[0]
    assert method == "post"
    assert url == "http://immich.test/api/search/metadata"
    assert kwargs["json"] == {"page": 1, "size": 60, "type": "IMAGE"}
    assert kwargs["headers"] == {"x-api-key": "secret-key"}
    assert kwargs["verify"] is True

    found = client.get("/api/immich/assets?q=Strand&page=2")
    assert found.status_code == 200
    assert found.get_json() == {
        "items": [{"id": UUID_3, "name": "b.jpg", "takenAt": ""}],
        "hasMore": False,
    }
    method, url, kwargs = calls[1]
    assert url == "http://immich.test/api/search/smart"
    assert kwargs["json"] == {"query": "Strand", "page": 2, "size": 60}


def test_immich_asset_listing_date_filters(app, client, monkeypatch):
    enable_immich(app)
    login(client)
    calls = []

    def fake_request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        return FakeResponse(
            {"assets": {"items": [fake_asset(UUID_1, "a.jpg")], "nextPage": None}}
        )

    monkeypatch.setattr(immich.requests, "request", fake_request)

    def local_utc(day, end_of_day):
        local = datetime.combine(day, time.max if end_of_day else time.min).astimezone()
        return local.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

    expected_after = local_utc(date(2025, 3, 1), False)
    expected_before = local_utc(date(2025, 3, 31), True)

    timeline = client.get("/api/immich/assets?from=2025-03-01&to=2025-03-31")
    assert timeline.status_code == 200
    timeline_body = calls[0][2]["json"]
    assert timeline_body["takenAfter"] == expected_after
    assert timeline_body["takenBefore"] == expected_before

    found = client.get(
        "/api/immich/assets?q=Sommer&from=2025-03-01&to=2025-03-31&page=2"
    )
    assert found.status_code == 200
    assert calls[1][1].endswith("/api/search/smart")
    search_body = calls[1][2]["json"]
    assert search_body["query"] == "Sommer"
    assert search_body["takenAfter"] == expected_after
    assert search_body["takenBefore"] == expected_before

    # Only one bound may be set, and full ISO datetimes pass through unchanged.
    one_sided = client.get("/api/immich/assets?from=2025-03-01T12:00:00Z")
    assert one_sided.status_code == 200
    one_sided_body = calls[2][2]["json"]
    assert one_sided_body["takenAfter"] == "2025-03-01T12:00:00Z"
    assert "takenBefore" not in one_sided_body

    for query in ("from=not-a-date", "to=2025-13-40", "from=2025-04-01&to=2025-03-01"):
        response = client.get(f"/api/immich/assets?{query}")
        assert response.status_code == 400, query
    assert len(calls) == 3


def test_immich_rejects_invalid_and_oversized_selections(app, client, monkeypatch):
    enable_immich(app)
    login(client)

    def fail_request(*args, **kwargs):
        raise AssertionError("Immich must not be called for invalid input")

    monkeypatch.setattr(immich.requests, "request", fail_request)

    assert client.get("/api/immich/thumb/not-a-uuid").status_code == 400
    for payload in (
        {"asset_ids": []},
        {"asset_ids": ["../../etc/passwd"]},
        {"asset_ids": [str(uuid.uuid4()) for _ in range(51)]},
    ):
        response = client.post("/api/pictures/immich", json=payload)
        assert response.status_code == 400, payload
    assert count_pictures(app) == 0


def test_immich_import_fetches_metadata_and_proxies_bytes(app, client, monkeypatch):
    enable_immich(app)
    login(client)
    upstreams = []

    def fake_request(method, url, **kwargs):
        if url.endswith(f"/api/assets/{UUID_1}"):
            assert method == "get"
            return FakeResponse(fake_asset(UUID_1, "strand.jpg"))
        if url.endswith(f"/api/assets/{UUID_1}/original"):
            upstream = FakeUpstream()
            upstreams.append(upstream)
            return upstream
        if url.endswith(f"/api/assets/{UUID_1}/thumbnail"):
            assert kwargs["params"] == {"size": "thumbnail"}
            upstream = FakeUpstream(content=b"thumb", content_type="image/webp")
            upstreams.append(upstream)
            return upstream
        raise AssertionError(url)

    monkeypatch.setattr(immich.requests, "request", fake_request)

    response = client.post("/api/pictures/immich", json={"asset_ids": [UUID_1, UUID_1]})
    assert response.status_code == 201
    pictures = response.get_json()["pictures"]
    assert len(pictures) == 1
    picture = pictures[0]
    assert picture["name"] == "strand.jpg"
    assert picture["url"] == f"/api/pictures/{picture['id']}/file"
    assert picture["thumb"] == f"/api/pictures/{picture['id']}/thumb"

    with app.app_context():
        row = db.session.get(Picture, picture["id"])
        assert row.is_immich
        assert row.immich_asset_id == UUID_1
        assert row.path == f"immich:{UUID_1}"
        assert row.thumb_path is None
    assert os.listdir(app.config["UPLOAD_FOLDER"]) == []

    original = client.get(picture["url"])
    assert original.status_code == 200
    assert original.data == b"\xff\xd8\xff\xd9"
    assert original.headers["Content-Type"] == "image/jpeg"
    assert original.headers["Cache-Control"].startswith("public, max-age=31536000")
    assert upstreams[0].closed

    thumb = client.get(picture["thumb"])
    assert thumb.status_code == 200
    assert thumb.data == b"thumb"
    assert thumb.headers["Content-Type"] == "image/webp"
    assert upstreams[1].closed

    deleted = client.delete(f"/api/pictures/{picture['id']}")
    assert deleted.status_code == 200
    assert count_pictures(app) == 0
    assert os.listdir(app.config["UPLOAD_FOLDER"]) == []


def test_immich_event_import_is_all_or_nothing_and_sets_cover(app, client, monkeypatch):
    enable_immich(app)
    login(client)
    event = client.post("/api/events", json={"title": "Ferien"}).get_json()["event"]

    def fake_request(method, url, **kwargs):
        if url.endswith(f"/api/assets/{UUID_1}"):
            return FakeResponse(fake_asset(UUID_1, "a.jpg"))
        if url.endswith(f"/api/assets/{UUID_2}"):
            return FakeResponse(fake_asset(UUID_2, "clip.mp4", asset_type="VIDEO"))
        if url.endswith(f"/api/assets/{UUID_3}"):
            return FakeResponse(fake_asset(UUID_3, "b.jpg"))
        raise AssertionError(url)

    monkeypatch.setattr(immich.requests, "request", fake_request)

    rejected = client.post(
        f"/api/events/{event['id']}/pictures/immich",
        json={"asset_ids": [UUID_1, UUID_2]},
    )
    assert rejected.status_code == 400
    assert "only images" in rejected.get_json()["error"]
    assert count_pictures(app) == 0
    refreshed = client.get(f"/api/events/{event['id']}").get_json()["event"]
    assert refreshed["pictures"] == []
    assert refreshed["cover"] is None

    imported = client.post(
        f"/api/events/{event['id']}/pictures/immich",
        json={"asset_ids": [UUID_1, UUID_3]},
    )
    assert imported.status_code == 201
    attached = imported.get_json()["event"]
    assert [p["name"] for p in attached["pictures"]] == ["a.jpg", "b.jpg"]
    assert attached["cover"]["id"] == attached["pictures"][0]["id"]
    assert all(p["thumb"].startswith("/api/pictures/") for p in attached["pictures"])
    assert os.listdir(app.config["UPLOAD_FOLDER"]) == []

    removed = client.delete(
        f"/api/events/{event['id']}/pictures/{attached['pictures'][0]['id']}"
    )
    assert removed.status_code == 200
    assert len(removed.get_json()["event"]["pictures"]) == 1
    assert os.listdir(app.config["UPLOAD_FOLDER"]) == []


def test_immich_upstream_errors_map_cleanly(app, client, monkeypatch):
    enable_immich(app)
    login(client)

    def not_found(method, url, **kwargs):
        return FakeResponse({}, status_code=404)

    monkeypatch.setattr(immich.requests, "request", not_found)
    response = client.post("/api/pictures/immich", json={"asset_ids": [UUID_1]})
    assert response.status_code == 404
    assert count_pictures(app) == 0

    def unauthorized(method, url, **kwargs):
        return FakeResponse({}, status_code=401)

    monkeypatch.setattr(immich.requests, "request", unauthorized)
    response = client.post("/api/pictures/immich", json={"asset_ids": [UUID_1]})
    assert response.status_code == 502
    assert "secret-key" not in response.get_json()["error"]

    def unreachable(method, url, **kwargs):
        raise requests.ConnectionError("no route to host")

    monkeypatch.setattr(immich.requests, "request", unreachable)
    response = client.post("/api/pictures/immich", json={"asset_ids": [UUID_1]})
    assert response.status_code == 502
    assert response.get_json()["error"] == "Immich is not reachable"

    def ssl_error(method, url, **kwargs):
        raise requests.exceptions.SSLError("unable to get local issuer certificate")

    monkeypatch.setattr(immich.requests, "request", ssl_error)
    response = client.post("/api/pictures/immich", json={"asset_ids": [UUID_1]})
    assert response.status_code == 502
    assert response.get_json()["error"] == "Immich TLS certificate could not be verified"

    captured = {}

    def no_verify(method, url, **kwargs):
        captured["verify"] = kwargs.get("verify")
        return FakeResponse(fake_asset(UUID_1, "a.jpg"))

    app.config["IMMICH_VERIFY_SSL"] = False
    monkeypatch.setattr(immich.requests, "request", no_verify)
    response = client.post("/api/pictures/immich", json={"asset_ids": [UUID_1]})
    assert response.status_code == 201
    assert captured["verify"] is False
    app.config["IMMICH_VERIFY_SSL"] = True
    monkeypatch.setattr(immich.requests, "request", unreachable)

    # Stored remote pictures also fail cleanly while Immich is down.
    monkeypatch.setattr(immich, "get_asset", lambda asset_id: {
        "id": UUID_1, "name": "a.jpg", "takenAt": "",
    })
    created = client.post("/api/pictures/immich", json={"asset_ids": [UUID_1]}).get_json()
    picture_id = created["pictures"][0]["id"]
    assert client.get(f"/api/pictures/{picture_id}/file").status_code == 502
    assert client.get(f"/api/immich/thumb/{UUID_1}").status_code == 502


def test_immich_import_requires_write_role(app, client, monkeypatch):
    enable_immich(app)

    def unreachable(method, url, **kwargs):
        raise requests.ConnectionError("no route to host")

    monkeypatch.setattr(immich.requests, "request", unreachable)
    login(client, username="viewer")
    # Read-only accounts may browse the picker but not create picture rows.
    assert client.get("/api/immich/assets").status_code == 502
    assert client.post("/api/pictures/immich", json={"asset_ids": [UUID_1]}).status_code == 403


def test_pin_with_immich_image(app, client, monkeypatch):
    enable_immich(app)
    login(client)
    assets = {
        UUID_1: fake_asset(UUID_1, "pin-a.jpg"),
        UUID_2: fake_asset(UUID_2, "pin-b.jpg"),
        UUID_3: fake_asset(UUID_3, "clip.mp4", asset_type="VIDEO"),
    }

    def fake_request(method, url, **kwargs):
        for asset_id, payload in assets.items():
            if url.endswith(f"/api/assets/{asset_id}"):
                return FakeResponse(payload)
        raise AssertionError(url)

    monkeypatch.setattr(immich.requests, "request", fake_request)

    created = client.post("/api/pins", json={"text": "Bild", "immich_asset_id": UUID_1})
    assert created.status_code == 201
    pin = created.get_json()["pin"]
    assert pin["image"]["name"] == "pin-a.jpg"
    assert count_pictures(app) == 1

    # Replacing the pin image drops the previous pin-owned row.
    replaced = client.put(
        f"/api/pins/{pin['id']}", json={"text": "Bild", "immich_asset_id": UUID_2}
    )
    assert replaced.status_code == 200
    new_pin = replaced.get_json()["pin"]
    assert new_pin["image"]["name"] == "pin-b.jpg"
    assert new_pin["image"]["id"] != pin["image"]["id"]
    assert count_pictures(app) == 1

    removed = client.put(f"/api/pins/{pin['id']}", json={"text": "Bild", "remove_image": True})
    assert removed.status_code == 200
    assert removed.get_json()["pin"]["image"] is None
    assert count_pictures(app) == 0

    video = client.post("/api/pins", json={"text": "Clip", "immich_asset_id": UUID_3})
    assert video.status_code == 400
    assert len(client.get("/api/pins").get_json()["items"]) == 1
    assert count_pictures(app) == 0
