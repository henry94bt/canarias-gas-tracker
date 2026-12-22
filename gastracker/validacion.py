"""Normaliza la respuesta de la API y aplica las reglas de calidad.

Regla de la casa: un dato dudoso se descarta o se marca, nunca se corrige ni se inventa.
"""

from __future__ import annotations

import math

import pandas as pd

from .api import Respuesta
from .config import COLUMNAS_IGNORADAS, COMBUSTIBLES, Config
from .islas import isla_de

COLUMNAS = [
    "fecha", "id_estacion", "combustible", "precio", "calidad", "nombre", "marca", "direccion",
    "codigo_postal", "localidad", "municipio", "id_municipio", "isla", "provincia", "latitud",
    "longitud", "horario", "tipo_venta", "fuente_actualizada", "consultado_en", "origen",
]  # fmt: skip
CLAVE = ["fecha", "id_estacion", "combustible"]

# La API no da la marca aparte: se deduce del rótulo. El orden importa (TGAS antes que BP, etc.).
_MARCAS = {
    "REPSOL": "Repsol", "MOEVE": "Moeve", "CEPSA": "Cepsa", "DISA": "Disa", "SHELL": "Shell",
    "PLENERGY": "Plenergy", "PETROPRIX": "Petroprix", "PCAN": "PCAN", "TGAS": "TGAS",
    "OCÉANO": "Océano", "OCEANO": "Océano", "CANARY OIL": "Canary Oil", "H2EXAGON": "H2exagon",
    "H2GO": "H2go", "GMOIL": "GM Oil", "GM OIL": "GM Oil", "SPL": "SPL", "BP": "BP",
}  # fmt: skip


def a_numero(texto) -> float | None:
    """«1,429» -> 1.429. Devuelve None si está vacío; ValueError si no es un número."""
    if texto is None:
        return None
    limpio = str(texto).strip().replace(",", ".")
    if not limpio:
        return None
    valor = float(limpio)
    if not math.isfinite(valor):
        raise ValueError(texto)
    return valor


def marca_de(rotulo: str) -> str:
    palabras = f" {rotulo.upper().replace('-', ' ')} "
    for clave, marca in _MARCAS.items():
        if f" {clave} " in palabras:
            return marca
    return "Otra"


def _coordenadas(e: dict) -> tuple[float | None, float | None]:
    """Latitud y longitud si caen en Canarias; si no, (None, None)."""
    try:
        lat, lon = a_numero(e.get("Latitud")), a_numero(e.get("Longitud (WGS84)"))
    except ValueError:
        return None, None
    if lat is None or lon is None or not (27.5 <= lat <= 29.5 and -18.3 <= lon <= -13.3):
        return None, None
    return lat, lon


