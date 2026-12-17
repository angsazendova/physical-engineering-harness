import ast
import csv
import io
import json
import math
from pathlib import PurePath
import re
import zipfile
import xml.etree.ElementTree as ET
import zlib

import numpy as np
from scipy.linalg import norm
import sympy as sp
from sympy.physics import units
from sympy.physics.units.systems.si import SI


class VerificationError(ValueError):
    pass


GENERATED_FILE_EXTENSIONS = frozenset({".xlsx", ".docx", ".pptx", ".pdf", ".png", ".zip", ".ifc", ".dxf"})


UNIT_NAMES = {
    "m": units.meter, "mm": units.millimeter, "s": units.second,
    "kg": units.kilogram, "N": units.newton, "kN": 1000 * units.newton,
    "Pa": units.pascal, "kPa": 1000 * units.pascal, "MPa": 10**6 * units.pascal,
    "J": units.joule, "W": units.watt, "K": units.kelvin, "V": units.volt,
    "A": units.ampere, "ohm": units.ohm,
}


def _expression(source, names, check_add=None):
    if len(source) > 250:
        raise VerificationError("expression too long")
    tree = ast.parse(source, mode="eval")
    if sum(1 for _ in ast.walk(tree)) > 45:
        raise VerificationError("expression too complex")

    def visit(node):
        if isinstance(node, ast.Name) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", node.id):
            if names is None:
                return sp.Symbol(node.id)
            if node.id in names:
                return names[node.id]
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            if not math.isfinite(node.value) or abs(node.value) > 10**15:
                raise VerificationError("out-of-range literal")
            return sp.Rational(str(node.value))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = visit(node.operand)
            return -value if isinstance(node.op, ast.USub) else value
        if isinstance(node, ast.BinOp):
            a, b = visit(node.left), visit(node.right)
            if isinstance(node.op, (ast.Add, ast.Sub)):
                if check_add:
                    check_add(a, b)
                return a + b if isinstance(node.op, ast.Add) else a - b
            if isinstance(node.op, ast.Mult):
                return a * b
            if isinstance(node.op, ast.Div):
                return a / b
            if isinstance(node.op, ast.Pow) and isinstance(node.right, ast.Constant) and b.is_Integer and 0 <= b <= 6:
                return a**b
        raise VerificationError("unsupported expression; use names, numbers and basic arithmetic")

    value = visit(tree.body)
    if value.has(sp.zoo, sp.nan, sp.oo, -sp.oo):
        raise VerificationError("non-finite symbolic expression")
    return value


def symbolic(lhs: str, rhs: str) -> dict:
    residual = sp.cancel(_expression(lhs, None) - _expression(rhs, None))
    return {"ok": residual == 0, "residual": str(residual)}


def _dimension(value):
    return SI.get_dimension_system().get_dimensional_dependencies(SI.get_dimensional_expr(value))


def _same_dimension(a, b):
    if _dimension(a) != _dimension(b):
        raise VerificationError("incompatible dimensions in sum")


def dimensions(lhs: str, rhs: str) -> dict:
    a = _expression(lhs, UNIT_NAMES, _same_dimension)
    b = _expression(rhs, UNIT_NAMES, _same_dimension)
    return {"ok": _dimension(a) == _dimension(b), "left": str(_dimension(a)), "right": str(_dimension(b))}


def _array(values, ndim):
    arr = np.asarray(values, dtype=float)
    if arr.ndim != ndim or not arr.size or arr.size > 10_000 or not np.isfinite(arr).all():
        raise VerificationError("expected finite nonempty array of the specified rank")
    return arr


def residual(matrix, values, target, atol=1e-8, rtol=1e-6) -> dict:
    """Check A·x=b, with each row expressed in one consistent unit."""
    a, x, b = _array(matrix, 2), _array(values, 1), _array(target, 1)
    if a.shape != (b.size, x.size) or not all(math.isfinite(t) and t >= 0 for t in (atol, rtol)):
        raise VerificationError("incompatible shapes or invalid tolerance")
    with np.errstate(over="ignore", invalid="ignore"):
        computed = a @ x
        scale = np.maximum(np.abs(a) @ np.abs(x), np.abs(b))
        delta = computed - b
        tolerance = atol + rtol * scale
    if not (np.isfinite(delta).all() and np.isfinite(tolerance).all()):
        raise VerificationError("arithmetic overflow")
    return {"ok": bool(np.all(np.abs(delta) <= tolerance)), "residual": delta.tolist(),
            "max_abs": float(norm(delta, ord=np.inf))}


def relation(kind: str, values, expected: float, atol=1e-8, rtol=1e-6) -> dict:
    """Compare a scalar result in coherent SI units against a candidate."""
    x = _array(values, 1).tolist()
    if kind == "stress" and len(x) == 2 and x[1] > 0:
        result = x[0] / x[1]  # N, m² -> Pa
    elif kind == "sensible_heat" and len(x) == 3 and x[0] >= 0 and x[1] > 0:
        result = x[0] * x[1] * x[2]  # kg/s, J/(kg K), delta K -> W
    elif kind == "continuity" and len(x) == 2 and x[0] > 0:
        result = x[0] * x[1]  # m², m/s -> m³/s
    elif kind == "effective_stress" and len(x) == 2:
        result = x[0] - x[1]  # total Pa, pore pressure Pa
    else:
        raise VerificationError("unknown relation or invalid input")
    check = residual([[1]], [result], [expected], atol, rtol)
    return {**check, "calculated": result}


