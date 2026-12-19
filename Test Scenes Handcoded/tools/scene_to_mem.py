#!/usr/bin/env python3
"""Convert .scene files into the two .mem files the hardware loads with $readmemh.

Format (project doc, Interfaces -> Scene file):

  <name>.mem       vertex data, one 192-bit word per vertex (48 hex digits per line),
                   3 lines per triangle, in file order. Bit layout:
                       [31:0]    x        Q16.16, two's complement
                       [63:32]   y        Q16.16
                       [95:64]   z        Q16.16
                       [127:96]  u        Q16.16
                       [159:128] v        Q16.16
                       [167:160] r        0..255
                       [175:168] g
                       [183:176] b
                       [191:184] 0
                   $readmemh reads each line most significant digit first, so a line reads
                       00 BB GG RR VVVVVVVV UUUUUUUU ZZZZZZZZ YYYYYYYY XXXXXXXX

  <name>_hdr.mem   header, one 32-bit word per line (8 hex digits), 18 lines:
                       line 0       triangle count
                       line 1       clear colour as 0x00RRGGBB
                       lines 2..17  the 16 MVP values, row by row (row 0 first), Q16.16

The files contain only hex digits, one word per line, no comments, so any $readmemh
(Vivado, Icarus, Verilator, cocotb) reads them the same way.

After writing, the script reads both files back, decodes every field and checks it
against the .scene file, so a packing mistake cannot go unnoticed.

usage:
  python3 tools/scene_to_mem.py scenes/01_rgb_triangle.scene            -> mem/01_rgb_triangle.mem + _hdr.mem
  python3 tools/scene_to_mem.py scenes/*.scene                          (several files)
  python3 tools/scene_to_mem.py scenes                                  (every .scene in a folder)
  python3 tools/scene_to_mem.py scenes -o some/other/folder
Exit code 0 if every file converted and verified, 1 otherwise.
"""

import argparse
import glob
import os
import sys

from scenelib import SceneError, parse_scene

VERTEX_BITS = 192
VERTEX_HEX = VERTEX_BITS // 4      # 48 hex digits per vertex line
WORD_HEX = 8                       # 8 hex digits per header line
HEADER_WORDS = 18


def u32(value):
    """Signed 32-bit value -> unsigned 32-bit (two's complement)."""
    return value & 0xFFFFFFFF


def s32(value):
    """Unsigned 32-bit -> signed 32-bit."""
    return value - (1 << 32) if value & 0x80000000 else value


def pack_vertex(v):
    """Pack one vertex into a 192-bit integer, field positions as in the doc."""
    word = 0
    word |= u32(v.x) << 0
    word |= u32(v.y) << 32
    word |= u32(v.z) << 64
    word |= u32(v.u) << 96
    word |= u32(v.v) << 128
    word |= (v.r & 0xFF) << 160
    word |= (v.g & 0xFF) << 168
    word |= (v.b & 0xFF) << 176
    # bits [191:184] stay 0
    return word


def unpack_vertex(word):
    """Inverse of pack_vertex, used for the read-back check."""
    f = lambda lo: s32((word >> lo) & 0xFFFFFFFF)
    byte = lambda lo: (word >> lo) & 0xFF
    return dict(x=f(0), y=f(32), z=f(64), u=f(96), v=f(128),
                r=byte(160), g=byte(168), b=byte(176), top=byte(184))


def header_words(sc):
    r, g, b = sc.clear
    words = [len(sc.tris), (r << 16) | (g << 8) | b]
    for row in sc.mvp:
        words.extend(u32(c) for c in row)
    return words


def write_lines(path, lines):
    with open(path, "w", newline="\n") as f:
        f.write("\n".join(lines) + ("\n" if lines else ""))


def read_hex_lines(path, digits):
    with open(path) as f:
        lines = [ln.strip() for ln in f if ln.strip()]
    for n, ln in enumerate(lines, 1):
        if len(ln) != digits or any(c not in "0123456789abcdefABCDEF" for c in ln):
            raise ValueError(f"{path} line {n}: expected {digits} hex digits, got {ln!r}")
    return [int(ln, 16) for ln in lines]


def verify(sc, vpath, hpath):
    """Read both files back and compare every field with the scene. Returns a list of problems."""
    problems = []
    verts = [v for tri in sc.tris for v in tri]
    words = read_hex_lines(vpath, VERTEX_HEX)
    if len(words) != len(verts):
        problems.append(f"{vpath}: {len(words)} lines, expected {len(verts)}")
    for k, (w, v) in enumerate(zip(words, verts)):
        d = unpack_vertex(w)
        want = dict(x=v.x, y=v.y, z=v.z, u=v.u, v=v.v, r=v.r, g=v.g, b=v.b, top=0)
        for key, val in want.items():
            if d[key] != val:
                problems.append(f"vertex {k} (scene line {v.line}): {key} reads back as {d[key]}, expected {val}")

    hdr = read_hex_lines(hpath, WORD_HEX)
    if len(hdr) != HEADER_WORDS:
        problems.append(f"{hpath}: {len(hdr)} lines, expected {HEADER_WORDS}")
    else:
        if hdr[0] != len(sc.tris):
            problems.append(f"header triangle count {hdr[0]}, expected {len(sc.tris)}")
        clear = ((hdr[1] >> 16) & 0xFF, (hdr[1] >> 8) & 0xFF, hdr[1] & 0xFF)
        if clear != tuple(sc.clear) or hdr[1] >> 24:
            problems.append(f"header clear colour 0x{hdr[1]:08x}, expected {sc.clear}")
        mvp = [[s32(hdr[2 + 4 * i + j]) for j in range(4)] for i in range(4)]
        if mvp != sc.mvp:
            problems.append(f"header MVP {mvp}, expected {sc.mvp}")
    return problems


def convert(scene_path, out_dir):
    sc = parse_scene(scene_path)
    name = os.path.splitext(os.path.basename(scene_path))[0]
    os.makedirs(out_dir, exist_ok=True)
    vpath = os.path.join(out_dir, name + ".mem")
    hpath = os.path.join(out_dir, name + "_hdr.mem")

    vlines = [f"{pack_vertex(v):0{VERTEX_HEX}x}" for tri in sc.tris for v in tri]
    hlines = [f"{w:0{WORD_HEX}x}" for w in header_words(sc)]
    write_lines(vpath, vlines)
    write_lines(hpath, hlines)
    return sc, vpath, hpath


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="+", help=".scene files, or folders containing them")
    ap.add_argument("-o", "--out", default="mem", help="output folder (default: mem)")
    args = ap.parse_args()

    scenes = []
    for p in args.inputs:
        if os.path.isdir(p):
            scenes += sorted(glob.glob(os.path.join(p, "*.scene")))
        else:
            scenes += sorted(glob.glob(p)) or [p]   # glob also expands *.scene on Windows
    if not scenes:
        print("ERROR: no .scene files found")
        return 1

    failed = 0
    for path in scenes:
        try:
            sc, vpath, hpath = convert(path, args.out)
            problems = verify(sc, vpath, hpath)
        except (SceneError, OSError, ValueError) as e:
            print(f"FAIL  {path}: {e}")
            failed += 1
            continue
        if problems:
            failed += 1
            print(f"FAIL  {path}:")
            for p in problems[:10]:
                print(f"        {p}")
        else:
            nv = 3 * len(sc.tris)
            print(f"ok    {path} -> {vpath} ({nv} vertex lines), {hpath} ({HEADER_WORDS} lines); read back and verified")
    print(f"{len(scenes) - failed} of {len(scenes)} scene(s) converted")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
