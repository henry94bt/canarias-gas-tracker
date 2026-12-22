"""Imagen cuadrada (1080 × 1080) con las gasolineras más baratas, para redes sociales.

Solo genera el archivo. Publicarlo es decisión de una persona.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
from PIL import Image, ImageDraw, ImageFont

from . import analisis, registro
from .almacen import Almacen
from .config import NOMBRES, RAIZ, Config
from .errores import ErrorDatos
from .islas import municipio_natural

LADO = 1080
MARGEN = 64
AZUL, AZUL_OSCURO, AMARILLO = "#0B4EA2", "#06264F", "#FFCC1A"
BLANCO, TINTA, GRIS, LINEA = "#FFFFFF", "#10233F", "#51617A", "#D5DEEA"
MESES = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
    "octubre", "noviembre", "diciembre",
]  # fmt: skip
ARTICULO = {
    "g95": "La gasolina 95",
    "g98": "La gasolina 98",
    "diesel": "El diésel",
    "glp": "El GLP",
}


def _fuente(nombre: str, tam: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(RAIZ / "web" / "fuentes" / f"{nombre}.ttf"), tam)


def fecha_larga(d: date) -> str:
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"


def _recortar(d: ImageDraw.ImageDraw, texto: str, fuente, ancho: int) -> str:
    if d.textlength(texto, font=fuente) <= ancho:
        return texto
    while texto and d.textlength(texto + "…", font=fuente) > ancho:
        texto = texto[:-1]
    return texto.rstrip() + "…"


def titulo(combustible: str, modo: str, isla: str | None) -> tuple[str, str]:
    sujeto = ARTICULO.get(combustible, NOMBRES[combustible])
    adjetivo = "más barata" if sujeto.startswith("La ") else "más barato"
    if modo == "islas":
        return f"{sujeto} {adjetivo}", "de cada isla"
    return f"{sujeto} {adjetivo}", f"de {isla or 'Canarias'}"


def _textos(f, modo: str) -> tuple[str, str]:
    """Línea principal y secundaria de una fila."""
    municipio = municipio_natural(f.municipio)
    if modo != "islas":
        return f.nombre, f"{f.isla}, {municipio}. {f.direccion.title()}"
    otras = f" y {f.empatadas} más a ese precio" if f.empatadas else ""
    return f.isla, f"{f.nombre}, {municipio}{otras}"


def dibujar(filas: pd.DataFrame, dia: date, combustible: str, modo: str, isla: str | None = None):
    img = Image.new("RGB", (LADO, LADO), AZUL)
    d = ImageDraw.Draw(img)

    # Cabecera: proyecto y fecha de los datos
    d.rounded_rectangle((MARGEN, 58, MARGEN + 14, 92), 3, fill=AMARILLO)
    d.text((MARGEN + 28, 75), "Canarias Gas Tracker", BLANCO, _fuente("Barlow-SemiBold", 30), "lm")
    d.text((LADO - MARGEN, 75), fecha_larga(dia), BLANCO, _fuente("Barlow-Medium", 30), "rm")

    grande, segunda = titulo(combustible, modo, isla)
    tam = 92
    while d.textlength(grande, font=_fuente("BarlowSemiCondensed-Bold", tam)) > LADO - 2 * MARGEN:
        tam -= 2
    fuente = _fuente("BarlowSemiCondensed-Bold", tam)
    d.text((MARGEN, 176), grande, BLANCO, fuente, "lm")
    d.text((MARGEN, 176 + tam), segunda, AMARILLO, fuente, "lm")

    # Panel: a la izquierda la gasolinera, a la derecha el precio como en el tótem
    arriba, abajo = 344, 978
    precio_x = LADO - MARGEN - 236
    d.rounded_rectangle((MARGEN, arriba, LADO - MARGEN, abajo), 18, fill=BLANCO)
    d.rounded_rectangle((precio_x, arriba, LADO - MARGEN, abajo), 18, fill=AZUL_OSCURO)
    d.rectangle((precio_x, arriba, precio_x + 20, abajo), fill=AZUL_OSCURO)

    alto = min((abajo - arriba) / len(filas), 112)
    f_nombre, f_lugar = _fuente("Barlow-SemiBold", 34), _fuente("Barlow-Medium", 25)
    f_precio = _fuente("BarlowSemiCondensed-Bold", 62)
    for i, f in enumerate(filas.itertuples()):
        y = arriba + alto * i
        centro = y + alto / 2
        if i:
            d.line((MARGEN + 28, y, precio_x - 28, y), fill=LINEA, width=2)
            d.line((precio_x + 28, y, LADO - MARGEN - 28, y), fill="#1D4377", width=2)
        ancho = precio_x - MARGEN - 60
        principal, lugar = _textos(f, modo)
        nombre = _recortar(d, principal, f_nombre, ancho)
        d.text((MARGEN + 32, centro - 17), nombre, TINTA, f_nombre, "lm")
        lugar = _recortar(d, lugar, f_lugar, ancho)
        d.text((MARGEN + 32, centro + 21), lugar, GRIS, f_lugar, "lm")
        texto = f"{f.precio:.3f}".replace(".", ",")
        d.text((LADO - MARGEN - 34, centro), texto, AMARILLO, f_precio, "rm")

    pie = _fuente("Barlow-Medium", 24)
    d.text((MARGEN, 1023), "Euros por litro. Datos del Ministerio (MITECO).", BLANCO, pie, "lm")
    web = "henry94bt.github.io/canarias-gas-tracker"
    d.text((LADO - MARGEN, 1023), web, BLANCO, pie, "rm")
    return img


def generar(
    cfg: Config,
    destino: Path,
    combustible: str = "g95",
    modo: str = "islas",
    isla: str | None = None,
    dia: date | None = None,
) -> Path:
    almacen = Almacen(cfg)
    if dia is None:
        actual = analisis.ultimo_dia(almacen)
        if actual is None:
            raise ErrorDatos("No hay datos para el ranking")
        dia, df = actual
    else:
        df = almacen.leer(desde=dia, hasta=dia)
    if modo == "islas":
        filas = analisis.mas_barata_por_isla(df, combustible)
    else:
        filas = analisis.mas_baratas(df, combustible, isla, cfg.ranking["puestos"])
    if len(filas) < 3:
        raise ErrorDatos(
            f"Solo hay {len(filas)} estaciones con {combustible} el {dia}: no se dibuja"
        )
    ruta = destino / f"ranking-{dia.isoformat()}-{combustible}-{_apodo(modo, isla)}.png"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    dibujar(filas, dia, combustible, modo, isla).save(ruta, "PNG", optimize=True)
    registro.info("ranking_generado", archivo=str(ruta), filas=len(filas), dia=dia)
    return ruta


def _apodo(modo: str, isla: str | None) -> str:
    return "por-isla" if modo == "islas" else (isla or "canarias").lower().replace(" ", "-")
