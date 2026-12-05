from __future__ import annotations

from pathlib import Path

import pytest

from app.routing.graph import load_network
from app.routing.models import Network

DATA_DIR = Path(__file__).resolve().parents[3] / "frontend" / "src" / "data"


@pytest.fixture(scope="session")
def campus_net() -> Network:
    """The real campus graph, from the same JSON files the frontend uses."""
    return load_network(DATA_DIR)
