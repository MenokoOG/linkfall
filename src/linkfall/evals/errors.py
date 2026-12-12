"""The one error for anything that stops an eval run before its first case."""


class EvalError(Exception):
    """Bad inputs, bad paths or a checkout that can't be pinned."""
