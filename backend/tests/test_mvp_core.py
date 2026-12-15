from app.services.mikrotik import MockMikrotikClient
from app.services.ticket_pdf import build_thermal_ticket_pdf


def _login(client, username: str, password: str) -> tuple[dict, dict]:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    data = res.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data


def test_login_refresh_logout_and_rbac(client):
    bad = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
    assert bad.status_code == 401

    op_hdr, op_data = _login(client, "caja1", "ApoloCaja2026!")
    assert op_data["role"] == "operador"
    assert op_data["tenant_id"] == 1
    assert client.post("/api/mikrotik/test", headers=op_hdr).status_code == 403
    assert client.get("/api/users", headers=op_hdr).status_code == 403
    assert client.get("/api/tenants", headers=op_hdr).status_code == 403

    # Refresh token rotation + revocation on logout
    ref_res = client.post("/api/auth/refresh", json={"refresh_token": op_data["refresh_token"]})
    assert ref_res.status_code == 200
    new_refresh = ref_res.json()["refresh_token"]

    # Old rotated refresh token must fail
    assert client.post("/api/auth/refresh", json={"refresh_token": op_data["refresh_token"]}).status_code == 401

    # Logout revokes current refresh token
    assert client.post("/api/auth/logout", headers=op_hdr, json={"refresh_token": new_refresh}).status_code == 200
    assert client.post("/api/auth/refresh", json={"refresh_token": new_refresh}).status_code == 401


def test_generate_single_code_vouchers(client):
    hdr, _ = _login(client, "caja1", "ApoloCaja2026!")
    profs = client.get("/api/mikrotik/profiles", headers=hdr).json()
    assert len(profs) >= 7

    res = client.post(
        "/api/vouchers/generate",
        headers=hdr,
        json={"profile_id": profs[0]["id"], "quantity": 10},
    )
    assert res.status_code == 200, res.text
    items = res.json()
    assert len(items) == 10
    for v in items:
        assert v["username"] == v["password"]
        assert len(v["username"]) == 6
        assert v["tenant_id"] == 1
        assert v["status"] == "Disponible"
        assert v["synced_mikrotik"] is True


def test_register_sale_and_prevent_double_sale(client):
    hdr, _ = _login(client, "caja1", "ApoloCaja2026!")
    profs = client.get("/api/mikrotik/profiles", headers=hdr).json()
    v = client.post("/api/vouchers/generate", headers=hdr, json={"profile_id": profs[0]["id"], "quantity": 1}).json()[0]

    s1 = client.post("/api/sales", headers=hdr, json={"voucher_id": v["id"], "payment_method": "Efectivo"})
    assert s1.status_code == 200, s1.text
    assert float(s1.json()["amount_bob"]) == float(profs[0]["price_bob"])

    s2 = client.post("/api/sales", headers=hdr, json={"voucher_id": v["id"], "payment_method": "Efectivo"})
    assert s2.status_code == 409


def test_void_voucher(client):
    hdr, _ = _login(client, "admin", "ApoloAdmin2026!")
    profs = client.get("/api/mikrotik/profiles", headers=hdr).json()
    v = client.post("/api/vouchers/generate", headers=hdr, json={"profile_id": profs[0]["id"], "quantity": 1}).json()[0]

    voided = client.post(f"/api/vouchers/{v['id']}/void", headers=hdr)
    assert voided.status_code == 200
    assert voided.json()["status"] == "Anulado"


def test_print_thermal_pdf_and_open_wifi_option(client):
    hdr, _ = _login(client, "caja1", "ApoloCaja2026!")
    profs = client.get("/api/mikrotik/profiles", headers=hdr).json()
    v = client.post("/api/vouchers/generate", headers=hdr, json={"profile_id": profs[0]["id"], "quantity": 1}).json()[0]

    pdf_res = client.post("/api/vouchers/print", headers=hdr, json={"voucher_ids": [v["id"]], "width_mm": 58})
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert pdf_res.content.startswith(b"%PDF")

    open_pdf = build_thermal_ticket_pdf(
        [{"code": "abc123", "duration_label": "1 Hora", "data_limit_label": "1,5 GB", "validity_label": "1 día", "price_bob": "3.00", "date_label": "12/12/2026"}],
        wifi_password=None,
    )
    assert open_pdf.startswith(b"%PDF")