def clearance(first, second, minimum: float) -> dict:
    """Check Euclidean separation between axis-aligned boxes in a common frame."""
    a, b = _array(first, 2), _array(second, 2)
    if a.shape != (2, 3) or b.shape != (2, 3) or (a[0] > a[1]).any() or (b[0] > b[1]).any():
        raise VerificationError("each box needs ordered XYZ minima and maxima")
    if not math.isfinite(minimum) or minimum < 0:
        raise VerificationError("invalid minimum clearance")
    with np.errstate(over="ignore"):
        separation = np.maximum(np.maximum(a[0] - b[1], b[0] - a[1]), 0)
    if not np.isfinite(separation).all():
        raise VerificationError("arithmetic overflow")
    distance = float(norm(separation))
    overlap = bool(np.all(a[1] > b[0]) and np.all(b[1] > a[0]))
    return {"ok": not overlap and distance >= minimum, "distance": distance, "overlap": overlap}


_NONFINITE = re.compile(r"(?<![\w])(?:nan|[+-]?inf(?:inity)?)(?![\w])", re.I)
_NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?", re.I)


def _finite_cell(cell: str):
    value = cell.strip()
    if _NONFINITE.fullmatch(value) or (_NUMBER.fullmatch(value) and not math.isfinite(float(value))):
        raise VerificationError("non-finite numeric value")


def _json_float(value):
    number = float(value)
    if not math.isfinite(number):
        raise VerificationError("non-finite JSON number")
    return number


def _forbidden_constant(value):
    raise VerificationError(f"non-finite JSON constant: {value}")


def _csv(text, delimiter):
    rows = csv.reader(io.StringIO(text), delimiter=delimiter, strict=True)
    width, count = 0, 0
    for row in rows:
        if not row:
            continue
        if not width:
            width = len(row)
        if len(row) != width:
            raise VerificationError("inconsistent table width")
        for cell in row:
            _finite_cell(cell)
        count += 1
    if not count:
        raise VerificationError("empty table")
    return {"rows": count, "columns": width}


def _ifc(text):
    structural = re.sub(r"'(?:''|[^'])*'|/\*.*?\*/", "''", text, flags=re.S)
    match = re.fullmatch(
        r"\s*ISO-10303-21;\s*HEADER;(.*?)ENDSEC;\s*DATA;(.*?)ENDSEC;\s*END-ISO-10303-21;\s*",
        structural, flags=re.S | re.I,
    )
    if not match or not re.search(r"\bFILE_SCHEMA\s*\(", match[1], re.I):
        raise VerificationError("invalid IFC STEP envelope or missing schema")
    entities = re.findall(r"#(\d+)\s*=\s*[A-Z][A-Z0-9_]*\s*\([^;]*\)\s*;", match[2], flags=re.I)
    if not entities or len(set(entities)) != len(entities):
        raise VerificationError("missing or duplicate IFC entity IDs")
    if re.sub(r"#\d+\s*=\s*[A-Z][A-Z0-9_]*\s*\([^;]*\)\s*;", "", match[2], flags=re.I).strip():
        raise VerificationError("invalid IFC entity record")
    if set(re.findall(r"#(\d+)", match[2])) - set(entities):
        raise VerificationError("unresolved IFC reference")
    if _NONFINITE.search(match[2]):
        raise VerificationError("non-finite IFC value")
    for token in re.findall(r"(?<![\w#])[-+]?(?:\d+(?:\.\d*)?|\.\d+)[Ee][-+]?\d+", match[2]):
        _finite_cell(token)
    try:
        import ifcopenshell
    except ImportError:
        return {"parser": "STEP structure", "entities": len(entities)}
    model = ifcopenshell.file.from_string(text)
    if sum(1 for _ in model) != len(entities):
        raise VerificationError("IFC parser lost entity records")
    return {"parser": "ifcopenshell", "entities": len(entities), "schema": model.schema}


def _dxf(text):
    lines = text.splitlines()
    if len(lines) % 2:
        raise VerificationError("DXF has an incomplete group pair")
    pairs = [(int(k.strip()), v.strip()) for k, v in zip(lines[::2], lines[1::2])]
    if pairs[-1:] != [(0, "EOF")] or not pairs or pairs[0] != (0, "SECTION"):
        raise VerificationError("invalid DXF envelope")
    section = False
    for code, value in pairs[:-1]:
        if (code, value) == (0, "SECTION"):
            if section:
                raise VerificationError("nested DXF section")
            section = True
        elif (code, value) == (0, "ENDSEC"):
            if not section:
                raise VerificationError("unmatched DXF section")
            section = False
        elif not section:
            raise VerificationError("DXF data outside a section")
        if 10 <= code <= 59 or 110 <= code <= 149 or 210 <= code <= 239 or 460 <= code <= 469 or 1010 <= code <= 1059:
            _finite_cell(value)
            if not _NUMBER.fullmatch(value):
                raise VerificationError("invalid DXF coordinate")
    if section:
        raise VerificationError("unclosed DXF section")
    try:
        import ezdxf
    except ImportError:
        return {"parser": "DXF group structure", "groups": len(pairs)}
    doc = ezdxf.read(io.StringIO(text))
    if doc.audit().has_errors:
        raise VerificationError("DXF audit found errors")
    return {"parser": "ezdxf", "entities": len(doc.modelspace())}


