# Test scenes

Hand-made `.scene` files (format: project doc, Interfaces -> Scene file). All use the
identity MVP, a 320x240 screen and background 40 40 40. Each file's header comments say
what it tests and what the image should look like; `expected/` has the reference image
for each one (from `tools/ref_render.py`).

| Scene | Tests | Expected |
|---|---|---|
| `01_rgb_triangle` | Rasterisation, Gouraud colour | Smooth R/G/B blend, r+g+b = 255 in every pixel |
| `02a_shared_edge_same_colour` | Top-left rule on an edge through pixel centres | One solid orange square, no seam |
| `02b_shared_edge_diff_colour` | Who owns the pixels on the shared edge | Red / blue halves, diagonal pixels red |
| `03a_depth_near_first` | Depth test | Overlap green |
| `03b_depth_far_first` | Depth test independent of order | Identical to 03a |
| `04a_same_depth_A_first` | Equal depth: earlier triangle stays | Overlap green |
| `04b_same_depth_B_first` | Same, order swapped | Overlap magenta |
| `05_back_facing` | Back-face culling | Only the small white control triangle |
| `06a_zero_area` | Zero-area triangles dropped | Only the small white control triangle |
| `06b_thin_sliver` | Precision on a tiny-area triangle | Dotted diagonal line, 46 pixels |
| `07_off_left_top` | Clamping at the left/top screen edges | Triangle cut cleanly at the borders |

Assumed conventions (not yet fixed in the doc): front-facing = counter-clockwise in NDC,
smaller z = closer, colours rounded to nearest.
