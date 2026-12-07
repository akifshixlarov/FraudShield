"""Integration and RBAC tests for Phase 2 Detection API endpoints and rule config validation."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.usefixtures("seeded_module")


def _get_seeded_ids(client: TestClient, headers: dict[str, str]) -> tuple[str, str, str]:
    cust_resp = client.get("/api/v1/customers?limit=1", headers=headers)
    assert cust_resp.status_code == 200
    customer_id = cust_resp.json()["items"][0]["id"]

    tx_resp = client.get(f"/api/v1/transactions?customer_id={customer_id}&limit=1", headers=headers)
    assert tx_resp.status_code == 200
    if tx_resp.json()["items"]:
        transaction_id = tx_resp.json()["items"][0]["id"]
    else:
        any_tx = client.get("/api/v1/transactions?limit=1", headers=headers)
        assert any_tx.status_code == 200
        transaction_id = any_tx.json()["items"][0]["id"]
        customer_id = any_tx.json()["items"][0]["customer_id"]

    login_resp = client.get(
        f"/api/v1/login-events?customer_id={customer_id}&limit=1", headers=headers
    )
    assert login_resp.status_code == 200
    if login_resp.json()["items"]:
        login_event_id = login_resp.json()["items"][0]["id"]
    else:
        any_login = client.get("/api/v1/login-events?limit=1", headers=headers)
        assert any_login.status_code == 200
        login_event_id = any_login.json()["items"][0]["id"]

    return customer_id, transaction_id, login_event_id


def test_detection_endpoints_require_authentication(client: TestClient) -> None:
    missing_id = str(uuid.uuid4())
    assert client.get("/api/v1/detection/rules").status_code == 401
    assert client.get("/api/v1/detection/rules/TXN_VELOCITY").status_code == 401
    assert client.post(f"/api/v1/detection/transactions/{missing_id}/evaluate").status_code == 401
    assert (
        client.post(f"/api/v1/detection/customers/{missing_id}/transactions/evaluate").status_code
        == 401
    )
    assert (
        client.post(
            f"/api/v1/detection/customers/{missing_id}/account-security/evaluate"
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/detection/rules/TXN_VELOCITY/evaluate",
            json={"customer_id": missing_id},
        ).status_code
        == 401
    )
    assert client.patch(f"/api/v1/fraud-rules/{missing_id}", json={"is_enabled": False}).status_code == 401


def test_detection_rules_list_and_get_by_code(
    client: TestClient,
    analyst_headers: dict[str, str],
    admin_headers: dict[str, str],
) -> None:
    for headers in (analyst_headers, admin_headers):
        list_resp = client.get("/api/v1/detection/rules?limit=50", headers=headers)
        assert list_resp.status_code == 200
        body = list_resp.json()
        assert body["total"] == 14
        assert len(body["items"]) == 14

        txn_only = client.get(
            "/api/v1/detection/rules?rule_category=TRANSACTION&is_enabled=true",
            headers=headers,
        )
        assert txn_only.status_code == 200
        assert txn_only.json()["total"] == 7

        detail = client.get("/api/v1/detection/rules/ATO_NEW_DEVICE", headers=headers)
        assert detail.status_code == 200
        assert detail.json()["rule_code"] == "ATO_NEW_DEVICE"
        assert detail.json()["rule_category"] == "ACCOUNT_TAKEOVER"

    assert client.get("/api/v1/detection/rules?limit=0", headers=analyst_headers).status_code == 422
    assert (
        client.get("/api/v1/detection/rules/NON_EXISTENT_RULE", headers=analyst_headers).status_code
        == 404
    )


def test_evaluate_transaction_and_customer_transactions(
    client: TestClient,
    analyst_headers: dict[str, str],
    admin_headers: dict[str, str],
) -> None:
    customer_id, transaction_id, _ = _get_seeded_ids(client, analyst_headers)

    for headers in (analyst_headers, admin_headers):
        resp = client.post(
            f"/api/v1/detection/transactions/{transaction_id}/evaluate",
            headers=headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["evaluated_count"] == 7
        assert len(data["results"]) == 7

        filtered = client.post(
            f"/api/v1/detection/transactions/{transaction_id}/evaluate",
            json={"rule_codes": ["TXN_VELOCITY", "TXN_GEO_ANOMALY"]},
            headers=headers,
        )
        assert filtered.status_code == 200
        assert filtered.json()["evaluated_count"] == 2

        cust_resp = client.post(
            f"/api/v1/detection/customers/{customer_id}/transactions/evaluate",
            json={"limit": 3, "rule_codes": ["TXN_HIGH_AMOUNT_DEVIATION"]},
            headers=headers,
        )
        assert cust_resp.status_code == 200
        assert cust_resp.json()["evaluated_count"] >= 1

    # 404 on missing IDs
    missing_id = str(uuid.uuid4())
    assert (
        client.post(
            f"/api/v1/detection/transactions/{missing_id}/evaluate",
            headers=analyst_headers,
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/detection/customers/{missing_id}/transactions/evaluate",
            headers=analyst_headers,
        ).status_code
        == 404
    )

    # 422 on invalid rule_codes or limit
    assert (
        client.post(
            f"/api/v1/detection/transactions/{transaction_id}/evaluate",
            json={"rule_codes": ["ATO_NEW_DEVICE"]},
            headers=analyst_headers,
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/detection/transactions/{transaction_id}/evaluate",
            json={"rule_codes": ["UNKNOWN_RULE"]},
            headers=analyst_headers,
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/detection/customers/{customer_id}/transactions/evaluate",
            json={"limit": 0},
            headers=analyst_headers,
        ).status_code
        == 422
    )


def test_evaluate_customer_account_security_and_single_rule(
    client: TestClient,
    analyst_headers: dict[str, str],
    admin_headers: dict[str, str],
) -> None:
    customer_id, transaction_id, login_event_id = _get_seeded_ids(client, analyst_headers)

    for headers in (analyst_headers, admin_headers):
        sec_resp = client.post(
            f"/api/v1/detection/customers/{customer_id}/account-security/evaluate",
            json={"rule_codes": ["ATO_NEW_DEVICE", "ATO_FAILED_LOGIN_BURST"]},
            headers=headers,
        )
        assert sec_resp.status_code == 200
        assert sec_resp.json()["evaluated_count"] == 2

        single_txn = client.post(
            "/api/v1/detection/rules/TXN_VELOCITY/evaluate",
            json={"customer_id": customer_id, "transaction_id": transaction_id},
            headers=headers,
        )
        assert single_txn.status_code == 200
        assert single_txn.json()["evaluated_count"] == 1
        assert single_txn.json()["results"][0]["rule_code"] == "TXN_VELOCITY"

        single_ato = client.post(
            "/api/v1/detection/rules/ATO_NEW_IP/evaluate",
            json={"customer_id": customer_id},
            headers=headers,
        )
        assert single_ato.status_code == 200
        assert single_ato.json()["evaluated_count"] == 1
        assert single_ato.json()["results"][0]["rule_code"] == "ATO_NEW_IP"

    missing_id = str(uuid.uuid4())
    assert (
        client.post(
            f"/api/v1/detection/customers/{missing_id}/account-security/evaluate",
            headers=analyst_headers,
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/detection/customers/{customer_id}/account-security/evaluate",
            json={"login_event_id": missing_id},
            headers=analyst_headers,
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/detection/rules/NO_SUCH_RULE/evaluate",
            json={"customer_id": customer_id},
            headers=analyst_headers,
        ).status_code
        == 404
    )

    # 422 on mismatched target or wrong category
    assert (
        client.post(
            f"/api/v1/detection/customers/{customer_id}/account-security/evaluate",
            json={"rule_codes": ["TXN_VELOCITY"]},
            headers=analyst_headers,
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/detection/rules/TXN_VELOCITY/evaluate",
            json={"customer_id": customer_id, "login_event_id": login_event_id},
            headers=analyst_headers,
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/detection/rules/ATO_NEW_DEVICE/evaluate",
            json={"customer_id": customer_id, "transaction_id": transaction_id},
            headers=analyst_headers,
        ).status_code
        == 422
    )


def test_patch_fraud_rule_rbac_and_parameter_validation(
    client: TestClient,
    analyst_headers: dict[str, str],
    admin_headers: dict[str, str],
) -> None:
    rule_resp = client.get("/api/v1/detection/rules/TXN_VELOCITY", headers=admin_headers)
    assert rule_resp.status_code == 200
    rule_id = rule_resp.json()["id"]

    # ANALYST forbidden (403)
    analyst_patch = client.patch(
        f"/api/v1/fraud-rules/{rule_id}",
        json={"is_enabled": False},
        headers=analyst_headers,
    )
    assert analyst_patch.status_code == 403

    # ADMIN invalid parameter config -> 422
    invalid_numeric = client.patch(
        f"/api/v1/fraud-rules/{rule_id}",
        json={"parameters": {"window_minutes": 0, "max_transactions": 5}},
        headers=admin_headers,
    )
    assert invalid_numeric.status_code == 422

    invalid_unknown_key = client.patch(
        f"/api/v1/fraud-rules/{rule_id}",
        json={"parameters": {"unknown_param": 10}},
        headers=admin_headers,
    )
    assert invalid_unknown_key.status_code == 422

    # ADMIN valid update -> 200 and affects evaluation
    disable_resp = client.patch(
        f"/api/v1/fraud-rules/{rule_id}",
        json={"is_enabled": False},
        headers=admin_headers,
    )
    assert disable_resp.status_code == 200
    assert disable_resp.json()["is_enabled"] is False

    _, transaction_id, _ = _get_seeded_ids(client, admin_headers)
    eval_resp = client.post(
        f"/api/v1/detection/transactions/{transaction_id}/evaluate",
        json={"rule_codes": ["TXN_VELOCITY"]},
        headers=admin_headers,
    )
    assert eval_resp.status_code == 200
    result = eval_resp.json()["results"][0]
    assert result["matched"] is False
    assert result["evidence"]["rule_enabled"] is False


def test_repeated_evaluation_consistency(
    client: TestClient,
    analyst_headers: dict[str, str],
) -> None:
    customer_id, transaction_id, _ = _get_seeded_ids(client, analyst_headers)

    tx_run_1 = client.post(
        f"/api/v1/detection/transactions/{transaction_id}/evaluate",
        headers=analyst_headers,
    ).json()
    tx_run_2 = client.post(
        f"/api/v1/detection/transactions/{transaction_id}/evaluate",
        headers=analyst_headers,
    ).json()
    assert tx_run_1 == tx_run_2

    ato_run_1 = client.post(
        f"/api/v1/detection/customers/{customer_id}/account-security/evaluate",
        json={"rule_codes": ["ATO_NEW_DEVICE", "ATO_NEW_IP", "ATO_GEO_ANOMALY"]},
        headers=analyst_headers,
    ).json()
    ato_run_2 = client.post(
        f"/api/v1/detection/customers/{customer_id}/account-security/evaluate",
        json={"rule_codes": ["ATO_NEW_DEVICE", "ATO_NEW_IP", "ATO_GEO_ANOMALY"]},
        headers=analyst_headers,
    ).json()
    assert ato_run_1 == ato_run_2
