import React, { useEffect, useState } from "react";
import {
  LayoutDashboard, Ticket, ShoppingCart, BarChart3,
  Router as RouterIcon, Users, LogOut, Printer, Building2, Settings,
  Menu, X, MessageCircle
} from "lucide-react";
import api from "./api/client";
import SuperAdminPanel from "./components/SuperAdminPanel";
import MikrotikPanel from "./components/MikrotikPanel";
import TenantSettingsPanel from "./components/TenantSettingsPanel";
import WhatsAppModal from "./components/WhatsAppModal";

export default function App() {
  const [user, setUser] = useState(() => {
    const saved = localStorage.getItem("apolonet_user");
    return saved ? JSON.parse(saved) : null;
  });
  const [tab, setTab] = useState("dashboard");
  const [loginForm, setLoginForm] = useState({ username: "", password: "" });
  const [loginError, setLoginError] = useState("");

  const [tenant, setTenant] = useState(null);
  const [tenantsList, setTenantsList] = useState([]);
  const [activeTenantId, setActiveTenantId] = useState(() => localStorage.getItem("apolonet_active_tenant_id") || "");

  const [dashboard, setDashboard] = useState(null);
  const [routers, setRouters] = useState([]);
  const [selectedRouterId, setSelectedRouterId] = useState("");
  const [profiles, setProfiles] = useState([]);
  const [vouchers, setVouchers] = useState([]);
  const [sales, setSales] = useState([]);
  const [reports, setReports] = useState(null);
  const [usersList, setUsersList] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);

  const [genProfile, setGenProfile] = useState("");
  const [genQty, setGenQty] = useState(10);
  const [statusFilter, setStatusFilter] = useState("");
  const [selectedIds, setSelectedIds] = useState([]);
  const [newUser, setNewUser] = useState({ username: "", full_name: "", password: "", role: "operador" });
  const [msg, setMsg] = useState("");
  const [menuOpen, setMenuOpen] = useState(false);
  const [whatsappVoucher, setWhatsappVoucher] = useState(null);

  const selectTab = (nextTab) => {
    setTab(nextTab);
    setMenuOpen(false);
  };

  const isAdmin = user && ["super_admin", "tenant_admin"].includes(user.role);
  const isSuperAdmin = user?.role === "super_admin";

  const loadAll = async () => {
    const [tRes, dRes, mkRes, pRes, vRes, sRes, rRes] = await Promise.allSettled([
      api.get("/tenants/me"),
      api.get("/reports/dashboard"),
      api.get("/mikrotik"),
      api.get("/mikrotik/profiles"),
      api.get("/vouchers"),
      api.get("/sales"),
      api.get("/reports/sales"),
    ]);
    if (tRes.status === "fulfilled") setTenant(tRes.value.data);
    if (dRes.status === "fulfilled") setDashboard(dRes.value.data);
    if (mkRes.status === "fulfilled") {
      setRouters(mkRes.value.data);
      if (mkRes.value.data.length && !selectedRouterId) setSelectedRouterId(mkRes.value.data[0].id);
    }
    if (pRes.status === "fulfilled") {
      setProfiles(pRes.value.data);
      if (pRes.value.data.length && !genProfile) setGenProfile(pRes.value.data[0].id);
    }
    if (vRes.status === "fulfilled") setVouchers(vRes.value.data);
    if (sRes.status === "fulfilled") setSales(sRes.value.data);
    if (rRes.status === "fulfilled") setReports(rRes.value.data);
  };

  const loadAdminExtras = async () => {
    if (!isAdmin) return;
    const reqs = [api.get("/users"), api.get("/reports/audit")];
    if (isSuperAdmin) reqs.push(api.get("/tenants"));
    const [uRes, aRes, tListRes] = await Promise.allSettled(reqs);
    if (uRes.status === "fulfilled") setUsersList(uRes.value.data);
    if (aRes.status === "fulfilled") setAuditLogs(aRes.value.data);
    if (tListRes && tListRes.status === "fulfilled") setTenantsList(tListRes.value.data);
  };

  useEffect(() => {
    if (user) {
      loadAll();
      loadAdminExtras();
    }
  }, [user, activeTenantId]);

  const handleLogin = async (e) => {
    e.preventDefault();
    setLoginError("");
    try {
      const res = await api.post("/auth/login", loginForm);
      localStorage.setItem("apolonet_token", res.data.access_token);
      localStorage.setItem("apolonet_refresh_token", res.data.refresh_token);
      const u = {
        username: res.data.username,
        full_name: res.data.full_name,
        role: res.data.role,
        tenant_id: res.data.tenant_id,
      };
      localStorage.setItem("apolonet_user", JSON.stringify(u));
      if (res.data.tenant_id) {
        localStorage.removeItem("apolonet_active_tenant_id");
        setActiveTenantId("");
      }
      setUser(u);
    } catch (err) {
      setLoginError(err.response?.data?.detail || "Error al iniciar sesión");
    }
  };

  const handleLogout = async () => {
    const refreshToken = localStorage.getItem("apolonet_refresh_token");
    try {
      await api.post("/auth/logout", { refresh_token: refreshToken });
    } catch {}
    localStorage.clear();
    setUser(null);
  };

  const handleSelectTenant = (tid) => {
    localStorage.setItem("apolonet_active_tenant_id", String(tid));
    setActiveTenantId(String(tid));
    setSelectedRouterId("");
    setGenProfile("");
    setMsg(`Gestionando Tenant #${tid}`);
  };

  const handleGenerate = async () => {
    setMsg("");
    try {
      const res = await api.post("/vouchers/generate", {
        profile_id: Number(genProfile),
        quantity: Number(genQty),
        mikrotik_id: selectedRouterId ? Number(selectedRouterId) : null,
      });
      setMsg(`Se generaron ${res.data.length} fichas sincronizadas en MikroTik.`);
      setSelectedIds(res.data.map((x) => x.id));
      await loadAll();
    } catch (err) {
      setMsg(err.response?.data?.detail || "Error generando fichas");
    }
  };

  const handleSell = async (voucherId) => {
    try {
      await api.post("/sales", { voucher_id: voucherId, payment_method: "Efectivo" });
      setMsg(`Venta registrada en ${tenant?.currency_symbol || "Bs"}.`);
      await loadAll();
    } catch (err) {
      setMsg(err.response?.data?.detail || "Error registrando venta");
    }
  };

  const handleVoid = async (voucherId) => {
    if (!confirm("¿Anular este voucher y desconectarlo del MikroTik?")) return;
    try {
      await api.post(`/vouchers/${voucherId}/void`);
      setMsg("Voucher anulado.");
      await loadAll();
    } catch (err) {
      setMsg(err.response?.data?.detail || "Error al anular");
    }
  };

  const handlePrintPdf = async (ids, widthMm = null) => {
    try {
      const res = await api.post("/vouchers/print", { voucher_ids: ids, width_mm: widthMm }, { responseType: "blob" });
      const url = URL.createObjectURL(new Blob([res.data], { type: "application/pdf" }));
      window.open(url, "_blank");
    } catch (err) {
      setMsg(err.response?.data?.detail || "Error generando PDF térmico");
    }
  };

  const handleSync = async () => {
    setMsg("Sincronizando estados con MikroTik...");
    try {
      const q = selectedRouterId ? `?mikrotik_id=${selectedRouterId}` : "";
      const res = await api.post(`/vouchers/sync${q}`);
      setMsg(`Sincronización: ${res.data.updated} actualizados, ${res.data.retried_pending} pendientes subidos, ${res.data.cleaned_from_router} expirados limpiados.`);
      await loadAll();
    } catch (err) {
      setMsg(err.response?.data?.detail || "Error al sincronizar con MikroTik");
    }
  };

  const handleCreateUser = async (e) => {
    e.preventDefault();
    try {
      await api.post("/users", newUser);
      setMsg(`Usuario ${newUser.username} creado.`);
      setNewUser({ username: "", full_name: "", password: "", role: "operador" });
      await loadAdminExtras();
    } catch (err) {
      setMsg(err.response?.data?.detail || "Error creando usuario");
    }
  };

  if (!user) {
    return (
      <div className="login-wrap">
        <form className="login-card" onSubmit={handleLogin}>
          <h2 style={{ marginBottom: 6 }}>APOLONET Manager</h2>
          <p style={{ fontSize: 13, color: "#64748b", marginBottom: 18 }}>Plataforma SaaS de Vouchers WiFi — ApoloDigital</p>
          {loginError && <p style={{ color: "#dc2626", fontSize: 13, marginBottom: 12 }}>{loginError}</p>}
          <div style={{ marginBottom: 12 }}>
            <label style={{ display: "block", fontSize: 13, marginBottom: 4 }}>Usuario</label>
            <input style={{ width: "100%" }} value={loginForm.username} onChange={(e) => setLoginForm({ ...loginForm, username: e.target.value })} required />
          </div>
          <div style={{ marginBottom: 16 }}>
            <label style={{ display: "block", fontSize: 13, marginBottom: 4 }}>Contraseña</label>
            <input type="password" style={{ width: "100%" }} value={loginForm.password} onChange={(e) => setLoginForm({ ...loginForm, password: e.target.value })} required />
          </div>
          <button className="btn" style={{ width: "100%" }} type="submit">Ingresar</button>
        </form>
      </div>
    );
  }

  const curr = tenant?.currency_symbol || "Bs";
  const lowStockRouters = routers.filter((r) => r.low_stock_alert);

  return (
    <div className="layout">
      <header className={`topbar ${menuOpen ? "menu-open" : ""}`}>
        <div className="brand">{tenant?.business_name || "APOLONET"} <span>SaaS</span></div>
        <div className="topbar-mobile-actions">
          <button
            type="button"
            className="icon-btn"
            aria-label="Menú"
            onClick={() => setMenuOpen((o) => !o)}
          >
            {menuOpen ? <X size={18} /> : <Menu size={18} />}
          </button>
        </div>
        <nav className={`nav ${menuOpen ? "open" : ""}`}>
          <button className={tab === "dashboard" ? "active" : ""} onClick={() => selectTab("dashboard")}><LayoutDashboard size={15} /> Dashboard</button>
          <button className={tab === "vouchers" ? "active" : ""} onClick={() => selectTab("vouchers")}><Ticket size={15} /> Vouchers</button>
          <button className={tab === "sales" ? "active" : ""} onClick={() => selectTab("sales")}><ShoppingCart size={15} /> Ventas ({curr})</button>
          <button className={tab === "reports" ? "active" : ""} onClick={() => selectTab("reports")}><BarChart3 size={15} /> Reportes</button>
          {isAdmin && (
            <>
              <button className={tab === "mikrotik" ? "active" : ""} onClick={() => selectTab("mikrotik")}><RouterIcon size={15} /> MikroTik</button>
              <button className={tab === "brand" ? "active" : ""} onClick={() => selectTab("brand")}><Settings size={15} /> Marca y Planes</button>
              <button className={tab === "users" ? "active" : ""} onClick={() => selectTab("users")}><Users size={15} /> Usuarios</button>
            </>
          )}
          {isSuperAdmin && (
            <button className={tab === "tenants" ? "active" : ""} onClick={() => selectTab("tenants")}><Building2 size={15} /> Tenants</button>
          )}
          <button onClick={handleLogout}><LogOut size={15} /> Salir ({user.username})</button>
        </nav>
      </header>

      <main className="main">
        {isSuperAdmin && tenant && (
          <div
            className="card"
            style={{
              background: "rgba(26, 79, 214, 0.26)",
              borderColor: "rgba(96, 165, 250, 0.55)",
              color: "#f0f6ff",
              padding: "10px 14px",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 10,
              flexWrap: "wrap",
            }}
          >
            <span>
              <b style={{ color: "#60a5fa" }}>MODO SUPERADMIN:</b> Gestionando Tenant #{tenant.id} — <b>{tenant.name}</b> ({tenant.business_name})
            </span>
            {tab !== "tenants" && (
              <button className="btn btn-secondary" style={{ minHeight: 32, padding: "4px 10px", fontSize: 12.5 }} onClick={() => selectTab("tenants")}>
                Cambiar Tenant
              </button>
            )}
          </div>
        )}
        {lowStockRouters.length > 0 && (
          <div className="card" style={{ background: "rgba(240, 180, 41, 0.14)", borderColor: "rgba(251, 191, 36, 0.45)", color: "#fef3c7", padding: 12 }}>
            <b>Alerta de stock bajo:</b> {lowStockRouters.map((r) => `${r.name} (${r.stock_available} disponibles)`).join(", ")}. Genera un lote mientras tengas conexión.
          </div>
        )}
        {msg && <div className="card" style={{ background: "rgba(59, 130, 246, 0.16)", borderColor: "rgba(96, 165, 250, 0.45)", color: "#f0f6ff", padding: 12 }}>{msg}</div>}

        {tab === "dashboard" && dashboard && (
          <>
            <div className="grid-4">
              <div className="card"><div className="kpi-label">Usuarios Conectados</div><div className="kpi-value">{dashboard.active_users}</div></div>
              <div className="card"><div className="kpi-label">Fichas Disponibles</div><div className="kpi-value">{dashboard.available_vouchers}</div></div>
              <div className="card"><div className="kpi-label">Ingresos Hoy</div><div className="kpi-value">{dashboard.income_today_bob.toFixed(2)} {curr}</div></div>
              <div className="card"><div className="kpi-label">Ingresos Mes</div><div className="kpi-value">{dashboard.income_month_bob.toFixed(2)} {curr}</div></div>
            </div>
            <div className="card">
              <h3 style={{ marginBottom: 12 }}>Ventas Últimos 7 Días ({curr})</h3>
              <div className="table-wrap">
                <table>
                  <thead><tr><th>Fecha</th><th>Total ({curr})</th></tr></thead>
                  <tbody>
                    {dashboard.daily_chart.map((d) => (
                      <tr key={d.date}><td>{d.date}</td><td><b>{d.total_bob.toFixed(2)} {curr}</b></td></tr>
                    ))}
                    {!dashboard.daily_chart.length && <tr><td colSpan={2}>Sin ventas registradas aún.</td></tr>}
                  </tbody>
                </table>
              </div>
            </div>
          </>
        )}

        {tab === "vouchers" && (
          <>
            {user.role !== "solo_lectura" && (
              <div className="card toolbar">
                <select value={selectedRouterId} onChange={(e) => setSelectedRouterId(e.target.value)}>
                  {routers.map((r) => <option key={r.id} value={r.id}>{r.name} ({r.stock_available} disp.)</option>)}
                </select>
                <select value={genProfile} onChange={(e) => setGenProfile(e.target.value)}>
                  {profiles.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.price_bob} {curr})</option>)}
                </select>
                <select value={genQty} onChange={(e) => setGenQty(e.target.value)}>
                  {[1, 10, 20, 50, 100].map((q) => <option key={q} value={q}>Lote de {q}</option>)}
                </select>
                <div className="toolbar-actions">
                  <button className="btn" onClick={handleGenerate}>Generar en MikroTik</button>
                  <button className="btn btn-secondary" onClick={handleSync}>Sincronizar Estados</button>
                </div>
                <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
                  <option value="">Todos los estados</option>
                  {["Disponible", "Vendido", "Activo", "Expirado", "Anulado", "Pendiente"].map((st) => (
                    <option key={st} value={st}>{st}</option>
                  ))}
                </select>
                {selectedIds.length > 0 && (
                  <div className="toolbar-actions">
                    <button className="btn btn-secondary" onClick={() => handlePrintPdf(selectedIds, 58)}><Printer size={14} /> Imprimir 58mm ({selectedIds.length})</button>
                    <button className="btn btn-secondary" onClick={() => handlePrintPdf(selectedIds, 80)}><Printer size={14} /> Imprimir 80mm</button>
                  </div>
                )}
              </div>
            )}

            <div className="voucher-cards">
              {vouchers.filter((v) => !statusFilter || v.status === statusFilter).map((v) => (
                <div key={v.id} className="voucher-card">
                  <div className="voucher-card-top">
                    <span className="voucher-code">{v.username}</span>
                    <span className={`badge badge-${v.status}`}>{v.status}</span>
                  </div>
                  <div className="voucher-meta">
                    <span><b>{v.profile_name}</b> • {v.price_bob} {curr}</span>
                    <span>{Math.floor(v.uptime_seconds / 60)}m • {(v.bytes_total / (1024 * 1024)).toFixed(1)} MB</span>
                  </div>
                  <div className="voucher-actions">
                    {v.status === "Disponible" && v.synced_mikrotik && user.role !== "solo_lectura" && (
                      <button className="btn btn-success" onClick={() => handleSell(v.id)}>Vender</button>
                    )}
                    {v.status !== "Pendiente" && v.synced_mikrotik && (
                      <>
                        <button className="btn btn-secondary" onClick={() => handlePrintPdf([v.id], 58)}><Printer size={14} /> 58mm</button>
                        <button className="btn btn-whatsapp" onClick={() => setWhatsappVoucher(v)}><MessageCircle size={14} /> WhatsApp</button>
                      </>
                    )}
                    {v.status !== "Anulado" && v.status !== "Expirado" && user.role !== "solo_lectura" && (
                      <button className="btn btn-danger" onClick={() => handleVoid(v.id)}>Anular</button>
                    )}
                  </div>
                </div>
              ))}
            </div>

            <div className="card desktop-only-table">
              <div className="table-wrap">
                <table>
                  <thead><tr><th>Código Único</th><th>Perfil</th><th>Precio</th><th>Uso / Datos</th><th>Estado</th><th>Acciones</th></tr></thead>
                  <tbody>
                    {vouchers.filter((v) => !statusFilter || v.status === statusFilter).map((v) => (
                      <tr key={v.id}>
                        <td><b>{v.username}</b></td>
                        <td>{v.profile_name}</td>
                        <td>{v.price_bob} {curr}</td>
                        <td>{Math.floor(v.uptime_seconds / 60)}m • {(v.bytes_total / (1024 * 1024)).toFixed(1)} MB</td>
                        <td><span className={`badge badge-${v.status}`}>{v.status}</span></td>
                        <td style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                          {v.status === "Disponible" && v.synced_mikrotik && user.role !== "solo_lectura" && (
                            <button className="btn btn-success" onClick={() => handleSell(v.id)}>Vender</button>
                          )}
                          {v.status !== "Pendiente" && v.synced_mikrotik && (
                            <>
                              <button className="btn btn-secondary" onClick={() => handlePrintPdf([v.id], 58)}>Ticket 58mm</button>
                              <button className="btn btn-whatsapp" onClick={() => setWhatsappVoucher(v)}><MessageCircle size={14} /> WhatsApp</button>
                            </>
                          )}
                          {v.status !== "Anulado" && v.status !== "Expirado" && user.role !== "solo_lectura" && (
                            <button className="btn btn-danger" onClick={() => handleVoid(v.id)}>Anular</button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </>
        )}

        {tab === "sales" && (
          <div className="card">
            <h3 style={{ marginBottom: 12 }}>Historial de Ventas ({curr})</h3>
            <div className="table-wrap">
              <table>
                <thead><tr><th>Fecha/Hora</th><th>Voucher</th><th>Perfil</th><th>Operador</th><th>Monto</th></tr></thead>
                <tbody>
                  {sales.map((s) => (
                    <tr key={s.id}>
                      <td>{new Date(s.sold_at).toLocaleString()}</td>
                      <td><b>{s.voucher_username}</b></td>
                      <td>{s.profile_name}</td>
                      <td>{s.operator_username}</td>
                      <td><b>{Number(s.amount_bob).toFixed(2)} {s.currency_symbol || curr}</b></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {tab === "reports" && reports && (
          <div className="grid-4">
            <div className="card">
              <h3 style={{ marginBottom: 10 }}>Ventas por Perfil</h3>
              <div className="table-wrap">
                <table>
                  <thead><tr><th>Perfil</th><th>Cant.</th><th>Total</th></tr></thead>
                  <tbody>
                    {reports.by_profile.map((r) => (
                      <tr key={r.label}><td>{r.label}</td><td>{r.count}</td><td>{r.total_bob.toFixed(2)} {curr}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
            <div className="card">
              <h3 style={{ marginBottom: 10 }}>Ventas por Operador</h3>
              <div className="table-wrap">
                <table>
                  <thead><tr><th>Operador</th><th>Cant.</th><th>Total</th></tr></thead>
                  <tbody>
                    {reports.by_operator.map((r) => (
                      <tr key={r.label}><td>{r.label}</td><td>{r.count}</td><td>{r.total_bob.toFixed(2)} {curr}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {tab === "mikrotik" && isAdmin && (
          <MikrotikPanel
            routers={routers}
            selectedRouterId={selectedRouterId}
            onSelectRouter={setSelectedRouterId}
            isSuperAdmin={isSuperAdmin}
            onReload={loadAll}
            setMsg={setMsg}
          />
        )}

        {tab === "brand" && isAdmin && (
          <TenantSettingsPanel tenant={tenant} profiles={profiles} onReload={loadAll} setMsg={setMsg} />
        )}

        {tab === "users" && isAdmin && (
          <>
            <div className="card">
              <h3 style={{ marginBottom: 12 }}>Crear Usuario del Sistema</h3>
              <form onSubmit={handleCreateUser} style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
                <input placeholder="Usuario" value={newUser.username} onChange={(e) => setNewUser({ ...newUser, username: e.target.value })} required />
                <input placeholder="Nombre completo" value={newUser.full_name} onChange={(e) => setNewUser({ ...newUser, full_name: e.target.value })} required />
                <input type="password" placeholder="Contraseña (min 6)" value={newUser.password} onChange={(e) => setNewUser({ ...newUser, password: e.target.value })} required />
                <select value={newUser.role} onChange={(e) => setNewUser({ ...newUser, role: e.target.value })}>
                  <option value="operador">Operador</option>
                  <option value="tenant_admin">Administrador Tenant</option>
                  <option value="solo_lectura">Solo lectura</option>
                </select>
                <button className="btn" type="submit">Crear Usuario</button>
              </form>
              <div className="table-wrap" style={{ marginTop: 14 }}>
                <table>
                  <thead><tr><th>Usuario</th><th>Nombre</th><th>Rol</th><th>Activo</th></tr></thead>
                  <tbody>
                    {usersList.map((u) => (
                      <tr key={u.id}><td><b>{u.username}</b></td><td>{u.full_name}</td><td>{u.role}</td><td>{u.is_active ? "Sí" : "No"}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
            <div className="card">
              <h3 style={{ marginBottom: 10 }}>Auditoría Reciente</h3>
              <div className="table-wrap">
                <table>
                  <thead><tr><th>Fecha</th><th>Acción</th><th>Entidad</th><th>IP</th><th>Detalle</th></tr></thead>
                  <tbody>
                    {auditLogs.map((a) => (
                      <tr key={a.id}>
                        <td>{new Date(a.created_at).toLocaleString()}</td>
                        <td><b>{a.action}</b></td>
                        <td>{a.entity}</td>
                        <td>{a.ip_address}</td>
                        <td><code>{JSON.stringify(a.details)}</code></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </>
        )}

        {tab === "tenants" && isSuperAdmin && (
          <SuperAdminPanel
            tenants={tenantsList}
            activeTenantId={activeTenantId || String(tenant?.id || "")}
            onSelectTenant={handleSelectTenant}
            onReload={async () => { await loadAdminExtras(); await loadAll(); }}
            setMsg={setMsg}
          />
        )}
      </main>

      <nav className="bottom-nav">
        <button className={tab === "dashboard" ? "active" : ""} onClick={() => selectTab("dashboard")}><LayoutDashboard size={18} />Inicio</button>
        <button className={tab === "vouchers" ? "active" : ""} onClick={() => selectTab("vouchers")}><Ticket size={18} />Vouchers</button>
        <button className={tab === "sales" ? "active" : ""} onClick={() => selectTab("sales")}><ShoppingCart size={18} />Ventas</button>
        <button className={tab === "reports" ? "active" : ""} onClick={() => selectTab("reports")}><BarChart3 size={18} />Reportes</button>
      </nav>

      {whatsappVoucher && (
        <WhatsAppModal
          voucher={whatsappVoucher}
          tenant={tenant}
          router={routers.find((r) => r.id === whatsappVoucher.mikrotik_id) || routers[0]}
          onClose={() => setWhatsappVoucher(null)}
        />
      )}
    </div>
  );
}
