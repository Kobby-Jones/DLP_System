"""Integration tests for the ML endpoints: inference, scanning, model registry.

These load the real trained artifacts from the ml/ package, so they exercise the
full cross-package model-loading path — not mocks.
"""


def _h(token):
    return {"Authorization": f"Bearer {token}"}


def test_predict_requires_auth(client):
    assert client.post("/api/v1/predict/classify", json={"text": "x"}).status_code == 401


def test_classify_endpoint(client, admin_token):
    r = client.post(
        "/api/v1/predict/classify",
        headers=_h(admin_token),
        json={"text": "PAYROLL REGISTER net pay gross salary SSNIT PAYE employee deductions GRA"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["predicted_class"] == "payroll"
    assert body["sensitivity_label"] == "sensitive"
    assert 0.0 <= body["confidence"] <= 1.0
    assert abs(sum(body["class_probabilities"].values()) - 1.0) < 1e-2


def test_behaviour_endpoint_flags_extreme(client, admin_token):
    anomaly = client.post(
        "/api/v1/predict/behaviour",
        headers=_h(admin_token),
        json={
            "role": "staff", "action": "usb_insert", "channel": "usb",
            "file_count": 180, "total_size_bytes": 900000000, "hour": 3,
            "day_of_week": 6, "sensitivity_score": 0.98, "recent_sensitive_count": 35,
        },
    ).json()
    normal = client.post(
        "/api/v1/predict/behaviour",
        headers=_h(admin_token),
        json={
            "role": "accountant", "action": "file_access", "channel": "local",
            "file_count": 1, "total_size_bytes": 120000, "hour": 10,
            "day_of_week": 2, "sensitivity_score": 0.1, "recent_sensitive_count": 1,
        },
    ).json()
    assert anomaly["is_anomaly"] is True
    assert normal["risk_level"] == "normal"
    assert anomaly["anomaly_score"] < normal["anomaly_score"]


def test_scan_persists_and_lists(client, admin_token):
    r = client.post(
        "/api/v1/files/scan",
        headers=_h(admin_token),
        json={"text": "INVOICE bill to total due VAT payment terms net 30 quantity unit price",
              "file_name": "acme_invoice.pdf"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["file_id"] and body["classification_id"]
    assert body["predicted_class"] == "invoice"

    listing = client.get("/api/v1/files", headers=_h(admin_token))
    assert listing.status_code == 200
    assert any(f["file_name"] == "acme_invoice.pdf" for f in listing.json()["items"])


def test_model_sync_list_activate(client, admin_token):
    synced = client.post("/api/v1/models/sync", headers=_h(admin_token))
    assert synced.status_code == 200, synced.text
    models = client.get("/api/v1/models", headers=_h(admin_token)).json()
    # Expect at least the two document classifiers + the behaviour detector.
    types = {m["model_type"] for m in models}
    assert "document_classifier" in types and "behaviour_detector" in types

    # Activate a document classifier and confirm exclusivity within its type.
    doc_models = [m for m in models if m["model_type"] == "document_classifier"]
    target = doc_models[0]
    act = client.post(f"/api/v1/models/{target['id']}/activate", headers=_h(admin_token))
    assert act.status_code == 200
    refreshed = client.get("/api/v1/models", headers=_h(admin_token)).json()
    active_docs = [m for m in refreshed if m["model_type"] == "document_classifier" and m["is_active"]]
    assert len(active_docs) == 1 and active_docs[0]["id"] == target["id"]
