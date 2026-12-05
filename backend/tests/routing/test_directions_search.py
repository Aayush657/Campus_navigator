from __future__ import annotations

import pytest

from app.routing.directions import build_directions, describe_way, format_distance
from app.routing.geo import js_round
from app.routing.models import Network
from app.routing.restrictions import MODES, ModeId
from app.routing.route_generator import find_route
from app.routing.search import search_places


def test_directions_start_arrive_and_list_landmarks_in_order(campus_net: Network) -> None:
    ids = {p.name: p.id for p in campus_net.places}
    route = find_route(campus_net, ids["Main Gate"], ids["Cos Complex"], MODES[ModeId.WALK]).route
    steps, landmarks = build_directions(route, campus_net)
    assert steps[0].kind == "start" and steps[0].text.startswith("Start at Main Gate")
    assert steps[-1].kind == "arrive" and steps[-1].text.endswith("Cos Complex")
    assert landmarks, "a 1.3 km route across campus passes some places"
    distances = [s.distance for s in steps]
    assert distances == sorted(distances)
    assert [lm.distance for lm in landmarks] == sorted(lm.distance for lm in landmarks)
    # Landmarks are real campus places, never invented.
    assert all(lm.place.id in campus_net.place_by_id for lm in landmarks)
    assert route.place_from.id not in {lm.place.id for lm in landmarks}


def test_describe_way() -> None:
    assert describe_way(None) == "path"
    assert describe_way({"highway": "footway"}) == "footpath"
    assert describe_way({"highway": "service", "service": "parking_aisle"}) == "parking lane"
    assert describe_way({"highway": "service"}) == "campus road"
    assert describe_way({"highway": "residential", "name": "Ring Road"}) == "Ring Road"


@pytest.mark.parametrize(("metres", "text"), [(2, "2 m"), (12.5, "15 m"), (997, "995 m"), (1234, "1.23 km")])
def test_format_distance_matches_frontend(metres: float, text: str) -> None:
    assert format_distance(metres) == text


def test_js_round_rounds_halves_up() -> None:
    assert js_round(2.5) == 3
    assert js_round(-2.5) == -2


def test_search_ranks_exact_first_and_ignores_punctuation(campus_net: Network) -> None:
    results = search_places(campus_net.places, "main-block")
    assert results[0].name == "Main Block"


def test_search_empty_or_no_match(campus_net: Network) -> None:
    assert search_places(campus_net.places, "   ") == []
    assert search_places(campus_net.places, "zzzzqqq") == []


def test_search_limit(campus_net: Network) -> None:
    assert len(search_places(campus_net.places, "a", limit=3)) <= 3
