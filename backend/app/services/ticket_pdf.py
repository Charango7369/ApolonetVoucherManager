from io import BytesIO
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas


def _clean_text(value: str | None, max_len: int = 40) -> str:
    if not value:
        return ""
    sanitized = "".join(ch for ch in str(value) if ch.isprintable())
    return sanitized.strip()[:max_len]


def build_thermal_ticket_pdf(
    tickets: list[dict],
    width_mm: int = 58,
    *,
    business_name: str = "INTERNET APOLONET",
    subtitle: str = "WiFi Alta Velocidad",
    wifi_ssid: str = "APOLONET_WIFI",
    wifi_password: str | None = "apolonetwifi",
    currency_symbol: str = "Bs",
) -> bytes:
    """Genera PDF térmico 58mm u 80mm con ficha de código único y marca parametrizable."""
    buffer = BytesIO()
    page_w = width_mm * mm
    page_h = 94 * mm
    c = canvas.Canvas(buffer, pagesize=(page_w, page_h))

    safe_biz = _clean_text(business_name, 28) or "INTERNET WIFI"
    safe_sub = _clean_text(subtitle, 30)
    safe_ssid = _clean_text(wifi_ssid, 32)
    safe_wifi_pwd = _clean_text(wifi_password, 32)
    safe_curr = _clean_text(currency_symbol, 6) or "Bs"

    for t in tickets:
        y = page_h - 8 * mm
        cx = page_w / 2
        left = 4.5 * mm

        c.setFont("Courier-Bold", 9.5)
        c.drawCentredString(cx, y, "--------------------------------")
        y -= 4.5 * mm
        c.setFont("Courier-Bold", 11)
        c.drawCentredString(cx, y, safe_biz)
        if safe_sub:
            y -= 4 * mm
            c.setFont("Courier", 8.5)
            c.drawCentredString(cx, y, safe_sub)
        y -= 4 * mm
        c.drawCentredString(cx, y, "--------------------------------")

        y -= 5.5 * mm
        c.setFont("Courier", 8.5)
        c.drawString(left, y, f"Red WiFi:   {safe_ssid}")
        if safe_wifi_pwd:
            y -= 4.5 * mm
            c.drawString(left, y, f"Clave WiFi: {safe_wifi_pwd}")
        y -= 4 * mm
        c.drawCentredString(cx, y, "--------------------------------")

        y -= 5.5 * mm
        c.setFont("Courier-Bold", 10.5)
        c.drawString(left, y, f"Codigo:     {_clean_text(t['code'], 24)}")

        y -= 5.5 * mm
        c.setFont("Courier", 8.5)
        c.drawString(left, y, f"Uso:        {_clean_text(t['duration_label'], 14)} ({_clean_text(t['data_limit_label'], 10)})")
        y -= 4.5 * mm
        c.drawString(left, y, f"Valida:     {_clean_text(t['validity_label'], 12)} (1er uso)")
        y -= 4.5 * mm
        c.drawString(left, y, f"Precio:     {_clean_text(t['price_bob'], 12)} {safe_curr}")
        y -= 4.5 * mm
        c.drawString(left, y, f"Fecha:      {_clean_text(t['date_label'], 16)}")

        y -= 5 * mm
        c.drawCentredString(cx, y, "--------------------------------")
        y -= 4.5 * mm
        c.setFont("Courier", 8)
        c.drawCentredString(cx, y, "1. Conectate al WiFi" + (" con la clave" if safe_wifi_pwd else ""))
        y -= 4 * mm
        c.drawCentredString(cx, y, "2. Abre tu navegador e ingresa")
        y -= 4 * mm
        c.drawCentredString(cx, y, "   tu Codigo. ¡Gracias!")
        y -= 4.5 * mm
        c.drawCentredString(cx, y, "--------------------------------")
        c.showPage()

    c.save()
    return buffer.getvalue()
