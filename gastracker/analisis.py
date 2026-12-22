"""Consultas sobre el histórico: variaciones, resúmenes y clasificación por precio."""

from __future__ import annotations

from datetime import date

import pandas as pd

from .almacen import Almacen


def ultimo_dia(almacen: Almacen) -> tuple[date, pd.DataFrame] | None:
    dias = almacen.dias()
    if not dias:
        return None
    return dias[-1], almacen.leer(desde=dias[-1])


def con_variacion(almacen: Almacen, dia: date, df: pd.DataFrame) -> pd.DataFrame:
    """Añade el último precio válido anterior, su fecha y la diferencia.

    Se compara con el último dato que exista, sea del día anterior o no; por eso va su fecha.
    """
    previos = almacen.ultimos_validos(dia).rename(
        columns={"precio": "precio_previo", "fecha": "fecha_previa"}
    )[["id_estacion", "combustible", "precio_previo", "fecha_previa"]]
    unido = df.merge(previos, on=["id_estacion", "combustible"], how="left")
    unido["variacion"] = (unido["precio"] - unido["precio_previo"].astype(float)).round(3)
    return unido


def publicables(df: pd.DataFrame) -> pd.DataFrame:
    """Lo que se puede recomendar: precio validado, venta al público e isla conocida."""
    return df[(df["calidad"] == "ok") & (df["tipo_venta"] == "P") & df["isla"].notna()]


def mas_baratas(df: pd.DataFrame, combustible: str, isla: str | None, n: int) -> pd.DataFrame:
    df = publicables(df)
    df = df[df["combustible"] == combustible]
    if isla:
        df = df[df["isla"] == isla]
    return df.sort_values(["precio", "nombre", "id_estacion"]).head(n).reset_index(drop=True)


def mas_barata_por_isla(df: pd.DataFrame, combustible: str) -> pd.DataFrame:
    """Una fila por isla. `empatadas` dice cuántas más venden a ese mismo precio."""
    df = publicables(df)
    df = df[df["combustible"] == combustible].sort_values(["precio", "nombre", "id_estacion"])
    df["empatadas"] = df.groupby(["isla", "precio"])["id_estacion"].transform("size") - 1
    return df.drop_duplicates("isla").reset_index(drop=True)


def serie(almacen: Almacen, combustible: str, estacion: str | None = None) -> pd.DataFrame:
    """Serie diaria de una estación, o media de Canarias. Los días sin datos no aparecen."""
    df = almacen.leer(
        combustible=combustible,
        estacion=estacion,
        columnas=["fecha", "id_estacion", "combustible", "precio", "calidad", "tipo_venta"],
    )
    df = df[df["calidad"] == "ok"]
    if estacion is None:
        df = df[df["tipo_venta"] == "P"]
    return df.groupby("fecha", as_index=False).agg(
        precio=("precio", "mean"), estaciones=("id_estacion", "nunique")
    )