def normalizar(
    resp: Respuesta, cfg: Config, ultimos: dict[tuple[str, str], float] | None = None
) -> tuple[pd.DataFrame, list[dict]]:
    """Estaciones canarias en formato largo (una fila por estación y combustible).

    `ultimos` son los últimos precios válidos por (estación, combustible) y sirven para detectar
    saltos raros. Devuelve la tabla y la lista de incidencias de calidad.
    """
    incidencias: list[dict] = []

    def anotar(regla: str, detalle: str, estacion: str = "", combustible: str = "") -> None:
        incidencias.append(
            {"fecha": resp.fecha.isoformat(), "regla": regla, "id_estacion": estacion,
             "combustible": combustible, "detalle": detalle}
        )  # fmt: skip

    canarias = [e for e in resp.estaciones if e.get("IDProvincia") in ("35", "38")]
    if canarias:
        nuevas = {c for c in canarias[0] if c.startswith("Precio ")}
        for columna in sorted(nuevas - set(COMBUSTIBLES) - COLUMNAS_IGNORADAS):
            anotar("columna_nueva", columna)
        for columna in sorted(set(COMBUSTIBLES) - nuevas):
            anotar("columna_ausente", columna)

    filas, vistas = [], set()
    for e in canarias:
        ide = str(e.get("IDEESS") or "").strip()
        if not ide:
            anotar("sin_identificador", str(e.get("Rótulo")))
            continue
        if ide in vistas:
            anotar("estacion_duplicada", "se conserva la primera aparición", ide)
            continue
        vistas.add(ide)

        isla = isla_de(str(e.get("IDMunicipio")), str(e.get("IDProvincia")))
        if isla is None:
            anotar("municipio_desconocido", f"{e.get('IDMunicipio')} {e.get('Municipio')}", ide)
        lat, lon = _coordenadas(e)
        if lat is None:
            crudas = f"{e.get('Latitud')!r}, {e.get('Longitud (WGS84)')!r}"
            anotar("coordenadas_invalidas", crudas, ide)

        rotulo = " ".join(str(e.get("Rótulo") or "").split())
        comun = {
            "fecha": resp.fecha.isoformat(),
            "id_estacion": ide,
            "nombre": rotulo or "Sin rótulo",
            "marca": marca_de(rotulo),
            "direccion": " ".join(str(e.get("Dirección") or "").split()),
            "codigo_postal": str(e.get("C.P.") or "").strip(),
            "localidad": " ".join(str(e.get("Localidad") or "").split()),
            "municipio": str(e.get("Municipio") or "").strip(),
            "id_municipio": str(e.get("IDMunicipio") or ""),
            "isla": isla,
            "provincia": str(e.get("Provincia") or "").strip(),
            "latitud": lat,
            "longitud": lon,
            "horario": str(e.get("Horario") or "").strip(),
            "tipo_venta": str(e.get("Tipo Venta") or "").strip(),
            "fuente_actualizada": (
                resp.fuente_actualizada.isoformat() if resp.fuente_actualizada else None
            ),
            "consultado_en": resp.consultado_en.isoformat(),
            "origen": resp.origen,
        }
        con_precio = False
        for columna, (codigo, _) in COMBUSTIBLES.items():
            try:
                precio = a_numero(e.get(columna))
            except ValueError:
                anotar("precio_ilegible", repr(e.get(columna)), ide, codigo)
                continue
            if precio is None:
                continue
            minimo, maximo = cfg.rango(codigo)
            if precio <= 0:
                anotar("precio_no_positivo", str(precio), ide, codigo)
                continue
            if not minimo <= precio <= maximo:
                anotar("precio_fuera_de_rango", f"{precio} (rango {minimo}-{maximo})", ide, codigo)
                continue
            con_precio = True
            filas.append({**comun, "combustible": codigo, "precio": precio, "calidad": "ok"})
        if not con_precio:
            anotar("sin_precios", "la estación no publica precio de los combustibles seguidos", ide)

    df = pd.DataFrame(filas, columns=COLUMNAS)
    if not df.empty:
        _marcar_anomalias(df, cfg, ultimos or {}, anotar)
    return df.sort_values(["id_estacion", "combustible"], ignore_index=True), incidencias


def _marcar_anomalias(df: pd.DataFrame, cfg: Config, ultimos: dict, anotar) -> None:
    """Marca como «revisar» lo que se aparta mucho de la mediana del día o de su último precio."""
    mediana = df.groupby("combustible")["precio"].transform("median")
    grupo = df.groupby("combustible")["precio"].transform("size")
    lejos = ((df["precio"] / mediana - 1).abs() > cfg.calidad["desviacion_mediana"]) & (grupo >= 20)
    for i in df.index[lejos]:
        df.loc[i, "calidad"] = "revisar"
        f = df.loc[i]
        anotar("lejos_de_la_mediana", f"{f.precio} frente a {mediana[i]:.3f}",
               f.id_estacion, f.combustible)  # fmt: skip
    for i, f in df.iterrows():
        previo = ultimos.get((f.id_estacion, f.combustible))
        if previo and abs(f.precio / previo - 1) > cfg.calidad["salto_maximo"]:
            df.loc[i, "calidad"] = "revisar"
            anotar("salto_brusco", f"de {previo} a {f.precio}", f.id_estacion, f.combustible)
