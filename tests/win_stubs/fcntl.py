"""Module Linux absent sous Windows, requis pour importer Home Assistant en test."""

LOCK_EX = LOCK_NB = LOCK_SH = LOCK_UN = 0


def flock(*args, **kwargs):
    return None


def ioctl(*args, **kwargs):
    return 0


def fcntl(*args, **kwargs):
    return 0
