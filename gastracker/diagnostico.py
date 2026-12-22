"""Prueba el acceso a la API por capas (DNS, TCP, TLS, HTTP) para saber dónde falla."""

from __future__ import annotations

import json
import socket
import ssl
import time
from urllib.parse import urlsplit

import requests

from .config import Config

RUTA_LIGERA = "/Listados/Provincias/"  # 4 KB: la petición más pequeña que sirve para probar


def ejecutar(cfg: Config, base: str | None = None) -> dict:
    """Se detiene en la primera capa que falla. Hace una sola petición HTTP."""
    url = (base or cfg.api["base"]).rstrip("/") + RUTA_LIGERA
    partes = urlsplit(url)
    if partes.scheme != "https" or not partes.hostname:
        return {"url": url, "resultado": "url_no_valida"}
    anfitrion, puerto = partes.hostname, partes.port or 443
    informe: dict = {"url": url}
    plazo = cfg.api["timeout_conexion"]

    def medir(clave: str, inicio: float) -> None:
        informe[f"{clave}_ms"] = round((time.monotonic() - inicio) * 1000)

    try:
        t = time.monotonic()
        informe["ip"] = socket.getaddrinfo(anfitrion, puerto, type=socket.SOCK_STREAM)[0][4][0]
        medir("dns", t)
    except OSError as e:
        return informe | {"resultado": "fallo_dns", "detalle": str(e)}
    try:
        t = time.monotonic()
        conexion = socket.create_connection((anfitrion, puerto), timeout=plazo)
        medir("tcp", t)
    except OSError as e:
        return informe | {"resultado": "fallo_tcp", "detalle": str(e)}
    try:
        t = time.monotonic()
        contexto = ssl.create_default_context()
        with conexion, contexto.wrap_socket(conexion, server_hostname=anfitrion) as s:
            informe["tls"] = s.version()
        medir("tls", t)
    except OSError as e:
        return informe | {"resultado": "fallo_tls", "detalle": str(e)}
    try:
        t = time.monotonic()
        r = requests.get(
            url,
            headers={"User-Agent": cfg.api["agente"], "Accept": "application/json"},
            timeout=(plazo, cfg.api["timeout_lectura"]),
        )
        medir("http", t)
    except requests.RequestException as e:
        return informe | {"resultado": "fallo_http", "detalle": str(e)[:300]}
    informe |= {
        "codigo": r.status_code,
        "servidor": r.headers.get("Server"),
        "retry_after": r.headers.get("Retry-After"),
        "bytes": len(r.content),
    }
    if r.status_code != 200:
        # http.sys (Microsoft-HTTPAPI) contesta 503 cuando el servicio de IIS está parado.
        parado = r.status_code == 503 and "HTTPAPI" in (r.headers.get("Server") or "")
        return informe | {"resultado": "servicio_parado" if parado else "error_http"}
    try:
        informe["provincias"] = len(json.loads(r.content))
    except (ValueError, TypeError):
        return informe | {"resultado": "respuesta_ilegible"}
    return informe | {"resultado": "ok"}
