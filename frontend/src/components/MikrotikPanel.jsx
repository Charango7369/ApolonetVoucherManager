import React, { useEffect, useState } from "react";
import api from "../api/client";

export default function MikrotikPanel({ routers, selectedRouterId, onSelectRouter, isSuperAdmin, onReload, setMsg }) {
  const activeRouter = routers.find((r) => r.id === Number(selectedRouterId)) || routers[0] || null;
  const [form, setForm] = useState(null);
  const [limits, setLimits] = useState({ limite_subida_mbps: "", limite_bajada_mbps: "" });
  const [creating, setCreating] = useState(false);
  const [testResult, setTestResult] = useState(null);

  useEffect(() => {
    if (activeRouter) {
      setLimits({
        limite_subida_mbps: activeRouter.limite_subida_mbps ?? "",
        limite_bajada_mbps: activeRouter.limite_bajada_mbps ?? "",
      });
    }
  }, [activeRouter?.id, activeRouter?.limite_subida_mbps, activeRouter?.limite_bajada_mbps]);

  const startEdit = (r) => {
    setCreating(false);
    setForm({ ...r, api_password: "", wifi_password: "" });
    setLimits({
      limite_subida_mbps: r.limite_subida_mbps ?? "",
      limite_bajada_mbps: r.limite_bajada_mbps ?? "",
    });
    onSelectRouter(r.id);
  };

  const startCreate = () => {
    setCreating(true);
    setForm({
      name: "MK-NUEVO",
      host_ip: "10.10.0.2",
      api_port: 8728,
      api_user: "apolonet_api",
      api_password: "",
      use_ssl: false,
      ssid: "MI_WIFI",
      wifi_password: "",
      mode: "real",
      routeros_version: "v7",
      tunnel_type: "wireguard",
      tunnel_ip: "10.10.0.2",
      hotspot_cidr: "10.50.0.0/24",
      stock_max: 150,
      stock_low_threshold: 10,
    });
  };

  const handleSaveRouter = async (e) => {
    e.preventDefault();
    try {
      const payload = {
        ...form,
        wifi_password: form.wifi_password === "" ? null : form.wifi_password,
      };
      if (creating) {
        await api.post("/mikrotik", payload);
        setMsg("Nuevo MikroTik registrado (puedes cargar límites después).");
      } else {
        await api.put(`/mikrotik/config?mikrotik_id=${activeRouter.id}`, payload);
        setMsg("Configuración MikroTik actualizada.");
      }
      setForm(null);
      await onReload();
    } catch (err) {
      setMsg(err.response?.data?.detail || "Error guardando MikroTik");
    }
  };

  const handleSaveLimits = async (e) => {
    e.preventDefault();
    if (!activeRouter) return;
    try {
      const res = await api.patch(`/mikrotik/${activeRouter.id}/limits`, {
        limite_subida_mbps: limits.limite_subida_mbps === "" ? null : Number(limits.limite_subida_mbps),
        limite_bajada_mbps: limits.limite_bajada_mbps === "" ? null : Number(limits.limite_bajada_mbps),
      });
      setTestResult(res.data);
      setMsg(res.data.fasttrack_warning ? res.data.warning_detail : "Límites de velocidad aplicados.");
      await onReload();
    } catch (err) {
      setMsg(err.response?.data?.detail || "Error aplicando límites");
    }
  };

  const handleAction = async (fn, label) => {
    try {
      const res = await fn();
      setTestResult(res.data);
      setMsg(label);
    } catch (err) {
      setTestResult({ status: "error", detail: err.response?.data?.detail || "Error de conexión" });
    }
  };

  const handleDownloadHtml = async (mkId) => {
    try {
      const res = await api.get(`/mikrotik/${mkId}/login-html`, { responseType: "blob" });
      const url = URL.createObjectURL(new Blob([res.data], { type: "text/html" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = "login.html";
      a.click();
    } catch {
      setMsg("Error descargando login.html");
    }
  };

  return (
    <>
      <div className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, flexWrap: "wrap", marginBottom: 12 }}>
          <h3>Routers MikroTik del Tenant</h3>
          <button className="btn" onClick={startCreate}>+ Agregar MikroTik</button>
        </div>
        <div className="table-wrap">
        <table>
          <thead><tr><th>Nombre</th><th>Host / Túnel</th><th>RouterOS</th><th>SSID</th><th>Stock</th><th>Límites (Sub/Baj)</th><th>Acciones</th></tr></thead>
          <tbody>
            {routers.map((r) => (
              <tr key={r.id}>
                <td><b>{r.name}</b> <small>({r.mode})</small></td>
                <td>{r.tunnel_type !== "direct" && r.tunnel_ip ? `${r.tunnel_ip} (${r.tunnel_type})` : r.host_ip}:{r.api_port}</td>
                <td>{r.routeros_version}</td>
                <td>{r.ssid} {r.has_wifi_password ? "🔒" : "(Abierta)"}</td>
                <td>
                  <span className={`badge ${r.low_stock_alert ? "badge-Anulado" : "badge-Disponible"}`}>
                    {r.stock_available} / {r.stock_max}
                  </span>
                </td>
                <td>{r.limite_subida_mbps && r.limite_bajada_mbps ? `${r.limite_subida_mbps}M / ${r.limite_bajada_mbps}M` : "Sin cola padre"}</td>
                <td style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  <button className="btn btn-secondary" onClick={() => startEdit(r)}>Editar / Límites</button>
                  <button className="btn btn-secondary" onClick={() => handleAction(() => api.post(`/mikrotik/test?mikrotik_id=${r.id}`), "Conexión verificada")}>Probar</button>
                  <button className="btn btn-secondary" onClick={() => handleAction(() => api.post(`/mikrotik/${r.id}/sync-profiles`), "Perfiles sincronizados en router")}>Sync Perfiles</button>
                  <button className="btn btn-secondary" onClick={() => handleDownloadHtml(r.id)}>login.html</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      </div>

      {form && (
        <div className="card">
          <h3 style={{ marginBottom: 10 }}>{creating ? "Registrar Nuevo MikroTik" : `Editar ${form.name}`}</h3>
          <form onSubmit={handleSaveRouter} style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 10 }}>
            <input placeholder="Nombre router" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
            <input placeholder="Host IP" value={form.host_ip} onChange={(e) => setForm({ ...form, host_ip: e.target.value })} required />
            <input type="number" placeholder="Puerto API" value={form.api_port} onChange={(e) => setForm({ ...form, api_port: Number(e.target.value) })} required />
            <input placeholder="Usuario API" value={form.api_user} onChange={(e) => setForm({ ...form, api_user: e.target.value })} required />
            <input type="password" placeholder="Contraseña API (opcional al editar)" value={form.api_password} onChange={(e) => setForm({ ...form, api_password: e.target.value })} />
            <select value={form.mode} onChange={(e) => setForm({ ...form, mode: e.target.value })}>
              <option value="real">Modo Real</option>
              <option value="mock">Modo Simulación (Mock)</option>
            </select>
            <select value={form.routeros_version} onChange={(e) => setForm({ ...form, routeros_version: e.target.value })}>
              <option value="v7">RouterOS v7</option>
              <option value="v6">RouterOS v6</option>
            </select>
            <select value={form.tunnel_type} onChange={(e) => setForm({ ...form, tunnel_type: e.target.value })}>
              <option value="direct">Conexión Directa (LAN)</option>
              <option value="wireguard">WireGuard</option>
              <option value="sstp">SSTP</option>
              <option value="openvpn">OpenVPN</option>
            </select>
            <input placeholder="IP del Túnel (ej. 10.10.0.2)" value={form.tunnel_ip || ""} onChange={(e) => setForm({ ...form, tunnel_ip: e.target.value })} />
            <input placeholder="Red Hotspot (10.50.0.0/24)" value={form.hotspot_cidr} onChange={(e) => setForm({ ...form, hotspot_cidr: e.target.value })} required />
            <input placeholder="SSID WiFi" value={form.ssid} onChange={(e) => setForm({ ...form, ssid: e.target.value })} required />
            <input placeholder="Clave WiFi (vacío = abierta)" value={form.wifi_password || ""} onChange={(e) => setForm({ ...form, wifi_password: e.target.value })} />
            <div style={{ display: "flex", gap: 8 }}>
              <button className="btn" type="submit">Guardar</button>
              <button className="btn btn-secondary" type="button" onClick={() => setForm(null)}>Cancelar</button>
            </div>
          </form>
        </div>
      )}

      {!creating && activeRouter && (
        <div className="card">
          <h3 style={{ marginBottom: 6 }}>Límites de Velocidad (Cola Padre — {activeRouter.name})</h3>
          <p style={{ fontSize: 12.5, color: "#475569", marginBottom: 12 }}>
            Recomendación: cargar <b>85–90% de la velocidad más baja medida en hora pico</b> (speedtests en 3 horarios durante 3 a 7 días). Si quedan vacíos, no se crea cola padre. Solo editable por <b>super_admin</b>.
          </p>
          <form onSubmit={handleSaveLimits} style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
            <input
              type="number"
              placeholder="Subida Mbps (ej. 6)"
              value={limits.limite_subida_mbps}
              onChange={(e) => setLimits({ ...limits, limite_subida_mbps: e.target.value })}
              disabled={!isSuperAdmin}
            />
            <input
              type="number"
              placeholder="Bajada Mbps (ej. 45)"
              value={limits.limite_bajada_mbps}
              onChange={(e) => setLimits({ ...limits, limite_bajada_mbps: e.target.value })}
              disabled={!isSuperAdmin}
            />
            {isSuperAdmin && <button className="btn" type="submit">Aplicar Límites</button>}
          </form>
        </div>
      )}

      {testResult && (
        <div className="card">
          <pre style={{ fontSize: 12.5 }}>{JSON.stringify(testResult, null, 2)}</pre>
        </div>
      )}
    </>
  );
}
