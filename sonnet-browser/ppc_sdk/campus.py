"""Shared campus & wetland-buffer layout (6 input files) with IFC4 export.

Every field sits on one campus: one world origin, one wetland with its buffer,
one roster of MENTE members. Field B reads its wetland from here, and the
campus card in desktop/ppc/fields.html shows where A–D sit relative to each
other. ``export_ifc()`` writes the same layout as an IFC4 STEP file
(IfcSite, IfcBuilding per zone, IfcGeographicElement for the wetland and
buffer, IfcAnnotation for corridors and member spawn points).
"""

from __future__ import annotations

import json
import math
import uuid
from dataclasses import dataclass
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data" / "campus"
INPUT_FILES = ("1_site.json", "2_wetland.json", "3_zones.json", "4_members.json",
               "5_corridors.json", "6_ifc.json")


class CampusError(ValueError):
    pass


@dataclass(frozen=True)
class Campus:
    site: dict
    wetland: list[tuple[float, float]]
    buffer_m: float
    rules: dict
    zones: list[dict]
    members: list[dict]
    corridors: list[dict]
    ifc: dict

    @property
    def buffer_polygon(self) -> list[tuple[float, float]]:
        return offset_convex(self.wetland, self.buffer_m)

    def zone(self, field: str, kind: str = "") -> dict:
        for z in self.zones:
            if z["field"] == field and (not kind or z["kind"] == kind):
                return z
        raise KeyError(field)


# ── geometry ─────────────────────────────────────────────────────────────────

def _area2(poly) -> float:
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1]))


def offset_convex(poly: list, d: float) -> list[tuple[float, float]]:
    """Outward offset of a convex polygon by d (mitred corners)."""
    pts = [tuple(map(float, p)) for p in poly]
    if _area2(pts) < 0:
        pts.reverse()
    n, out = len(pts), []
    for i in range(n):
        p0, p1, p2 = pts[i - 1], pts[i], pts[(i + 1) % n]
        e1 = (p1[0] - p0[0], p1[1] - p0[1])
        e2 = (p2[0] - p1[0], p2[1] - p1[1])
        n1 = _unit((e1[1], -e1[0]))
        n2 = _unit((e2[1], -e2[0]))
        bis = _unit((n1[0] + n2[0], n1[1] + n2[1]))
        k = d / max(1e-9, bis[0] * n1[0] + bis[1] * n1[1])
        out.append((round(p1[0] + bis[0] * k, 6), round(p1[1] + bis[1] * k, 6)))
    return out


def _unit(v):
    m = math.hypot(*v)
    return (v[0] / m, v[1] / m)


def point_in_polygon(p, poly) -> bool:
    x, y, inside = p[0], p[1], False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def _seg_intersect(a, b, c, d) -> bool:
    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    o1, o2, o3, o4 = orient(a, b, c), orient(a, b, d), orient(c, d, a), orient(c, d, b)
    return o1 * o2 < 0 and o3 * o4 < 0


def path_hits_polygon(points, poly) -> bool:
    if any(point_in_polygon(p, poly) for p in points):
        return True
    edges = list(zip(poly, poly[1:] + poly[:1]))
    return any(_seg_intersect(a, b, c, d) for a, b in zip(points, points[1:]) for c, d in edges)


def rect_poly(r):
    x, y, w, d = r
    return [(x, y), (x + w, y), (x + w, y + d), (x, y + d)]


# ── loading + validation ─────────────────────────────────────────────────────

def load_campus(data_dir: Path = DATA_DIR) -> Campus:
    docs = {}
    for name in INPUT_FILES:
        path = Path(data_dir) / name
        try:
            docs[name] = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise CampusError(f"{name}: {exc}") from None
    w = docs["2_wetland.json"]
    return Campus(docs["1_site.json"], [tuple(p) for p in w["wetland"]], float(w["buffer_m"]), w["rules"],
                  docs["3_zones.json"]["zones"], docs["4_members.json"]["members"],
                  docs["5_corridors.json"]["corridors"], docs["6_ifc.json"])


