from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass
class ProviderConfig:
    name: str
    base_url: str
    model: str
    api_key_env: str | None = None
    local: bool = False
    timeout: float = 60.0

    @property
    def api_key(self) -> str | None:
        return os.environ.get(self.api_key_env) if self.api_key_env else None

    @property
    def usable(self) -> bool:
        """Keyless (local) providers are always usable; others need their key."""
        return self.api_key_env is None or bool(self.api_key)


def load_providers(path: str | Path) -> list[ProviderConfig]:
    data = yaml.safe_load(Path(path).read_text()) or {}
    items = data.get("providers") or []
    if not items:
        raise ValueError(f"No providers listed in {path}")
    out = []
    for item in items:
        try:
            out.append(
                ProviderConfig(
                    name=item["name"],
                    base_url=item["base_url"],
                    model=item["model"],
                    api_key_env=item.get("api_key_env"),
                    local=bool(item.get("local", False)),
                    timeout=float(item.get("timeout", 60.0)),
                )
            )
        except KeyError as e:
            raise ValueError(f"Provider entry missing field {e}: {item}") from e
    return out


def cloud_providers_in_use(providers: list[ProviderConfig]) -> list[str]:
    """Names of usable, non-local providers: the ones that would receive transcript text."""
    return [p.name for p in providers if p.usable and not p.local]
