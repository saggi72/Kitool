"""Connectivity graph analysis (M04).

Computes structural metrics from the graph built by graph.build_connectivity_graph:
net fanout, isolated components, connected components, signal paths, power
distribution paths and feedback loops. All results are structural; they do not
prove electrical behaviour.
"""
from __future__ import annotations

from collections import deque


def _component_adjacency(graph: dict) -> dict[str, set[str]]:
    """Undirected component adjacency through shared nets."""
    pin_to_component = {
        n["id"]: n["reference"] for n in graph["nodes"] if n["type"] == "pin"
    }
    net_members: dict[str, set[str]] = {}
    for edge in graph["edges"]:
        if edge["type"] != "CONNECTED_TO":
            continue
        ref = pin_to_component.get(edge["source"])
        if ref:
            net_members.setdefault(edge["target"], set()).add(ref)

    adjacency: dict[str, set[str]] = {
        n["reference"]: set() for n in graph["nodes"] if n["type"] == "component"
    }
    for members in net_members.values():
        for ref in members:
            adjacency[ref].update(members - {ref})
    return adjacency


def net_fanout(graph: dict) -> dict[str, int]:
    """Number of component pins connected to each net."""
    fanout: dict[str, int] = {}
    for edge in graph["edges"]:
        if edge["type"] == "CONNECTED_TO":
            fanout[edge["target"]] = fanout.get(edge["target"], 0) + 1
    return fanout


def isolated_components(graph: dict) -> list[str]:
    """Components with no net connection to any other component."""
    adjacency = _component_adjacency(graph)
    return sorted(ref for ref, neighbours in adjacency.items() if not neighbours)


def connected_components(graph: dict) -> list[list[str]]:
    """Groups of components connected through nets (undirected)."""
    adjacency = _component_adjacency(graph)
    seen: set[str] = set()
    groups: list[list[str]] = []
    for ref in sorted(adjacency):
        if ref in seen:
            continue
        group: list[str] = []
        queue = deque([ref])
        seen.add(ref)
        while queue:
            current = queue.popleft()
            group.append(current)
            for neighbour in sorted(adjacency[current]):
                if neighbour not in seen:
                    seen.add(neighbour)
                    queue.append(neighbour)
        groups.append(sorted(group))
    return groups


def signal_path(graph: dict, source: str, target: str, max_depth: int = 12) -> list[str]:
    """Shortest component path between two components through shared nets.

    Returns the component reference sequence, or an empty list when no path
    exists within max_depth. This is a structural path, not a signal simulation.
    """
    adjacency = _component_adjacency(graph)
    if source not in adjacency or target not in adjacency:
        return []
    queue = deque([(source, [source])])
    visited = {source}
    while queue:
        current, path = queue.popleft()
        if current == target:
            return path
        if len(path) > max_depth:
            continue
        for neighbour in sorted(adjacency[current]):
            if neighbour not in visited:
                visited.add(neighbour)
                queue.append((neighbour, path + [neighbour]))
    return []


def power_distribution_paths(graph: dict) -> dict[str, list[str]]:
    """Power nets and the components powered from them (POWERED_BY edges)."""
    paths: dict[str, list[str]] = {}
    for edge in graph["edges"]:
        if edge["type"] == "POWERED_BY":
            ref = edge["source"].split(":", 1)[1]
            net = edge["target"].split(":", 2)[-1]
            paths.setdefault(net, []).append(ref)
    return {net: sorted(refs) for net, refs in sorted(paths.items())}


def feedback_loops(graph: dict) -> list[dict]:
    """Feedback relationships and the components they involve."""
    loops = []
    for edge in graph["edges"]:
        if edge["type"] == "DEPENDS_ON" and edge.get("relationship") == "FEEDBACK":
            loops.append({
                "source": edge["source"].split(":", 1)[1],
                "target": edge["target"].split(":", 1)[1],
                "via_net": edge.get("via_net", ""),
                "confidence": edge.get("confidence", 0.0),
            })
    return loops


def analyze_graph(graph: dict) -> dict:
    """Run all graph analyses and return a JSON-friendly summary."""
    fanout = net_fanout(graph)
    groups = connected_components(graph)
    return {
        "schema_version": 1,
        "net_fanout": dict(sorted(fanout.items())),
        "isolated_components": isolated_components(graph),
        "connected_component_groups": groups,
        "power_distribution_paths": power_distribution_paths(graph),
        "feedback_loops": feedback_loops(graph),
        "analysis_note": (
            "Graph metrics are structural. They do not prove electrical "
            "behaviour, signal integrity or power integrity."
        ),
    }
