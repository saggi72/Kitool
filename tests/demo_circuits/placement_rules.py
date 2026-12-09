"""Placement rules for the demo PCBs (M17).

Pure functions over netlist data: no pcbnew import, so every rule can be
tested without KiCad installed.

The rules decide the order in which components are placed and which parts
must sit next to each other:

  R1 connectors first      - connectors land on the board edge
  R2 signal flow           - BFS from the connectors through nets, so input
                             parts come before output parts
  R3 decoupling adjacency  - a capacitor across an IC's power pin and GND is
                             placed next to that IC
  R4 signal cluster        - parts sharing a non-power net with an IC are
                             placed next to that IC (feedback, bias, load)
  R5 power chain           - power parts follow the input-to-output chain

The combined order keeps each IC and its cluster together, which gives the
router short paths and open channels.
"""
from __future__ import annotations

# Reference prefixes that mark a connector.
CONNECTOR_PREFIXES = ("J", "P", "CN", "CON")

# Net names that carry power. Matching is by upper-case substring.
POWER_NET_HINTS = (
    "GND", "VCC", "VDD", "VIN", "VBUS", "VBAT",
    "+5V", "+3V3", "+3.3V", "+12V", "+24V", "+48V",
    "VSS", "AGND", "DGND", "PGND",
)


def is_connector(ref: str) -> bool:
    """True when the reference names a connector."""
    return ref.upper().startswith(CONNECTOR_PREFIXES)


def is_power_net(name: str) -> bool:
    """True when the net name looks like a power or ground net."""
    upper = name.upper()
    return any(hint in upper for hint in POWER_NET_HINTS)


def is_ground_net(name: str) -> bool:
    upper = name.upper()
    return "GND" in upper or "VSS" in upper


def component_nets(nets: dict[str, list[tuple[str, str]]]) -> dict[str, set[str]]:
    """Map every component reference to the set of nets it touches."""
    comp_nets: dict[str, set[str]] = {}
    for net_name, members in nets.items():
        for ref, _pin in members:
            comp_nets.setdefault(ref, set()).add(net_name)
    return comp_nets


def connectors(components: dict[str, dict]) -> list[str]:
    """R1: connectors, sorted by reference."""
    return sorted(ref for ref in components if is_connector(ref))


def signal_flow_order(
    components: dict[str, dict],
    nets: dict[str, list[tuple[str, str]]],
) -> list[str]:
    """R2: breadth-first walk from the first connector through signal nets.

    Power and ground nets are skipped: every part touches GND, so walking
    them would put the whole board at distance one. Following only signal
    nets gives the real input-to-output chain. Remaining connectors and parts
    the walk does not reach are appended in reference order.
    """
    # Component -> neighbouring components through shared signal nets.
    neighbours: dict[str, set[str]] = {ref: set() for ref in components}
    for net_name, members in nets.items():
        if is_power_net(net_name):
            continue
        refs = [ref for ref, _pin in members if ref in components]
        for ref in refs:
            neighbours[ref].update(r for r in refs if r != ref)

    order: list[str] = []
    seen: set[str] = set()

    def walk(start: str) -> None:
        queue = [start]
        seen.add(start)
        while queue:
            ref = queue.pop(0)
            order.append(ref)
            for other in sorted(neighbours.get(ref, ())):
                if other not in seen:
                    seen.add(other)
                    queue.append(other)

    # Start from the first connector, then from any connector the walk missed.
    for ref in connectors(components):
        if ref not in seen:
            walk(ref)
    # Parts no connector reaches.
    order.extend(sorted(ref for ref in components if ref not in seen))
    return order


def decoupling_pairs(
    components: dict[str, dict],
    nets: dict[str, list[tuple[str, str]]],
) -> dict[str, str]:
    """R3: capacitor -> IC it decouples.

    A capacitor decouples an IC when both sit on the same power net and on
    the same ground net. When several ICs qualify, the one sharing the most
    nets wins.
    """
    comp_nets = component_nets(nets)
    ics = [ref for ref in components if ref.upper().startswith("U")]
    caps = [ref for ref in components if ref.upper().startswith("C")]
    pairs: dict[str, str] = {}
    for cap in caps:
        cap_nets = comp_nets.get(cap, set())
        if not any(is_power_net(n) and not is_ground_net(n) for n in cap_nets):
            continue
        if not any(is_ground_net(n) for n in cap_nets):
            continue
        best_ic = ""
        best_score = 0
        for ic in ics:
            ic_nets = comp_nets.get(ic, set())
            if not any(is_ground_net(n) for n in ic_nets):
                continue
            score = len(cap_nets & ic_nets)
            if score > best_score:
                best_ic = ic
                best_score = score
        if best_ic:
            pairs[cap] = best_ic
    return pairs


def signal_clusters(
    components: dict[str, dict],
    nets: dict[str, list[tuple[str, str]]],
) -> dict[str, list[str]]:
    """R4: IC -> parts sharing a non-power net with it.

    These are the feedback, bias and load parts that belong next to the IC.
    Connectors and other ICs are not part of a cluster.
    """
    comp_nets = component_nets(nets)
    ics = [ref for ref in components if ref.upper().startswith("U")]
    clusters: dict[str, list[str]] = {}
    for ic in ics:
        ic_nets = comp_nets.get(ic, set())
        members = []
        for ref in components:
            if ref == ic or is_connector(ref):
                continue
            if ref.upper().startswith("U"):
                continue
            shared = ic_nets & comp_nets.get(ref, set())
            if any(not is_power_net(n) for n in shared):
                members.append(ref)
        clusters[ic] = sorted(members)
    return clusters


