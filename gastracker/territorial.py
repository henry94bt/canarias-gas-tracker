"""Medias diarias de Canarias y de la península.

De la península solo se guardan los agregados: el detalle de 11.000 estaciones no hace falta para
comparar y multiplicaría por veinte el tamaño del histórico.
"""

from __future__ import annotations

import csv
import statistics
from datetime import date

from .almacen import a_csv, escribir_atomico
from .api import CCAA_CANARIAS, Respuesta
from .config import COMBUSTIBLES, Config
from .validacion import a_numero

NO_PENINSULA = {"04", CCAA_CANARIAS, "18", "19"}  # Baleares, Canarias, Ceuta y Melilla
CAMPOS = ["fecha", "territorio", "combustible", "estaciones", "media", "mediana"]
MINIMO_ESTACIONES = 20  # con menos, la media no representa al territorio


def territorio_de(ccaa: str) -> str | None:
    if ccaa == CCAA_CANARIAS:
        return "canarias"
    return None if ccaa in NO_PENINSULA or not ccaa else "peninsula"


def agregar(resp: Respuesta, cfg: Config) -> list[dict]:
    """Media simple entre estaciones de venta al público, por territorio y combustible."""
    precios: dict[tuple[str, str], list[float]] = {}
    for e in resp.estaciones:
        territorio = territorio_de(str(e.get("IDCCAA") or ""))
        if territorio is None or e.get("Tipo Venta") != "P":
            continue
        for columna, (codigo, _) in COMBUSTIBLES.items():
            try:
                precio = a_numero(e.get(columna))
            except ValueError:
                continue
            minimo, maximo = cfg.rango(codigo)
            if precio is not None and minimo <= precio <= maximo:
                precios.setdefault((territorio, codigo), []).append(precio)
    return [
        {
            "fecha": resp.fecha.isoformat(), "territorio": territorio, "combustible": codigo,
            "estaciones": len(valores), "media": f"{statistics.fmean(valores):.4f}",
            "mediana": f"{statistics.median(valores):.4f}",
        }
        for (territorio, codigo), valores in sorted(precios.items())
        if len(valores) >= MINIMO_ESTACIONES
    ]  # fmt: skip


def leer(cfg: Config) -> list[dict]:
    if not cfg.territorial.exists():
        return []
    with cfg.territorial.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def guardar(cfg: Config, dia: date, filas: list[dict]) -> None:
    """Sustituye las filas de ese día y de esos territorios; el resto no se toca."""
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
