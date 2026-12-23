"""Mensaje diario para un canal público de Telegram: la más barata de cada isla y las bajadas.

Es aparte de las alertas personales: otro destino y otro estado. Aquí nunca van favoritas ni
avisos de fallos. Sin la variable TELEGRAM_CANAL no se publica nada.
"""

from __future__ import annotations

import json
import os
import re
from datetime import date, datetime, timedelta
from html import escape

import pandas as pd

from . import analisis, registro, territorial
from .alertas import Telegram
from .almacen import Almacen, escribir_atomico
from .config import CANARIAS, NOMBRES, Config
from .errores import ErrorConfiguracion, ErrorDatos
from .islas import ISLAS, municipio_natural
from .proceso import hoy_en_canarias
from .ranking import fecha_larga

_SEMANA = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
_MARGEN = 1e-9


def del_entorno() -> Telegram | None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    canal = os.environ.get("TELEGRAM_CANAL", "").strip()
    if not canal:
        return None
    if not re.fullmatch(r"@[A-Za-z]\w{4,31}|-100\d+", canal, re.ASCII):
        raise ErrorConfiguracion(
            "TELEGRAM_CANAL tiene que ser @nombre o un número que empiece por -100"
        )
    if not token:
        raise ErrorConfiguracion("Hay TELEGRAM_CANAL, pero falta TELEGRAM_BOT_TOKEN")
    return Telegram(token, canal)


def redactar(cfg: Config, dia: date) -> str | None:
    """Mensaje de ese día en el HTML de Telegram, o None si no hay precios del propio día."""
    almacen = Almacen(cfg)
    if not almacen.ruta(dia).exists():
        return None
    hoy = almacen.leer(desde=dia, hasta=dia)
    hoy = analisis.publicables(hoy[hoy["origen"] == "actual"])
    combustibles = cfg.canal["combustibles"]
    bloques = [b for c in combustibles if (b := _por_isla(cfg, hoy, c, dia))]
    if not bloques:
        return None
    titulo = f"⛽ <b>Repostar hoy, {_SEMANA[dia.weekday()]} {fecha_larga(dia)}</b>"
    bajadas = _bajadas(cfg, almacen, hoy, dia)
    pie = f'<a href="{escape(cfg.canal["web"])}">Mapa y rutas</a>. Datos del Ministerio (MITECO).'
    return "\n\n".join([titulo, *bloques, *([bajadas] if bajadas else []), pie])


def _por_isla(cfg: Config, hoy: pd.DataFrame, combustible: str, dia: date) -> str | None:
    filas = {f.isla: f for f in analisis.mas_barata_por_isla(hoy, combustible).itertuples()}
    if not filas:
        return None
    lineas = [f"<b>{NOMBRES[combustible]}, la más barata de cada isla</b>"]
    for isla in ISLAS:
        if f := filas.get(isla):
            otras = f" y {f.empatadas} más" if f.empatadas else ""
            lineas.append(f"{isla}: <b>{_eur(f.precio)}</b> {_sitio(f)}{otras}")
    if tendencia := _tendencia(cfg, combustible, dia):
        lineas.append(tendencia)
    return "\n".join(lineas)


def _tendencia(cfg: Config, combustible: str, dia: date) -> str | None:
    """Media de Canarias frente a la de hace justo una semana. Si falta alguna, no se dice."""
    medias = {
        f["fecha"]: float(f["media"])
        for f in territorial.leer(cfg)
        if f["territorio"] == "canarias" and f["combustible"] == combustible
    }
    ahora = medias.get(dia.isoformat())
    antes = medias.get((dia - timedelta(days=7)).isoformat())
    if ahora is None or antes is None:
        return None
    centimos = round((ahora - antes) * 100, 1)
    if centimos == 0:
        cambio = "igual que hace una semana"
    else:
        cantidad = f"{abs(centimos):.1f}".replace(".", ",")
        cambio = f"{cantidad} céntimos {'más' if centimos > 0 else 'menos'} que hace una semana"
    return f"<i>Media de Canarias: {_eur(ahora)}, {cambio}</i>"


def _bajadas(cfg: Config, almacen: Almacen, hoy: pd.DataFrame, dia: date) -> str | None:
    """Bajadas fuertes desde ayer que además dejan un precio mejor que el normal en su isla."""
    df = hoy[hoy["combustible"].isin(cfg.canal["combustibles"])]
    df = analisis.con_variacion(almacen, dia, df)
    normal = df.groupby(["isla", "combustible"])["precio"].transform("median")
    ayer = (dia - timedelta(days=1)).isoformat()
    minima = cfg.canal["bajada_minima"]
    df = df[
        (df["fecha_previa"] == ayer)
        & (df["variacion"] <= -minima + _MARGEN)
        & (df["precio"] <= normal)
    ].sort_values(["variacion", "precio", "nombre"])
    if df.empty:
        return None
    limite = cfg.canal["bajadas_maximas"]
    lineas = [f"<b>Bajan {minima * 100:.0f} céntimos o más desde ayer</b>"]
    for f in df.head(limite).itertuples():
        lineas.append(
            f"{f.isla}: {_sitio(f)}. {NOMBRES[f.combustible]}, "
            f"de {_eur(f.precio_previo)} a <b>{_eur(f.precio)}</b>"
        )
    if len(df) > limite:
        lineas.append(f"Y {len(df) - limite} más en el mapa.")
    return "\n".join(lineas)


def _sitio(f) -> str:
    return escape(f"{f.nombre} ({municipio_natural(f.municipio)})", quote=False)


def _eur(v: float) -> str:
    return f"{v:.3f} €".replace(".", ",")


def _ultimo(cfg: Config) -> str:
    try:
        return str(json.loads(cfg.estado_canal.read_text(encoding="utf-8"))["ultimo"])
    except FileNotFoundError:
        return ""
    except (ValueError, KeyError, TypeError) as e:
        raise ErrorDatos("El estado del canal está dañado; bórralo o recupéralo de git") from e


def publicar(cfg: Config, telegram: Telegram | None, ahora: datetime | None = None) -> bool:
    """Publica el mensaje de hoy, una sola vez. Devuelve si se envió."""
    if telegram is None:
        registro.info("canal_sin_configurar")
        return False
    dia = hoy_en_canarias()
    if _ultimo(cfg) >= dia.isoformat():
        registro.info("canal_ya_publicado", dia=dia)
        return False
    texto = redactar(cfg, dia)
    if texto is None:
        registro.aviso("canal_sin_datos_de_hoy", dia=dia)
        return False
    hora = (ahora or datetime.now(CANARIAS)).hour
    telegram.enviar(texto, html=True, silencio=not 8 <= hora < 21)
    escribir_atomico(cfg.estado_canal, json.dumps({"ultimo": dia.isoformat()}).encode())
    registro.info("canal_publicado", dia=dia)
    return True
