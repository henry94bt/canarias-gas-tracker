"""Orquesta la descarga diaria y la recuperación de días pasados."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from . import registro, territorial
from .almacen import Almacen, renovar_bloqueo
from .api import ClienteAPI, Respuesta
from .config import CANARIAS, Config
from .errores import ErrorAPI, ErrorDatos, ErrorSinServicio
from .validacion import normalizar


def hoy_en_canarias() -> date:
    return datetime.now(CANARIAS).date()


def incorporar(cfg: Config, resp: Respuesta, sustituir: bool = False) -> int:
    """Valida una respuesta y la guarda. Devuelve las filas escritas en el histórico."""
    almacen = Almacen(cfg)
    dia = resp.fecha
    filas = 0
    # Primero las medias: si el proceso se corta aquí, el día sigue siendo un hueco y se repetirá.
    territorial.guardar(cfg, territorial.de_peninsula(resp, cfg))
    if sustituir or not almacen.ruta(dia).exists():
        df, incidencias = normalizar(resp, cfg, almacen.previos(dia))
        estaciones = df["id_estacion"].nunique()
        if estaciones < cfg.api["minimo_canarias"]:
            raise ErrorDatos(f"Solo {estaciones} estaciones canarias válidas el {dia}")
        territorial.guardar(cfg, territorial.de_canarias(df))
        almacen.guardar(df, dia)
        almacen.anotar_incidencias(dia, incidencias)
        filas = len(df)
        registro.info(
            "dia_guardado", dia=dia, origen=resp.origen, estaciones=estaciones, filas=filas,
            a_revisar=int((df["calidad"] == "revisar").sum()), incidencias=len(incidencias),
        )  # fmt: skip
    return filas


def actualizar(cfg: Config, api: ClienteAPI, si_falta: bool = False) -> bool:
    """Descarga los precios de hoy. Con `si_falta` no pide nada si el día ya está guardado."""
    hoy = hoy_en_canarias()
    if si_falta and Almacen(cfg).ruta(hoy).exists():
        registro.info("dia_ya_guardado", dia=hoy)
        return False
    resp = api.actual()
    if abs((resp.fecha - hoy).days) > 1:
        raise ErrorDatos(f"La fuente dice que es {resp.fecha} y hoy es {hoy}: no se guarda")
    incorporar(cfg, resp, sustituir=True)
    return True


def huecos(cfg: Config, desde: date, hasta: date) -> list[date]:
    tengo = set(Almacen(cfg).dias())
    total = (hasta - desde).days + 1
    return [d for i in range(total) if (d := desde + timedelta(days=i)) not in tengo]


def recuperar(cfg: Config, api: ClienteAPI, dias: list[date], solo_canarias: bool) -> list[date]:
    """Pide al histórico oficial los días indicados. Los que no existan se quedan sin datos.

    Si el servicio está caído, para: insistir con cada día solo añadiría minutos de espera.
    """
    logrados = []
    for dia in dias:
        renovar_bloqueo(cfg)
        try:
            incorporar(cfg, api.historico(dia, solo_canarias=solo_canarias))
            logrados.append(dia)
        except ErrorSinServicio as e:
            registro.aviso("recuperacion_interrumpida", dia=dia, motivo=str(e))
            break
        except (ErrorAPI, ErrorDatos) as e:
            registro.aviso("dia_no_recuperado", dia=dia, motivo=str(e))
    return logrados


def recuperar_recientes(cfg: Config, api: ClienteAPI) -> list[date]:
    """Huecos de los últimos días. Solo mira a partir del primer día que tiene el histórico."""
    dias = Almacen(cfg).dias()
    if not dias:
        return []
    ayer = hoy_en_canarias() - timedelta(days=1)
    desde = max(dias[0], ayer - timedelta(days=cfg.recuperacion["dias_maximos"] - 1))
    return recuperar(cfg, api, huecos(cfg, desde, ayer), solo_canarias=False)


def reclasificar(cfg: Config) -> int:
    """Reaplica las reglas de anomalía y rehace las medias de Canarias con el resultado."""
    almacen = Almacen(cfg)
    cambios = almacen.reclasificar()
    columnas = ["fecha", "combustible", "precio", "calidad", "tipo_venta"]
    filas = []
    for dia in almacen.dias():
        filas += territorial.de_canarias(almacen.leer(desde=dia, hasta=dia, columnas=columnas))
    territorial.guardar(cfg, filas)
    return cambios
