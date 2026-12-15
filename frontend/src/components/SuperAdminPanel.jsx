import React, { useState } from "react";
import api from "../api/client";

export default function SuperAdminPanel({ tenants, activeTenantId, onSelectTenant, onReload, setMsg }) {
  const [form, setForm] = useState({
    name: "",
    slug: "",
    business_name: "",
    currency_symbol: "Bs",
    ticket_width_mm: 58,
    plan: "Basico",
    expires_at: "",
  });

  const handleCreate = async (e) => {
    e.preventDefault();
    try {
      const payload = {
        ...form,
        expires_at: form.expires_at ? new Date(form.expires_at).toISOString() : null,
      };
      await api.post("/tenants", payload);
      setMsg(`Tenant "${form.name}" creado correctamente.`);
      setForm({ name: "", slug: "", business_name: "", currency_symbol: "Bs", ticket_width_mm: 58, plan: "Basico", expires_at: "" });
      await onReload();
    } catch (err) {
      setMsg(err.response?.data?.detail || "Error creando tenant");
    }
  };

  const toggleActive = async (t) => {
    try {
      await api.patch(`/tenants/${t.id}`, { is_active: !t.is_active });
      setMsg(`Tenant ${t.name} ${!t.is_active ? "activado" : "suspendido"}.`);
      await onReload();
    } catch (err) {
      setMsg(err.response?.data?.detail || "Error actualizando tenant");
    }
  };

  return (
    <>
      <div className="card">
        <h3 style={{ marginBottom: 12 }}>Nuevo Tenant (Operador / Hotel / Cibercafé)</h3>
        <form onSubmit={handleCreate} style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
          <input placeholder="Nombre (ej. Hotel Andes)" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
          <input placeholder="Slug (ej. hotel-andes)" value={form.slug} onChange={(e) => setForm({ ...form, slug: e.target.value })} required />
          <input placeholder="Nombre comercial ticket" value={form.business_name} onChange={(e) => setForm({ ...form, business_name: e.target.value })} required />
          <input placeholder="Moneda (Bs)" style={{ width: 80 }} value={form.currency_symbol} onChange={(e) => setForm({ ...form, currency_symbol: e.target.value })} required />
          <select value={form.plan} onChange={(e) => setForm({ ...form, plan: e.target.value })}>
            <option value="Basico">Plan Básico</option>
            <option value="Pro">Plan Pro</option>
            <option value="WISP">Plan WISP</option>
          </select>
          <input type="date" title="Fecha vencimiento" value={form.expires_at} onChange={(e) => setForm({ ...form, expires_at: e.target.value })} />
          <button className="btn" type="submit">Crear Tenant</button>
        </form>
      </div>

      <div className="card">
        <h3 style={{ marginBottom: 12 }}>Tenants Registrados</h3>
        <div className="table-wrap">
        <table>
          <thead><tr><th>ID</th><th>Nombre</th><th>Marca</th><th>Plan</th><th>Vencimiento</th><th>Estado</th><th>Acciones</th></tr></thead>
          <tbody>
            {tenants.map((t) => {
              const isSelected = String(activeTenantId) === String(t.id);
              return (
                <tr
                  key={t.id}
                  style={{
                    background: isSelected ? "rgba(59, 130, 246, 0.22)" : "transparent",
                    boxShadow: isSelected ? "inset 3px 0 0 #60a5fa" : "none",
                  }}
                >
                  <td><b>{t.id}</b></td>
                  <td><b>{t.name}</b> <small style={{ color: "#93c5fd" }}>({t.slug})</small></td>
                  <td>{t.business_name}</td>
                  <td>{t.plan}</td>
                  <td>{t.expires_at ? new Date(t.expires_at).toLocaleDateString() : "Sin fecha"}</td>
                  <td><span className={`badge ${t.is_active ? "badge-Disponible" : "badge-Anulado"}`}>{t.is_active ? "Activo" : "Suspendido"}</span></td>
                  <td style={{ display: "flex", gap: 6 }}>
                    <button className={`btn ${isSelected ? "" : "btn-secondary"}`} onClick={() => onSelectTenant(t.id)}>
                      {isSelected ? "Seleccionado ✓" : "Gestionar"}
                    </button>
                    <button className={`btn ${t.is_active ? "btn-danger" : "btn-success"}`} onClick={() => toggleActive(t)}>
                      {t.is_active ? "Suspender" : "Activar"}
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        </div>
      </div>
    </>
  );
}
