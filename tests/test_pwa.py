"""Installable app (PWA): manifest, service worker at site root, offline page, tags on every page."""
import json


def test_manifest(client):
    r = client.get("/manifest.webmanifest")
    assert r.status_code == 200 and "manifest+json" in r.headers["content-type"]
    m = json.loads(r.content)
    assert m["display"] == "standalone"
    assert {"192x192", "512x512"} <= {i["sizes"] for i in m["icons"]}
    assert any(i.get("purpose") == "maskable" for i in m["icons"])


def test_icons_exist(client):
    for icon in json.loads(client.get("/manifest.webmanifest").content)["icons"]:
        assert client.get(icon["src"]).status_code == 200


def test_service_worker_served_from_root(client):
    r = client.get("/sw.js")
    assert r.status_code == 200 and "javascript" in r.headers["content-type"]
    assert r.headers["cache-control"] == "no-cache"   # users get SW updates immediately


def test_service_worker_never_caches_api(client):
    # health data must not sit in the device cache
    assert "/api" not in client.get("/sw.js").text.split("SHELL")[1].split("];")[0]


def test_offline_page(client):
    r = client.get("/offline")
    assert r.status_code == 200 and "offline" in r.text.lower()


def test_every_page_is_installable(client):
    for path in ("/", "/login", "/register", "/patient/dashboard", "/doctor/dashboard", "/admin/dashboard"):
        html = client.get(path).text
        assert 'rel="manifest"' in html and "/static/js/pwa.js" in html, path