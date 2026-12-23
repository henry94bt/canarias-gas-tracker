"""Línea de órdenes: python -m gastracker <orden>. Con --help se ve cada una."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from . import alertas, analisis, canal, diagnostico, proceso, ranking, registro, web_datos
from .almacen import Almacen, bloqueo
from .api import ClienteAPI
from .config import NOMBRES, RAIZ, Config, cargar
from .errores import ErrorAPI, ErrorConfiguracion, ErrorDatos, ErrorGasTracker
from .islas import ISLAS


def _actualizar(cfg: Config, a: argparse.Namespace) -> None:
    api = ClienteAPI(cfg)
    with bloqueo(cfg):
        try:
            proceso.actualizar(cfg, api, si_falta=a.si_falta)
            if not a.sin_recuperar:
                proceso.recuperar_recientes(cfg, api)
        finally:
            # Aunque hoy falle la fuente, la web se rehace con lo último que haya, con su fecha.
            if Almacen(cfg).dias():
                web_datos.generar(cfg)


def _recuperar(cfg: Config, a: argparse.Namespace) -> None:
    hasta = a.hasta or proceso.hoy_en_canarias() - timedelta(days=1)
    if a.desde is None and (a.hasta or a.peninsula or a.cada != 1):
        raise ErrorConfiguracion("--hasta, --cada y --peninsula necesitan --desde")
    with bloqueo(cfg):
        if a.desde is None:
            logrados = proceso.recuperar_recientes(cfg, ClienteAPI(cfg))
            if logrados:
                web_datos.generar(cfg)
            print(f"Huecos recientes recuperados: {len(logrados)}")
            return
        if a.peninsula:
            total = (hasta - a.desde).days + 1
            dias = [a.desde + timedelta(days=i) for i in range(0, total, a.cada)]
        else:
            dias = proceso.huecos(cfg, a.desde, hasta)[:: a.cada]
        logrados = proceso.recuperar(cfg, ClienteAPI(cfg), dias, solo_canarias=not a.peninsula)
    print(f"Recuperados {len(logrados)} de {len(dias)} días")


def _alertas(cfg: Config, a: argparse.Namespace) -> None:
    n = alertas.avisar(cfg, alertas.Telegram.del_entorno(), simular=a.simular)
    print(f"{'Bajadas encontradas' if a.simular else 'Avisos enviados'}: {n}")


def _canal(cfg: Config, a: argparse.Namespace) -> None:
    if a.simular:
        texto = canal.redactar(cfg, a.dia or proceso.hoy_en_canarias())
        print(texto or "No hay precios de ese día para publicar")
        return
    if a.dia:
        raise ErrorConfiguracion("--dia solo vale con --simular")
    print("Publicado" if canal.publicar(cfg, canal.del_entorno()) else "No se publicó nada")


def _telegram(texto: str) -> None:
    telegram = alertas.Telegram.del_entorno()
    if telegram is None:
        raise ErrorConfiguracion("Faltan TELEGRAM_BOT_TOKEN o TELEGRAM_CHAT_ID en el entorno")
    telegram.enviar(texto)
    print("Mensaje enviado")


def _avisar_fallo(cfg: Config, a: argparse.Namespace) -> None:
    dias = Almacen(cfg).dias()
    ultimo = dias[-1].strftime("%d/%m/%Y") if dias else "ninguno"
    enlace = os.environ.get("ENLACE_EJECUCION", "")
    _telegram(f"⚠️ Canarias Gas Tracker: falló la actualización.\nÚltimo día: {ultimo}\n{enlace}")


def _ranking(cfg: Config, a: argparse.Namespace) -> None:
    modo = a.modo or ("general" if a.isla else "islas")
    if modo == "islas" and a.isla:
        raise ErrorConfiguracion("--isla solo vale con --modo general")
    for combustible in a.combustible or ["g95", "diesel"]:
        print(ranking.generar(cfg, a.destino, combustible, modo, a.isla, a.dia))


def _estaciones(cfg: Config, a: argparse.Namespace) -> None:
    actual = analisis.ultimo_dia(Almacen(cfg))
    if actual is None:
        raise ErrorDatos("El histórico está vacío")
    df = actual[1].drop_duplicates("id_estacion")
    texto = df["nombre"] + " " + df["municipio"] + " " + df["localidad"] + " " + df["direccion"]
    for f in df[texto.str.contains(a.texto, case=False, regex=False)].itertuples():
        print(f"{f.id_estacion:>6}  {f.nombre} | {f.direccion} | {f.municipio} ({f.isla})")


def _consulta(cfg: Config, a: argparse.Namespace) -> None:
    serie = analisis.serie(Almacen(cfg), a.combustible, a.estacion)
    print(serie.to_csv(index=False, float_format="%.4f", lineterminator="\n"), end="")


def _verificar(cfg: Config, a: argparse.Namespace) -> None:
    almacen = Almacen(cfg)
    problemas = almacen.verificar(solo_ultimo=a.ultimo)
    if problemas:
        raise ErrorDatos("; ".join(problemas))
    dias = almacen.dias()
    if a.ultimo:
        print(f"Último día correcto: {dias[-1] if dias else 'ninguno'}")
    elif dias:
        faltan = proceso.huecos(cfg, dias[0], dias[-1])
        print(f"{len(dias)} días correctos, del {dias[0]} al {dias[-1]}")
        print(f"Días sin datos: {', '.join(map(str, faltan)) or 'ninguno'}")


def _reclasificar(cfg: Config, a: argparse.Namespace) -> None:
    with bloqueo(cfg):
        print(f"Filas que cambian de calidad: {proceso.reclasificar(cfg)}")
        web_datos.generar(cfg)


def _copia(cfg: Config, a: argparse.Namespace) -> None:
    print(Almacen(cfg).copiar(a.destino))


def _restaurar(cfg: Config, a: argparse.Namespace) -> None:
    with bloqueo(cfg):
        if a.sobrescribir:
            marca = datetime.now().strftime("%Y%m%d-%H%M%S")
            previa = Almacen(cfg).copiar(cfg.raiz / "salida" / f"antes-de-restaurar-{marca}.zip")
            print(f"Copia de lo que había: {previa}")
        hechos, omitidos = Almacen(cfg).restaurar(a.copia, sobrescribir=a.sobrescribir)
    print(f"Restaurados {hechos}; ya existían y no se tocaron {omitidos}")


def _diagnostico(cfg: Config, a: argparse.Namespace) -> None:
    informe = diagnostico.ejecutar(cfg, a.base)
    print(json.dumps(informe, ensure_ascii=False, indent=2))
    if informe["resultado"] != "ok":
        raise ErrorAPI(f"La API no está accesible: {informe['resultado']}")


def _positivo(texto: str) -> int:
    n = int(texto)
    if n < 1:
        raise argparse.ArgumentTypeError("tiene que ser 1 o más")
    return n


def _opciones() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="gastracker", description="Precios de carburantes en Canarias")
    sub = p.add_subparsers(dest="orden", required=True)

    def orden(nombre: str, funcion, ayuda: str) -> argparse.ArgumentParser:
        s = sub.add_parser(nombre, help=ayuda, description=ayuda)
        s.set_defaults(funcion=funcion)
        return s

    s = orden("actualizar", _actualizar, "Descarga los precios de hoy y rehace los datos de la web")
    s.add_argument("--si-falta", action="store_true", help="no pide nada si el día ya está")
    s.add_argument("--sin-recuperar", action="store_true", help="no busca los huecos recientes")

    s = orden("recuperar", _recuperar, "Pide días pasados al histórico oficial")
    s.add_argument("--desde", type=date.fromisoformat, help="sin ella, los de la última semana")
    s.add_argument("--hasta", type=date.fromisoformat)
    s.add_argument("--cada", type=_positivo, default=1, help="un día de cada N")
    s.add_argument("--peninsula", action="store_true", help="toda España, para la comparativa")

    orden("web", lambda cfg, a: web_datos.generar(cfg), "Rehace los datos de la web sin descargar")

    s = orden("alertas", _alertas, "Avisa por Telegram de las bajadas de tus favoritas")
    s.add_argument("--simular", action="store_true", help="las muestra sin enviar nada")
    s = orden("canal", _canal, "Publica el mensaje del día en el canal público de Telegram")
    s.add_argument("--simular", action="store_true", help="lo muestra sin enviar nada")
    s.add_argument("--dia", type=date.fromisoformat, help="otro día, solo para simular")
    orden(
        "probar-telegram",
        lambda cfg, a: _telegram("✅ Canarias Gas Tracker: las alertas funcionan."),
        "Envía un mensaje de prueba",
    )
    orden("avisar-fallo", _avisar_fallo, "Avisa por Telegram de que falló la actualización")

    s = orden("ranking", _ranking, "Genera la imagen para redes (no publica nada)")
    s.add_argument("--destino", type=Path, default=RAIZ / "salida")
    s.add_argument("--combustible", action="append", choices=list(NOMBRES))
    s.add_argument("--modo", choices=["islas", "general"], help="por defecto, islas")
    s.add_argument("--isla", choices=ISLAS)
    s.add_argument("--dia", type=date.fromisoformat)

    s = orden("estaciones", _estaciones, "Busca estaciones y su identificador")
    s.add_argument("texto")
    s = orden("consulta", _consulta, "Serie diaria en CSV, de una estación o la media de Canarias")
    s.add_argument("--combustible", choices=list(NOMBRES), default="g95")
    s.add_argument("--estacion")

    s = orden("diagnostico", _diagnostico, "Prueba el acceso a la API con una petición mínima")
    s.add_argument("--base", help="otra dirección base, para comparar")

    s = orden("verificar", _verificar, "Relee el histórico y lista los días que faltan")
    s.add_argument("--ultimo", action="store_true", help="comprueba solo el último día")
    orden("reclasificar", _reclasificar, "Reaplica las reglas de anomalía a todo el histórico")
    s = orden("copia", _copia, "Copia de seguridad de datos/ con huellas SHA-256")
    s.add_argument("destino", type=Path)
    s = orden("restaurar", _restaurar, "Repone archivos desde una copia")
    s.add_argument("copia", type=Path)
    s.add_argument(
        "--sobrescribir",
        action="store_true",
        help="pisa lo que haya, también medias e incidencias posteriores a la copia",
    )
    return p


def main(argumentos: list[str] | None = None) -> int:
    for salida in (sys.stdout, sys.stderr):
        if hasattr(salida, "reconfigure"):
            salida.reconfigure(encoding="utf-8")
    a = _opciones().parse_args(argumentos)
    registro.preparar()
    try:
        a.funcion(cargar(), a)
    except ErrorGasTracker as e:
        registro.error("fallo", orden=a.orden, tipo=type(e).__name__, motivo=str(e))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
