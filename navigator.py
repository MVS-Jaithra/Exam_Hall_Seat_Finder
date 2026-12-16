"""Dijkstra shortest-path indoor navigator from Main Entrance to Exam Halls & Seats."""

from __future__ import annotations

from dataclasses import dataclass
import heapq
import math
from typing import Any


@dataclass(frozen=True)
class NavNode:
    """A physical waypoint node on Ground Floor (0) or First Floor (1)."""

    node_id: str
    label: str
    floor: int
    x: float
    y: float


# Coordinates are pixels on the floor plan images (static/img/*.jpg, 734 x 994).
NODES: dict[str, NavNode] = {
    # Ground Floor (floor = 0)
    "MAIN_ENTRANCE": NavNode("MAIN_ENTRANCE", "Main Entrance", 0, 368, 945),
    "GF_SOUTH_MID": NavNode("GF_SOUTH_MID", "Ground Floor South Corridor", 0, 368, 885),
    "GF_SOUTH_WEST": NavNode("GF_SOUTH_WEST", "Ground Floor South-West Corner", 0, 50, 885),
    "GF_SOUTH_EAST": NavNode("GF_SOUTH_EAST", "Ground Floor South-East Corner", 0, 682, 885),
    "GF_WEST_MID": NavNode("GF_WEST_MID", "Ground Floor West Corridor", 0, 50, 610),
    "GF_EAST_MID": NavNode("GF_EAST_MID", "Ground Floor East Corridor", 0, 682, 610),
    "GF_NORTH_WEST": NavNode("GF_NORTH_WEST", "Ground Floor North-West Corridor", 0, 50, 337),
    "GF_NORTH_EAST": NavNode("GF_NORTH_EAST", "Ground Floor North-East Corridor", 0, 682, 337),
    "G01_DOOR": NavNode("G01_DOOR", "G01 Exam Hall Entrance", 0, 163, 337),
    "GF_STAIR_BASE": NavNode("GF_STAIR_BASE", "Central Staircase (Ground Floor)", 0, 368, 337),
    "G02_DOOR": NavNode("G02_DOOR", "G02 Exam Hall Entrance", 0, 578, 337),
    # First Floor (floor = 1)
    "FF_STAIR_TOP": NavNode("FF_STAIR_TOP", "Central Staircase Landing (First Floor)", 1, 368, 337),
    "F01_DOOR": NavNode("F01_DOOR", "F01 Exam Hall Entrance", 1, 163, 337),
    "F02_DOOR": NavNode("F02_DOOR", "F02 Exam Hall Entrance", 1, 578, 337),
    "FF_NORTH_WEST": NavNode("FF_NORTH_WEST", "First Floor North-West Corridor", 1, 48, 337),
    "FF_NORTH_EAST": NavNode("FF_NORTH_EAST", "First Floor North-East Corridor", 1, 684, 337),
    "FF_WEST_MID": NavNode("FF_WEST_MID", "First Floor West Corridor", 1, 48, 500),
    "FF_EAST_MID": NavNode("FF_EAST_MID", "First Floor East Corridor", 1, 684, 500),
    "FF_SOUTH_WEST": NavNode("FF_SOUTH_WEST", "First Floor South-West Corridor", 1, 48, 662),
    "FF_SOUTH_EAST": NavNode("FF_SOUTH_EAST", "First Floor South-East Corridor", 1, 684, 662),
    "F03_DOOR": NavNode("F03_DOOR", "F03 Exam Hall Entrance", 1, 368, 662),
}

# Undirected edges: (node_a, node_b, distance_meters, closure_tag)
# Scale is roughly 25 image pixels per meter, plus staircase vertical climb.
BASE_EDGES: list[tuple[str, str, float, str | None]] = [
    ("MAIN_ENTRANCE", "GF_SOUTH_MID", 4.0, None),
    ("GF_SOUTH_MID", "GF_SOUTH_WEST", 13.0, None),
    ("GF_SOUTH_MID", "GF_SOUTH_EAST", 13.0, None),
    ("GF_SOUTH_WEST", "GF_WEST_MID", 9.5, "gf_west"),
    ("GF_WEST_MID", "GF_NORTH_WEST", 9.0, "gf_west"),
    ("GF_SOUTH_EAST", "GF_EAST_MID", 9.5, "gf_east"),
    ("GF_EAST_MID", "GF_NORTH_EAST", 9.0, "gf_east"),
    ("GF_NORTH_WEST", "G01_DOOR", 5.0, None),
    ("G01_DOOR", "GF_STAIR_BASE", 8.0, None),
    ("GF_STAIR_BASE", "G02_DOOR", 8.0, None),
    ("G02_DOOR", "GF_NORTH_EAST", 5.0, None),
    # Central Staircase linking Ground Floor <-> First Floor
    ("GF_STAIR_BASE", "FF_STAIR_TOP", 6.5, None),
    # First Floor North Wing
    ("FF_NORTH_WEST", "F01_DOOR", 5.0, None),
    ("F01_DOOR", "FF_STAIR_TOP", 8.0, None),
    ("FF_STAIR_TOP", "F02_DOOR", 8.0, None),
    ("F02_DOOR", "FF_NORTH_EAST", 5.0, None),
    # First Floor West & East Courtyard Corridors to F03
    ("FF_NORTH_WEST", "FF_WEST_MID", 6.5, "ff_west"),
    ("FF_WEST_MID", "FF_SOUTH_WEST", 6.5, "ff_west"),
    ("FF_SOUTH_WEST", "F03_DOOR", 13.0, None),
    ("FF_NORTH_EAST", "FF_EAST_MID", 6.5, "ff_east"),
    ("FF_EAST_MID", "FF_SOUTH_EAST", 6.5, "ff_east"),
    ("FF_SOUTH_EAST", "F03_DOOR", 13.0, None),
]

