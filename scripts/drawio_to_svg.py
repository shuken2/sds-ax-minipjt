"""docs/architecture.drawio 를 단순한 SVG 로 그린다 (draw.io 없이 배치를 확인하고 README 에 넣기 위한 용도)."""
import html
import re
import sys
import xml.etree.ElementTree as ET

src, dst = sys.argv[1], sys.argv[2]
root = ET.parse(src).getroot().find(".//root")
cells = {c.get("id"): c for c in root.findall("mxCell")}


def style_of(c):
    out = {}
    for part in (c.get("style") or "").split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k] = v
        elif part:
            out[part] = "1"
    return out


def geom(c):
    g = c.find("mxGeometry")
    x, y, w, h = (float(g.get(k, 0)) for k in ("x", "y", "width", "height"))
    p = cells.get(c.get("parent"))
    if p is not None and p.get("vertex") == "1":
        px, py, _, _ = geom(p)
        x, y = x + px, y + py
    return x, y, w, h


def lines_of(value):
    parts = re.split(r"<br\s*/?>", html.unescape(value or ""))
    return [(re.sub(r"<[^>]+>", "", p), "<b>" in p) for p in parts]


def text(cx, cy, value, size, anchor="middle", bold_all=False):
    ls = lines_of(value)
    lh = size * 1.35
    y0 = cy - lh * (len(ls) - 1) / 2 + size * 0.35
    out = []
    for i, (t, b) in enumerate(ls):
        w = ' font-weight="700"' if (b or bold_all) else ""
        out.append(f'<text x="{cx:.0f}" y="{y0 + i * lh:.0f}" font-size="{size}" text-anchor="{anchor}"{w}>{html.escape(t)}</text>')
    return "".join(out)


svg, edges_svg, labels_svg = [], [], []
for c in cells.values():
    if c.get("vertex") != "1":
        continue
    s = style_of(c)
    x, y, w, h = geom(c)
    fill, stroke = s.get("fillColor", "#ffffff"), s.get("strokeColor", "#333333")
    size = int(s.get("fontSize", 12))
    dash = ' stroke-dasharray="5 4"' if s.get("dashed") == "1" else ""
    v = c.get("value", "")
    if "text" in s:
        svg.append(text(x, y + h / 2, v, size, "start", s.get("fontStyle") == "1"))
    elif s.get("shape") == "umlActor":
        cx = x + w / 2
        svg.append(f'<g stroke="#333" fill="none" stroke-width="1.5"><circle cx="{cx}" cy="{y + 9}" r="9" fill="#fff"/>'
                   f'<path d="M{cx} {y + 18}V{y + 44}M{x} {y + 28}H{x + w}M{cx} {y + 44}L{x + 4} {y + h}M{cx} {y + 44}L{x + w - 4} {y + h}"/></g>')
        svg.append(text(cx, y + h + 14, v, size))
    elif "swimlane" in s:
        st = float(s.get("startSize", 26))
        svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="#fffdf5" stroke="{stroke}" stroke-width="1.5"/>')
        svg.append(f'<path d="M{x} {y + st}H{x + w}V{y + 8}a8 8 0 0 0 -8 -8H{x + 8}a8 8 0 0 0 -8 8Z" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>')
        svg.append(text(x + w / 2, y + st / 2, v, size, bold_all=True))
    else:
        shape = s.get("shape", "")
        if shape == "cloud":
            svg.append(f'<ellipse cx="{x + w / 2}" cy="{y + h / 2}" rx="{w / 2}" ry="{h / 2}" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>')
        elif shape == "cylinder3":
            r = 9
            svg.append(f'<path d="M{x} {y + r}V{y + h - r}a{w / 2} {r} 0 0 0 {w} 0V{y + r}" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>'
                       f'<ellipse cx="{x + w / 2}" cy="{y + r}" rx="{w / 2}" ry="{r}" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>')
        else:
            rx = 8 if s.get("rounded") == "1" else 0
            svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="1.5"{dash}/>')
        if s.get("align") == "left":
            svg.append(text(x + 12, y + h / 2, v, size, "start"))
        else:
            svg.append(text(x + w / 2, y + h / 2 + (6 if shape == "cylinder3" else 0), v, size))


