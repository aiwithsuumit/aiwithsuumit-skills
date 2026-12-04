import json, gzip, numpy as np
def rdp(pts, eps):
    if len(pts) < 4: return pts
    a, b = pts[0], pts[-1]; ab = b - a; n = np.hypot(*ab)
    d = np.abs(np.cross(ab, pts - a)) / n if n > 0 else np.hypot(*(pts - a).T)
    i = int(np.argmax(d))
    if d[i] > eps:
        return np.vstack([rdp(pts[:i + 1], eps)[:-1], rdp(pts[i:], eps)])
    return np.vstack([a, b])
def area(p): x, y = p[:, 0], p[:, 1]; return 0.5 * abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1)))
def polys(geom, eps, min_area):
    rings = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    out = []
    for poly in rings:
        p = np.array(poly[0], float)
        if area(p) < min_area: continue
        s = rdp(p, eps)
        if len(s) >= 4: out.append([int(round(v * 1000)) for v in s.ravel()])   # lon,lat * 1000, flat
    return out
C = json.load(open("ne_10m_countries.geojson"))
countries = {}
for f in C["features"]:
    pr = f["properties"]; key = pr["ADM0_A3"]
    ps = polys(f["geometry"], 0.008, 0.0004)
    if ps: countries[key] = {"name": pr["NAME"], "polys": ps, "lon": pr.get("LABEL_X"), "lat": pr.get("LABEL_Y")}
A = json.load(open("ne_10m_admin1.geojson"))
regions = {}
for f in A["features"]:
    pr = f["properties"]; key = f'{pr["adm0_a3"]}/{pr["name"]}'
    ps = polys(f["geometry"], 0.01, 0.0004)
    if not ps: continue
    if key in regions: regions[key]["polys"] += ps
    else: regions[key] = {"name": pr["name"], "polys": ps, "lon": pr.get("longitude"), "lat": pr.get("latitude")}
data = {"source": "Natural Earth 1:10m (public domain), simplified", "countries": countries, "regions": regions}
raw = json.dumps(data, separators=(",", ":")).encode()
gzip.open("mapdata.json.gz", "wb", 9).write(raw)
print(len(countries), "countries", len(regions), "regions", len(raw)//1024, "KB raw")
