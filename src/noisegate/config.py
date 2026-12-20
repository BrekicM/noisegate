"""Load the YAML configuration files."""

from pathlib import Path

import yaml

from noisegate.models import PathConfig, SourcesConfig


def load_sources(path: Path) -> SourcesConfig:
    return SourcesConfig.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))


def load_path(path: Path) -> PathConfig:
    return PathConfig.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))
