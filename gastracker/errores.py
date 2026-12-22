"""Errores del proyecto. Todos heredan de ErrorGasTracker para tratarlos en un solo sitio."""


class ErrorGasTracker(Exception):
    """Error previsto: la CLI lo registra y sale con código 1, sin traza."""


class ErrorAPI(ErrorGasTracker):
    """La API no respondió o respondió con un error."""


class ErrorSinServicio(ErrorAPI):
    """Se agotaron los reintentos: la API está caída o no se llega a ella."""


class ErrorEsquema(ErrorAPI):
    """La respuesta llegó, pero no tiene la forma esperada o viene incompleta."""


class ErrorRespuestaCortada(ErrorEsquema):
    """No es JSON o faltan estaciones. Puede ser pasajero: merece un segundo intento."""


class ErrorDatos(ErrorGasTracker):
    """Los datos no superan las validaciones o el almacén está dañado."""


class ErrorConfiguracion(ErrorGasTracker):
    """Falta o sobra algo en la configuración."""


class ErrorEnvio(ErrorGasTracker):
    """Telegram no aceptó el mensaje."""


class EjecucionEnCurso(ErrorGasTracker):
    """Ya hay otro proceso escribiendo en el almacén."""
