"""Medias diarias de Canarias y de la península.

De la península solo se guardan los agregados: el detalle de 11.000 estaciones no hace falta para
comparar y multiplicaría por veinte el tamaño del histórico.
"""

from __future__ import annotations

import csv
import statistics

import pandas as pd

from .almacen import a_csv, escribir_atomico
from .api import CCAA_CANARIAS, Respuesta
from .config import COMBUSTIBLES, Config
from .validacion import a_numero

NO_PENINSULA = {"04", CCAA_CANARIAS, "18", "19"}  # Baleares, Canarias, Ceuta y Melilla
CAMPOS = ["fecha", "territorio", "combustible", "estaciones", "media", "mediana"]
MINIMO_ESTACIONES = 20  # con menos, la media no representa al territorio


def de_peninsula(resp: Respuesta, cfg: Config) -> list[dict]:
    """Media simple de las estaciones peninsulares de venta al público, por combustible."""
    precios: dict[str, list[float]] = {}
    for e in resp.estaciones:
        ccaa = str(e.get("IDCCAA") or "")
        if not ccaa or ccaa in NO_PENINSULA or e.get("Tipo Venta") != "P":
            continue
        for columna, (codigo, _) in COMBUSTIBLES.items():
            try:
                precio = a_numero(e.get(columna))
            except ValueError:
                continue
            minimo, maximo = cfg.rango(codigo)
            if precio is not None and minimo <= precio <= maximo:
                precios.setdefault(codigo, []).append(precio)
    return _filas(resp.fecha.isoformat(), "peninsula", precios)


def de_canarias(df: pd.DataFrame) -> list[dict]:
    """Medias de Canarias a partir de un día ya guardado, solo con precios validados."""
    if df.empty:
        return []
    validos = df[(df["calidad"] == "ok") & (df["tipo_venta"] == "P")]
    precios = {codigo: list(g) for codigo, g in validos.groupby("combustible")["precio"]}
    return _filas(df["fecha"].iloc[0], "canarias", precios)


def _filas(fecha: str, territorio: str, precios: dict[str, list[float]]) -> list[dict]:
    return [
        {
            "fecha": fecha, "territorio": territorio, "combustible": codigo,
            "estaciones": len(valores), "media": f"{statistics.fmean(valores):.4f}",
            "mediana": f"{statistics.median(valores):.4f}",
        }
        for codigo, valores in sorted(precios.items())
        if len(valores) >= MINIMO_ESTACIONES
    ]  # fmt: skip


def leer(cfg: Config) -> list[dict]:
    if not cfg.territorial.exists():
        return []
    with cfg.territorial.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def guardar(cfg: Config, filas: list[dict]) -> None:
    """Sustituye las filas de esos días y territorios; el resto no se toca."""
    nuevas = {(f["fecha"], f["territorio"]) for f in filas}
    previas = [f for f in leer(cfg) if (f["fecha"], f["territorio"]) not in nuevas]
    todas = sorted(previas + filas, key=lambda f: (f["fecha"], f["territorio"], f["combustible"]))
    escribir_atomico(cfg.territorial, a_csv(todas, CAMPOS))


def comparar(filas: list[dict], combustible: str) -> list[dict]:
    """Diferencia Canarias - península, solo en los días en que hay datos de ambas."""
    por_dia: dict[str, dict[str, float]] = {}
    for f in filas:
        if f["combustible"] == combustible:
            por_dia.setdefault(f["fecha"], {})[f["territorio"]] = float(f["media"])
    salida = []
    for fecha, m in sorted(por_dia.items()):
        if {"canarias", "peninsula"} <= m.keys():
            dif = m["canarias"] - m["peninsula"]
            salida.append(
                {"fecha": fecha, "canarias": m["canarias"], "peninsula": m["peninsula"],
                 "diferencia": round(dif, 4), "porcentaje": round(dif / m["peninsula"] * 100, 2)}
            )  # fmt: skip
    return salida
