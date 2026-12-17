import io
import math
import struct
import zipfile
import zlib

import pytest

from physeng_harness.budget import Budget, compact
from physeng_harness.routing import GENERAL, route
from physeng_harness.verifiers import (
    VerificationError, clearance, dimensions, inspect_file, relation, residual, symbolic,
)


def test_png_structure():
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(b"\x00\x00")) + chunk(b"IEND", b""))
    assert inspect_file("figure.png", png)["ok"]
    with pytest.raises(VerificationError, match="empty deliverable"):
        inspect_file("figure.png", b"")
    with pytest.raises(VerificationError, match="checksum"):
        inspect_file("figure.png", png[:29] + bytes([png[29] ^ 1]) + png[30:])


def test_zip_structure():
    def packed(has_file):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as doc:
            if has_file:
                doc.writestr("report.txt", "measured")
        return out.getvalue()

    content = packed(True)
    assert inspect_file("report.zip", content)["ok"]
    with pytest.raises(VerificationError, match="empty ZIP"):
        inspect_file("report.zip", packed(False))
    with pytest.raises(VerificationError, match="integrity check"):
        inspect_file("report.zip", content.replace(b"measured", b"tampered"))


@pytest.mark.parametrize(("instruction", "inventory", "expected"), [
    ("Check seismic beam load combinations", "cable.csv", "Structural"),
    ("Check outlet", "drainage/spillway.pdf", "Civil"),
    ("Check feeder ampacity and voltage", "beam.dxf", "Electrical"),
    ("", "cooling/pump.dxf", "Mechanical"),
    ("beam and pump", "", GENERAL.name),
    ("", "", GENERAL.name),
])
def test_route(instruction, inventory, expected):
    assert route(instruction, inventory).name == expected


def test_beam_equilibrium_and_symbolic_units():
    assert residual([[1, 1], [0, 6]], [8, 4], [12, 24])["ok"]
    assert not residual([[1, 1], [0, 6]], [7, 5], [12, 24])["ok"]
    assert symbolic("2*x + y - x", "x + y")["ok"]
    assert not symbolic("2*x", "x")["ok"]
    assert dimensions("kN / mm**2", "MPa")["ok"]
    assert not dimensions("N * m", "Pa")["ok"]
    with pytest.raises(VerificationError, match="sum"):
        dimensions("m + s", "m")
    with pytest.raises(VerificationError, match="unsupported"):
        symbolic("__import__('os')", "1")


def test_electrical_kcl_kvl():
    assert residual([[1, -1, -1]], [5, 2, 3], [0])["ok"]
    assert residual([[1, -1, -1]], [12, 7, 5], [0])["ok"]
    assert not residual([[1, -1, -1]], [12, 7, 4], [0])["ok"]
    assert dimensions("V / ohm", "A")["ok"]


def test_mechanical_stress_thermal_and_clearance():
    assert relation("stress", [8000, 0.004], 2e6)["ok"]
    assert relation("sensible_heat", [2, 4180, 5], 41800)["ok"]
    assert not relation("sensible_heat", [2, 4180, 5], 41.8)["ok"]
    assert clearance([[0, 0, 0], [1, 1, 1]], [[2, 0, 0], [3, 1, 1]], 1)["ok"]
    assert not clearance([[0, 0, 0], [2, 2, 2]], [[1, 1, 1], [3, 3, 3]], 0)["ok"]
    with pytest.raises(VerificationError):
        relation("stress", [1, 0], 0)


def test_civil_hydraulics_and_geotech():
    assert relation("continuity", [0.2, 3], 0.6)["ok"]
    assert relation("effective_stress", [250_000, 90_000], 160_000)["ok"]
    assert not relation("effective_stress", [250_000, 90_000], 340_000)["ok"]
    with pytest.raises(VerificationError):
        residual([[1]], [math.inf], [1])
    with pytest.raises(VerificationError):
        residual([], [], [])


IFC = b"""ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('ViewDefinition [CoordinationView]'),'2;1');
FILE_NAME('fixture.ifc','2025-01-01T00:00:00',('Author'),('Organization'),'Author','System','');
FILE_SCHEMA(('IFC4'));
ENDSEC;
DATA;
#1=IFCCARTESIANPOINT((0.,0.,0.));
ENDSEC;
END-ISO-10303-21;
"""
DXF = b"0\nSECTION\n2\nENTITIES\n0\nLINE\n10\n0\n20\n0\n30\n0\n11\n1\n21\n0\n31\n0\n0\nENDSEC\n0\nEOF\n"


@pytest.mark.parametrize(("name", "payload"), [
    ("out.csv", b"station,flow\n1,0.5\n"),
    ("out.json", b'{"stress": 3.0}'),
    ("out.ifc", IFC),
    ("out.dxf", DXF),
])
def test_deliverable(name, payload):
    assert inspect_file(name, payload)["ok"]


@pytest.mark.parametrize(("name", "payload"), [
    ("out.csv", b""),
    ("out.csv", b"station,flow\n1\n"),
    ("out.csv", b"station,flow\n1,1e999\n"),
    ("out.csv", b"station,flow\n1,Inf\n"),
    ("out.json", b'{"stress": NaN}'),
    ("out.json", b'{"stress": 1e999}'),
    ("out.json", b'{"stress": }'),
    ("out.ifc", IFC.replace(b"0.,0.,0.", b"0.,INF,0.")),
    ("out.ifc", IFC.replace(b"ENDSEC;", b"", 1)),
    ("out.dxf", DXF.replace(b"11\n1", b"11\nNaN")),
    ("out.dxf", DXF[:-2]),
    ("out.md", b"stress = -Infinity"),
])
def test_deliverable_rejects_damage(name, payload):
    with pytest.raises(ValueError):
        inspect_file(name, payload)


def test_compaction_and_budget():
    assert compact("") == ""
    assert compact("short") == "short"
    original = "begin\n" + "a" * 110 + "\nERROR: bad solver input\n" + "b" * 110 + "\nend"
    trimmed = compact(original, 120)
    assert trimmed.startswith("begin") and trimmed.endswith("end")
    assert "ERROR: bad solver input" in trimmed and len(trimmed) <= 120
    budget = Budget(max_steps=6, max_tokens=100, reserve_steps=2, reserve_tokens=20)
    assert not budget.finalizing(200)
    assert budget.record({"prompt_tokens": 60, "completion_tokens": 20,
                          "prompt_tokens_details": {"cached_tokens": 10}}) == (60, 20, 10)
    assert budget.finalizing(None) and not budget.stopped(None)
    assert budget.record({"prompt_tokens": -5, "completion_tokens": True}) == (0, 0, 0)
    assert budget.cache_tokens == 10
    assert budget.stopped(5)