def validate(c: Campus) -> list[str]:
    """Rule violations (empty list = layout OK)."""
    problems = []
    W, D = c.site["size_m"]
    buf = c.buffer_polygon
    for z in c.zones:
        poly = rect_poly(z["rect"])
        if any(not (0 <= x <= W and 0 <= y <= D) for x, y in poly):
            problems.append(f"zone {z['name']} leaves the campus")
        if z["kind"] == "building" and c.rules.get("no_buildings_in_buffer") and (
                path_hits_polygon(poly + poly[:1], buf) or any(point_in_polygon(p, poly) for p in buf)):
            problems.append(f"building {z['name']} enters the wetland buffer")
    buildings = [rect_poly(z["rect"]) for z in c.zones if z["kind"] == "building"]
    for m in c.members:
        p = tuple(m["spawn"])
        if not (0 <= p[0] <= W and 0 <= p[1] <= D):
            problems.append(f"member {m['id']} spawns off campus")
        if c.rules.get("no_spawn_in_buffer") and point_in_polygon(p, buf):
            problems.append(f"member {m['id']} spawns in the wetland buffer")
        if any(point_in_polygon(p, b) for b in buildings):
            problems.append(f"member {m['id']} spawns inside a building")
    for cor in c.corridors:
        if c.rules.get("corridors_may_not_cross_wetland") and path_hits_polygon(cor["points"], c.wetland):
            problems.append(f"corridor {cor['id']} crosses the wetland")
    return problems


def buffer_crossings(c: Campus) -> list[str]:
    return [cor["id"] for cor in c.corridors if path_hits_polygon(cor["points"], c.buffer_polygon)]


# ── IFC4 export ──────────────────────────────────────────────────────────────

_IFC64 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"


def ifc_guid(namespace: str, name: str) -> str:
    """Deterministic 22-character IFC GlobalId (uuid5 → IFC base64)."""
    n = uuid.uuid5(uuid.uuid5(uuid.NAMESPACE_URL, namespace), name).int
    chars = []
    for _ in range(22):
        chars.append(_IFC64[n % 64])
        n //= 64
    return "".join(reversed(chars))


def ifc_str(s: str) -> str:
    """STEP string literal; non-ASCII as \\X2\\ UTF-16 hex blocks."""
    out, wide = [], []

    def flush():
        if wide:
            out.append("\\X2\\" + "".join(f"{ord(ch):04X}" for ch in wide) + "\\X0\\")
            wide.clear()
    for ch in s:
        if 32 <= ord(ch) < 127:
            flush()
            out.append("''" if ch == "'" else ("\\\\" if ch == "\\" else ch))
        elif ord(ch) <= 0xFFFF:
            wide.append(ch)
    flush()
    return "'" + "".join(out) + "'"


def _f(v: float) -> str:
    s = repr(float(v))
    return s if "e" in s else s.rstrip("0") if not s.endswith(".0") else s[:-1]


class _Step:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def add(self, text: str) -> str:
        self.lines.append(text)
        return f"#{len(self.lines)}"

    def render(self) -> str:
        return "\n".join(f"#{i}={t};" for i, t in enumerate(self.lines, 1))


