from __future__ import annotations

import sys
from pathlib import Path
import shutil

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture
def temp_project(tmp_path):
    """Isolate generated replays from user data."""
    config_dir = tmp_path / "configs"
    config_dir.mkdir()
    for name in ("game_rules.yaml", "trump_cards.yaml", "hidden_card.yaml", "network.yaml"):
        shutil.copyfile(ROOT / "configs" / name, config_dir / name)
    return tmp_path
