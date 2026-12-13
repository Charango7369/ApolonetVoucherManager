#!/usr/bin/env bash
set -euo pipefail

# Ejecutar como root en el VPS Linux (Ubuntu 22.04/24.04 o Debian 12).
# Instala WireGuard en el HOST (fuera de Docker) y aísla los routers entre sí.

apt-get update && apt-get install -y wireguard ufw

# Habilitar IP forwarding para que Docker alcance 10.10.0.0/24 por wg0
cat <<'EOF' > /etc/sysctl.d/99-apolonet-wg.conf
net.ipv4.ip_forward = 1
EOF
sysctl --system

mkdir -p /etc/wireguard
chmod 700 /etc/wireguard

if [ ! -f /etc/wireguard/server_private.key ]; then
  wg genkey | tee /etc/wireguard/server_private.key | wg pubkey > /etc/wireguard/server_public.key
  chmod 600 /etc/wireguard/server_private.key
fi

SERVER_PRIV=$(cat /etc/wireguard/server_private.key)

cat <<EOF > /etc/wireguard/wg0.conf
[Interface]
Address = 10.10.0.1/24
ListenPort = 51820
PrivateKey = ${SERVER_PRIV}

# Aislamiento estricto: ningún MikroTik puede ver a otro MikroTik dentro de wg0
PostUp = iptables -I FORWARD -i wg0 -o wg0 -j DROP
PostUp = iptables -I FORWARD -s 172.16.0.0/12 -o wg0 -p tcp -m multiport --dports 8728,8729 -j ACCEPT
PostDown = iptables -D FORWARD -i wg0 -o wg0 -j DROP
PostDown = iptables -D FORWARD -s 172.16.0.0/12 -o wg0 -p tcp -m multiport --dports 8728,8729 -j ACCEPT

# Ejemplo de Peer (Tenant A - APOLONET):
# [Peer]
# PublicKey = <CLAVE_PUBLICA_MIKROTIK>
# AllowedIPs = 10.10.0.2/32
EOF
chmod 600 /etc/wireguard/wg0.conf

# Firewall del host (siempre habilitar SSH ANTES de activar ufw)
ufw allow 22/tcp
ufw allow 80/tcp
ufw allow 443/tcp
ufw allow 51820/udp
ufw --force enable

systemctl enable wg-quick@wg0
systemctl restart wg-quick@wg0

echo "WireGuard listo en 10.10.0.1/24. Clave pública del VPS:"
cat /etc/wireguard/server_public.key
