def test_smart_upload_column_detection_pii_and_dedup(client):
    res = client.post(
        "/api/v1/auth/register",
        json={"email": "pharma@example.com", "full_name": "Pharma Owner", "password": "StrongPassword1!"},
    )
    token = res.json()["access_token"]
    biz_id = client.post(
        "/api/v1/businesses",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "CarePlus Pharmacy", "category": "pharmacy", "currency": "INR"},
    ).json()["id"]
    headers = {"Authorization": f"Bearer {token}", "X-Business-Id": biz_id}

    # CSV includes PII columns (Patient Name, Phone) that MUST be flagged & blocked
    csv_data = (
        "Bill Date,Item Name,Category,Qty,Selling Price,Patient Name,Phone\n"
        "01-11-26,Paracetamol 500mg,Pain Relief,10,₹35,John Doe,9999999999\n"
        "02-11-26,Vitamin D3,Supplements,5,₹180,Jane Doe,8888888888\n"
    )
    prev = client.post(
        "/api/v1/uploads/preview",
        headers=headers,
        files={"file": ("pharma.csv", csv_data.encode("utf-8"), "text/csv")},
    )
    assert prev.status_code == 201
    preview = prev.json()
    assert set(preview["pii_columns_flagged"]) == {"Patient Name", "Phone"}
    assert preview["suggested_mapping"]["Item Name"] == "product_name"
    assert preview["suggested_mapping"]["Selling Price"] == "unit_price"

    upload_id = preview["upload_id"]

    # Validate before commit
    val_res = client.post(
        f"/api/v1/uploads/{upload_id}/validate",
        headers=headers,
        json={
            "column_map": preview["suggested_mapping"],
            "granularity": "daily_summary",
            "date_format": "DD-MM-YY",
        },
    )
    assert val_res.status_code == 200
    assert val_res.json()["is_valid"] is True
    assert val_res.json()["has_cost_price"] is False

    # Commit first upload
    commit1 = client.post(
        f"/api/v1/uploads/{upload_id}/commit",
        headers=headers,
        json={
            "column_map": preview["suggested_mapping"],
            "granularity": "daily_summary",
            "date_format": "DD-MM-YY",
        },
    )
    assert commit1.status_code == 200
    assert commit1.json()["inserted_rows"] == 2

    # Re-upload overlapping file -> duplicates should be skipped automatically
    prev2 = client.post(
        "/api/v1/uploads/preview",
        headers=headers,
        files={"file": ("pharma_dup.csv", csv_data.encode("utf-8"), "text/csv")},
    )
    commit2 = client.post(
        f"/api/v1/uploads/{prev2.json()['upload_id']}/commit",
        headers=headers,
        json={
            "column_map": prev2.json()["suggested_mapping"],
            "granularity": "daily_summary",
            "date_format": "DD-MM-YY",
        },
    )
    assert commit2.status_code == 200
    assert commit2.json()["duplicate_rows"] == 2

    analytics = client.get("/api/v1/analytics/dashboard", headers=headers).json()
    assert analytics["kpis"]["total_revenue"] == 1250.0  # 10*35 + 5*180
    assert analytics["kpis"]["has_cost_data"] is False
    assert any(i["type"] == "cost_data_missing" for i in analytics["insights"])
