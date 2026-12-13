"""Préparation des tests. Sous Windows, lancer avec PYTHONPATH=tests/win_stubs."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Sous Windows, asyncio ouvre une paire de sockets locales que le greffon
# Home Assistant bloque : on les réautorise (aucun accès réseau réel).
if sys.platform == "win32":
    import pytest_socket

    pytest_socket.disable_socket = lambda *args, **kwargs: None
    pytest_socket.socket_allow_hosts = lambda *args, **kwargs: None
