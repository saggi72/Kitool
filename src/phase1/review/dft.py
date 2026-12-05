"""DFT schematic review (M10.7.B).

Schematic-level testability: programming interface, debug interface, reset
accessibility, measurement points and communication test access. A missing
test point is only INFO unless a test requirement is declared.
"""
from __future__ import annotations

from ..circuit.helpers import (
    DEBUG_PIN_NAMES,
    RESET_PIN_NAMES,
    CircuitContext,
    is_connector,
    is_mcu,
)
from .findings import (
    CATEGORY_DFT,
    HIGH,
    INFO,
    LOW,
    MEDIUM,
    NEEDS_REVIEW,
)


def _debug_nets(ctx: CircuitContext, ref: str) -> set[str]:
    """Debug nets by pin name or by net name (SWDIO/SWCLK are often net names)."""
    nets = set(ctx.nets_with_pin_name(ref, *DEBUG_PIN_NAMES))
    for net in ctx.ref_nets.get(ref, set()):
        if net.strip().upper() in DEBUG_PIN_NAMES:
            nets.add(net)
    return nets


def review_debug_interface(ctx: CircuitContext, collector) -> None:
    """MCUs should expose a debug interface."""
    for comp in ctx.components:
        ref = comp.reference
        if not is_mcu(ctx, ref):
            continue
        debug_nets = _debug_nets(ctx, ref)
        if not debug_nets:
            collector.add(
                "DFT-001", CATEGORY_DFT,
                "MCU has no debug interface",
                f"{ref} has no SWD/JTAG pin connected.",
                MEDIUM, subject=ref,
                related_components=[ref],
                confidence=0.7,
                suggested_action="Expose SWD/JTAG on a programming header.",
            )
        else:
            collector.add(
                "DFT-002", CATEGORY_DFT,
                "Debug interface present",
                f"{ref} debug nets: {', '.join(sorted(debug_nets))}.",
                INFO, subject=ref,
                related_components=[ref],
                related_nets=sorted(debug_nets),
                confidence=0.9,
            )


def review_reset_access(ctx: CircuitContext, collector) -> None:
    """MCU reset should be accessible for production test."""
    for comp in ctx.components:
        ref = comp.reference
        if not is_mcu(ctx, ref):
            continue
        reset_nets = ctx.nets_with_pin_name(ref, *RESET_PIN_NAMES)
        if not reset_nets:
            collector.add(
                "DFT-003", CATEGORY_DFT,
                "MCU reset not identified",
                f"{ref} has no reset pin connected.",
                INFO, subject=ref,
                related_components=[ref],
                review_status=NEEDS_REVIEW,
                suggested_action="Confirm the reset wiring.",
            )
            continue
        # Reset is accessible when it reaches a connector or a test point.
        accessible = False
        for net in reset_nets:
            for other in ctx.refs_on(net):
                if other != ref and is_connector(ctx, other):
                    accessible = True
                    break
            if accessible:
                break
        if not accessible:
            collector.add(
                "DFT-004", CATEGORY_DFT,
                "MCU reset not externally accessible",
                f"{ref} reset net(s) {', '.join(sorted(reset_nets))} "
                "do not reach a connector.",
                LOW, subject=ref,
                related_components=[ref],
                related_nets=sorted(reset_nets),
                confidence=0.6,
                suggested_action="Expose reset on a test point or programming header.",
            )


def review_programming_interface(ctx: CircuitContext, collector) -> None:
    """MCUs need a programming interface for production."""
    for comp in ctx.components:
        ref = comp.reference
        if not is_mcu(ctx, ref):
            continue
        debug_nets = _debug_nets(ctx, ref)
        reaches_connector = False
        for net in debug_nets:
            for other in ctx.refs_on(net):
                if other != ref and is_connector(ctx, other):
                    reaches_connector = True
                    break
            if reaches_connector:
                break
        if debug_nets and not reaches_connector:
            collector.add(
                "DFT-005", CATEGORY_DFT,
                "Programming interface not accessible",
                f"{ref} debug nets do not reach a connector.",
                MEDIUM, subject=ref,
                related_components=[ref],
                related_nets=sorted(debug_nets),
                confidence=0.6,
                suggested_action="Route SWD/JTAG to a programming header.",
            )


def review_measurement_points(ctx: CircuitContext, collector) -> None:
    """Power rails should have a measurement access point when required."""
    power_nets = ctx.power_nets()
    for net in sorted(power_nets):
        members = ctx.refs_on(net)
        if len(members) < 2:
            continue
        has_access = any(
            is_connector(ctx, ref) for ref in members
        )
        if not has_access:
            collector.add(
                "DFT-006", CATEGORY_DFT,
                "Power rail has no measurement access",
                f"Power net {net} does not reach a connector or test point.",
                INFO, subject=net,
                related_components=sorted(members),
                related_nets=[net],
                review_status=NEEDS_REVIEW,
                suggested_action="Add a test point if production measurement is required.",
            )


def review_communication_access(ctx: CircuitContext, collector) -> None:
    """Communication buses should be accessible for production test."""
    from ..circuit.helpers import CAN_PIN_NAMES, UART_PIN_NAMES

    for comp in ctx.components:
        ref = comp.reference
        names = ctx.pin_names(ref)
        if not (names & (CAN_PIN_NAMES | UART_PIN_NAMES)):
            continue
        bus_nets = ctx.nets_with_pin_name(ref, *CAN_PIN_NAMES, *UART_PIN_NAMES)
        reaches_connector = False
        for net in bus_nets:
            for other in ctx.refs_on(net):
                if other != ref and is_connector(ctx, other):
                    reaches_connector = True
                    break
            if reaches_connector:
                break
        if bus_nets and not reaches_connector:
            collector.add(
                "DFT-007", CATEGORY_DFT,
                "Communication bus not externally accessible",
                f"{ref} bus nets do not reach a connector.",
                INFO, subject=ref,
                related_components=[ref],
                related_nets=sorted(bus_nets),
                review_status=NEEDS_REVIEW,
                suggested_action="Expose the bus on a connector if production test needs it.",
            )


def run_dft_review(ctx: CircuitContext, component_knowledge, collector) -> None:
    """Run all DFT schematic checks."""
    review_debug_interface(ctx, collector)
    review_reset_access(ctx, collector)
    review_programming_interface(ctx, collector)
    review_measurement_points(ctx, collector)
    review_communication_access(ctx, collector)
