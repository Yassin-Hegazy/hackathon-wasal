"""Street grades from the Copernicus GLO-30 surface model, for the wheelchair persona.

Copernicus GLO-30 is a surface model (it includes buildings and trees), 30 m posting. Around Narges the buildings
are low villas and blocks of flats smaller than ~90 m, so a 3 x 3 minimum filter (a ground proxy: streets and
gaps between buildings are the lowest cells) followed by a light Gaussian blur is used as the terrain. Each street
node gets the filtered height (bilinear); an edge's grade is |dz| over its length, never over less than
`min_grade_run` metres, because 30 m data cannot resolve a short ramp.

What it changes (only with Params.terrain=True; the default leaves every result as it was):
  * wheelchair walking time x (1 + grade_wheel_k * (grade - grade_ok)) above grade_ok (5 %, the usual walkway limit)
  * streets steeper than grade_block (10 %) are closed to the wheelchair persona (ramps max out at 8.33 %, and the
    extra margin absorbs DEM error)
New links built by fixes (crossings, connectors) are graded to standard: grade 0.
"""
from pathlib import Path

import numpy as np

DEM_FILE = Path("data/raw/dem/copernicus_glo30_narges.tif")
DEM_URL = ("/vsicurl/https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N30_00_E031_00_DEM/"
           "Copernicus_DSM_COG_10_N30_00_E031_00_DEM.tif")
DEM_WINDOW = (31.425, 29.995, 31.495, 30.055)      # W S E N, degrees


def fetch_dem(out_path) -> Path:
    """Cut the Narges window out of the public Copernicus GLO-30 tile (AWS open data, no account) into out_path."""
    import rasterio
    from rasterio.windows import from_bounds

    out_path = Path(out_path)
    if out_path.exists():
        return out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(DEM_URL) as src:
        win = from_bounds(*DEM_WINDOW, transform=src.transform).round_offsets().round_lengths()
        a = src.read(1, window=win)
        prof = src.profile | dict(driver="GTiff", width=a.shape[1], height=a.shape[0],
                                  transform=src.window_transform(win), tiled=False, compress="deflate")
        prof.pop("blockxsize", None); prof.pop("blockysize", None)
    with rasterio.open(out_path, "w", **prof) as dst:
        dst.write(a, 1)
    return out_path


def ground_heights(dem_path, xy_utm36: np.ndarray) -> np.ndarray:
    """Filtered DEM height (m) at each (easting, northing) in EPSG:32636."""
    import rasterio
    from pyproj import Transformer
    from scipy.ndimage import gaussian_filter, map_coordinates, minimum_filter

    with rasterio.open(dem_path) as src:
        a = src.read(1).astype(np.float64)
        inv = ~src.transform
        crs = src.crs.to_string()
    ground = gaussian_filter(minimum_filter(a, size=3, mode="nearest"), sigma=1.0, mode="nearest")
    lon, lat = Transformer.from_crs("EPSG:32636", crs, always_xy=True).transform(xy_utm36[:, 0], xy_utm36[:, 1])
    col, row = inv * (np.asarray(lon), np.asarray(lat))
    # pixel centres sit at +0.5
    return map_coordinates(ground, [np.asarray(row) - 0.5, np.asarray(col) - 0.5], order=1, mode="nearest")


def edge_grades(net, z: np.ndarray, min_run: float) -> np.ndarray:
    """|dz| / max(length, min_run) per edge of a Network."""
    return np.abs(z[net.u] - z[net.v]) / np.maximum(net.length, min_run)