def test_sync_voucher_states_from_mock(client):
    hdr, _ = _login(client, "admin", "ApoloAdmin2026!")
    profs = client.get("/api/mikrotik/profiles", headers=hdr).json()
    v1 = client.post("/api/vouchers/generate", headers=hdr, json={"profile_id": profs[0]["id"], "quantity": 1}).json()[0]
    v2 = client.post("/api/vouchers/generate", headers=hdr, json={"profile_id": profs[0]["id"], "quantity": 1}).json()[0]

    MockMikrotikClient._users[v1["username"]]["uptime"] = "15m"
    MockMikrotikClient._users[v1["username"]]["bytes-in"] = 1024
    MockMikrotikClient._users[v1["username"]]["bytes-out"] = 2048
    MockMikrotikClient._active[v1["username"]] = {"user": v1["username"]}
    MockMikrotikClient._users[v2["username"]]["uptime"] = "1h"

    sync_res = client.post("/api/vouchers/sync", headers=hdr)
    assert sync_res.status_code == 200, sync_res.text
    assert sync_res.json()["active_now"] == 1

    all_v = {x["username"]: x for x in client.get("/api/vouchers", headers=hdr).json()}
    assert all_v[v1["username"]]["status"] == "Activo"
    assert all_v[v2["username"]]["status"] == "Expirado"


def test_multi_tenant_isolation(client):
    sa_hdr, _ = _login(client, "superadmin", "ApoloSuper2026!")

    # Crear Tenant B (Hotel Los Andes)
    t_res = client.post(
        "/api/tenants",
        headers=sa_hdr,
        json={
            "name": "Hotel Los Andes",
            "slug": "hotel-andes",
            "business_name": "HOTEL LOS ANDES WIFI",
            "currency_symbol": "Bs",
            "plan": "Basico",
        },
    )
    assert t_res.status_code == 201, t_res.text
    tenant_b_id = t_res.json()["id"]

    # Crear tenant_admin de Tenant B
    u_res = client.post(
        "/api/users",
        headers=sa_hdr,
        json={
            "username": "andes_admin",
            "full_name": "Admin Hotel Andes",
            "password": "AndesPass2026!",
            "role": "tenant_admin",
            "tenant_id": tenant_b_id,
        },
    )
    assert u_res.status_code == 201, u_res.text

    # Configurar MikroTik de Tenant B
    b_hdr, _ = _login(client, "andes_admin", "AndesPass2026!")
    mk_b = client.put(
        "/api/mikrotik/config",
        headers=b_hdr,
        json={
            "name": "MK-ANDES",
            "host_ip": "10.10.0.2",
            "api_port": 8728,
            "api_user": "api_andes",
            "api_password": "secret",
            "ssid": "ANDES_WIFI",
        },
    )
    assert mk_b.status_code == 200, mk_b.text

    # Generar voucher en Tenant B
    profs_b = client.get("/api/mikrotik/profiles", headers=b_hdr).json()
    v_b = client.post("/api/vouchers/generate", headers=b_hdr, json={"profile_id": profs_b[0]["id"], "quantity": 1}).json()[0]
    assert v_b["tenant_id"] == tenant_b_id

    # Tenant A (admin) NO debe ver el voucher de Tenant B ni poder venderlo/anularlo
    a_hdr, _ = _login(client, "admin", "ApoloAdmin2026!")
    a_vouchers = {v["id"] for v in client.get("/api/vouchers", headers=a_hdr).json()}
    assert v_b["id"] not in a_vouchers
    assert client.post("/api/sales", headers=a_hdr, json={"voucher_id": v_b["id"]}).status_code == 404
    assert client.get("/api/vouchers", headers={**a_hdr, "X-Tenant-Id": str(tenant_b_id)}).status_code == 403


def test_speed_limits_rbac_fasttrack_and_no_default_queue(client):
    sa_hdr, _ = _login(client, "superadmin", "ApoloSuper2026!")
    ta_hdr, _ = _login(client, "admin", "ApoloAdmin2026!")

    routers = client.get("/api/mikrotik", headers=ta_hdr).json()
    mk_id = routers[0]["id"]

    # tenant_admin NO puede editar límites
    assert client.patch(
        f"/api/mikrotik/{mk_id}/limits",
        headers=ta_hdr,
        json={"limite_subida_mbps": 10, "limite_bajada_mbps": 50},
    ).status_code == 403

    # Si límites quedan vacíos, no crea cola padre
    empty_res = client.patch(
        f"/api/mikrotik/{mk_id}/limits",
        headers=sa_hdr,
        json={"limite_subida_mbps": None, "limite_bajada_mbps": None},
    )
    assert empty_res.status_code == 200
    assert empty_res.json()["applied"] is False
    assert MockMikrotikClient._queues == {}

    # Con FastTrack activo, aplica cola pero devuelve fasttrack_warning=True
    MockMikrotikClient._fasttrack_enabled = True
    apply_res = client.patch(
        f"/api/mikrotik/{mk_id}/limits",
        headers=sa_hdr,
        json={"limite_subida_mbps": 6, "limite_bajada_mbps": 45},
    )
    assert apply_res.status_code == 200
    assert apply_res.json()["applied"] is True
    assert apply_res.json()["max_limit"] == "6M/45M"
    assert apply_res.json()["fasttrack_warning"] is True
    assert MockMikrotikClient._queues["APOLONET-PADRE-HOTSPOT"]["max-limit"] == "6M/45M"


