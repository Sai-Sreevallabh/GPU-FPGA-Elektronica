# Test-scene tools

Python 3, standard library only. Run from the repo root (on Windows use `python` instead of `python3`).

Every image written also gets a `.png` copy at 2x size, since Windows can't open `.ppm` files. Add `--show` to `ref_render.py` or `ppmdiff.py` to open it automatically.

| Script | Question it answers |
|---|---|
| `scene_check.py scene` | Does the `.scene` file say what I meant? Parses strictly, then prints every vertex in NDC and screen pixels, and every triangle's area, winding, bounding box and warnings. |
| `ref_render.py scene -o out.ppm` | What image does the spec say this scene gives? Exact (rational) reference renderer, independent of the golden model. Prints the same counters the hardware keeps. |
| `ppmdiff.py a.ppm b.ppm -o diff.ppm` | Where do two images differ? Counts differing pixels and writes a diff image (red = different). `--tol N`, `--rgb565`. Exit 0 = same. |
| `view.py image.ppm` | Converts any PPM (e.g. the golden model's output) to PNG and opens it. |
| `check_01_rgb.py image.ppm` | Does an image of scene 01 have the properties the geometry guarantees? Works on any renderer's output. |

Unsettled conventions are switches on `ref_render.py` (`--front`, `--colour`, `--closer`); defaults are listed in its docstring.

## Typical flow for one scene

```
python3 tools/scene_check.py scenes/01_rgb_triangle.scene
python3 tools/ref_render.py  scenes/01_rgb_triangle.scene -o out/01_ref.ppm
python3 tools/check_01_rgb.py out/01_ref.ppm
python3 tools/check_01_rgb.py out/01_golden.ppm
python3 tools/ppmdiff.py out/01_ref.ppm out/01_golden.ppm -o out/01_diff.ppm --tol 1
```

If `scene_check` shows the wrong geometry, the scene file is wrong. If the reference passes the checks and the golden model doesn't, the golden model is wrong.
