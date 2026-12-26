"""Turn a trip name or tag into places on the map: 'BusanTokyo' -> Busan and Tokyo. Works offline."""
import re
import unicodedata

from . import load


def plain(x):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKD", x)).lower()


_known = {}


def known(root=load.ROOT):
    """Your own places come first, then regions and countries, then cities (largest first). One name can have several places."""
    if root not in _known:
        mine, rest = {}, {}
        own = root / "config" / "places.csv"
        for r in load.read_csv(own) if own.exists() else []:
            if r["name"] and r["latitude"] and r["longitude"]:
                mine.setdefault(plain(r["name"]), []).append(
                    {"n": r.get("shown_as") or r["name"], "lat": float(r["latitude"]), "lon": float(r["longitude"])})
        for name in ("regions.csv", "cities.csv"):
            for r in load.read_csv(root / "map" / name):
                rest.setdefault(plain(r["name"]), [{"n": r["name"], "lat": float(r["latitude"]), "lon": float(r["longitude"])}])
        _known[root] = mine, rest
    return _known[root]


def words(name):
    """'DongguanGuangzhou2025' -> ['Dongguan', 'Guangzhou']"""
    name = re.sub(r"20\d\d", " ", name)
    return re.findall(r"[A-Z]{2,}(?![a-z])|[^\W\d_][^\W\d_A-Z]*", name)


def find(name, root=load.ROOT):
    """Return (places, words not recognised). The longest match wins, so NewYork is one place."""
    mine, rest_of_world = known(root)
    w, own, places, rest, i = words(name), [], [], [], 0
    while i < len(w):
        for j in range(min(len(w), i + 4), i, -1):
            key = plain("".join(w[i:j]))
            hit = mine.get(key) or rest_of_world.get(key)
            if hit:
                (own if key in mine else places).extend(p for p in hit if p not in own + places)
                i = j
                break
        else:
            rest.append(w[i])
            i += 1
    return own or places, rest


def title(tag, root=load.ROOT):
    """'YixingShanghai2026' -> 'Yixing & Shanghai'. Anything not recognised keeps its own words."""
    places, rest = find(tag, root)
    if places and not rest and not any(plain(w) in known(root)[0] for w in words(tag)):
        return " & ".join(p["n"] for p in places)
    return " ".join(words(tag)) or tag