def test_pending_voucher_cannot_be_sold_or_printed_and_html_escapes(client, db_session):
    sa_hdr, _ = _login(client, "superadmin", "ApoloSuper2026!")
    ta_hdr, _ = _login(client, "admin", "ApoloAdmin2026!")

    # Tenant con HTML peligroso en business_name
    assert client.patch("/api/tenants/me", headers=ta_hdr, json={"business_name": "WIFI <script>alert(1)</script>"}).status_code == 200
    routers = client.get("/api/mikrotik", headers=ta_hdr).json()
    mk_id = routers[0]["id"]
    html_res = client.get(f"/api/mikrotik/{mk_id}/login-html", headers=ta_hdr)
    assert html_res.status_code == 200
    assert "<script>alert(1)</script>" not in html_res.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_res.text

    # Crear segundo router en modo real apuntando a IP inalcanzable para probar Pendiente interno
    mk2 = client.post(
        "/api/mikrotik",
        headers=sa_hdr,
        json={
            "name": "MK-SUCURSAL",
            "host_ip": "192.0.2.1",
            "api_port": 8728,
            "api_user": "api",
            "api_password": "pwd",
            "mode": "real",
            "tunnel_type": "wireguard",
            "tunnel_ip": "10.10.0.2",
        },
    )
    assert mk2.status_code == 201, mk2.text
    profs = client.get("/api/mikrotik/profiles", headers=ta_hdr).json()

    # Sincronización de perfiles al router 1
    sync_p = client.post(f"/api/mikrotik/{mk_id}/sync-profiles", headers=ta_hdr)
    assert sync_p.status_code == 200
    assert "Perfil_1H" in sync_p.json()["synced_profiles"]

    # Insertar un voucher Pendiente en DB y verificar que ni /sales ni /print lo permiten
    from app.models.domain import Voucher, VoucherStatus
    pending = Voucher(
        tenant_id=1,
        username="pend01",
        password="pend01",
        profile_id=profs[0]["id"],
        mikrotik_id=mk_id,
        created_by=2,
        status=VoucherStatus.PENDIENTE,
        synced_mikrotik=False,
    )
    db_session.add(pending)
    db_session.commit()
    pid = str(pending.id)

    assert client.post("/api/sales", headers=ta_hdr, json={"voucher_id": pid}).status_code == 409
    assert client.post("/api/vouchers/print", headers=ta_hdr, json={"voucher_ids": [pid]}).status_code == 409

    # Al sincronizar con router 1 online, Pendiente pasa a Disponible
    sync_res = client.post(f"/api/vouchers/sync?mikrotik_id={mk_id}", headers=ta_hdr)
    assert sync_res.status_code == 200
    assert sync_res.json()["retried_pending"] >= 1


def test_super_admin_update_tenant_plan_and_expiry(client):
    sa_hdr, _ = _login(client, "superadmin", "ApoloSuper2026!")
    ta_hdr, _ = _login(client, "admin", "ApoloAdmin2026!")

    created = client.post(
        "/api/tenants",
        headers=sa_hdr,
        json={
            "name": "Hotel Plan Test",
            "slug": "hotel-plan-test",
            "business_name": "HOTEL PLAN WIFI",
            "plan": "Basico",
        },
    )
    assert created.status_code == 201, created.text
    tid = created.json()["id"]
    assert created.json()["plan"] == "Basico"
    assert created.json()["expires_at"] is None

    # Superadmin actualiza plan a WISP y asigna vencimiento
    upd = client.patch(
        f"/api/tenants/{tid}",
        headers=sa_hdr,
        json={"plan": "WISP", "expires_at": "2027-06-15T12:00:00Z", "name": "Hotel Plan Upgrade"},
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["plan"] == "WISP"
    assert upd.json()["name"] == "Hotel Plan Upgrade"
    assert upd.json()["expires_at"].startswith("2027-06-15")

    # Superadmin puede limpiar expires_at (dejar sin fecha)
    cleared = client.patch(f"/api/tenants/{tid}", headers=sa_hdr, json={"expires_at": None})
    assert cleared.status_code == 200
    assert cleared.json()["expires_at"] is None

    # Plan inválido rechazado con 422
    assert client.patch(f"/api/tenants/{tid}", headers=sa_hdr, json={"plan": "Inexistente"}).status_code == 422

    # tenant_admin no puede editar /api/tenants/{id} ni escalar su propio plan en /api/tenants/me
    assert client.patch(f"/api/tenants/{tid}", headers=ta_hdr, json={"plan": "WISP"}).status_code == 403
    me_upd = client.patch("/api/tenants/me", headers=ta_hdr, json={"plan": "Basico", "business_name": "INTERNET APOLONET"})
    assert me_upd.status_code == 200
    assert me_upd.json()["plan"] == "Pro"
