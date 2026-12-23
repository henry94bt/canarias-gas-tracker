"""Configuración: rutas, parámetros del TOML y catálogo de combustibles."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo

from .errores import ErrorConfiguracion

RAIZ = Path(__file__).resolve().parent.parent
CANARIAS = ZoneInfo("Atlantic/Canary")
MADRID = ZoneInfo("Europe/Madrid")

# Columna de la API -> (código interno, nombre para mostrar)
COMBUSTIBLES: dict[str, tuple[str, str]] = {
    "Precio Gasolina 95 E5": ("g95", "Gasolina 95"),
    "Precio Gasolina 95 E5 Premium": ("g95plus", "Gasolina 95 prémium"),
    "Precio Gasolina 98 E5": ("g98", "Gasolina 98"),
    "Precio Gasoleo A": ("diesel", "Diésel"),
    "Precio Gasoleo Premium": ("dieselplus", "Diésel prémium"),
    "Precio Diésel Renovable": ("dieselren", "Diésel renovable"),
    "Precio Gases licuados del petróleo": ("glp", "GLP"),
}
NOMBRES = dict(COMBUSTIBLES.values())

# Precios que la API publica y este proyecto no usa (no son €/l de automoción, o casi no existen
# en Canarias). Si aparece una columna "Precio ..." que no está ni aquí ni arriba, se avisa.
COLUMNAS_IGNORADAS = {
    "Precio Adblue", "Precio Amoniaco", "Precio Biodiesel", "Precio Bioetanol",
    "Precio Biogas Natural Comprimido", "Precio Biogas Natural Licuado",
    "Precio Gas Natural Comprimido", "Precio Gas Natural Licuado", "Precio Gasoleo B",
    "Precio Gasolina 95 E10", "Precio Gasolina 95 E25", "Precio Gasolina 95 E85",
    "Precio Gasolina 98 E10", "Precio Gasolina Renovable", "Precio Hidrogeno", "Precio Metanol",
}  # fmt: skip


@dataclass(frozen=True)
class Config:
    raiz: Path = RAIZ
    api: dict = field(default_factory=dict)
    calidad: dict = field(default_factory=dict)
    recuperacion: dict = field(default_factory=dict)
    web: dict = field(default_factory=dict)
    ranking: dict = field(default_factory=dict)
    canal: dict = field(default_factory=dict)

    @property
    def historico(self) -> Path:
        return self.raiz / "datos" / "historico"

    @property
    def territorial(self) -> Path:
        return self.raiz / "datos" / "territorial" / "medias.csv"

    @property
    def incidencias(self) -> Path:
        return self.raiz / "datos" / "calidad"

    @property
    def salida_web(self) -> Path:
        return self.raiz / "datos" / "web"

    @property
    def estado_alertas(self) -> Path:
        return self.raiz / "datos" / "estado" / "alertas_enviadas.json"

    @property
    def estado_canal(self) -> Path:
        return self.raiz / "datos" / "estado" / "canal.json"

    def rango(self, combustible: str) -> tuple[float, float]:
        minimo, maximo = self.calidad.get("rangos", {}).get(
            combustible, (self.calidad["minimo_general"], self.calidad["maximo_general"])
        )
        return float(minimo), float(maximo)


def cargar(raiz: Path = RAIZ, archivo: Path | None = None) -> Config:
    archivo = archivo or RAIZ / "config" / "gastracker.toml"
    try:
        datos = tomllib.loads(archivo.read_text(encoding="utf-8"))
        return Config(raiz=raiz, **datos)
    except (OSError, tomllib.TOMLDecodeError, TypeError) as e:
        raise ErrorConfiguracion(f"No se pudo leer {archivo}: {e}") from e
