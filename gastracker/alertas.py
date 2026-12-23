"""Avisos de bajadas de precio por Telegram.

Las estaciones favoritas dicen mucho de dónde vive uno y el repositorio es público: por eso
pueden ir en un secreto (ALERTAS_CONFIG) y el estado solo guarda huellas, nunca estaciones.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import tomllib
from dataclasses import dataclass
from datetime import date, timedelta

import requests

from . import registro
from .almacen import Almacen, escribir_atomico
from .config import NOMBRES, RAIZ, Config
from .errores import ErrorConfiguracion, ErrorDatos, ErrorEnvio
from .islas import municipio_natural
from .proceso import hoy_en_canarias

_MARGEN = 1e-9
_LIMITE_MENSAJE = 3800  # Telegram admite 4096 caracteres
_DIAS_ESTADO = 60


@dataclass(frozen=True)
class Favorita:
    estacion: str
    combustibles: tuple[str, ...]
    umbral: float


@dataclass(frozen=True)
class Bajada:
    id_estacion: str
    combustible: str
    nombre: str
    municipio: str
    antes: float
    fecha_antes: str
    ahora: float
    fecha: str

    @property
    def diferencia(self) -> float:
        return round(self.antes - self.ahora, 3)

    def texto(self) -> str:
        return (
            f"⛽ {self.nombre} ({municipio_natural(self.municipio)})\n"
            f"{NOMBRES[self.combustible]}: {_eur(self.antes)} → {_eur(self.ahora)} "
            f"(baja {_eur(self.diferencia)}/l)\n"
            f"Precio del {_dia(self.fecha)}; el anterior era del {_dia(self.fecha_antes)}"
        )


def _eur(v: float) -> str:
    return f"{v:.3f} €".replace(".", ",")


def _dia(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%d/%m/%Y")


def cargar_favoritas() -> list[Favorita]:
    texto = os.environ.get("ALERTAS_CONFIG", "").strip()
    if not texto:
        archivo = RAIZ / "config" / "alertas.toml"
        if not archivo.exists():
            return []
        texto = archivo.read_text(encoding="utf-8")
    try:
        datos = tomllib.loads(texto)
        general = float(datos.get("umbral", 0.01))
        favoritas = [
            Favorita(
                str(f["estacion"]),
                tuple(f.get("combustibles", ["g95"])),
                float(f.get("umbral", general)),
            )
            for f in datos.get("favorita", [])
        ]
    except (tomllib.TOMLDecodeError, KeyError, TypeError, ValueError) as e:
        # Sin detalle: el contenido puede venir de un secreto y los logs son públicos.
        raise ErrorConfiguracion(
            f"La configuración de alertas no es válida ({type(e).__name__})"
        ) from None
    for f in favoritas:
        if f.umbral <= 0 or not f.combustibles or set(f.combustibles) - set(NOMBRES):
            raise ErrorConfiguracion("Una favorita tiene un umbral o un combustible no válido")
    return favoritas


def detectar(almacen: Almacen, favoritas: list[Favorita], dia: date) -> list[Bajada]:
    """Bajadas del día frente al último precio válido anterior de cada favorita."""
    if not favoritas or not almacen.ruta(dia).exists():
        return []
    hoy = almacen.leer(desde=dia, hasta=dia)
    hoy = hoy[(hoy["calidad"] == "ok") & (hoy["origen"] == "actual")]
    actuales = {(f.id_estacion, f.combustible): f for f in hoy.itertuples()}
    previos = {(f.id_estacion, f.combustible): f for f in almacen.ultimos_validos(dia).itertuples()}
    bajadas: dict[tuple[str, str], Bajada] = {}
    for fav in favoritas:
        for combustible in fav.combustibles:
            clave = (fav.estacion, combustible)
            a, p = actuales.get(clave), previos.get(clave)
            if a is None or p is None or p.precio - a.precio < fav.umbral - _MARGEN:
                continue
            bajadas[clave] = Bajada(
                fav.estacion, combustible, a.nombre, a.municipio, p.precio, p.fecha, a.precio,
                dia.isoformat(),
            )  # fmt: skip
    return list(bajadas.values())


class Telegram:
    def __init__(self, token: str, chat: str, sesion: requests.Session | None = None):
        self._token, self._chat = token, chat
        self._sesion = sesion or requests.Session()

    @classmethod
    def del_entorno(cls) -> Telegram | None:
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
        return cls(token, chat) if token and chat else None

    def huella(self, b: Bajada) -> str:
        texto = f"{b.id_estacion}|{b.combustible}|{b.fecha}|{b.ahora:.3f}"
        return hmac.new(self._token.encode(), texto.encode(), hashlib.sha256).hexdigest()

    def enviar(self, texto: str, html: bool = False, silencio: bool = False) -> None:
        extra = {"parse_mode": "HTML"} if html else {}
        if silencio:
            extra["disable_notification"] = True
        try:
            r = self._sesion.post(
                f"https://api.telegram.org/bot{self._token}/sendMessage",
                json={
                    "chat_id": self._chat,
                    "text": texto,
                    "link_preview_options": {"is_disabled": True},
                    **extra,
                },
                timeout=(10, 20),
            )
        except requests.RequestException as e:
            # La excepción original lleva la URL, y la URL lleva el token.
            raise ErrorEnvio(f"No se pudo contactar con Telegram ({type(e).__name__})") from None
        if r.status_code != 200:
            raise ErrorEnvio(f"Telegram respondió HTTP {r.status_code}")


def _leer_estado(cfg: Config) -> dict[str, str]:
    try:
        return json.loads(cfg.estado_alertas.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError as e:
        raise ErrorDatos("El estado de las alertas está dañado; bórralo o recupéralo de git") from e


def avisar(cfg: Config, telegram: Telegram | None, simular: bool = False) -> int:
    """Envía las bajadas nuevas de hoy. Devuelve cuántas se avisaron."""
    favoritas = cargar_favoritas()
    if not favoritas:
        registro.info("alertas_sin_favoritas")
        return 0
    dia = hoy_en_canarias()
    bajadas = detectar(Almacen(cfg), favoritas, dia)
    if simular:
        for b in bajadas:
            print(b.texto(), end="\n\n")
        return len(bajadas)
    if telegram is None:
        registro.aviso("telegram_sin_configurar", pendientes=len(bajadas))
        return 0

    limite = (dia - timedelta(days=_DIAS_ESTADO)).isoformat()
    estado = {h: f for h, f in _leer_estado(cfg).items() if f >= limite}
    nuevas = [b for b in bajadas if telegram.huella(b) not in estado]
    for grupo in _agrupar(nuevas):
        telegram.enviar("\n\n".join(b.texto() for b in grupo))
        # Se anota tras cada envío: si el siguiente falla, estos no se repiten.
        estado.update({telegram.huella(b): b.fecha for b in grupo})
        escribir_atomico(cfg.estado_alertas, json.dumps(estado, indent=1, sort_keys=True).encode())
    registro.info("alertas_enviadas", bajadas=len(bajadas), nuevas=len(nuevas))
    return len(nuevas)


def _agrupar(bajadas: list[Bajada]) -> list[list[Bajada]]:
    grupos: list[list[Bajada]] = []
    largo = 0
    for b in bajadas:
        n = len(b.texto()) + 2
        if not grupos or largo + n > _LIMITE_MENSAJE:
            grupos.append([])
            largo = 0
        grupos[-1].append(b)
        largo += n
    return grupos
