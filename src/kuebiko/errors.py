"""Errors meant for users. Each message says what went wrong and how to fix it."""


class KuebikoError(Exception):
    """Base class for every expected failure."""


class ConfigError(KuebikoError):
    """The settings are invalid."""


class FetchError(KuebikoError):
    """A page or API could not be fetched."""


class BlockedError(FetchError):
    """Kuebiko's own rules forbid this request."""


class ExtractionError(KuebikoError):
    """No usable text could be read from a response."""


class LibraryError(KuebikoError):
    """The local library cannot be used."""
