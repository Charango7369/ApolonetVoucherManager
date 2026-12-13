import random
import re
import time
from typing import Protocol
import routeros_api
import routeros_api.sentence as _ros_sentence
from routeros_api.exceptions import RouterOsApiCommunicationError, RouterOsApiConnectionError

# RouterOS 7.x emite `!empty` antes de `!done` cuando una consulta no tiene filas.
# routeros_api solo acepta re|trap|fatal|done por defecto y lanza RouterOsApiParsingError.
_ros_sentence.response_re = re.compile(b"^!(re|trap|fatal|done|empty)$")

from app.core.config import settings
from app.core.security import decrypt_secret
from app.models.domain import MikrotikConfig

OWN_PARENT_QUEUE_COMMENT = "APOLONET-PARENT-QUEUE"
OWN_PARENT_QUEUE_NAME = "APOLONET-PADRE-HOTSPOT"


class MikrotikGateway(Protocol):
    def test_connection(self) -> dict: ...
    def get_hotspot_profiles(self) -> list[dict]: ...
    def ensure_hotspot_profile(self, name: str, rate_limit: str, session_timeout: str, parent_queue: str | None = None) -> None: ...
    def get_active_users(self) -> list[dict]: ...
    def get_hotspot_users(self) -> list[dict]: ...
    def create_hotspot_user(self, username: str, password: str, profile: str, limit_uptime: str, limit_bytes: int | None = None) -> None: ...
    def revoke_hotspot_user(self, username: str) -> None: ...
    def delete_hotspot_user(self, username: str) -> None: ...
    def has_active_fasttrack(self) -> bool: ...
    def apply_parent_queue(self, target_cidr: str, upload_mbps: int, download_mbps: int) -> None: ...
    def remove_parent_queue(self) -> None: ...


class MockMikrotikClient:
    """Simulador en memoria para desarrollo y pruebas sin RouterOS físico."""

    _users: dict[str, dict] = {}
    _active: dict[str, dict] = {}
    _profiles: dict[str, dict] = {}
    _queues: dict[str, dict] = {}
    _fasttrack_enabled: bool = False

    @classmethod
    def reset_mock_state(cls) -> None:
        cls._users.clear()
        cls._active.clear()
        cls._profiles.clear()
        cls._queues.clear()
        cls._fasttrack_enabled = False

    def test_connection(self) -> dict:
        return {
            "status": "online (mock)",
            "mode": "mock",
            "identity": "MK-APOLONET-CORE-SIM",
            "board": "hEX Refresh (E50UG)",
            "version": "7.16 (Mock)",
            "cpu_load": f"{random.randint(4, 18)}%",
        }

    def get_hotspot_profiles(self) -> list[dict]:
        if self._profiles:
            return list(self._profiles.values())
        return [
            {"name": "Perfil_1H", "rate-limit": "1M/5M", "session-timeout": "1h", "shared-users": "1"},
            {"name": "Perfil_3H", "rate-limit": "1M/5M", "session-timeout": "3h", "shared-users": "1"},
            {"name": "Perfil_6H", "rate-limit": "2M/8M", "session-timeout": "6h", "shared-users": "1"},
            {"name": "Perfil_1D", "rate-limit": "2M/8M", "session-timeout": "1d", "shared-users": "1"},
            {"name": "Perfil_7D", "rate-limit": "2M/8M", "session-timeout": "7d", "shared-users": "1"},
            {"name": "Perfil_15D", "rate-limit": "2M/10M", "session-timeout": "15d", "shared-users": "1"},
            {"name": "Perfil_30D", "rate-limit": "2M/10M", "session-timeout": "30d", "shared-users": "1"},
        ]

    def ensure_hotspot_profile(self, name: str, rate_limit: str, session_timeout: str, parent_queue: str | None = None) -> None:
        self._profiles[name] = {
            "name": name,
            "rate-limit": rate_limit,
            "session-timeout": session_timeout,
            "shared-users": "1",
            "parent-queue": parent_queue or "none",
        }

    def get_active_users(self) -> list[dict]:
        return list(self._active.values())

    def get_hotspot_users(self) -> list[dict]:
        return list(self._users.values())

    def create_hotspot_user(
        self,
        username: str,
        password: str,
        profile: str,
        limit_uptime: str,
        limit_bytes: int | None = None,
    ) -> None:
        self._users[username] = {
            "name": username,
            "password": password,
            "profile": profile,
            "limit-uptime": limit_uptime,
            "limit-bytes-total": limit_bytes,
            "disabled": "no",
        }

    def revoke_hotspot_user(self, username: str) -> None:
        self._active.pop(username, None)
        if username in self._users:
            self._users[username]["disabled"] = "yes"

    def delete_hotspot_user(self, username: str) -> None:
        self._active.pop(username, None)
        self._users.pop(username, None)

    def has_active_fasttrack(self) -> bool:
        return self._fasttrack_enabled

    def apply_parent_queue(self, target_cidr: str, upload_mbps: int, download_mbps: int) -> None:
        self._queues[OWN_PARENT_QUEUE_NAME] = {
            "name": OWN_PARENT_QUEUE_NAME,
            "target": target_cidr,
            "max-limit": f"{upload_mbps}M/{download_mbps}M",
            "comment": OWN_PARENT_QUEUE_COMMENT,
        }

    def remove_parent_queue(self) -> None:
        self._queues.pop(OWN_PARENT_QUEUE_NAME, None)


