"""Real terrain for the market map, from NOAA NCEI ETOPO 2022 (60 arc-second, free to use and redistribute).

Source file (git-ignored): data/external/etopo2022/etopo2022_60s_n54-72_e10-33.nc, from
https://oceanwatch.pifsc.noaa.gov/erddap/griddap/ETOPO_2022_v1_60s.nc?z[(54):1:(72)][(10):1:(33)]

Elevation and coastlines are measured. Land borders between bidding zones follow the hand-simplified rings in
apps/web/src/market/geo.ts, so those stay approximate.

    uv run python tools/terrain/build_market_terrain.py
Writes apps/web/public/terrain/market.bin (int16 metres, then uint8 zone, row-major from the north-west) and
apps/web/src/market/terrain.json (grid description and smoothed zone outlines).
"""

import json
import re
from pathlib import Path

import numpy as np
from scipy.io import netcdf_file
from scipy.ndimage import gaussian_filter, label

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "data/external/etopo2022/etopo2022_60s_n54-72_e10-33.nc"
IDS = ["FI", "SE1", "SE2", "SE3", "SE4", "NO4", "EE"]  # zone code = index + 1; 0 = sea, 8 = other land
OTHER = 8
KX = np.cos(np.radians(64))  # the map's projection: equirectangular, scaled at 64 N
REACH = (
    1.15  # degrees of latitude: how far a zone may claim land its simplified ring misses (coasts, islands)
)
# land that must never be claimed by a zone: (lon, lat) polygons for Russia, Latvia/Russia, Denmark and south Norway
KEEP_OUT = [
    [
        (27.9, 60.55),
        (29.6, 61.5),
        (31.6, 62.9),
        (30.1, 64.0),
        (30.2, 65.8),
        (29.4, 66.9),
        (30.0, 67.7),
        (28.8, 68.9),
        (28.95, 69.05),
        (30.9, 69.75),
        (31.0, 70.3),
        (33, 70.3),
        (33, 59.7),
        (28.1, 59.7),
    ],
    [
        (28.1, 59.6),
        (27.45, 58.9),
        (27.6, 57.85),
        (25.9, 57.5),
        (24.35, 57.85),
        (21.0, 57.75),
        (18.8, 54),
        (33, 54),
        (33, 59.8),
        (28.1, 59.8),
    ],
    [(9, 58.0), (11.0, 57.8), (12.55, 56.3), (12.7, 55.7), (12.7, 54), (9, 54)],
    [(12.6, 54), (12.6, 55.25), (16.5, 55.3), (19, 54)],
    [
        (9, 58.2),
        (11.1, 58.95),
        (11.5, 59.3),
        (11.8, 60.0),
        (12.2, 61.0),
        (12.75, 62.2),
        (12.2, 63.9),
        (13.5, 65.2),
        (9, 65.2),
    ],
]


def inside(poly, x, y):
    out = np.zeros(x.shape, bool)
    for (xa, ya), (xb, yb) in zip(poly, poly[1:] + poly[:1], strict=True):
        if ya != yb:
            out ^= ((ya > y) != (yb > y)) & (x < (xb - xa) * (y - ya) / (yb - ya) + xa)
    return out


def distance(poly, x, y):
    d = np.full(x.shape, np.inf)
    for (xa, ya), (xb, yb) in zip(poly, poly[1:] + poly[:1], strict=True):
        ax, bx, px = xa * KX, xb * KX, x * KX
        t = np.clip(((px - ax) * (bx - ax) + (y - ya) * (yb - ya)) / ((bx - ax) ** 2 + (yb - ya) ** 2), 0, 1)
        d = np.minimum(d, np.hypot(px - ax - t * (bx - ax), y - ya - t * (yb - ya)))
    return d


def contours(f, level):
    """Marching squares with linear interpolation, joined into polylines of (col, row)."""
    seg = {}
    b = f >= level
    cells = b[:-1, :-1] * 1 + b[:-1, 1:] * 2 + b[1:, 1:] * 4 + b[1:, :-1] * 8
    for r, c in zip(*np.nonzero((cells > 0) & (cells < 15)), strict=True):
        edge = {
            "t": ((r, c), (r, c + 1)),
            "r": ((r, c + 1), (r + 1, c + 1)),
            "b": ((r + 1, c), (r + 1, c + 1)),
            "l": ((r, c), (r + 1, c)),
        }
        hit = [e for e in edge.values() if b[e[0]] != b[e[1]]]
        for p, q in [hit] if len(hit) == 2 else [hit[:2], hit[2:]]:
            seg.setdefault(p, []).append(q)
            seg.setdefault(q, []).append(p)

    def at(e):
        (r0, c0), (r1, c1) = e
        t = (level - f[r0, c0]) / (f[r1, c1] - f[r0, c0])
        return c0 + t * (c1 - c0), r0 + t * (r1 - r0)

    lines, seen = [], set()
    for s in seg:
        if s in seen:
            continue
        line, cur = [s], s
        seen.add(s)
        while nxt := next((n for n in seg[cur] if n not in seen), None):
            seen.add(nxt)
            line.append(nxt)
            cur = nxt
        lines.append([at(e) for e in line])
    return lines


