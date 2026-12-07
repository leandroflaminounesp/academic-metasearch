"""Configuração comum da suíte: nenhuma conexão de rede real é permitida nos testes (AGENTS.md §4)."""

import socket

import pytest
import requests.adapters

_CONNECT_ORIGINAL = socket.socket.connect
_GETADDRINFO_ORIGINAL = socket.getaddrinfo
_HOSTS_LOCAIS = {"127.0.0.1", "::1", "localhost"}
_AF_UNIX = getattr(socket, "AF_UNIX", None)  # inexistente no Windows


def _erro_rede(host) -> RuntimeError:
    return RuntimeError(f"Teste tentou acessar a rede real ({host!r}); use unittest.mock e dados sintéticos.")


def _connect_somente_local(sock: socket.socket, endereco, *args, **kwargs):
    host = endereco[0] if isinstance(endereco, tuple) else endereco
    if (_AF_UNIX is not None and sock.family == _AF_UNIX) or host in _HOSTS_LOCAIS:
        return _CONNECT_ORIGINAL(sock, endereco, *args, **kwargs)
    raise _erro_rede(host)


def _getaddrinfo_somente_local(host, *args, **kwargs):
    if host in _HOSTS_LOCAIS or host is None:
        return _GETADDRINFO_ORIGINAL(host, *args, **kwargs)
    raise _erro_rede(host)


def _envio_http_bloqueado(adapter, request, *args, **kwargs):
    # Cobre também conexões via proxy (HTTPS_PROXY), que passariam pela checagem de socket local
    raise _erro_rede(request.url)


@pytest.fixture(autouse=True)
def _bloquear_rede_real(monkeypatch):
    monkeypatch.setattr(socket.socket, "connect", _connect_somente_local)
    monkeypatch.setattr(socket, "getaddrinfo", _getaddrinfo_somente_local)
    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", _envio_http_bloqueado)
