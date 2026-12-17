from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Discipline:
    name: str
    terms: tuple[str, ...]
    checklist: str


DISCIPLINES = (
    Discipline("Structural", ("beam", "column", "joist", "seismic", "diaphragm", "rebar", "bending", "shear wall", "load combination", "steel deck"),
               "Trace loads to supports. Check force and moment equilibrium, load combinations, strength and serviceability. Separate N from kN, and mm from m; record the sign convention."),
    Discipline("Civil", ("drainage", "geotech", "settlement", "footing", "runoff", "spillway", "grading", "compaction", "excavation", "site plan", "shoring", "foundation"),
               "Check elevations against a common datum, drainage continuity and slopes, soil bearing and settlement assumptions. Use consistent depths, areas, and flow units; distinguish total from effective stress."),
    Discipline("Electrical", ("circuit", "ampacity", "transformer", "voltage", "feeder", "solar", "energization", "panelboard", "cable", "division 26", "utility service"),
               "Check single-line topology, KCL/KVL, ampacity and derating, fault/protection coordination and voltage drop. Distinguish phase/line values, RMS/peak, W/VA, and AC/DC units."),
    Discipline("Mechanical", ("hvac", "duct", "thermal", "mep", "chilled water", "pump", "cooling", "pressure drop", "fire simulation", "fluid", "heat rejection", "stress", "thermo"),
               "Check mass and energy balances, clearance and clash geometry, operating conditions, and material allowables. Separate absolute/gauge pressures, mass/volume flow, and absolute/differential temperatures."),
)
GENERAL = Discipline("General", (), "Audit dimensions, assumptions, tolerances, residuals and output formats; do not assume code compliance.")


def route(instruction: str, inventory: str = "") -> Discipline:
    def matches(text, terms):
        text = re.sub(r"[_-]", " ", text.lower())
        return sum(bool(re.search(rf"\b{term}(?:s|es)?\b", text)) for term in terms)

    scores = [(4 * matches(instruction, d.terms) + matches(inventory, d.terms), d) for d in DISCIPLINES]
    best = max(score for score, _ in scores)
    winners = [d for score, d in scores if score == best]
    return winners[0] if best and len(winners) == 1 else GENERAL
