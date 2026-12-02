"""Made-up roads near Ålesund, laid out in metres east and north of a point."""

from __future__ import annotations

LAT0, LON0 = 62.47, 6.20  # a made-up straight road, west to east
_M_LAT = 111_320.0
_M_LON = 111_320.0 * 0.4632  # cos(62.47°)


def at(east_m: float, north_m: float) -> tuple[float, float]:
    return (LAT0 + north_m / _M_LAT, LON0 + east_m / _M_LON)


def road(*corners: tuple[float, float], step: float = 25.0) -> list[tuple[float, float]]:
    """A road through the given (east, north) corners, a point every `step` m."""
    out = []
    for (e0, n0), (e1, n1) in zip(corners, corners[1:], strict=False):
        n = max(1, int(((e1 - e0) ** 2 + (n1 - n0) ** 2) ** 0.5 // step))
        out += [at(e0 + (e1 - e0) * i / n, n0 + (n1 - n0) * i / n) for i in range(n)]
    return [*out, at(*corners[-1])]
