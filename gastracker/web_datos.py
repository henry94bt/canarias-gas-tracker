"""Genera los JSON que lee la web (datos/web). La página en sí es estática."""

from __future__ import annotations

import json

import pandas as pd

from . import analisis, registro, territorial
from .almacen import Almacen, escribir_atomico
from .config import NOMBRES, Config
from .errores import ErrorDatos
from .islas import ISLAS, municipio_natural


def _json(datos: dict) -> bytes:
    return json.dumps(datos, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def _texto(valor) -> str | None:
    return None if pd.isna(valor) else valor


def precios(cfg: Config, almacen: Almacen) -> dict:
    actual = analisis.ultimo_dia(almacen)
    if actual is None:
        raise ErrorDatos("El histórico está vacío: no hay nada que publicar")
    dia, df = actual
    df = analisis.con_variacion(almacen, dia, df)
    estaciones = []
    for ide, g in df.groupby("id_estacion", sort=True):
        f = g.iloc[0]
        ok = g[g["calidad"] == "ok"]
        cambios = ok[ok["variacion"].notna() & (ok["variacion"] != 0)]
        estacion = {
            "id": ide, "nombre": f.nombre, "marca": f.marca, "direccion": f.direccion,
            "localidad": f.localidad, "municipio": municipio_natural(f.municipio),
            "isla": _texto(f.isla),
            "horario": f.horario, "publica": f.tipo_venta == "P",
            "lat": _texto(f.latitud), "lon": _texto(f.longitud),
            "precios": {r.combustible: r.precio for r in ok.itertuples()},
        }  # fmt: skip
        if len(cambios):
            estacion["antes"] = {
                r.combustible: [r.precio_previo, r.fecha_previa] for r in cambios.itertuples()
            }
        dudosos = sorted(g.loc[g["calidad"] != "ok", "combustible"])
        if dudosos:
            estacion["revisar"] = dudosos
        estaciones.append(estacion)
    primera = df.iloc[0]
    return {
        "fecha": dia.isoformat(),
        "fuente_actualizada": _texto(primera.fuente_actualizada),
        "consultado_en": primera.consultado_en,
        "origen": primera.origen,
        "horas_vigencia": cfg.web["horas_vigencia"],
        "combustibles": NOMBRES,
        "islas": ISLAS,
        "estaciones": estaciones,
    }


def comparativa(cfg: Config, almacen: Almacen) -> dict:
    filas = territorial.leer(cfg)
    medias = {}
    for codigo in NOMBRES:
        serie = {"canarias": [], "peninsula": []}
        for f in filas:
            if f["combustible"] == codigo:
                serie[f["territorio"]].append(
                    [f["fecha"], round(float(f["media"]), 4), int(f["estaciones"])]
                )
        if {x[0] for x in serie["canarias"]} & {x[0] for x in serie["peninsula"]}:
            medias[codigo] = serie
    por_isla: dict[str, list] = {}
    actual = analisis.ultimo_dia(almacen)
    if actual:
        df = analisis.publicables(actual[1])
        g = df.groupby(["combustible", "isla"])["precio"].agg(["mean", "min", "size"])
        for (codigo, isla), r in g.iterrows():
            por_isla.setdefault(codigo, []).append(
                [isla, round(r["mean"], 4), r["min"], int(r["size"])]
            )
    return {
        "fecha_islas": actual[0].isoformat() if actual else None,
        "combustibles": {c: NOMBRES[c] for c in medias},
        "medias": medias,
        "por_isla": por_isla,
    }


def generar(cfg: Config) -> None:
    almacen = Almacen(cfg)
    for nombre, datos in (
        ("precios.json", precios(cfg, almacen)),
        ("comparativa.json", comparativa(cfg, almacen)),
    ):
        contenido = _json(datos)
        escribir_atomico(cfg.salida_web / nombre, contenido)
        registro.info("web_generada", archivo=nombre, bytes=len(contenido))
