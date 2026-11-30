"""Larangan koneksi jaringan nyata pada seluruh unit test."""
import socket

import pytest


@pytest.fixture(autouse=True)
def block_external_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("Unit test mencoba mengakses jaringan nyata")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket.socket, "connect_ex", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    monkeypatch.setattr(socket, "gethostbyaddr", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