def export_ifc(c: Campus, timestamp: str = "2026-12-03T00:00:00") -> str:
    ns = c.ifc["guid_namespace"]
    g = lambda name: ifc_str(ifc_guid(ns, name))  # noqa: E731
    s = _Step()
    origin = s.add("IFCCARTESIANPOINT((0.,0.,0.))")
    wcs = s.add(f"IFCAXIS2PLACEMENT3D({origin},$,$)")
    ctx = s.add(f"IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-05,{wcs},$)")
    units = [s.add("IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.)"), s.add("IFCSIUNIT(*,.AREAUNIT.,$,.SQUARE_METRE.)"),
             s.add("IFCSIUNIT(*,.PLANEANGLEUNIT.,$,.RADIAN.)")]
    ua = s.add(f"IFCUNITASSIGNMENT(({','.join(units)}))")
    project = s.add(f"IFCPROJECT({g('project')},$,{ifc_str(c.ifc['project'])},$,$,$,$,({ctx}),{ua})")
    site_pl = s.add(f"IFCLOCALPLACEMENT($,{wcs})")

    def shape(ident: str, rtype: str, item: str) -> str:
        rep = s.add(f"IFCSHAPEREPRESENTATION({ctx},'{ident}','{rtype}',({item}))")
        return s.add(f"IFCPRODUCTDEFINITIONSHAPE($,$,({rep}))")

    def polyline(points, close: bool = False) -> str:
        pts = [tuple(p) for p in points] + ([tuple(points[0])] if close else [])
        ids = [s.add(f"IFCCARTESIANPOINT(({_f(x)},{_f(y)}))") for x, y in pts]
        return s.add(f"IFCPOLYLINE(({','.join(ids)}))")

    W, D = c.site["size_m"]
    site = s.add(f"IFCSITE({g('site')},$,{ifc_str(c.ifc['site'])},$,$,{site_pl},"
                 f"{shape('FootPrint', 'Curve2D', polyline(rect_poly([0, 0, W, D]), True))},$,.ELEMENT.,$,$,"
                 f"{_f(c.site['ref_elevation_m'])},$,$)")
    s.add(f"IFCRELAGGREGATES({g('rel-project-site')},$,$,$,{project},({site}))")

    buildings, contained = [], []
    for z in c.zones:
        if z["kind"] != "building":
            continue
        rep = shape("FootPrint", "Curve2D", polyline(rect_poly(z["rect"]), True))
        b = s.add(f"IFCBUILDING({g('zone-' + z['name'])},$,{ifc_str(z['name'])},"
                  f"{ifc_str('field ' + z['field'])},$,{site_pl},{rep},$,.ELEMENT.,$,$,$)")
        buildings.append(b)
    if buildings:
        s.add(f"IFCRELAGGREGATES({g('rel-site-buildings')},$,$,$,{site},({','.join(buildings)}))")

    ex = c.ifc["export"]
    if ex.get("wetland"):
        contained.append(s.add(
            f"IFCGEOGRAPHICELEMENT({g('wetland')},$,'Wetland',$,'WETLAND',{site_pl},"
            f"{shape('FootPrint', 'Curve2D', polyline(c.wetland, True))},$,.USERDEFINED.)"))
    if ex.get("buffer"):
        contained.append(s.add(
            f"IFCGEOGRAPHICELEMENT({g('wetland-buffer')},$,'Wetland buffer',"
            f"{ifc_str(f'{c.buffer_m:g} m')},'WETLAND_BUFFER',{site_pl},"
            f"{shape('FootPrint', 'Curve2D', polyline(c.buffer_polygon, True))},$,.USERDEFINED.)"))
    if ex.get("corridors"):
        for cor in c.corridors:
            contained.append(s.add(
                f"IFCANNOTATION({g('corridor-' + cor['id'])},$,{ifc_str(cor['id'])},"
                f"{ifc_str(cor['from'] + ' -> ' + cor['to'])},{ifc_str(cor['kind'].upper())},{site_pl},"
                f"{shape('Annotation', 'Curve2D', polyline(cor['points']))})"))
    if ex.get("members"):
        for m in c.members:
            pt = s.add(f"IFCCARTESIANPOINT(({_f(m['spawn'][0])},{_f(m['spawn'][1])},0.))")
            ann = s.add(f"IFCANNOTATION({g('member-' + m['id'])},$,{ifc_str(m['id'] + ' ' + m['slot'])},"
                        f"{ifc_str(m['faction'])},'MENTE_MEMBER_SPAWN',{site_pl},"
                        f"{shape('Annotation', 'Point', pt)})")
            contained.append(ann)
            props = [s.add(f"IFCPROPERTYSINGLEVALUE('Faction',$,IFCLABEL({ifc_str(m['faction'])}),$)"),
                     s.add(f"IFCPROPERTYSINGLEVALUE('HomeField',$,IFCLABEL({ifc_str(m['home_field'])}),$)"),
                     s.add(f"IFCPROPERTYSINGLEVALUE('Slot',$,IFCLABEL({ifc_str(m['slot'])}),$)")]
            pset = s.add(f"IFCPROPERTYSET({g('pset-' + m['id'])},$,'PPC_MenteMember',$,({','.join(props)}))")
            s.add(f"IFCRELDEFINESBYPROPERTIES({g('rel-pset-' + m['id'])},$,$,$,({ann}),{pset})")
    if contained:
        s.add(f"IFCRELCONTAINEDINSPATIALSTRUCTURE({g('rel-site-contained')},$,$,$,({','.join(contained)}),{site})")

    header = ("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('ViewDefinition [ReferenceView]'),'2;1');\n"
              f"FILE_NAME('campus.ifc','{timestamp}',(''),(''),'{c.ifc['application']}',"
              f"'{c.ifc['application']}','');\nFILE_SCHEMA(('{c.ifc['schema']}'));\nENDSEC;\nDATA;\n")
    return header + s.render() + "\nENDSEC;\nEND-ISO-10303-21;\n"