ROOM_DOOR_MAP: dict[str, str] = {
    "G01": "G01_DOOR",
    "G02": "G02_DOOR",
    "F01": "F01_DOOR",
    "F02": "F02_DOOR",
    "F03": "F03_DOOR",
}

START_POINTS: dict[str, str] = {
    "MAIN_ENTRANCE": "Main Entrance (Ground Floor)",
    "GF_WEST_MID": "West Courtyard Corridor (Ground Floor)",
    "GF_EAST_MID": "East Courtyard Corridor (Ground Floor)",
}

CLOSURE_OPTIONS: dict[str, str] = {
    "none": "None (All corridors open)",
    "gf_west": "Ground Floor West Corridor closed",
    "gf_east": "Ground Floor East Corridor closed",
    "ff_west": "First Floor West Corridor closed",
    "ff_east": "First Floor East Corridor closed",
}


def _seat_coordinates(
    room_number: str,
    row_num: int,
    col_num: int,
    bench_pos: int,
    total_rows: int = 7,
) -> tuple[int, float, float]:
    """Compute SVG coordinates of a bench/seat inside G01, G02, F01, F02, or F03."""
    row_clamped = max(1, min(row_num, total_rows))
    # Each bench is ~66 px wide; seat A is its left half, seat B its right half.
    pos_offset = -16.0 if bench_pos == 1 else 16.0
    row_step = 31.0

    if room_number in ("G01", "F01"):
        floor = 0 if room_number == "G01" else 1
        col_x = 90.0 if col_num == 1 else 217.0
        row_y = 283.0 - ((row_clamped - 1) * row_step)  # Row 1 is nearest the door.
        return floor, col_x + pos_offset, row_y

    if room_number in ("G02", "F02"):
        floor = 0 if room_number == "G02" else 1
        col_x = 517.0 if col_num == 1 else 645.0
        row_y = 283.0 - ((row_clamped - 1) * row_step)
        return floor, col_x + pos_offset, row_y

    # F03 (First Floor south hall); its door is on the north wall.
    col_x = 231.0 if col_num == 1 else 501.0
    row_y = 732.0 + ((row_clamped - 1) * row_step)
    return 1, col_x + pos_offset, row_y


def _build_directions(
    node_path: list[str],
    room_number: str,
    row_num: int,
    col_num: int,
    bench_pos: int,
    seat_label: str,
) -> list[str]:
    """Convert a sequence of graph nodes into clear human walking directions."""
    steps: list[str] = []
    start_node = NODES[node_path[0]]
    steps.append(f"Start at {start_node.label}.")

    if "GF_SOUTH_MID" in node_path:
        if "GF_WEST_MID" in node_path:
            steps.append(
                "Enter past the Central Courtyard and turn left into the Ground Floor West Corridor."
            )
        elif "GF_EAST_MID" in node_path:
            steps.append(
                "Enter past the Central Courtyard and turn right into the Ground Floor East Corridor."
            )

    if "GF_STAIR_BASE" in node_path and "FF_STAIR_TOP" in node_path:
        steps.append(
            "At the north corridor, take the Central Staircase up to the First Floor landing."
        )

    if room_number == "G01":
        steps.append("Turn into Exam Hall G01 (north-west room on the Ground Floor).")
    elif room_number == "G02":
        steps.append("Turn into Exam Hall G02 (north-east room on the Ground Floor).")
    elif room_number == "F01":
        steps.append("From the First Floor landing, turn left into Exam Hall F01.")
    elif room_number == "F02":
        steps.append("From the First Floor landing, turn right into Exam Hall F02.")
    elif room_number == "F03":
        if "FF_WEST_MID" in node_path:
            steps.append(
                "Walk south along the First Floor West Corridor past the Central Courtyard to Exam Hall F03."
            )
        elif "FF_EAST_MID" in node_path:
            steps.append(
                "Walk south along the First Floor East Corridor past the Central Courtyard to Exam Hall F03."
            )

    side_name = "Left seat (A)" if bench_pos == 1 else "Right seat (B)"
    col_name = "Left column" if col_num == 1 else "Right column"
    steps.append(
        f"Enter {room_number} and walk to Row {row_num}, {col_name}, {side_name} (Seat {seat_label})."
    )
    return steps