def border(box, toward):
    """상자 중심에서 toward 쪽으로 나가는 선이 테두리와 만나는 점."""
    x, y, w, h = box
    cx, cy = x + w / 2, y + h / 2
    dx, dy = toward[0] - cx, toward[1] - cy
    if not dx and not dy:
        return cx, cy
    t = min((w / 2) / abs(dx) if dx else 1e9, (h / 2) / abs(dy) if dy else 1e9)
    return cx + dx * t, cy + dy * t


for c in cells.values():
    if c.get("edge") != "1":
        continue
    s = style_of(c)
    sb, tb = geom(cells[c.get("source")]), geom(cells[c.get("target")])
    way = [(float(p.get("x")), float(p.get("y"))) for p in c.findall(".//Array/mxPoint")]
    center = lambda b: (b[0] + b[2] / 2, b[1] + b[3] / 2)
    if "exitX" in s:
        p0 = (sb[0] + sb[2] * float(s["exitX"]), sb[1] + sb[3] * float(s["exitY"]))
    else:
        p0 = border(sb, way[0] if way else center(tb))
    if "entryX" in s:
        p1 = (tb[0] + tb[2] * float(s["entryX"]), tb[1] + tb[3] * float(s["entryY"]))
    else:
        p1 = border(tb, way[-1] if way else center(sb))
    pts = [p0, *way, p1]
    if s.get("edgeStyle") == "orthogonalEdgeStyle":
        fixed = [pts[0]]
        for a, b in zip(pts, pts[1:]):
            if abs(a[0] - b[0]) > 1 and abs(a[1] - b[1]) > 1:   # 꺾임 추가: 세로-가로-세로
                if len(pts) == 2:
                    my = (a[1] + b[1]) / 2
                    fixed += [(a[0], my), (b[0], my)]
                else:
                    fixed.append((b[0], a[1]) if b is pts[-1] else (a[0], b[1]))
            fixed.append(b)
        pts = fixed
    d = "M" + " L".join(f"{px:.0f} {py:.0f}" for px, py in pts)
    dash = ' stroke-dasharray="5 4"' if s.get("dashed") == "1" else ""
    start = ' marker-start="url(#as)"' if s.get("startArrow") == "classic" else ""
    edges_svg.append(f'<path d="{d}" fill="none" stroke="#444" stroke-width="1.4"{dash} marker-end="url(#ae)"{start}/>')
    if c.get("value"):
        # 가장 긴 구간의 가운데에 라벨을 둔다
        a, b = max(zip(pts, pts[1:]), key=lambda ab: abs(ab[0][0] - ab[1][0]) + abs(ab[0][1] - ab[1][1]))
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        ls = lines_of(c.get("value"))
        size = int(s.get("fontSize", 11))
        bw = max(len(t) for t, _ in ls) * size * 0.72 + 8
        bh = len(ls) * size * 1.35 + 4
        labels_svg.append(f'<rect x="{mx - bw / 2:.0f}" y="{my - bh / 2:.0f}" width="{bw:.0f}" height="{bh:.0f}" fill="#fff" opacity="0.92"/>')
        labels_svg.append(text(mx, my, c.get("value"), size))

W, H = 1340, 820
open(dst, "w", encoding="utf-8", newline="\n").write(
    f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
    'font-family="Segoe UI, Malgun Gothic, Apple SD Gothic Neo, sans-serif" fill="#1c2330">\n'
    '<defs><marker id="ae" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto">'
    '<path d="M0 0L10 5L0 10Z" fill="#444"/></marker>'
    '<marker id="as" viewBox="0 0 10 10" refX="1" refY="5" markerWidth="8" markerHeight="8" orient="auto">'
    '<path d="M10 0L0 5L10 10Z" fill="#444"/></marker></defs>\n'
    f'<rect width="{W}" height="{H}" fill="#ffffff"/>\n'
    + "\n".join(svg) + "\n" + "\n".join(edges_svg) + "\n" + "\n".join(labels_svg) + "\n</svg>\n")
print("wrote", dst)
