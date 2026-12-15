#!/usr/bin/env python3
"""Check a rendered image of scenes/01_rgb_triangle.scene against properties that
follow from the geometry alone, without trusting any renderer.

  1. background: every pixel outside the triangle's bounding box is the clear colour
  2. r + g + b = 255 (+/- tol) for every drawn pixel  (weights sum to 1, corners are pure R, G, B)
  3. blue depends only on the row: b = 255 * (217 - j) / 195  (+/- tol)
     (red and green vertices share row 217, blue vertex is on row 22)
  4. drawn pixel count is within 1% of the triangle area (24862.5 px^2)
  5. pixels just inside each corner are close to that corner's pure colour

usage: python3 tools/check_01_rgb.py image.ppm [--tol 2]
Exit code 0 if every check passes, 1 otherwise.
"""

import argparse
import sys

from scenelib import read_ppm

CLEAR = (40, 40, 40)
BBOX = (32, 22, 287, 217)          # pixel bounding box of the vertices (x0, y0, x1, y1)
AREA = 24862.5
CORNERS = {                         # a pixel a few steps inside each corner -> dominant channel
    "red   (near 32,217)": ((36, 214), 0),
    "green (near 287,217)": ((283, 214), 1),
    "blue  (near 157,22)": ((157, 27), 2),
}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image")
    ap.add_argument("--tol", type=int, default=2, help="allowed rounding error per check (default 2)")
    args = ap.parse_args()
    w, h, px = read_ppm(args.image)
    ok = True

    def report(name, failures, detail=""):
        nonlocal ok
        if failures:
            ok = False
            print(f"FAIL  {name}: {len(failures)} pixel(s), e.g. {failures[:3]} {detail}")
        else:
            print(f"pass  {name} {detail}")

    if (w, h) != (320, 240):
        print(f"FAIL  image is {w}x{h}, expected 320x240")
        return 1

    x0, y0, x1, y1 = BBOX
    outside = [(x, y, px[y * w + x]) for y in range(h) for x in range(w)
               if not (x0 <= x <= x1 and y0 <= y <= y1) and px[y * w + x] != CLEAR]
    report("1 background outside bounding box", outside)

    drawn = [(x, y, px[y * w + x]) for y in range(h) for x in range(w) if px[y * w + x] != CLEAR]
    bad_sum = [(x, y, p) for x, y, p in drawn if abs(sum(p) - 255) > args.tol]
    report("2 r+g+b = 255", bad_sum, f"(over {len(drawn)} drawn pixels)")

    bad_b = [(x, y, p) for x, y, p in drawn if abs(p[2] - 255 * (217 - y) / 195) > args.tol]
    report("3 blue = 255*(217-row)/195", bad_b)

    n = len(drawn)
    rel = abs(n - AREA) / AREA
    if rel > 0.01:
        ok = False
        print(f"FAIL  4 pixel count {n}, area {AREA} ({100 * rel:.2f}% off)")
    else:
        print(f"pass  4 pixel count {n} vs area {AREA} ({100 * rel:.2f}% off)")

    for name, ((x, y), ch) in CORNERS.items():
        p = px[y * w + x]
        if p == CLEAR or p[ch] < 200:
            ok = False
            print(f"FAIL  5 corner {name}: pixel ({x},{y}) is {p}")
        else:
            print(f"pass  5 corner {name}: pixel ({x},{y}) is {p}")

    print("ALL CHECKS PASSED" if ok else "SOME CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
