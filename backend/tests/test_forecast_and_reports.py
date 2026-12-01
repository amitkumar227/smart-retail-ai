from datetime import date, timedelta


def test_end_to_end_forecast_inventory_and_reports(client):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "e2e@example.com", "full_name": "E2E Owner", "password": "StrongPassword1!"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]

    biz = client.post(
        "/api/v1/businesses",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "E2E Mart", "category": "grocery", "currency": "INR"},
    )
    assert biz.status_code == 201
    biz_id = biz.json()["id"]
    headers = {"Authorization": f"Bearer {token}", "X-Business-Id": biz_id}

    # Generate 20 days of CSV sales with stock levels
    lines = ["Date,Product,Category,Quantity,Selling Price,Current Stock,Lead Time"]
    start = date(2026, 9, 1)
    for d in range(20):
        cur = (start + timedelta(days=d)).strftime("%d-%m-%y")
        lines.append(f"{cur},Rice 5kg,Staples,{12 + (d % 4)},₹450,20,4")
    csv_bytes = "\n".join(lines).encode("utf-8")

    prev = client.post(
        "/api/v1/uploads/preview",
        headers=headers,
        files={"file": ("e2e.csv", csv_bytes, "text/csv")},
    )
    assert prev.status_code == 201
    upload_id = prev.json()["upload_id"]

    commit = client.post(
        f"/api/v1/uploads/{upload_id}/commit",
        headers=headers,
        json={
            "column_map": prev.json()["suggested_mapping"],
            "granularity": "daily_summary",
            "date_format": "DD-MM-YY",
        },
    )
    assert commit.status_code == 200
    assert commit.json()["inserted_rows"] == 20

    # Run forecast & inventory refresh
    f_gen = client.post(
        "/api/v1/forecasts/generate",
        headers=headers,
        json={"horizon_days": 7, "run_async": False},
    )
    assert f_gen.status_code == 200
    assert f_gen.json()["status"] == "completed"
    assert f_gen.json()["model_name"] == "seasonal_naive"
    assert f_gen.json()["forecast_rows"] == 7

    forecasts = client.get("/api/v1/forecasts", headers=headers)
    assert forecasts.status_code == 200
    assert len(forecasts.json()) == 1

    recs = client.get("/api/v1/inventory/recommendations", headers=headers)
    assert recs.status_code == 200
    assert len(recs.json()) == 1
    assert recs.json()[0]["status"] == "reorder_soon"

    alerts = client.get("/api/v1/inventory/alerts", headers=headers)
    assert alerts.status_code == 200
    assert len(alerts.json()) >= 1

    # Generate & download Excel and PDF reports
    for fmt in ("csv", "xlsx", "pdf"):
        rep = client.post(
            "/api/v1/reports/generate",
            headers=headers,
            json={"report_type": "sales_summary", "format": fmt},
        )
        assert rep.status_code == 201
        dl = client.get(f"/api/v1/reports/{rep.json()['id']}/download", headers=headers)
        assert dl.status_code == 200
        assert len(dl.content) > 0
