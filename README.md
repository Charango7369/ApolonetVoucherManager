# APOLONET Voucher Manager — MVP (ApoloDigital)

Plataforma web para administrar un MikroTik Hotspot (`hEX Refresh` / RouterOS v7) con venta de vouchers por tiempo, impresión térmica 58mm/80mm, caja en Bolivianos (`BOB`) y auditoría.

## Arquitectura MVP (PC de Caja + Tailscale)

- **Despliegue:** PC local de administración conectada a la LAN Admin del MikroTik (`192.168.10.10` -> MikroTik `192.168.10.1:8728`).
- **Soporte Remoto:** Tailscale instalado en la PC de caja (sin tocar Starlink CGNAT ni abrir puertos).
- **Modo Simulación (`MIKROTIK_MODE=mock`):** Permite probar todo el flujo (login, lotes, ventas, PDF 58mm, dashboard y reportes) sin MikroTik físico conectado.
- **Migración futura a Railway:** El dominio de negocio está desacoplado de la infraestructura; basta configurar `DATABASE_URL` y `PORT` en Railway cuando se escale a múltiples hotspots.

## Inicio rápido con Docker Compose

1. Copia `.env.example` a `.env` y ajusta las claves:
   ```bash
   cp .env.example .env
   ```
2. Levanta los servicios:
   ```bash
   docker compose up -d --build
   ```
3. Accede a:
   - **Frontend:** http://localhost:8080
   - **Backend Swagger UI:** http://localhost:8010/docs

## Credenciales iniciales (Seed automático)

- **Administrador:** `admin` / `ApoloAdmin2026!`
- **Operador de Caja:** `caja1` / `ApoloCaja2026!`

*(Cambiar ambas contraseñas desde el panel de Usuarios antes de salir a producción).*