def power_chain_order(
    components: dict[str, dict],
    nets: dict[str, list[tuple[str, str]]],
) -> list[str]:
    """R5: power parts in input-to-output order.

    Starts from the connectors and walks the power nets, so a fuse comes
    before the regulator and the regulator before the output capacitor.
    Ground nets are skipped: every part touches GND, so following it would
    put the whole board at distance one.
    """
    comp_nets = component_nets(nets)
    order: list[str] = []
    seen: set[str] = set()

    def visit(ref: str) -> None:
        if ref in seen or ref not in components:
            return
        seen.add(ref)
        order.append(ref)
        # Follow non-ground power nets to the next part.
        for net_name in sorted(comp_nets.get(ref, ())):
            if not is_power_net(net_name) or is_ground_net(net_name):
                continue
            for other, _pin in nets.get(net_name, ()):
                if other != ref and other not in seen:
                    visit(other)

    for ref in connectors(components):
        visit(ref)
    for ref in sorted(components):
        visit(ref)
    return order


def net_clusters(
    components: dict[str, dict],
    nets: dict[str, list[tuple[str, str]]],
) -> list[list[str]]:
    """R6: groups of parts joined by signal nets.

    Two parts belong to the same cluster when they share a non-power net.
    The clusters are returned largest first, each sorted by reference.
    """
    # Union-find over components.
    parent: dict[str, str] = {ref: ref for ref in components}

    def find(ref: str) -> str:
        while parent[ref] != ref:
            parent[ref] = parent[parent[ref]]
            ref = parent[ref]
        return ref

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for net_name, members in nets.items():
        if is_power_net(net_name):
            continue
        refs = [ref for ref, _pin in members if ref in components]
        for ref in refs[1:]:
            union(refs[0], ref)

    groups: dict[str, list[str]] = {}
    for ref in components:
        groups.setdefault(find(ref), []).append(ref)
    clusters = [sorted(members) for members in groups.values()]
    clusters.sort(key=lambda c: (-len(c), c))
    return clusters


def order_components(
    components: dict[str, dict],
    nets: dict[str, list[tuple[str, str]]],
) -> list[str]:
    """Combined placement order.

    1. Connectors first (R1), so they land on the board edge.
    2. Power-chain parts that feed an IC (R5), so a fuse comes before the
       regulator it protects.
    3. Each IC followed by its cluster (R3 decoupling caps first, then R4
       signal parts), so the IC and its support parts stay together.
    4. Everything else in signal-flow order (R2).
    """
    flow = signal_flow_order(components, nets)
    decoupling = decoupling_pairs(components, nets)
    clusters = signal_clusters(components, nets)
    power_chain = power_chain_order(components, nets)
    power_index = {ref: index for index, ref in enumerate(power_chain)}

    order: list[str] = []
    seen: set[str] = set()

    def add(ref: str) -> None:
        if ref in components and ref not in seen:
            seen.add(ref)
            order.append(ref)

    # R1: connectors.
    for ref in connectors(components):
        add(ref)

    # R5: power parts that come before the first IC in the power chain.
    # Decoupling caps and cluster members are skipped here: they belong next
    # to their IC in step 3.
    ics = sorted(
        (ref for ref in components if ref.upper().startswith("U")),
        key=lambda r: power_index.get(r, len(power_chain)),
    )
    first_ic_power = power_index.get(ics[0], len(power_chain)) if ics else 0
    cluster_members = {
        part for members in clusters.values() for part in members
    }
    for ref in power_chain:
        if power_index[ref] >= first_ic_power:
            continue
        if ref in decoupling or ref in cluster_members:
            continue
        add(ref)

    # R3 + R4: IC clusters, ordered by power chain.
    for ic in ics:
        add(ic)
        # Decoupling capacitors first: they must sit closest to the IC.
        for cap in sorted(decoupling):
            if decoupling[cap] == ic:
                add(cap)
        for part in clusters.get(ic, ()):
            add(part)

    # R2: the rest in signal-flow order.
    for ref in flow:
        add(ref)

    # R5: anything left, in power-chain order.
    for ref in power_chain:
        add(ref)

    # R6: keep parts that share a signal net next to each other. The IC and
    # its decoupling caps form one unit: when a cluster moves, the caps of
    # every IC in it move along.
    clusters = net_clusters(components, nets)
    position = {ref: index for index, ref in enumerate(order)}
    for cluster in clusters:
        if len(cluster) < 2:
            continue
        # Attach the decoupling caps of every IC in the cluster.
        unit = list(cluster)
        for ic in cluster:
            for cap, owner in decoupling.items():
                if owner == ic and cap not in unit:
                    unit.append(cap)
        indices = sorted(position[ref] for ref in unit if ref in position)
        if not indices:
            continue
        # The unit already sits in one contiguous block: nothing to do.
        if indices[-1] - indices[0] + 1 == len(indices):
            continue
        # Move the unit together at the position of its first member,
        # keeping the members' relative order.
        members = [ref for ref in order if ref in unit]
        rest = [ref for ref in order if ref not in unit]
        insert_at = min(position[ref] for ref in members)
        order = rest[:insert_at] + members + rest[insert_at:]
        position = {ref: index for index, ref in enumerate(order)}
    return order
