"""
build_zone_map.py -- approximate NYISO load-zone polygons (A-K) for the result maps.

NYISO does not publish a zone boundary file, so the zones are built by merging New York county outlines
(US Census 2010 cartographic boundary, 1:20m; data_raw/gis/ny_counties_census2010_20m.geojson) by the
county -> zone table below. Westchester is split between H (Millwood, north) and I (Dunwoodie, south) at
latitude WESTCHESTER_CUT. Real zone borders do not follow county lines everywhere (e.g. parts of
St. Lawrence, Oswego, Allegany), so the result is for display only, not for any calculation.

    python scripts/build_zone_map.py      # -> data_raw/gis/nyiso_zones_approx.geojson (+ county table csv)
"""
import json
import os

import pandas as pd
from shapely.geometry import box, mapping, shape
from shapely.ops import unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
GIS = os.path.join(HERE, "..", "data_raw", "gis")

COUNTY_ZONE = {
    "A": ["Chautauqua", "Cattaraugus", "Erie", "Niagara", "Orleans", "Genesee", "Wyoming"],
    "B": ["Monroe", "Livingston", "Allegany"],
    "C": ["Wayne", "Ontario", "Seneca", "Yates", "Steuben", "Schuyler", "Chemung", "Tompkins", "Cayuga", "Onondaga",
          "Oswego", "Cortland", "Tioga", "Broome", "Chenango"],
    "D": ["Clinton", "Franklin"],
    "E": ["St. Lawrence", "Jefferson", "Lewis", "Hamilton", "Herkimer", "Oneida", "Madison", "Otsego", "Delaware"],
    "F": ["Essex", "Warren", "Washington", "Saratoga", "Fulton", "Montgomery", "Schenectady", "Schoharie", "Albany",
          "Rensselaer", "Greene", "Columbia"],
    "G": ["Sullivan", "Ulster", "Dutchess", "Orange", "Putnam", "Rockland"],
    "H": ["Westchester (north)"],
    "I": ["Westchester (south)"],
    "J": ["New York", "Kings", "Queens", "Bronx", "Richmond"],
    "K": ["Nassau", "Suffolk"],
}
WESTCHESTER_CUT = 41.10   # deg N; north of it -> H, south -> I


def main():
    gj = json.load(open(os.path.join(GIS, "ny_counties_census2010_20m.geojson")))
    geo = {f["properties"]["NAME"]: shape(f["geometry"]).buffer(0) for f in gj["features"]}
    w = geo.pop("Westchester")
    geo["Westchester (north)"] = w.intersection(box(-75, WESTCHESTER_CUT, -72, 42))
    geo["Westchester (south)"] = w.intersection(box(-75, 40, -72, WESTCHESTER_CUT))
    used = [c for cs in COUNTY_ZONE.values() for c in cs]
    assert sorted(used) == sorted(geo), set(geo) ^ set(used)
    feats, rows = [], []
    for z, cs in COUNTY_ZONE.items():
        g = unary_union([geo[c].buffer(1e-4) for c in cs]).buffer(-1e-4)   # close slivers between counties
        feats.append(dict(type="Feature", properties=dict(zone=z, counties=", ".join(cs)), geometry=mapping(g)))
        rows += [dict(county=c, zone=z) for c in cs]
    out = os.path.join(GIS, "nyiso_zones_approx.geojson")
    with open(out, "w") as fh:
        json.dump(dict(type="FeatureCollection", features=feats), fh)
    pd.DataFrame(rows).to_csv(os.path.join(GIS, "nyiso_zones_approx_counties.csv"), index=False)
    print(out)


if __name__ == "__main__":
    main()