def _office(content, root):
    with zipfile.ZipFile(io.BytesIO(content)) as doc:
        entries = [e for e in doc.infolist() if e.filename.endswith((".xml", ".rels"))]
        if sum(e.file_size for e in entries) > 40_000_000:
            raise VerificationError("office XML exceeds inspection bound")
        if root not in doc.namelist() or "[Content_Types].xml" not in doc.namelist():
            raise VerificationError("incomplete Office archive")
        for entry in entries:
            xml = doc.read(entry)
            if re.search(rb"<!\s*(?:DOCTYPE|ENTITY)", xml, re.I):
                raise VerificationError("unexpected XML entity definition")
            tree = ET.fromstring(xml)
            if entry.filename.startswith("xl/worksheets/"):
                for cell in tree.findall(".//{*}c"):
                    if cell.get("t") == "e":
                        raise VerificationError("spreadsheet contains an error cell")
                    if cell.get("t", "n") == "n":
                        _finite_cell(cell.findtext("{*}v", ""))


def _png(content):
    if not content.startswith(b"\x89PNG\r\n\x1a\n"):
        raise VerificationError("invalid PNG signature")
    cursor = 8
    seen_image = False
    while cursor + 12 <= len(content):
        size = int.from_bytes(content[cursor:cursor + 4], "big")
        end = cursor + size + 12
        if end > len(content):
            raise VerificationError("truncated PNG chunk")
        chunk = content[cursor + 4:end - 4]
        kind = chunk[:4]
        if cursor == 8 and (kind != b"IHDR" or size != 13 or not all(
            int.from_bytes(chunk[i:i + 4], "big") for i in (4, 8)
        )):
            raise VerificationError("invalid PNG image header")
        if zlib.crc32(chunk) != int.from_bytes(content[end - 4:end], "big"):
            raise VerificationError("PNG chunk checksum mismatch")
        if kind == b"IDAT":
            seen_image |= size > 0
        if kind == b"IEND":
            if size == 0 and seen_image and end == len(content):
                return
            break
        cursor = end
    raise VerificationError("incomplete PNG image")


def _archive(content):
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        files = [entry for entry in archive.infolist() if not entry.is_dir()]
        if not files:
            raise VerificationError("empty ZIP archive")
        if sum(entry.file_size for entry in files) > 256 * 1024 * 1024:
            raise VerificationError("ZIP contents exceed inspection bound")
        if archive.testzip() is not None:
            raise VerificationError("ZIP member failed integrity check")


def inspect_file(path: str, content: bytes) -> dict:
    if not content or not content.strip():
        raise VerificationError("empty deliverable")
    ext = PurePath(path).suffix.lower()
    if ext in {".xlsx", ".docx", ".pptx"}:
        _office(content, {".xlsx": "xl/workbook.xml", ".docx": "word/document.xml", ".pptx": "ppt/presentation.xml"}[ext])
        return {"ok": True, "parser": "Office ZIP/XML"}
    if ext == ".pdf":
        if not content.startswith(b"%PDF-") or not content.rstrip().endswith(b"%%EOF"):
            raise VerificationError("invalid PDF envelope")
        return {"ok": True, "parser": "PDF envelope only"}
    if ext == ".png":
        _png(content)
        return {"ok": True, "parser": "PNG structure and checksums"}
    if ext == ".zip":
        _archive(content)
        return {"ok": True, "parser": "ZIP archive"}
    text = content.decode("utf-8-sig")
    details = {"parser": "UTF-8 text"}
    if ext == ".json":
        value = json.loads(text, parse_constant=_forbidden_constant, parse_float=_json_float)
        pending = [value]
        while pending:
            item = pending.pop()
            if isinstance(item, str):
                _finite_cell(item)
            elif isinstance(item, list):
                pending.extend(item)
            elif isinstance(item, dict):
                pending.extend(item.values())
        details = {"parser": "JSON"}
    elif ext in {".csv", ".tsv"}:
        details = {"parser": "delimited table", **_csv(text, "\t" if ext == ".tsv" else ",")}
    elif ext == ".ifc":
        details = _ifc(text)
    elif ext == ".dxf":
        details = _dxf(text)
    elif ext == ".py":
        ast.parse(text)
    elif _NONFINITE.search(text):
        raise VerificationError("non-finite value in text")
    return {"ok": True, **details}


CHECKS = {
    "symbolic": symbolic, "dimensions": dimensions, "residual": residual,
    "relation": relation, "clearance": clearance,
}
