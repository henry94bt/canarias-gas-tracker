"""Capturas reales de la web para el README. Requiere Playwright (no es dependencia del proyecto).

    python herramientas/capturas.py [carpeta]

Sirve la carpeta del proyecto en local y usa los servicios reales de mapas y rutas.
"""

import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parent.parent


class Silencioso(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def main() -> int:
    destino = Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ / "docs" / "capturas"
    destino.mkdir(parents=True, exist_ok=True)
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), partial(Silencioso, directory=RAIZ))
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{servidor.server_port}"
    problemas: list[str] = []
    with sync_playwright() as p:
        navegador = p.chromium.launch()

        def abrir(ruta: str, ancho: int, alto: int):
            pagina = navegador.new_page(viewport={"width": ancho, "height": alto})
            pagina.on("pageerror", lambda e: problemas.append(f"{ruta}: {e}"))
            pagina.on(
                "console",
                lambda m: problemas.append(f"{ruta}: {m.text}") if m.type == "error" else None,
            )
            pagina.goto(f"{base}/{ruta}", wait_until="networkidle")
            return pagina

        def foto(pagina, nombre: str, **opciones):
            pagina.wait_for_timeout(600)
            pagina.screenshot(path=destino / f"{nombre}.png", **opciones)

        pagina = abrir("index.html", 1360, 820)
        foto(pagina, "mapa")
        pagina.select_option("#isla", "Gran Canaria")
        pagina.wait_for_load_state("networkidle")
        pagina.click("#t-ruta")
        pagina.fill("#origen", "Telde")
        pagina.fill("#destino", "Puerto de Mogán")
        pagina.click("#calcular")
        pagina.wait_for_selector("#resultado .lista, #resultado .error", timeout=60_000)
        pagina.wait_for_load_state("networkidle")
        foto(pagina, "ruta")

        foto(abrir("comparativa.html", 1200, 900), "comparativa")
        foto(abrir("comparativa.html", 1200, 900), "comparativa-completa", full_page=True)
        foto(abrir("index.html", 390, 844), "movil", full_page=True)
        foto(abrir("comparativa.html", 390, 844), "comparativa-movil", full_page=True)
        navegador.close()
    servidor.shutdown()
    print("\n".join(problemas) or "Sin errores en la consola")
    return 1 if problemas else 0


if __name__ == "__main__":
    sys.exit(main())
