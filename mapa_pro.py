"""Se conserva por compatibilidad: `python mapa_pro.py` equivale a la orden de abajo.

El código vive en el paquete gastracker/. La versión anterior está en el historial de git.
"""

import sys

from gastracker.__main__ import main

if __name__ == "__main__":
    sys.exit(main(["actualizar"]))
