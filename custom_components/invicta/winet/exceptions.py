"""Errors raised by the Winet client.

They subclass ConnectionError so that callers catching connection problems
also catch a module that answers with something unusable.
"""


class WinetError(ConnectionError):
    """Base class for Winet module errors."""


class WinetConnectionError(WinetError):
    """The module could not be reached or closed the connection."""


class WinetResponseError(WinetError):
    """The module answered with an HTTP error or a body that cannot be used."""
