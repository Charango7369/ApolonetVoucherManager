import React, { useState } from "react";
import { MessageCircle, Copy, X, Share2, Download } from "lucide-react";
import { API_BASE_URL } from "../api/client";

export function buildWhatsappMessage({ voucher, tenant, router, includeQrLink }) {
  const brand = tenant?.business_name || "APOLONET";
  const curr = tenant?.currency_symbol || "Bs";
  const ssid = router?.ssid || "APOLONET_WIFI";
  const wifiNote = router?.has_wifi_password ? "(solicitar clave WiFi en caja)" : "(Red abierta)";
  const portalUrl = tenant?.hotspot_login_url || "http://wifi.apolodigital.lat";
  const directIpUrl = "http://10.50.0.1";
  const qrBase = API_BASE_URL.startsWith("http")
    ? API_BASE_URL
    : `${window.location.origin}${API_BASE_URL}`;
  const qrUrl =
    includeQrLink && tenant?.payment_qr_data
      ? `${qrBase}/tenants/${tenant.id}/payment-qr`
      : null;

  const linkLines =
    portalUrl.trim() === directIpUrl
      ? [`${directIpUrl}`, `http://wifi.apolodigital.lat`]
      : [`${directIpUrl}`, `${portalUrl}`];

  const lines = [
    `*${brand}*`,
    `Tu ticket de acceso WiFi está listo:`,
    ``,
    `*Código:* \`${voucher.username}\``,
    `*Plan:* ${voucher.profile_name}`,
    `*Precio:* ${voucher.price_bob} ${curr}`,
    `*Red WiFi:* ${ssid} ${wifiNote}`,
    ``,
    `1. Conéctate a la red WiFi *${ssid}*.`,
    `2. Entra a cualquiera de estos enlaces para colocar tu código:`,
    ...linkLines,
  ];

  if (qrUrl) {
    lines.push(``, `*QR de pago:* ${qrUrl}`);
  }

  return lines.join("\n");
}

export default function WhatsAppModal({ voucher, tenant, router, onClose }) {
  const [countryCode, setCountryCode] = useState("591");
  const [phone, setPhone] = useState("");
  const [includeQrLink, setIncludeQrLink] = useState(Boolean(tenant?.payment_qr_data));
  const [message, setMessage] = useState(() =>
    buildWhatsappMessage({ voucher, tenant, router, includeQrLink: Boolean(tenant?.payment_qr_data) })
  );
  const [copied, setCopied] = useState(false);

  const toggleQrLink = (checked) => {
    setIncludeQrLink(checked);
    setMessage(buildWhatsappMessage({ voucher, tenant, router, includeQrLink: checked }));
  };

  const handleSend = (e) => {
    e.preventDefault();
    const cleanPhone = phone.replace(/\D/g, "");
    const cleanCode = countryCode.replace(/\D/g, "");
    const fullNumber = cleanPhone
      ? cleanPhone.startsWith(cleanCode) && cleanPhone.length > 8
        ? cleanPhone
        : `${cleanCode}${cleanPhone}`
      : "";
    const encoded = encodeURIComponent(message);
    const url = fullNumber ? `https://wa.me/${fullNumber}?text=${encoded}` : `https://wa.me/?text=${encoded}`;
    window.open(url, "_blank", "noopener,noreferrer");
  };

  const handleShareWithQr = async () => {
    if (!tenant?.payment_qr_data) return;
    try {
      const res = await fetch(tenant.payment_qr_data);
      const blob = await res.blob();
      const file = new File([blob], "qr-pago.png", { type: blob.type || "image/png" });
      if (navigator.canShare && navigator.canShare({ files: [file] })) {
        await navigator.share({ files: [file], title: "Ticket y QR de Pago", text: message });
        return;
      }
    } catch {}
    handleDownloadQr();
  };

  const handleDownloadQr = () => {
    if (!tenant?.payment_qr_data) return;
    const a = document.createElement("a");
    a.href = tenant.payment_qr_data;
    a.download = `qr-pago-${tenant.slug || "tenant"}.png`;
    a.click();
  };

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(message);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {}
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
          <h3 style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <MessageCircle size={18} color="#4ade80" /> Enviar Ticket por WhatsApp
          </h3>
          <button type="button" className="btn btn-secondary" style={{ minHeight: 34, padding: "4px 10px" }} onClick={onClose}>
            <X size={16} />
          </button>
        </div>

        <form onSubmit={handleSend} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div>
            <label style={{ display: "block", fontSize: 13, fontWeight: 600, marginBottom: 4 }}>
              Número de WhatsApp (opcional para elegir contacto en la app)
            </label>
            <div style={{ display: "grid", gridTemplateColumns: "90px 1fr", gap: 8 }}>
              <input
                type="tel"
                inputMode="numeric"
                placeholder="591"
                value={countryCode}
                onChange={(e) => setCountryCode(e.target.value)}
                aria-label="Código de país"
              />
              <input
                type="tel"
                inputMode="tel"
                placeholder="Ej. 71234567"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                aria-label="Número de teléfono"
              />
            </div>
          </div>

          {tenant?.payment_qr_data && (
            <div style={{ display: "flex", alignItems: "center", gap: 12, background: "rgba(8,18,34,0.7)", padding: 10, borderRadius: 10, border: "1px solid rgba(59,130,246,0.22)" }}>
              <img src={tenant.payment_qr_data} alt="QR de Pago" style={{ width: 64, height: 64, objectFit: "contain", background: "#fff", borderRadius: 6, padding: 3 }} />
              <div style={{ flex: 1, fontSize: 12.5 }}>
                <label style={{ display: "flex", alignItems: "center", gap: 8, cursor: "pointer", marginBottom: 6 }}>
                  <input type="checkbox" checked={includeQrLink} onChange={(e) => toggleQrLink(e.target.checked)} style={{ width: "auto", minHeight: "auto" }} />
                  <span>Incluir enlace del QR en el texto</span>
                </label>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  <button type="button" className="btn btn-secondary" style={{ minHeight: 32, padding: "4px 10px", fontSize: 12 }} onClick={handleShareWithQr}>
                    <Share2 size={13} /> Compartir Imagen QR
                  </button>
                  <button type="button" className="btn btn-secondary" style={{ minHeight: 32, padding: "4px 10px", fontSize: 12 }} onClick={handleDownloadQr}>
                    <Download size={13} /> Descargar QR
                  </button>
                </div>
              </div>
            </div>
          )}

          <div>
            <label style={{ display: "block", fontSize: 13, fontWeight: 600, marginBottom: 4 }}>
              Mensaje del Ticket
            </label>
            <textarea value={message} onChange={(e) => setMessage(e.target.value)} />
          </div>

          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button type="submit" className="btn btn-whatsapp" style={{ flex: 1 }}>
              <MessageCircle size={16} /> Abrir WhatsApp
            </button>
            <button type="button" className="btn btn-secondary" onClick={handleCopy}>
              <Copy size={15} /> {copied ? "Copiado ✓" : "Copiar"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
