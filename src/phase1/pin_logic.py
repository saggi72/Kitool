from pathlib import Path
import yaml

class PinLogicError(ValueError):
    pass

def load_pin_logic(path: Path | None) -> dict:
    if path is None:
        return {"schema_version": 1, "components": {}}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception as exc:
        raise PinLogicError(f"Cannot read Pin Logic YAML: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        raise PinLogicError("Pin Logic must be a mapping with schema_version: 1.")
    components = data.get("components", {})
    if not isinstance(components, dict):
        raise PinLogicError("'components' must be a mapping.")
    return data

def apply_pin_logic(components, pin_logic: dict) -> list[dict]:
    mismatches = []
    logic_components = pin_logic.get("components", {})
    by_ref = {c.reference: c for c in components}
    for ref, spec in logic_components.items():
        if ref not in by_ref:
            mismatches.append({"type": "UNKNOWN_COMPONENT", "reference": ref})
            continue
        if not isinstance(spec, dict):
            mismatches.append({"type": "INVALID_COMPONENT_SPEC", "reference": ref})
            continue
        comp = by_ref[ref]
        comp.fields["pin_logic_description"] = str(spec.get("description", ""))
        if spec.get("block_hint"):
            comp.fields["block_hint"] = str(spec["block_hint"])
        pin_specs = spec.get("pins", {}) or {}
        actual = {p.number: p for p in comp.pins}
        for pin_num, pin_spec in pin_specs.items():
            pin_num = str(pin_num)
            if pin_num not in actual:
                mismatches.append({
                    "type": "UNKNOWN_PIN", "reference": ref, "pin": pin_num
                })
            elif isinstance(pin_spec, dict):
                actual[pin_num].logic = pin_spec
    return mismatches
