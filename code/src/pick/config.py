"""Study-area configuration, repository paths, and shared HTTP helpers."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ROOT = Path(__file__).resolve().parents[2]
CONFIG_FILE = ROOT / "configs" / "study_area.json"


def note(message: str) -> None:
    """Print a progress line; every pipeline script reports through this."""
    print(f"[pick] {message}", flush=True)


def load_config(path: Path | str = CONFIG_FILE) -> dict:
    """Read the JSON config and attach resolved repository paths."""
    with open(path, encoding="utf-8") as handle:
        cfg = json.load(handle)
    data = ROOT / "data"
    cfg["paths"] = {
        "raw": data / "raw",
        "processed": data / "processed",
        "sites": data / "sites",
        "outputs": ROOT / "outputs",
    }
    return cfg


def ensure_dirs(cfg: dict) -> None:
    for path in cfg["paths"].values():
        path.mkdir(parents=True, exist_ok=True)


def load_env(path: Path | str | None = None) -> None:
    """Export KEY=VALUE lines from the local .env file without overriding real environment variables."""
    candidates = [Path(path)] if path is not None else [ROOT / ".env", ROOT.parent / ".env"]
    target = next((candidate for candidate in candidates if candidate.exists()), None)
    if target is None:
        return
    for line in target.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$", line)
        if match and match.group(1) not in os.environ:
            os.environ[match.group(1)] = match.group(2).strip("'\"")


def require_env(name: str) -> str:
    """Return a secret from the environment or .env. Never log or print the result."""
    load_env()
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"{name} is not set. Add it to {ROOT.parent / '.env'} (gitignored) or export it.")
    return value


def make_session(user_agent: str, retries: int = 4) -> requests.Session:
    """Session that retries throttling and server errors with backoff."""
    session = requests.Session()
    retry = Retry(
        total=retries,
        backoff_factor=1.5,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update({"User-Agent": user_agent})
    return session
