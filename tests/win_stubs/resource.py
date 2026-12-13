"""Module Linux absent sous Windows, requis pour importer Home Assistant en test."""

RLIMIT_NOFILE = 7


def getrlimit(*args):
    return (4096, 4096)


def setrlimit(*args):
    return None