def find_route(
    room_number: str,
    row_num: int = 1,
    col_num: int = 1,
    bench_pos: int = 1,
    seat_label: str = "R1-C1-A",
    total_rows: int = 7,
    start_node: str = "MAIN_ENTRANCE",
    closure: str = "none",
) -> dict[str, Any]:
    """Compute shortest route using Dijkstra from start_node to target room and seat."""
    target_door = ROOM_DOOR_MAP.get(room_number)
    if start_node not in NODES:
        start_node = "MAIN_ENTRANCE"

    if target_door is None:
        return {
            "supported": False,
            "room_number": room_number,
            "distance_m": None,
            "est_minutes": None,
            "nodes_explored": 0,
            "steps": [
                f"Proceed to Exam Hall {room_number}, Row {row_num}, Column {col_num} (Seat {seat_label})."
            ],
            "path_nodes": [],
            "seat_point": None,
            "graph_nodes": [],
            "graph_edges": [],
        }

    adjacency: dict[str, list[tuple[str, float]]] = {nid: [] for nid in NODES}
    active_edges: list[dict[str, Any]] = []
    for u, v, weight, tag in BASE_EDGES:
        is_closed = closure != "none" and tag == closure
        active_edges.append(
            {
                "from": u,
                "to": v,
                "floor_from": NODES[u].floor,
                "floor_to": NODES[v].floor,
                "x1": NODES[u].x,
                "y1": NODES[u].y,
                "x2": NODES[v].x,
                "y2": NODES[v].y,
                "closed": is_closed,
            }
        )
        if not is_closed:
            adjacency[u].append((v, weight))
            adjacency[v].append((u, weight))

    distances: dict[str, float] = {nid: math.inf for nid in NODES}
    previous: dict[str, str | None] = {nid: None for nid in NODES}
    distances[start_node] = 0.0
    pq: list[tuple[float, str]] = [(0.0, start_node)]
    visited: set[str] = set()

    while pq:
        curr_dist, curr = heapq.heappop(pq)
        if curr in visited:
            continue
        visited.add(curr)
        if curr == target_door:
            break
        for nxt, weight in adjacency[curr]:
            cand = curr_dist + weight
            if cand < distances[nxt]:
                distances[nxt] = cand
                previous[nxt] = curr
                heapq.heappush(pq, (cand, nxt))

    node_path: list[str] = []
    cursor: str | None = target_door
    while cursor is not None:
        node_path.append(cursor)
        cursor = previous[cursor]
    node_path.reverse()

    if not node_path or node_path[0] != start_node:
        return {
            "supported": False,
            "room_number": room_number,
            "distance_m": None,
            "est_minutes": None,
            "nodes_explored": len(visited),
            "steps": ["No open route available with the current corridor closure."],
            "path_nodes": [],
            "seat_point": None,
            "graph_nodes": [vars(n) for n in NODES.values()],
            "graph_edges": active_edges,
        }

    seat_floor, seat_x, seat_y = _seat_coordinates(
        room_number, row_num, col_num, bench_pos, total_rows=total_rows
    )
    door_node = NODES[target_door]
    inside_distance = round(math.hypot(seat_x - door_node.x, seat_y - door_node.y) / 25.0, 1)
    total_distance = round(distances[target_door] + max(1.5, inside_distance), 1)
    est_minutes = round(max(0.1, total_distance / 55.0), 1)

    path_points = [
        {
            "node_id": nid,
            "label": NODES[nid].label,
            "floor": NODES[nid].floor,
            "x": NODES[nid].x,
            "y": NODES[nid].y,
        }
        for nid in node_path
    ]
    # Step through the doorway before walking to the bench, so the route never cuts a wall.
    inside_y = door_node.y + 28.0 if room_number == "F03" else door_node.y - 40.0
    path_points.append(
        {
            "node_id": f"{room_number}_INSIDE_DOOR",
            "label": f"Inside {room_number}",
            "floor": door_node.floor,
            "x": door_node.x,
            "y": inside_y,
        }
    )
    path_points.append(
        {
            "node_id": f"SEAT_{seat_label}",
            "label": f"Seat {seat_label}",
            "floor": seat_floor,
            "x": seat_x,
            "y": seat_y,
        }
    )

    return {
        "supported": True,
        "room_number": room_number,
        "start_node": start_node,
        "closure": closure,
        "distance_m": total_distance,
        "est_minutes": est_minutes,
        "nodes_explored": len(visited),
        "steps": _build_directions(
            node_path, room_number, row_num, col_num, bench_pos, seat_label
        ),
        "path_nodes": path_points,
        "seat_point": {"floor": seat_floor, "x": seat_x, "y": seat_y, "label": seat_label},
        "graph_nodes": [vars(n) for n in NODES.values()],
        "graph_edges": active_edges,
    }