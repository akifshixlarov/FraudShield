"""API v1 endpoint tests: health, listing, detail, filtering, pagination, and error handling."""

from __future__ import annotations

import re
import uuid
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.usefixtures("seeded_module")

MASKED_CARD_PATTERN = re.compile(r"\*{4}")


def test_health_endpoint(client: TestClient) -> None:
    """GET /api/v1/health returns healthy status and connected database without auth."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "healthy"
    assert body["database"] == "connected"
    assert "api_version" in body


def test_customers_list_filter_and_detail(
    client: TestClient, analyst_headers: dict[str, str]
) -> None:
    """List, search, paginate, and retrieve individual customers."""
    list_resp = client.get("/api/v1/customers?limit=5&offset=0", headers=analyst_headers)
    assert list_resp.status_code == 200
    body = list_resp.json()
    assert body["total"] == 20
    assert body["limit"] == 5
    assert body["offset"] == 0
    assert len(body["items"]) == 5

    first_customer = body["items"][0]
    detail_resp = client.get(
        f"/api/v1/customers/{first_customer['id']}", headers=analyst_headers
    )
    assert detail_resp.status_code == 200
    assert detail_resp.json()["customer_reference"] == first_customer["customer_reference"]

    search_resp = client.get(
        f"/api/v1/customers?search={first_customer['customer_reference']}",
        headers=analyst_headers,
    )
    assert search_resp.status_code == 200
    assert search_resp.json()["total"] == 1
    assert search_resp.json()["items"][0]["id"] == first_customer["id"]


def test_accounts_and_cards_masked_references(
    client: TestClient, analyst_headers: dict[str, str]
) -> None:
    """List and retrieve accounts and cards, verifying card_reference is always masked."""
    acc_resp = client.get("/api/v1/accounts?limit=10", headers=analyst_headers)
    assert acc_resp.status_code == 200
    acc_body = acc_resp.json()
    assert acc_body["total"] == 28
    assert len(acc_body["items"]) == 10

    account_id = acc_body["items"][0]["id"]
    acc_detail = client.get(f"/api/v1/accounts/{account_id}", headers=analyst_headers)
    assert acc_detail.status_code == 200
    assert acc_detail.json()["id"] == account_id

    cards_resp = client.get("/api/v1/cards?limit=24", headers=analyst_headers)
    assert cards_resp.status_code == 200
    cards_body = cards_resp.json()
    assert cards_body["total"] == 24
    assert len(cards_body["items"]) == 24

    for card in cards_body["items"]:
        ref = card["card_reference"]
        assert MASKED_CARD_PATTERN.search(ref), f"Unmasked card_reference detected: {ref}"
        assert len(ref.replace("-", "").replace("*", "")) <= 8

    card_id = cards_body["items"][0]["id"]
    card_detail = client.get(f"/api/v1/cards/{card_id}", headers=analyst_headers)
    assert card_detail.status_code == 200
    assert card_detail.json()["id"] == card_id


def test_devices_and_beneficiaries_list_and_detail(
    client: TestClient, analyst_headers: dict[str, str]
) -> None:
    """List, filter, and retrieve devices and beneficiaries."""
    dev_resp = client.get("/api/v1/devices?limit=10", headers=analyst_headers)
    assert dev_resp.status_code == 200
    dev_body = dev_resp.json()
    assert dev_body["total"] == 34
    device_id = dev_body["items"][0]["id"]
    assert client.get(f"/api/v1/devices/{device_id}", headers=analyst_headers).status_code == 200

    trusted_resp = client.get("/api/v1/devices?is_trusted=true", headers=analyst_headers)
    assert trusted_resp.status_code == 200
    assert all(item["is_trusted"] is True for item in trusted_resp.json()["items"])

    ben_resp = client.get("/api/v1/beneficiaries?limit=10", headers=analyst_headers)
    assert ben_resp.status_code == 200
    ben_body = ben_resp.json()
    assert ben_body["total"] == 27
    ben_id = ben_body["items"][0]["id"]
    assert (
        client.get(f"/api/v1/beneficiaries/{ben_id}", headers=analyst_headers).status_code == 200
    )


def test_transactions_filtering_pagination_and_deterministic_sort(
    client: TestClient, analyst_headers: dict[str, str]
) -> None:
    """Verify transaction filtering (customer_id, status, type, date range), pagination, and sort."""
    page1 = client.get("/api/v1/transactions?limit=15&offset=0", headers=analyst_headers)
    page2 = client.get("/api/v1/transactions?limit=15&offset=15", headers=analyst_headers)
    assert page1.status_code == 200
    assert page2.status_code == 200

    p1_items = page1.json()["items"]
    p2_items = page2.json()["items"]
    assert page1.json()["total"] == 160
    assert len(p1_items) == 15
    assert len(p2_items) == 15

    # Deterministic newest-first ordering across pages
    p1_ids = {item["id"] for item in p1_items}
    p2_ids = {item["id"] for item in p2_items}
    assert p1_ids.isdisjoint(p2_ids)

    timestamps = [datetime.fromisoformat(item["transaction_timestamp"]) for item in p1_items + p2_items]
    assert timestamps == sorted(timestamps, reverse=True)

    # Repeat same request to confirm deterministic order
    page1_repeat = client.get("/api/v1/transactions?limit=15&offset=0", headers=analyst_headers)
    assert [i["id"] for i in page1_repeat.json()["items"]] == [i["id"] for i in p1_items]

    # Detail endpoint
    sample = p1_items[0]
    detail = client.get(f"/api/v1/transactions/{sample['id']}", headers=analyst_headers)
    assert detail.status_code == 200
    assert detail.json()["transaction_reference"] == sample["transaction_reference"]

    # Filter by customer_id, transaction_status, transaction_type
    cust_id = sample["customer_id"]
    tx_status = sample["transaction_status"]
    tx_type = sample["transaction_type"]
    filtered = client.get(
        f"/api/v1/transactions?customer_id={cust_id}"
        f"&transaction_status={tx_status}&transaction_type={tx_type}",
        headers=analyst_headers,
    )
    assert filtered.status_code == 200
    filtered_items = filtered.json()["items"]
    assert len(filtered_items) >= 1
    for item in filtered_items:
        assert item["customer_id"] == cust_id
        assert item["transaction_status"] == tx_status
        assert item["transaction_type"] == tx_type

    # Filter by start_date and end_date
    end_ts = p1_items[0]["transaction_timestamp"]
    start_ts = p1_items[-1]["transaction_timestamp"]
    date_filtered = client.get(
        "/api/v1/transactions",
        params={"start_date": start_ts, "end_date": end_ts, "limit": 100},
        headers=analyst_headers,
    )
    assert date_filtered.status_code == 200
    assert date_filtered.json()["total"] >= len(p1_items)
    for item in date_filtered.json()["items"]:
        ts = datetime.fromisoformat(item["transaction_timestamp"])
        assert datetime.fromisoformat(start_ts) <= ts <= datetime.fromisoformat(end_ts)


def test_login_events_filtering_and_pagination(
    client: TestClient, analyst_headers: dict[str, str]
) -> None:
    """Verify login-events pagination, filtering, and detail retrieval."""
    resp = client.get("/api/v1/login-events?limit=20&offset=0", headers=analyst_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 126
    assert len(body["items"]) == 20

    sample = body["items"][0]
    detail = client.get(f"/api/v1/login-events/{sample['id']}", headers=analyst_headers)
    assert detail.status_code == 200
    assert detail.json()["id"] == sample["id"]

    filtered = client.get(
        f"/api/v1/login-events?customer_id={sample['customer_id']}"
        f"&authentication_status={sample['authentication_status']}",
        headers=analyst_headers,
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] >= 1
    for item in filtered.json()["items"]:
        assert item["customer_id"] == sample["customer_id"]
        assert item["authentication_status"] == sample["authentication_status"]


@pytest.mark.parametrize(
    "resource",
    [
        "customers",
        "accounts",
        "cards",
        "devices",
        "beneficiaries",
        "transactions",
        "login-events",
        "fraud-rules",
    ],
)
def test_missing_uuid_returns_404(
    client: TestClient, analyst_headers: dict[str, str], resource: str
) -> None:
    """Requesting a non-existent UUID on any detail endpoint returns 404 Not Found."""
    response = client.get(f"/api/v1/{resource}/{uuid.uuid4()}", headers=analyst_headers)
    assert response.status_code == 404


def test_invalid_uuid_and_pagination_limits_return_422(
    client: TestClient, analyst_headers: dict[str, str]
) -> None:
    """Invalid UUID path parameters and out-of-range pagination params return 422."""
    assert client.get("/api/v1/customers/not-a-uuid", headers=analyst_headers).status_code == 422
    assert client.get("/api/v1/transactions/12345", headers=analyst_headers).status_code == 422
    assert client.get("/api/v1/transactions?limit=0", headers=analyst_headers).status_code == 422
    assert client.get("/api/v1/transactions?limit=999", headers=analyst_headers).status_code == 422
    assert client.get("/api/v1/transactions?offset=-1", headers=analyst_headers).status_code == 422
