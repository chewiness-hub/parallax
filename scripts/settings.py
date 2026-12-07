"""Where the estate lives, and what to call it.

Nothing about a particular machine is compiled in. Three environment variables describe the
estate this run should map; every default is generic, so a fresh clone works against any
Hermes install and any directory of projects.

    PARALLAX_ROOT       the directory whose immediate children are project nodes
                        (default: ~/projects)
    PARALLAX_UNIT_GLOB  optional systemd user-unit glob to map (e.g. 'myapp*'). When unset,
                        every user unit whose ExecStart or WorkingDirectory points inside
                        PARALLAX_ROOT is mapped instead
    HERMES_HOME         the Hermes home to read (default: ~/.hermes)
    PARALLAX_SINCE      first date on the time slider, YYYY-MM-DD (default: 30 days back)
    PARALLAX_STATE_KNOWN_FROM
                        the date from which enabled/disabled state is trustworthy, e.g. the
                        day the config entered version control (default: unset, state is
                        treated as known throughout)
"""
import os
import re
from datetime import date
from pathlib import Path


def _path(var: str, default: str) -> Path:
    return Path(os.environ.get(var) or default).expanduser()


def _day(var: str) -> str:
    """An ISO date from the environment, or '' — a typo must not silently shift the slider."""
    raw = (os.environ.get(var) or '').strip()
    if raw and not re.fullmatch(r'\d{4}-\d{2}-\d{2}', raw):
        raise SystemExit(f'{var} must be YYYY-MM-DD, got {raw!r}')
    if raw:
        date.fromisoformat(raw)
    return raw


HERMES_HOME: Path = _path('HERMES_HOME', '~/.hermes')
ESTATE_ROOT: Path = _path('PARALLAX_ROOT', '~/projects')
UNIT_GLOB: str = (os.environ.get('PARALLAX_UNIT_GLOB') or '').strip()
SINCE: str = _day('PARALLAX_SINCE')
STATE_KNOWN_FROM: str = _day('PARALLAX_STATE_KNOWN_FROM')


def describe() -> str:
    """One line for the extractor's report, so a run says which estate it just mapped."""
    units = f'units {UNIT_GLOB!r}' if UNIT_GLOB else 'units under the root'
    span = f'since {SINCE}' if SINCE else 'last 30 days'
    return f'root {ESTATE_ROOT} · hermes {HERMES_HOME} · {units} · {span}'
