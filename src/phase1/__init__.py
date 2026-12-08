"""Phase 1 circuit intelligence engine."""
from pathlib import Path

__version__ = "0.7.0"


def default_config_dir() -> Path:
    """Directory holding the packaged YAML configuration files.

    The files ship inside the package (``phase1/config``) so an installed
    wheel works without the source tree.
    """
    return Path(__file__).resolve().parent / "config"
