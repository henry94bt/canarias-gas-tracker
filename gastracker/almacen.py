"""Histórico en Parquet: un archivo por día en datos/historico/AAAA/AAAA-MM-DD.parquet.

Repetir una ejecución reescribe el archivo de ese día, así que no puede duplicar filas. Un día
sin datos es, sencillamente, un archivo que no existe.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import time
import zipfile
from contextlib import contextmanager
from datetime import date, timedelta
from io import StringIO
from pathlib import Path, PurePosixPath

import pandas as pd

from .config import Config
from .errores import EjecucionEnCurso, ErrorDatos
from .validacion import CLAVE, COLUMNAS, REGLAS_ANOMALIA, Previos, marcar_anomalias

CAMPOS_INCIDENCIA = ["fecha", "regla", "id_estacion", "combustible", "detalle"]
_BLOQUEO_CADUCA = 2 * 3600


def escribir_atomico(destino: Path, contenido: bytes) -> None:
    """Escribe en un temporal y lo renombra: nunca queda un archivo a medias."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporal = destino.with_name(destino.name + ".tmp")
    with temporal.open("wb") as f:
        f.write(contenido)
        f.flush()
        os.fsync(f.fileno())
    temporal.replace(destino)


@contextmanager
def bloqueo(cfg: Config):
    """Impide que dos procesos escriban a la vez en la misma máquina."""
    ruta = cfg.raiz / "datos" / ".bloqueo"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    if ruta.exists() and time.time() - ruta.stat().st_mtime > _BLOQUEO_CADUCA:
        ruta.unlink(missing_ok=True)
    try:
        descriptor = os.open(ruta, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as e:
        raise EjecucionEnCurso(f"Hay otra ejecución en marcha ({ruta})") from e
    try:
        os.write(descriptor, str(os.getpid()).encode())
        os.close(descriptor)
        yield
    finally:
        ruta.unlink(missing_ok=True)


class Almacen:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.dir = cfg.historico

    def ruta(self, dia: date) -> Path:
        return self.dir / str(dia.year) / f"{dia.isoformat()}.parquet"

    def dias(self) -> list[date]:
        return sorted(date.fromisoformat(p.stem) for p in self.dir.glob("*/*.parquet"))

    def guardar(self, df: pd.DataFrame, dia: date) -> Path:
        self._comprobar(df, dia)
        ruta = self.ruta(dia)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        temporal = ruta.with_name(ruta.name + ".tmp")
        df[COLUMNAS].to_parquet(temporal, index=False, compression="zstd")
        if len(pd.read_parquet(temporal)) != len(df):
            temporal.unlink()
            raise ErrorDatos(f"El archivo de {dia} no se escribió completo")
        temporal.replace(ruta)
        return ruta

    @staticmethod
    def _comprobar(df: pd.DataFrame, dia: date) -> None:
        if df.empty:
            raise ErrorDatos(f"No hay filas válidas para {dia}: no se guarda nada")
        if set(df["fecha"]) != {dia.isoformat()}:
            raise ErrorDatos(f"Hay filas de otra fecha en los datos de {dia}")
        if df.duplicated(CLAVE).any():
            raise ErrorDatos(f"Claves repetidas en los datos de {dia}")
        if df["precio"].isna().any() or (df["precio"] <= 0).any():
            raise ErrorDatos(f"Precios nulos o no positivos en los datos de {dia}")

    def leer(
        self,
        desde: date | None = None,
        hasta: date | None = None,
        estacion: str | None = None,
        combustible: str | None = None,
        columnas: list[str] | None = None,
    ) -> pd.DataFrame:
        filtros = []
        if estacion:
            filtros.append(("id_estacion", "==", estacion))
        if combustible:
            filtros.append(("combustible", "==", combustible))
        partes = [
            pd.read_parquet(self.ruta(d), columns=columnas, filters=filtros or None)
            for d in self.dias()
            if (desde is None or d >= desde) and (hasta is None or d <= hasta)
        ]
        partes = [p for p in partes if not p.empty]
        if not partes:
            return pd.DataFrame(columns=columnas or COLUMNAS)
        return pd.concat(partes, ignore_index=True)

    def ultimos_validos(self, antes_de: date, dias: int = 30) -> pd.DataFrame:
        """Último precio «ok» de cada estación y combustible anterior a una fecha."""
        df = self.leer(
            desde=antes_de - timedelta(days=dias),
            hasta=antes_de - timedelta(days=1),
            columnas=["fecha", "id_estacion", "combustible", "precio", "calidad"],
        )
        df = df[df["calidad"] == "ok"].sort_values("fecha")
        return df.drop_duplicates(["id_estacion", "combustible"], keep="last")

    def previos(self, antes_de: date, dias: int = 30) -> Previos:
        """Último precio válido y último publicado de cada estación, para detectar saltos."""
        df = self.leer(
            desde=antes_de - timedelta(days=dias),
            hasta=antes_de - timedelta(days=1),
            columnas=["fecha", "id_estacion", "combustible", "precio", "calidad"],
        ).sort_values("fecha")
        clave = ["id_estacion", "combustible"]
        observado = df.drop_duplicates(clave, keep="last").set_index(clave)["precio"]
        valido = df[df["calidad"] == "ok"].drop_duplicates(clave, keep="last")
        valido = valido.set_index(clave)["precio"].to_dict()
        return {k: (valido.get(k), p) for k, p in observado.items()}

    # --- calidad -------------------------------------------------------------------------------

    def incidencias(self, ano: int) -> list[dict]:
        ruta = self.cfg.incidencias / f"incidencias-{ano}.csv"
        if not ruta.exists():
            return []
        with ruta.open(encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))

    def anotar_incidencias(self, dia: date, incidencias: list[dict]) -> None:
        """Sustituye las incidencias de ese día en el CSV del año."""
        ruta = self.cfg.incidencias / f"incidencias-{dia.year}.csv"
        previas = [x for x in self.incidencias(dia.year) if x["fecha"] != dia.isoformat()]
        todas = sorted(previas + incidencias, key=lambda x: x["fecha"])
        escribir_atomico(ruta, a_csv(todas, CAMPOS_INCIDENCIA))

    def reclasificar(self) -> int:
        """Vuelve a aplicar las reglas de anomalía a todo el histórico, en orden.

        Hace falta al cambiar los umbrales o al rellenar huecos intermedios. Solo toca `calidad`:
        los precios no cambian. Devuelve cuántas filas cambiaron.
        """
        cambios = 0
        # Se arrastra lo ya leído en vez de releer 30 días por paso. Misma ventana que previos().
        validos: dict[tuple[str, str], tuple[date, float]] = {}
        observados: dict[tuple[str, str], tuple[date, float]] = {}
        for dia in self.dias():
            limite = dia - timedelta(days=30)
            previos = {
                k: (validos[k][1] if k in validos and validos[k][0] >= limite else None, p)
                for k, (d, p) in observados.items()
                if d >= limite
            }
            df = pd.read_parquet(self.ruta(dia))
            antes = df["calidad"].copy()
            incidencias = marcar_anomalias(df, self.cfg, previos)
            for f in df.itertuples():
                observados[f.id_estacion, f.combustible] = (dia, f.precio)
                if f.calidad == "ok":
                    validos[f.id_estacion, f.combustible] = (dia, f.precio)
            distintas = int((df["calidad"] != antes).sum())
            if distintas:
                self.guardar(df, dia)
                cambios += distintas
            otras = [
                x for x in self.incidencias(dia.year)
                if x["fecha"] == dia.isoformat() and x["regla"] not in REGLAS_ANOMALIA
            ]  # fmt: skip
            self.anotar_incidencias(dia, otras + incidencias)
        return cambios

    # --- integridad y copias -------------------------------------------------------------------

    def verificar(self) -> list[str]:
        """Relee todo el histórico y devuelve los problemas encontrados."""
        problemas = []
        for dia in self.dias():
            try:
                self._comprobar(pd.read_parquet(self.ruta(dia))[COLUMNAS], dia)
            except Exception as e:  # noqa: BLE001 - cualquier fallo de lectura es un problema
                problemas.append(f"{dia}: {e}")
        return problemas

    def copiar(self, destino: Path) -> Path:
        """Copia comprimida de datos/ con la huella SHA-256 de cada archivo."""
        base = self.cfg.raiz / "datos"
        archivos = [
            p for p in sorted(base.rglob("*"))
            if p.is_file() and p.suffix != ".tmp" and p.name != ".bloqueo"
        ]  # fmt: skip
        huellas = {}
        destino.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
            for p in archivos:
                contenido = p.read_bytes()
                nombre = p.relative_to(base).as_posix()
                huellas[nombre] = hashlib.sha256(contenido).hexdigest()
                z.writestr(nombre, contenido)
            z.writestr("MANIFIESTO.json", json.dumps(huellas, indent=1))
        return destino

    def restaurar(self, copia: Path, sobrescribir: bool = False) -> tuple[int, int]:
        """Recupera archivos de una copia. Por defecto solo repone los que faltan.

        Devuelve (restaurados, omitidos). Comprueba todas las huellas antes de tocar el disco.
        """
        base = (self.cfg.raiz / "datos").resolve()
        with zipfile.ZipFile(copia) as z:
            huellas = json.loads(z.read("MANIFIESTO.json"))
            contenidos = {}
            for nombre, huella in huellas.items():
                partes = PurePosixPath(nombre)
                if partes.is_absolute() or ".." in partes.parts or ":" in nombre:
                    raise ErrorDatos(f"Ruta no permitida en la copia: {nombre}")
                contenidos[nombre] = z.read(nombre)
                if hashlib.sha256(contenidos[nombre]).hexdigest() != huella:
                    raise ErrorDatos(f"La copia está dañada: {nombre}")
        restaurados = omitidos = 0
        for nombre, contenido in contenidos.items():
            destino = base / nombre
            if destino.exists() and not sobrescribir:
                omitidos += 1
                continue
            escribir_atomico(destino, contenido)
            restaurados += 1
        return restaurados, omitidos


def a_csv(filas: list[dict], campos: list[str]) -> bytes:
    salida = StringIO()
    escritor = csv.DictWriter(salida, campos, lineterminator="\n")
    escritor.writeheader()
    escritor.writerows(filas)
    return salida.getvalue().encode("utf-8")
