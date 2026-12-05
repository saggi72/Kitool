"""M10 thermal calculation tests: formulas, units, NOT_VERIFIED behaviour."""
import pytest

from phase1.review import (
    junction_temperature,
    ldo_dissipation,
    mosfet_conduction_loss,
    resistor_power,
    voltage_power,
)


def test_resistor_power():
    calc = resistor_power(0.1, 100.0)
    assert calc.result == pytest.approx(1.0)
    assert calc.unit == "W"
    assert calc.status == "ESTIMATED"
    assert calc.formula == "P = I^2 * R"


def test_resistor_power_missing_input():
    calc = resistor_power(None, 100.0)
    assert calc.result is None
    assert calc.status == "NOT_VERIFIED"
    assert calc.assumptions


def test_voltage_power():
    calc = voltage_power(5.0, 0.2)
    assert calc.result == pytest.approx(1.0)


def test_mosfet_conduction_loss():
    calc = mosfet_conduction_loss(2.0, 0.05)
    assert calc.result == pytest.approx(0.2)
    assert calc.formula == "P = I^2 * RDS(on)"


def test_ldo_dissipation():
    calc = ldo_dissipation(12.0, 3.3, 0.5)
    assert calc.result == pytest.approx(4.35)
    assert calc.formula == "P = (VIN - VOUT) * IOUT"


def test_ldo_dissipation_rejects_vin_below_vout():
    calc = ldo_dissipation(3.0, 5.0, 0.5)
    assert calc.result is None
    assert calc.status == "NOT_VERIFIED"
    assert any("dropout" in a for a in calc.assumptions)


def test_junction_temperature():
    calc = junction_temperature(1.0, 50.0, ambient=25.0)
    assert calc.result == pytest.approx(75.0)
    assert calc.unit == "C"
    assert any("Ambient assumed" in a for a in calc.assumptions)


def test_junction_temperature_missing_rth():
    calc = junction_temperature(1.0, None)
    assert calc.result is None
    assert calc.status == "NOT_VERIFIED"


def test_calculations_record_assumptions():
    calc = junction_temperature(2.0, 40.0)
    assert calc.assumptions
    assert calc.to_dict()["assumptions"] == calc.assumptions


def test_calculation_serializes():
    calc = resistor_power(0.5, 10.0)
    data = calc.to_dict()
    assert data["formula"] == "P = I^2 * R"
    assert data["result"] == pytest.approx(2.5)
    assert data["status"] == "ESTIMATED"
