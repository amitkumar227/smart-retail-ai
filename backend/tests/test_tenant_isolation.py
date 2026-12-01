def _register_and_create_shop(client, email: str, shop_name: str, category: str) -> tuple[str, str]:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Shop Owner", "password": "StrongPassword1!"},
    )
    assert res.status_code == 201
    token = res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    biz_res = client.post(
        "/api/v1/businesses",
        headers=headers,
        json={"name": shop_name, "category": category, "currency": "INR", "country_code": "IN"},
    )
    assert biz_res.status_code == 201
    return token, biz_res.json()["id"]


def test_cross_tenant_isolation(client):
    token_a, biz_a = _register_and_create_shop(client, "grocery@example.com", "Fresh Grocery Mart", "grocery")
    token_b, biz_b = _register_and_create_shop(client, "tech@example.com", "Apex Tech Store", "electronics")

    # Shopkeeper A uploads grocery data
    csv_a = "Date,Product,Category,Quantity,Price,Current Stock\n01-11-26,Rice 5kg,Staples,12,₹450,30\n"
    prev_res = client.post(
        "/api/v1/uploads/preview",
        headers={"Authorization": f"Bearer {token_a}", "X-Business-Id": biz_a},
        files={"file": ("grocery.csv", csv_a.encode("utf-8"), "text/csv")},
    )
    assert prev_res.status_code == 201
    upload_id = prev_res.json()["upload_id"]

    commit_res = client.post(
        f"/api/v1/uploads/{upload_id}/commit",
        headers={"Authorization": f"Bearer {token_a}", "X-Business-Id": biz_a},
        json={
            "column_map": prev_res.json()["suggested_mapping"],
            "granularity": "daily_summary",
            "date_format": "DD-MM-YY",
        },
    )
    assert commit_res.status_code == 200
    assert commit_res.json()["inserted_rows"] == 1

    # Shopkeeper B attempting to access Shopkeeper A's business_id MUST get 403 Forbidden
    forged_analytics = client.get(
        "/api/v1/analytics/dashboard",
        headers={"Authorization": f"Bearer {token_b}", "X-Business-Id": biz_a},
    )
    assert forged_analytics.status_code == 403

    forged_products = client.get(
        "/api/v1/products",
        headers={"Authorization": f"Bearer {token_b}", "X-Business-Id": biz_a},
    )
    assert forged_products.status_code == 403

    # Shopkeeper B's own dashboard must contain 0 products and 0 revenue
    own_analytics = client.get(
        "/api/v1/analytics/dashboard",
        headers={"Authorization": f"Bearer {token_b}", "X-Business-Id": biz_b},
    )
    assert own_analytics.status_code == 200
    assert own_analytics.json()["kpis"]["total_revenue"] == 0.0
    assert own_analytics.json()["kpis"]["total_products"] == 0
