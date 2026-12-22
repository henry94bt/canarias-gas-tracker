import socket

import pytest
import requests

from gastracker import diagnostico


class _Enchufe:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def version(self):
        return "TLSv1.3"


class _Contexto:
    def wrap_socket(self, conexion, server_hostname):
        return _Enchufe()


@pytest.fixture
def red(monkeypatch):
    """Red simulada que funciona; cada test rompe la capa que le interesa."""
    direccion = [(None, None, None, "", ("192.0.2.1", 443))]
    monkeypatch.setattr(diagnostico.socket, "getaddrinfo", lambda *a, **k: direccion)
    monkeypatch.setattr(diagnostico.socket, "create_connection", lambda *a, **k: _Enchufe())
    monkeypatch.setattr(diagnostico.ssl, "create_default_context", _Contexto)

    def responder(codigo=200, cuerpo=b"[{}, {}]", servidor="Microsoft-IIS/10.0"):
        r = requests.Response()
        r.status_code, r._content = codigo, cuerpo
        r.headers["Server"] = servidor
        monkeypatch.setattr(diagnostico.requests, "get", lambda *a, **k: r)

    responder()
    return responder


def test_todo_bien(cfg, red):
    informe = diagnostico.ejecutar(cfg)
    assert informe["resultado"] == "ok" and informe["provincias"] == 2


def test_distingue_las_capas(cfg, red, monkeypatch):
    def romper(error):
        def f(*a, **k):
            raise error

        return f

    monkeypatch.setattr(diagnostico.requests, "get", romper(requests.ConnectionError("reset")))
    assert diagnostico.ejecutar(cfg)["resultado"] == "fallo_http"
    monkeypatch.setattr(diagnostico.socket, "create_connection", romper(TimeoutError("lento")))
    assert diagnostico.ejecutar(cfg)["resultado"] == "fallo_tcp"
    monkeypatch.setattr(diagnostico.socket, "getaddrinfo", romper(socket.gaierror("no existe")))
    assert diagnostico.ejecutar(cfg)["resultado"] == "fallo_dns"


@pytest.mark.parametrize(
    "codigo,cuerpo,servidor,resultado",
    [
        (503, b"", "Microsoft-HTTPAPI/2.0", "servicio_parado"),
        (503, b"", "nginx", "error_http"),
        (403, b"", "x", "error_http"),
        (200, b"<html>", "x", "respuesta_ilegible"),
    ],
)
def test_clasifica_la_respuesta(cfg, red, codigo, cuerpo, servidor, resultado):
    red(codigo, cuerpo, servidor)
    assert diagnostico.ejecutar(cfg)["resultado"] == resultado
