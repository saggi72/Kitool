"""Signal and interface review (M10.4).

MCU interface, communication, analog signal and signal path review. Bus
termination is only checked when the bus structure and device role are known.
"""
from __future__ import annotations

from ..circuit.helpers import (
    CAN_PIN_NAMES,
    I2C_PIN_NAMES,
    RESET_PIN_NAMES,
    SPI_PIN_NAMES,
    UART_PIN_NAMES,
    CircuitContext,
    is_adc,
    is_crystal,
    is_i2c_device,
    is_mcu,
    is_opamp,
    is_resistor,
    is_spi_device,
    is_transceiver,
)
from .findings import (
    CATEGORY_SIGNAL,
    HIGH,
    INFO,
    LOW,
    MEDIUM,
    NEEDS_REVIEW,
)


def review_mcu_interface(ctx: CircuitContext, knowledge_by_ref, collector) -> None:
    """MCU reset, clock, boot and pull-up review."""
    power_nets = ctx.power_nets()
    for comp in ctx.components:
        ref = comp.reference
        if not is_mcu(ctx, ref):
            continue

        # Reset pull-up.
        reset_nets = ctx.nets_with_pin_name(ref, *RESET_PIN_NAMES)
        for net in reset_nets:
            pullup = None
            for other in ctx.refs_on(net):
                if other == ref or not is_resistor(ctx, other):
                    continue
                for pin in ctx.by_ref[other].pins:
                    candidate = ctx.pin_net.get((other, pin.number))
                    if candidate and candidate != net and candidate in power_nets:
                        pullup = other
                        break
                if pullup:
                    break
            if not pullup:
                collector.add(
                    "SIG-001", CATEGORY_SIGNAL,
                    "MCU reset has no pull-up",
                    f"{ref} reset net {net} has no pull-up resistor to a power net.",
                    MEDIUM, subject=ref,
                    related_components=[ref],
                    related_nets=[net],
                    confidence=0.7,
                    suggested_action="Add a 10k pull-up from reset to the supply rail.",
                )

        # Clock.
        has_clock = any(
            is_crystal(ctx, other.reference)
            and len(ctx.shared_nets(ref, other.reference)) >= 2
            for other in ctx.components if other.reference != ref
        )
        if not has_clock:
            collector.add(
                "SIG-002", CATEGORY_SIGNAL,
                "MCU has no external clock",
                f"{ref} has no crystal sharing two nets; it may use an internal clock.",
                INFO, subject=ref,
                related_components=[ref],
                review_status=NEEDS_REVIEW,
                suggested_action="Confirm the clock source is intentional.",
            )

        # Decoupling.
        comp_power_nets = {
            ctx.pin_net.get((ref, pin.number))
            for pin in comp.pins
            if pin.electrical_type.strip().lower() == "power_in"
        } - {None}
        comp_power_nets &= power_nets
        has_decoupling = False
        for other in ctx.components:
            if other.reference == ref:
                continue
            other_nets = ctx.ref_nets.get(other.reference, set())
            if other_nets & comp_power_nets and len(other.pins) == 2:
                has_decoupling = True
                break
        if comp_power_nets and not has_decoupling:
            collector.add(
                "SIG-003", CATEGORY_SIGNAL,
                "MCU has no decoupling capacitor",
                f"{ref} supply net(s) {', '.join(sorted(comp_power_nets))} "
                "have no decoupling capacitor.",
                MEDIUM, subject=ref,
                related_components=[ref],
                related_nets=sorted(comp_power_nets),
                confidence=0.7,
                suggested_action="Add a 100nF decoupling capacitor near each supply pin.",
            )