def simplify(pts, tol):
    p = np.array(pts)
    if len(p) < 3:
        return p
    keep, stack = {0, len(p) - 1}, [(0, len(p) - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        d, v = p[b] - p[a], p[a + 1 : b] - p[a]
        n = np.hypot(*d)
        dist = np.abs(d[0] * v[:, 1] - d[1] * v[:, 0]) / n if n > 1e-9 else np.hypot(v[:, 0], v[:, 1])
        k = int(dist.argmax())
        if dist[k] > tol:
            keep.add(a + 1 + k)
            stack += [(a, a + 1 + k), (a + 1 + k, b)]
    return p[sorted(keep)]


def main():
    with netcdf_file(SRC, "r", mmap=False) as nc:
        lat, lon = nc.variables["latitude"][:].astype(float), nc.variables["longitude"][:].astype(float)
        z = nc.variables["z"][:].astype(np.float32)
    z, lat = z[::-1], lat[::-1]  # north first
    X, Y = np.meshgrid(lon, lat)

    geo = (ROOT / "apps/web/src/market/geo.ts").read_text(encoding="utf8")
    rings = {}
    for i in IDS:
        body = re.search(rf"\n  {i}: \{{.*?ring: (\[\[.*?\]\])", geo, re.S).group(1)
        rings[i] = [tuple(map(float, m)) for m in re.findall(r"\[([\d.]+), ([\d.]+)\]", body)]

    land = z > 0
    blobs, _ = label(land)
    land &= np.bincount(blobs.ravel())[blobs] >= 40  # drop skerries too small to draw
    blocked = np.any([inside(p, X, Y) for p in KEEP_OUT], axis=0)
    d = np.stack([np.where(inside(rings[i], X, Y), 0, distance(rings[i], X, Y)) for i in IDS])
    zone = np.where(d.min(0) <= np.where(blocked, 0, REACH), d.argmin(0) + 1, OTHER)
    zone[inside([(19.3, 59.7), (21.2, 59.7), (21.2, 60.6), (19.3, 60.6)], X, Y)] = (
        1  # Aland belongs to Finland
    )
    zone = np.where(land, zone, 0).astype(np.uint8)

    # a border strip can leave specks of one zone inside another: hand them to "other land"
    for k in range(1, 8):
        lb, _ = label(zone == k)
        size = np.bincount(lb.ravel())
        zone[(lb > 0) & (size[lb] < 60)] = OTHER

    outlines = {}
    for k, i in enumerate(IDS, 1):
        f = np.pad(gaussian_filter((zone == k).astype(float), 1.3), 1)
        lines = [c for c in contours(f, 0.5) if len(c) > 45]
        lines.sort(key=len, reverse=True)
        outlines[i] = [
            [
                [
                    round(float(np.interp(c - 1, range(len(lon)), lon)), 3),
                    round(float(np.interp(r - 1, range(len(lat)), -lat) * -1), 3),
                ]
                for c, r in simplify(c, 0.7)
            ]
            for c in lines
        ]

    # web grid: 3' of latitude by 6' of longitude, about 5.5 km either way
    sm = gaussian_filter(np.where(z > 0, z, 0), (1.0, 2.0))
    rows, cols = np.arange(1, z.shape[0], 3), np.arange(2, z.shape[1], 6)
    grid = np.clip(np.rint(sm[np.ix_(rows, cols)]), 0, 3000).astype("<i2")
    (ROOT / "apps/web/public/terrain/market.bin").write_bytes(
        grid.tobytes() + zone[np.ix_(rows, cols)].tobytes()
    )
    meta = {
        "source": "NOAA NCEI ETOPO 2022, 60 arc-second",
        "zones": IDS,
        "other": OTHER,
        "rows": len(rows),
        "cols": len(cols),
        "lat0": round(float(lat[rows[0]]), 5),
        "dlat": round(float(lat[rows[1]] - lat[rows[0]]), 6),
        "lon0": round(float(lon[cols[0]]), 5),
        "dlon": round(float(lon[cols[1]] - lon[cols[0]]), 6),
        "outlines": outlines,
    }
    (ROOT / "apps/web/src/market/terrain.json").write_text(
        json.dumps(meta, separators=(",", ":")) + "\n", encoding="utf8", newline="\n"
    )
    print(
        {
            i: (int((zone == k).sum()), len(outlines[i]), sum(map(len, outlines[i])), int(z[zone == k].max()))
            for k, i in enumerate(IDS, 1)
        },
        grid.shape,
    )


if __name__ == "__main__":
    main()
