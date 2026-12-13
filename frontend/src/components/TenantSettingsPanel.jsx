import React, { useEffect, useState } from "react";
import api from "../api/client";

function compressImageToDataUrl(file, maxSize = 600) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = reject;
    reader.onload = () => {
      const img = new Image();
      img.onerror = reject;
      img.onload = () => {
        const scale = Math.min(1, maxSize / Math.max(img.width, img.height));
        const w = Math.round(img.width * scale);
        const h = Math.round(img.height * scale);
        const canvas = document.createElement("canvas");
        canvas.width = w;
        canvas.height = h;
        const ctx = canvas.getContext("2d");
        ctx.drawImage(img, 0, 0, w, h);
        resolve(canvas.toDataURL("image/png", 0.9));
      };
      img.src = reader.result;
    };
    reader.readAsDataURL(file);
  });
}

export default function TenantSettingsPanel({ tenant, profiles, onReload, setMsg }) {
  const [brand, setBrand] = useState(
    tenant || {
      business_name: "",
      currency_symbol: "Bs",
      ticket_width_mm: 58,
      timezone: "America/La_Paz",
      hotspot_login_url: "http://wifi.apolodigital.lat",
      payment_qr_data: null,
    }
  );

  useEffect(() => {
    if (tenant) setBrand(tenant);
  }, [tenant?.id]);

  const [prof, setProf] = useState({
    name: "",
    mikrotik_profile: "",
    prefix: "",
    duration_minutes: 60,
    rate_limit: "1M/5M",
    price_bob: 5,
  });

  const handleQrUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const dataUrl = await compressImageToDataUrl(file, 600);
      setBrand({ ...brand, payment_qr_data: dataUrl });
      setMsg("QR cargado. Presiona 'Guardar Marca y QR' para guardarlo.");
    } catch {
      setMsg("No se pudo leer la imagen del QR.");
    }
  };

  const handleSaveBrand = async (e) => {
    e.preventDefault();
    try {
      await api.patch("/tenants/me", {
        business_name: brand.business_name,
        currency_symbol: brand.currency_symbol,
        ticket_width_mm: Number(brand.ticket_width_mm),
        timezone: brand.timezone,
        hotspot_login_url: brand.hotspot_login_url || "http://wifi.apolodigital.lat",
        payment_qr_data: brand.payment_qr_data || null,
      });
      setMsg("Marca, portal y QR de pago actualizados.");
      await onReload();
    } catch (err) {
      setMsg(err.response?.data?.detail || "Error guardando marca");
    }
  };

  const handleCreateProfile = async (e) => {
    e.preventDefault();
    try {
      await api.post("/mikrotik/profiles", { ...prof, duration_minutes: Number(prof.duration_minutes), price_bob: Number(prof.price_bob) });
      setMsg(`Plan ${prof.name} agregado al catálogo del tenant.`);
      setProf({ name: "", mikrotik_profile: "", prefix: "", duration_minutes: 60, rate_limit: "1M/5M", price_bob: 5 });
      await onReload();
    } catch (err) {
      setMsg(err.response?.data?.detail || "Error creando plan");
    }
  };

  return (
    <>
      <div className="card">
        <h3 style={{ marginBottom: 12 }}>Marca, Portal y QR de Pago del Tenant</h3>
        <form onSubmit={handleSaveBrand} style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: 10, alignItems: "center" }}>
          <input placeholder="Nombre comercial" value={brand.business_name} onChange={(e) => setBrand({ ...brand, business_name: e.target.value })} required />
          <input placeholder="Moneda (Bs)" value={brand.currency_symbol} onChange={(e) => setBrand({ ...brand, currency_symbol: e.target.value })} required />
          <select value={brand.ticket_width_mm} onChange={(e) => setBrand({ ...brand, ticket_width_mm: Number(e.target.value) })}>
            <option value={58}>Ticket 58mm</option>
            <option value={80}>Ticket 80mm</option>
          </select>
          <input placeholder="Zona horaria" value={brand.timezone} onChange={(e) => setBrand({ ...brand, timezone: e.target.value })} required />
          <input
            placeholder="Enlace portal (ej. http://wifi.apolodigital.lat)"
            value={brand.hotspot_login_url || ""}
            onChange={(e) => setBrand({ ...brand, hotspot_login_url: e.target.value })}
            required
          />
          <div>
            <label style={{ display: "block", fontSize: 12, color: "#c8deff", marginBottom: 4 }}>Subir QR de Pago (PNG/JPG)</label>
            <input type="file" accept="image/*" onChange={handleQrUpload} style={{ padding: 6 }} />
          </div>
          {brand.payment_qr_data && (
            <div style={{ display: "flex", alignItems: "center", gap: 10, gridColumn: "1 / -1" }}>
              <img src={brand.payment_qr_data} alt="QR de Pago" style={{ width: 88, height: 88, objectFit: "contain", background: "#fff", borderRadius: 8, padding: 4 }} />
              <button type="button" className="btn btn-danger" onClick={() => setBrand({ ...brand, payment_qr_data: null })}>
                Quitar QR
              </button>
            </div>
          )}
          <button className="btn" type="submit">Guardar Marca y QR</button>
        </form>
      </div>

      <div className="card">
        <h3 style={{ marginBottom: 12 }}>Catálogo de Planes del Tenant</h3>
        <form onSubmit={handleCreateProfile} style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 14 }}>
          <input placeholder="Nombre (ej. 2 Horas)" value={prof.name} onChange={(e) => setProf({ ...prof, name: e.target.value })} required />
          <input placeholder="Perfil MikroTik (ej. Perfil_2H)" value={prof.mikrotik_profile} onChange={(e) => setProf({ ...prof, mikrotik_profile: e.target.value })} required />
          <input placeholder="Prefijo (2H)" style={{ width: 90 }} value={prof.prefix} onChange={(e) => setProf({ ...prof, prefix: e.target.value })} required />
          <input type="number" placeholder="Minutos" style={{ width: 95 }} value={prof.duration_minutes} onChange={(e) => setProf({ ...prof, duration_minutes: e.target.value })} required />
          <input placeholder="Rate (1M/5M)" style={{ width: 110 }} value={prof.rate_limit} onChange={(e) => setProf({ ...prof, rate_limit: e.target.value })} required />
          <input type="number" step="0.01" placeholder="Precio" style={{ width: 90 }} value={prof.price_bob} onChange={(e) => setProf({ ...prof, price_bob: e.target.value })} required />
          <button className="btn" type="submit">+ Agregar Plan</button>
        </form>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Plan</th><th>Perfil RouterOS</th><th>Duración</th><th>Velocidad</th><th>Precio</th></tr></thead>
            <tbody>
              {profiles.map((p) => (
                <tr key={p.id}>
                  <td><b>{p.name}</b></td>
                  <td>{p.mikrotik_profile}</td>
                  <td>{p.duration_minutes} min</td>
                  <td>{p.rate_limit}</td>
                  <td><b>{p.price_bob} {brand.currency_symbol}</b></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}
