"""Workspace resolution and configuration (learning.yaml)."""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

import yaml

DEFAULT_PORT = 8765


@dataclass
class Workspace:
    root: Path
    config: dict = field(default_factory=dict)

    @property
    def learning_dir(self) -> Path:
        return self.root / "learning"

    @property
    def memory_dir(self) -> Path:
        return self.root / "memory"

    @property
    def db_path(self) -> Path:
        return self.memory_dir / "learning.db"

    @property
    def backups_dir(self) -> Path:
        return self.memory_dir / "backups"

    @property
    def runtime_dir(self) -> Path:
        return self.memory_dir / ".runtime"

    @property
    def host(self) -> str:
        return str(self.config.get("runtime", {}).get("host", "127.0.0.1"))

    @property
    def port(self) -> int:
        return int(self.config.get("runtime", {}).get("port", DEFAULT_PORT))

    @property
    def domain(self) -> str:
        return str(self.config.get("domain", {}).get("name", ""))

    def token(self, name: str = "portal-token") -> str:
        """Per-workspace secret, created on first use, stored outside version control.
        'portal-token' is handed to the trusted portal page; 'agent-token' is only read by local agents/CLI."""
        path = self.runtime_dir / name
        if path.exists():
            return path.read_text(encoding="utf-8").strip()
        self.runtime_dir.mkdir(parents=True, exist_ok=True)
        value = secrets.token_urlsafe(32)
        path.write_text(value, encoding="utf-8")
        try:
            path.chmod(0o600)
        except OSError:  # Windows ignores POSIX modes; the file is still gitignored
            pass
        return value


def find_root(start: Path | None = None) -> Path:
    """LOS_WORKSPACE wins; otherwise walk up from cwd looking for learning.yaml."""
    env = os.environ.get("LOS_WORKSPACE")
    if env:
        return Path(env).resolve()
    here = (start or Path.cwd()).resolve()
    for candidate in [here, *here.parents]:
        if (candidate / "learning.yaml").exists():
            return candidate
    raise FileNotFoundError("No learning.yaml found here or in parent folders. Run 'los init' or set LOS_WORKSPACE.")


def load_workspace(root: Path | None = None) -> Workspace:
    root = (root or find_root()).resolve()
    config_path = root / "learning.yaml"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
    return Workspace(root=root, config=config or {})
