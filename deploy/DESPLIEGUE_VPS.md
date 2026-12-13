# Guía de Despliegue en VPS Linux — **APOLONET Voucher Manager (SaaS)**

## 1. Requisitos del VPS
- Ubuntu 22.04 / 24.04 o Debian 12 (1–2 vCPU, 2 GB RAM, 20+ GB SSD).
- Docker Engine + Docker Compose v2.
- Dominio apuntando por DNS (registro `A`) a la IP pública del VPS.

## 2. Configurar WireGuard en el Host del VPS (fuera de Docker)
```bash
chmod +x deploy/vps_setup_wireguard.sh deploy/backup_postgres.sh
sudo ./deploy/vps_setup_wireguard.sh
```
Esto crea `wg0` (`10.10.0.1/24`), abre `22/tcp`, `80/tcp`, `443/tcp`, `51820/udp` y aplica `iptables -I FORWARD -i wg0 -o wg0 -j DROP` para que los routers de distintos tenants **nunca puedan verse entre sí**.

## 3. Levantar el Stack Docker de Producción
```bash
cp .env.prod.example .env
# Editar .env con DB_PASSWORD, DOMAIN, CORS_ORIGINS, JWT_SECRET y FERNET_KEY reales
docker compose -f docker-compose.prod.yml up -d --build
```
- **Caddy** gestiona TLS/HTTPS automático en `:443`.
- **PostgreSQL** no expone el puerto `5432` al exterior.
- Todos los contenedores rotan logs (`json-file`, máx. 10 MB × 5 archivos).

## 4. Programar Backups Diarios Automáticos
```bash
sudo crontab -e
# Agregar (3:00 AM cada día):
0 3 * * * /opt/apolonet/deploy/backup_postgres.sh >> /var/log/apolonet_backup.log 2>&1
```

## 5. Checklist Manual de Alta de un Nuevo Tenant / MikroTik (`super_admin`)
1. Crear **Tenant** y su **`tenant_admin`** desde el panel (`Tenants` → `Usuarios`).
2. Configurar **WireGuard en el MikroTik cliente (RouterOS v7+)** (si es RouterOS 6, usar SSTP/OpenVPN hacia el VPS):
   ```routeros
   /interface wireguard add name=wg-vps listen-port=51820
   /ip address add address=10.10.0.2/24 interface=wg-vps
   /interface wireguard peers add interface=wg-vps public-key="<CLAVE_PUBLICA_VPS>" \
       endpoint-address=<IP_PUBLICA_VPS> endpoint-port=51820 allowed-address=10.10.0.1/32 \
       persistent-keepalive=25s

   # Usuario API con permisos mínimos y acceso SOLO desde 10.10.0.1 (nunca desde WAN)
   /user group add name=apolonet_api policy=read,write,api,policy,test
   /user add name=apolonet_api group=apolonet_api address=10.10.0.1/32 password="<CLAVE_API_FUERTE>"
   /ip service set api address=10.10.0.1/32 disabled=no
   /ip firewall filter add chain=input in-interface=wg-vps src-address=10.10.0.1 protocol=tcp dst-port=8728 action=accept place-before=0 comment="API desde VPS WireGuard"
   ```
3. Agregar el `[Peer]` del MikroTik en `/etc/wireguard/wg0.conf` del VPS y recargar: `wg syncconf wg0 <(wg-quick strip wg0)`.
4. Registrar el MikroTik en el panel web (`tunnel_type=wireguard`, `tunnel_ip=10.10.0.2`, `host_ip=10.10.0.2`, `hotspot_cidr`, `ssid`, `wifi_password`). **No es necesario cargar límites de velocidad en el alta.**
5. Presionar **Probar** y **Sync Perfiles**, generar 1 ficha de prueba y descargar `login.html`.
6. Cuando existan mediciones de hora pico (3 horarios durante 3–7 días), el `super_admin` carga el **85–90% del valor más bajo** en `limite_subida_mbps` y `limite_bajada_mbps`.
