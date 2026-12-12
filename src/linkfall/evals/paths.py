"""Case files and results stay out of code checkouts, where they could be committed."""

from pathlib import Path

_MARKERS = (("src", "linkfall", "__init__.py"), ("runner", "gullveig", "__init__.py"))


def refusal_for(path: Path) -> str | None:
    """Why `path` may not be used, or None. Refused inside a Linkfall or Gullveig checkout."""
    target = path.expanduser().resolve()
    for folder in (target, *target.parents):
        if any(folder.joinpath(*marker).is_file() for marker in _MARKERS):
            return f"{target} is inside a code checkout ({folder}); keep case files outside"
    return None