class RealMikrotikClient:
    """Cliente real RouterOS API (:8728/:8729) con reconexión automática."""

    def __init__(self, host: str, port: int, username: str, password: str, use_ssl: bool = False):
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.use_ssl = use_ssl
        self._pool = None

    def _connect(self):
        if self._pool is not None:
            try:
                self._pool.disconnect()
            except Exception:
                pass
        self._pool = routeros_api.RouterOsApiPool(
            host=self.host,
            port=self.port,
            username=self.username,
            password=self.password,
            use_ssl=self.use_ssl,
            plaintext_login=True,
        )
        return self._pool.get_api()

    def _execute_with_retry(self, fn, retries: int = 3, delay: float = 0.8):
        last_err = None
        for attempt in range(retries):
            try:
                api = self._connect()
                result = fn(api)
                if self._pool:
                    self._pool.disconnect()
                return result
            except (RouterOsApiConnectionError, RouterOsApiCommunicationError, OSError) as exc:
                last_err = exc
                time.sleep(delay * (attempt + 1))
        raise ConnectionError(f"No se pudo conectar a MikroTik ({self.host}:{self.port}): {last_err}")

    def test_connection(self) -> dict:
        def _run(api):
            res = api.get_resource("/system/resource").get()[0]
            ident = api.get_resource("/system/identity").get()[0]
            return {
                "status": "online",
                "mode": "real",
                "identity": ident.get("name"),
                "board": res.get("board-name"),
                "version": res.get("version"),
                "cpu_load": f"{res.get('cpu-load', 0)}%",
            }

        return self._execute_with_retry(_run)

    def get_hotspot_profiles(self) -> list[dict]:
        return self._execute_with_retry(lambda api: api.get_resource("/ip/hotspot/user/profile").get())

    def ensure_hotspot_profile(self, name: str, rate_limit: str, session_timeout: str, parent_queue: str | None = None) -> None:
        def _run(api):
            res = api.get_resource("/ip/hotspot/user/profile")
            existing = res.get(name=name)
            fields = {
                "rate-limit": rate_limit,
                "session-timeout": session_timeout,
                "keepalive-timeout": "15m",
                "shared-users": "1",
                "status-autorefresh": "1m",
                "add-mac-cookie": "yes",
                "mac-cookie-timeout": session_timeout,
                "transparent-proxy": "no",
            }
            if parent_queue:
                fields["parent-queue"] = parent_queue
            if existing:
                res.set(id=existing[0]["id"], **fields)
            else:
                res.add(name=name, **fields)

        self._execute_with_retry(_run)

    def get_active_users(self) -> list[dict]:
        return self._execute_with_retry(lambda api: api.get_resource("/ip/hotspot/active").get())

    def get_hotspot_users(self) -> list[dict]:
        return self._execute_with_retry(lambda api: api.get_resource("/ip/hotspot/user").get())

    def create_hotspot_user(
        self,
        username: str,
        password: str,
        profile: str,
        limit_uptime: str,
        limit_bytes: int | None = None,
    ) -> None:
        def _run(api):
            payload = {
                "name": username,
                "password": password,
                "profile": profile,
                "limit-uptime": limit_uptime,
                "comment": "APOLONET SaaS",
            }
            if limit_bytes:
                payload["limit-bytes-total"] = str(limit_bytes)
            api.get_resource("/ip/hotspot/user").add(**payload)

        self._execute_with_retry(_run)

    def revoke_hotspot_user(self, username: str) -> None:
        def _run(api):
            active_res = api.get_resource("/ip/hotspot/active")
            for act in active_res.get(user=username):
                active_res.remove(id=act["id"])
            user_res = api.get_resource("/ip/hotspot/user")
            for usr in user_res.get(name=username):
                user_res.set(id=usr["id"], disabled="yes")

        self._execute_with_retry(_run)

    def delete_hotspot_user(self, username: str) -> None:
        def _run(api):
            active_res = api.get_resource("/ip/hotspot/active")
            for act in active_res.get(user=username):
                active_res.remove(id=act["id"])
            user_res = api.get_resource("/ip/hotspot/user")
            for usr in user_res.get(name=username):
                user_res.remove(id=usr["id"])

        self._execute_with_retry(_run)

    def has_active_fasttrack(self) -> bool:
        def _run(api):
            rules = api.get_resource("/ip/firewall/filter").get()
            for r in rules:
                if r.get("action") == "fasttrack-connection" and r.get("disabled") not in ("true", "yes"):
                    return True
            return False

        return self._execute_with_retry(_run)

    def apply_parent_queue(self, target_cidr: str, upload_mbps: int, download_mbps: int) -> None:
        def _run(api):
            q_res = api.get_resource("/queue/simple")
            own = [q for q in q_res.get() if q.get("comment") == OWN_PARENT_QUEUE_COMMENT]
            max_limit = f"{upload_mbps}M/{download_mbps}M"
            if own:
                q_res.set(id=own[0]["id"], target=target_cidr, **{"max-limit": max_limit})
            else:
                q_res.add(name=OWN_PARENT_QUEUE_NAME, target=target_cidr, comment=OWN_PARENT_QUEUE_COMMENT, **{"max-limit": max_limit})

        self._execute_with_retry(_run)

    def remove_parent_queue(self) -> None:
        def _run(api):
            q_res = api.get_resource("/queue/simple")
            for q in q_res.get():
                if q.get("comment") == OWN_PARENT_QUEUE_COMMENT:
                    q_res.remove(id=q["id"])

        self._execute_with_retry(_run)


def get_mikrotik_gateway(cfg: MikrotikConfig | None) -> MikrotikGateway:
    if settings.MIKROTIK_MODE.lower() == "mock" or cfg is None or cfg.mode.lower() == "mock":
        return MockMikrotikClient()
    effective_host = cfg.tunnel_ip if (cfg.tunnel_type != "direct" and cfg.tunnel_ip) else cfg.host_ip
    return RealMikrotikClient(
        host=effective_host,
        port=cfg.api_port,
        username=cfg.api_user,
        password=decrypt_secret(cfg.api_password_enc),
        use_ssl=cfg.use_ssl,
    )