def review_communication(ctx: CircuitContext, knowledge_by_ref, collector) -> None:
    """CAN termination, I2C pull-ups and SPI chip select review."""
    # CAN termination: only when a CAN transceiver is present.
    for comp in ctx.components:
        ref = comp.reference
        names = ctx.pin_names(ref)
        if not (names & CAN_PIN_NAMES):
            continue
        canh_nets = ctx.nets_with_pin_name(ref, "CANH", "CAN_H")
        canl_nets = ctx.nets_with_pin_name(ref, "CANL", "CAN_L")
        if not canh_nets or not canl_nets:
            collector.add(
                "SIG-004", CATEGORY_SIGNAL,
                "CAN bus nets not identified",
                f"{ref} has CAN pins but CANH/CANL nets were not identified.",
                INFO, subject=ref,
                related_components=[ref],
                review_status=NEEDS_REVIEW,
                suggested_action="Confirm the CANH/CANL net names.",
            )
            continue
        termination = []
        for net in canh_nets:
            for other in ctx.refs_on(net):
                if other == ref:
                    continue
                # Only a resistor between CANH and CANL is a termination.
                if not is_resistor(ctx, other):
                    continue
                if ctx.ref_nets.get(other, set()) & canl_nets:
                    termination.append(other)
        if not termination:
            collector.add(
                "SIG-005", CATEGORY_SIGNAL,
                "CAN bus has no termination",
                f"{ref}: no resistor between CANH and CANL.",
                MEDIUM, subject=ref,
                related_components=[ref],
                related_nets=sorted(canh_nets | canl_nets),
                confidence=0.7,
                suggested_action="Add a 120 ohm termination resistor between CANH and CANL.",
            )

    # I2C pull-ups.
    for comp in ctx.components:
        ref = comp.reference
        if not is_i2c_device(ctx, ref):
            continue
        power_nets = ctx.power_nets()
        for pin_name in ("SDA", "SCL"):
            nets = ctx.nets_with_pin_name(ref, pin_name)
            for net in nets:
                pullup = None
                for other in ctx.refs_on(net):
                    if other == ref or not is_resistor(ctx, other):
                        continue
                    for pin in ctx.by_ref[other].pins:
                        candidate = ctx.pin_net.get((other, pin.number))
                        if candidate and candidate != net and candidate in power_nets:
                            pullup = other
                            break
                    if pullup:
                        break
                if not pullup:
                    collector.add(
                        "SIG-006", CATEGORY_SIGNAL,
                        f"I2C {pin_name} has no pull-up",
                        f"{ref} {pin_name} net {net} has no pull-up resistor.",
                        MEDIUM, subject=f"{ref}:{pin_name}",
                        related_components=[ref],
                        related_nets=[net],
                        confidence=0.7,
                        suggested_action="Add a 4.7k pull-up from SDA/SCL to the supply rail.",
                    )

    # SPI chip select.
    for comp in ctx.components:
        ref = comp.reference
        if not is_spi_device(ctx, ref):
            continue
        names = ctx.pin_names(ref)
        if not (names & {"CS", "NSS", "SS"}):
            collector.add(
                "SIG-007", CATEGORY_SIGNAL,
                "SPI device has no chip select",
                f"{ref} has SPI pins but no CS/NSS pin.",
                LOW, subject=ref,
                related_components=[ref],
                review_status=NEEDS_REVIEW,
                suggested_action="Confirm the chip-select wiring.",
            )


def review_analog(ctx: CircuitContext, knowledge_by_ref, collector) -> None:
    """Op-amp supply and feedback review."""
    power_nets = ctx.power_nets()
    ground_nets = ctx.ground_nets()
    for comp in ctx.components:
        ref = comp.reference
        if not is_opamp(ctx, ref):
            continue
        nets = ctx.ref_nets.get(ref, set())
        if not (nets & power_nets):
            collector.add(
                "SIG-008", CATEGORY_SIGNAL,
                "Op-amp has no power connection",
                f"{ref} has no pin on a power net.",
                HIGH, subject=ref,
                related_components=[ref],
                confidence=0.8,
                suggested_action="Connect the op-amp supply pins to the correct rails.",
            )
        if not (nets & ground_nets):
            collector.add(
                "SIG-009", CATEGORY_SIGNAL,
                "Op-amp has no ground connection",
                f"{ref} has no pin on a ground net.",
                HIGH, subject=ref,
                related_components=[ref],
                confidence=0.8,
                suggested_action="Connect the op-amp ground pin.",
            )


def review_signal_paths(ctx: CircuitContext, knowledge_by_ref, collector) -> None:
    """Flag nets with an input pin but no driver."""
    for net in sorted(ctx.nets_by_name):
        members = ctx.net_members.get(net, [])
        if len(members) < 2:
            continue
        has_driver = False
        inputs = []
        for ref, pin_num in members:
            pin = ctx.pin(ref, pin_num)
            if pin is None:
                continue
            pin_type = pin.electrical_type.strip().lower()
            if pin_type in {"output", "power_out", "bidirectional"}:
                has_driver = True
            elif pin_type == "input":
                inputs.append(f"{ref}.{pin_num}")
        if inputs and not has_driver:
            collector.add(
                "SIG-010", CATEGORY_SIGNAL,
                "Signal net has no driver",
                f"Net {net} has input(s) {', '.join(inputs)} but no output driver.",
                MEDIUM, subject=net,
                related_pins=inputs,
                related_nets=[net],
                confidence=0.6,
                suggested_action="Confirm the signal source for this net.",
            )


def run_signal_review(ctx: CircuitContext, component_knowledge, collector) -> None:
    """Run all signal review checks."""
    knowledge_by_ref = {k.reference: k for k in component_knowledge}
    review_mcu_interface(ctx, knowledge_by_ref, collector)
    review_communication(ctx, knowledge_by_ref, collector)
    review_analog(ctx, knowledge_by_ref, collector)
    review_signal_paths(ctx, knowledge_by_ref, collector)
