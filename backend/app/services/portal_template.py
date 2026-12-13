import html
from app.models.domain import HotspotProfile, Tenant


def render_login_html(tenant: Tenant, profiles: list[HotspotProfile]) -> str:
    """Genera una plantilla HTML liviana para RouterOS con todo texto del tenant escapado."""
    biz = html.escape(tenant.business_name or "INTERNET WIFI")
    curr = html.escape(tenant.currency_symbol or "Bs")
    dec = int(tenant.currency_decimals or 2)

    plans_html = "\n".join(
        f'      <div class="plan"><b>{html.escape(p.name)}</b><span>{p.price_bob:.{dec}f} {curr}</span></div>'
        for p in profiles[:6]
    )

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
  <meta http-equiv="pragma" content="no-cache">
  <meta http-equiv="expires" content="-1">
  <title>{biz} - Acceso WiFi</title>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }}
    body {{ background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 100%); min-height: 100vh; display: flex; align-items: center; justify-content: center; padding: 16px; color: #1e293b; }}
    .card {{ background: #fff; width: 100%; max-width: 390px; border-radius: 16px; padding: 26px 20px; box-shadow: 0 20px 40px rgba(0,0,0,.35); text-align: center; }}
    .brand {{ font-size: 21px; font-weight: 800; color: #0f172a; margin-top: 8px; }}
    .subtitle {{ font-size: 13px; color: #64748b; margin: 4px 0 16px; }}
    .alert {{ background: #fee2e2; color: #b91c1c; border: 1px solid #fecaca; padding: 10px; border-radius: 8px; font-size: 13px; margin-bottom: 14px; }}
    .info-box {{ background: #eff6ff; color: #1e40af; border-radius: 10px; padding: 10px 12px; font-size: 12.5px; margin-bottom: 16px; text-align: left; }}
    label {{ display: block; text-align: left; font-size: 13px; font-weight: 600; color: #334155; margin-bottom: 5px; }}
    input[type="text"] {{ width: 100%; padding: 12px 14px; border: 1.5px solid #cbd5e1; border-radius: 10px; font-size: 16px; margin-bottom: 12px; }}
    .btn {{ width: 100%; padding: 13px; background: #2563eb; color: #fff; border: none; border-radius: 10px; font-size: 16px; font-weight: 700; cursor: pointer; }}
    .plans {{ margin-top: 18px; border-top: 1px solid #e2e8f0; padding-top: 12px; display: flex; flex-wrap: wrap; gap: 8px; }}
    .plan {{ flex: 1 1 28%; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 8px 4px; }}
    .plan b {{ display: block; font-size: 12px; color: #0f172a; }}
    .plan span {{ font-size: 12px; color: #2563eb; font-weight: 700; }}
    .footer {{ margin-top: 14px; font-size: 11px; color: #94a3b8; }}
  </style>
</head>
<body>
  <div class="card">
    <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="#2563eb" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.55a11 11 0 0 1 14.08 0"/><path d="M1.42 9a16 16 0 0 1 21.16 0"/><path d="M8.53 16.11a6 6 0 0 1 6.95 0"/><line x1="12" y1="20" x2="12.01" y2="20"/></svg>
    <div class="brand">{biz}</div>
    <div class="subtitle">Acceso WiFi por Fichas</div>
    $(if error)<div class="alert">$(error)</div>$(endif)
    <div class="info-box">Ingresa el <b>Código</b> impreso en tu ficha. Válido para 1 dispositivo.</div>
    <form name="login" action="$(link-login-only)" method="post" onSubmit="return doLogin()">
      <input type="hidden" name="dst" value="$(link-orig)" />
      <input type="hidden" name="popup" value="true" />
      <input type="hidden" name="password" value="" />
      <label for="username">Código de tu ficha</label>
      <input id="username" name="username" type="text" value="$(username)" placeholder="Ingresa tu código" required autocomplete="off" autocapitalize="none" autocorrect="off" spellcheck="false" />
      <button type="submit" class="btn">Conectar a Internet</button>
    </form>
    <div class="plans">
{plans_html}
    </div>
    <div class="footer">IP: $(ip) • MAC: $(mac)</div>
  </div>
  $(if chap-id)
  <form name="sendin" action="$(link-login-only)" method="post" style="display:none">
    <input type="hidden" name="username" /><input type="hidden" name="password" />
    <input type="hidden" name="dst" value="$(link-orig)" /><input type="hidden" name="popup" value="true" />
  </form>
  <script src="/md5.js"></script>
  $(endif)
  <script>
    function doLogin() {{
      var code = document.login.username.value.replace(/\\s+/g, '');
      document.login.username.value = code;
      $(if chap-id)
      document.sendin.username.value = code;
      document.sendin.password.value = hexMD5('$(chap-id)' + code + '$(chap-challenge)');
      document.sendin.submit();
      return false;
      $(else)
      document.login.password.value = code;
      return true;
      $(endif)
    }}
  </script>
</body>
</html>
"""
