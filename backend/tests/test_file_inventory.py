"""The dashboard's "Files scanned" tile: agent ingestion must build a file
inventory, not just behaviour events.

Before the inventory service existed the `files` table was written only by the
manual POST /files/scan endpoint, so on a live deployment the tile read 0 no
matter how much the agents reported.
"""


def _h(token):
    return {"Authorization": f"Bearer {token}"}


def _enroll(client, hostname):
    return client.post("/api/v1/agent/enroll", json={
        "enrollment_secret": "change_me", "hostname": hostname,
        "user_email": "admin@dlpsystem.com", "agent_version": "0.9.0",
    }).json()["agent_token"]


def _files_scanned(client, admin_token):
    return client.get("/api/v1/dashboard/stats", headers=_h(admin_token)).json()["files_scanned"]


def test_agent_events_populate_files_scanned(client, admin_token):
    token = _enroll(client, "ws-inventory-1")
    before = _files_scanned(client, admin_token)

    response = client.post("/api/v1/agent/events", headers=_h(token), json={"events": [{
        "action": "file_copy", "channel": "usb", "file_count": 2,
        "total_size_bytes": 2048, "sensitivity_score": 0.9,
        "file_name": "payroll_march.xlsx (+1 more)",
        "files": [
            {"name": "payroll_march.xlsx", "hash": "a" * 64, "size": 1024},
            {"name": "tax_return.pdf", "hash": "b" * 64, "size": 1024},
        ],
    }]})

    assert response.status_code == 200
    assert _files_scanned(client, admin_token) == before + 2


def test_the_same_file_is_not_counted_twice(client, admin_token):
    token = _enroll(client, "ws-inventory-2")
    event = {"events": [{
        "action": "file_copy", "channel": "usb", "file_name": "ledger.xlsx",
        "files": [{"name": "ledger.xlsx", "hash": "c" * 64, "size": 512}],
    }]}

    client.post("/api/v1/agent/events", headers=_h(token), json=event)
    after_first = _files_scanned(client, admin_token)
    client.post("/api/v1/agent/events", headers=_h(token), json=event)

    assert _files_scanned(client, admin_token) == after_first


def test_print_jobs_count_even_though_they_have_no_hash(client, admin_token):
    """A printed document has no bytes on disk; it still leaves the building."""
    token = _enroll(client, "ws-inventory-3")
    before = _files_scanned(client, admin_token)

    client.post("/api/v1/agent/events", headers=_h(token), json={"events": [{
        "action": "print", "channel": "printer", "file_name": "board_pack.pdf",
        "files": [{"name": "board_pack.pdf", "hash": None, "size": 40960}],
    }]})

    assert _files_scanned(client, admin_token) == before + 1


def test_older_agents_without_a_file_list_still_count(client, admin_token):
    token = _enroll(client, "ws-inventory-4")
    before = _files_scanned(client, admin_token)

    client.post("/api/v1/agent/events", headers=_h(token), json={"events": [
        {"action": "file_access", "channel": "local", "file_name": "invoice_881.pdf"},
        # A burst summary name is not a real file; counting it would be worse
        # than counting nothing.
        {"action": "file_copy", "channel": "usb", "file_count": 60,
         "file_name": "payroll_0.xlsx (+59 more)"},
        # Device insertions and clipboard activity are not files at all.
        {"action": "usb_insert", "channel": "usb", "file_name": "E:\\"},
        {"action": "clipboard", "channel": "local"},
    ]})

    assert _files_scanned(client, admin_token) == before + 1


def test_inventory_failure_never_breaks_event_ingestion(client, admin_token, monkeypatch):
    """The behaviour event is the security-relevant part of the request."""
    from app.services import file_inventory

    monkeypatch.setattr(
        file_inventory, "_upsert",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("disk on fire")),
    )
    token = _enroll(client, "ws-inventory-5")

    response = client.post("/api/v1/agent/events", headers=_h(token), json={"events": [{
        "action": "file_copy", "channel": "usb", "sensitivity_score": 0.9,
        "file_name": "payroll.xlsx",
        "files": [{"name": "payroll.xlsx", "hash": "d" * 64, "size": 10}],
    }]})

    assert response.status_code == 200
    assert response.json()["accepted"] == 1
    assert response.json()["decisions"][0]["response"]  # decision still made
