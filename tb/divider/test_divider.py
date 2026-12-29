"""cocotb test for rtl/divider.

What is checked (see the Divider and Testing sections of the project doc):
  * every answer equals Python's  dividend // divisor  (the low Q_W bits)
  * known values from the doc (2^48 / W and 2^(30+k) / area examples)
  * random divisions, plus edge cases (0, equal, divisor 1, biggest divisor)
  * the golden model's dumps, if they exist:
        2^48 / wc        (wc from 01_clip.csv)       == inv_w in 02_screen.csv
        2^(30+k) / area  (area, k from 03_tri.csv)   == M     in 03_tri.csv
  * every test runs twice: "ideal" (no stalls) and "stalled" (random gaps in
    in_valid, random drops of out_ready, fixed seed so failures repeat)
  * handshake rules: quotient must not change while out_valid=1 and
    out_ready=0, and in_ready must stay low until the answer is taken

On a mismatch it prints the first one and how many there were in total.
"""

import csv
import os
import random
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge

SEED = int(os.environ.get("SEED", "1"))
NUM_RANDOM = int(os.environ.get("NUM_RANDOM", "500"))
DUMPS = Path(os.environ.get("DUMPS", Path(__file__).resolve().parents[2] / "build" / "dumps"))

MODES = ("ideal", "stalled")


class Widths:
    def __init__(self, dut):
        self.dvd = len(dut.dividend)
        self.dvs = len(dut.divisor)
        self.q = len(dut.quotient)
        self.cycles = self.dvd  # one quotient bit per clock


async def reset(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.rst.value = 1
    dut.in_valid.value = 0
    dut.out_ready.value = 0
    dut.dividend.value = 0
    dut.divisor.value = 0
    for _ in range(3):
        await RisingEdge(dut.clk)
    dut.rst.value = 0
    await FallingEdge(dut.clk)


async def run_divisions(dut, cases, mode, rng):
    """Send every (dividend, divisor, label) in cases through the divider.

    Everything is driven and sampled on the falling edge, so values are stable.
    A transfer happens on the next rising edge when valid and ready are both 1
    at that falling edge (in_ready / out_valid are Moore outputs, so they
    can't change in between).

    Returns a list of mismatch strings (empty means all good).
    """
    w = Widths(dut)
    qmask = (1 << w.q) - 1
    stalled = mode == "stalled"

    to_send = list(cases)
    in_flight = []          # sent, waiting for the answer (in order)
    errors = []
    current = None          # case being offered on the input
    gap = 0                 # idle cycles before offering the next case
    held = None             # quotient seen while out_valid=1, out_ready=0
    timeout = (len(cases) + 2) * (w.cycles + 40) * (4 if stalled else 1) + 100
    cycles = 0

    while to_send or current is not None or in_flight:
        cycles += 1
        if cycles > timeout:
            errors.append(f"[{mode}] timeout: {len(in_flight)} answer(s) never came out")
            break

        in_ready = int(dut.in_ready.value)
        out_valid = int(dut.out_valid.value)

        # ---------------- output side ----------------
        if out_valid:
            q = int(dut.quotient.value)
            if held is not None and q != held:
                errors.append(f"[{mode}] quotient changed while stalled: {held} -> {q}")
            if in_ready:
                errors.append(f"[{mode}] in_ready high while an answer is waiting")
            take = (rng.random() < 0.6) if stalled else True
            dut.out_ready.value = int(take)
            if take:
                held = None
                if not in_flight:
                    errors.append(f"[{mode}] out_valid with nothing sent (quotient={q})")
                else:
                    a, b, label = in_flight.pop(0)
                    exp = (a // b) & qmask
                    if q != exp:
                        errors.append(
                            f"[{mode}] {label}: {a} // {b} expected {exp} got {q}"
                        )
            else:
                held = q
        else:
            held = None
            dut.out_ready.value = int(rng.random() < 0.6) if stalled else 1

        # ---------------- input side ----------------
        if current is None and to_send:
            if gap > 0:
                gap -= 1
            else:
                current = to_send.pop(0)
                gap = rng.choice((0, 0, 1, 3, 10)) if stalled else 0
        if current is not None:
            # once valid is up it stays up with the same data until accepted
            dut.in_valid.value = 1
            dut.dividend.value = current[0]
            dut.divisor.value = current[1]
            if in_ready:
                in_flight.append(current)
                current = None
        else:
            dut.in_valid.value = 0
            if stalled:  # junk on the bus while not valid must be ignored
                dut.dividend.value = rng.getrandbits(w.dvd)
                dut.divisor.value = rng.getrandbits(w.dvs)

        await FallingEdge(dut.clk)

    dut.in_valid.value = 0
    dut.out_ready.value = 0
    return errors


async def check_both_modes(dut, cases, what):
    await reset(dut)
    rng = random.Random(SEED)
    all_errors = []
    for mode in MODES:
        errs = await run_divisions(dut, cases, mode, rng)
        dut._log.info(f"{what} [{mode}]: {len(cases)} divisions, {len(errs)} mismatches")
        all_errors += errs
    if all_errors:
        raise AssertionError(
            f"{what}: first mismatch: {all_errors[0]}  ({len(all_errors)} mismatches in total)"
        )


def fits(w, a, b):
    """Valid input: dividend fits, divisor non-zero and fits, answer fits Q_W bits."""
    return 0 <= a < (1 << w.dvd) and 0 < b < (1 << w.dvs) and a // b < (1 << w.q)


# ------------------------------------------------------------------ tests


@cocotb.test()
async def test_known_values(dut):
    """Examples worked out in the doc."""
    w = Widths(dut)
    cases = [
        (1 << 48, 65536, "1/W, W = 1.0 -> 2^32"),
        (1 << 48, 4096, "1/W, smallest W -> 2^36"),
        (1 << 48, (1 << 31) - 1, "1/W, biggest W"),
        (1 << 40, 1000, "1/area, area 1000, k 10 -> 1099511627"),
        (13, 3, "13 / 3 = 4"),
    ]
    cases = [c for c in cases if fits(w, c[0], c[1])]
    await check_both_modes(dut, cases, "known values")


@cocotb.test()
async def test_edge_cases(dut):
    w = Widths(dut)
    rng = random.Random(SEED + 1)
    big_b = (1 << w.dvs) - 1
    cases = [
        (0, 1, "0 / 1"),
        (0, big_b, "0 / max divisor"),
        (1, 1, "1 / 1"),
        (5, 7, "dividend < divisor"),
        (7, 7, "equal"),
        (big_b, big_b, "max / max"),
        ((1 << w.q) - 1, 1, "divisor 1, biggest answer"),
        (big_b * ((1 << w.q) - 1), big_b, "max divisor, biggest answer"),
        (big_b * ((1 << w.q) - 1) + big_b - 1, big_b, "max divisor, biggest answer, max remainder"),
    ]
    for _ in range(50):  # exact multiples and one-below-multiples
        b = rng.randrange(1, 1 << rng.randint(1, w.dvs))
        q = rng.randrange(0, 1 << w.q)
        cases.append((q * b, b, "exact multiple"))
        if q * b > 0:
            cases.append((q * b - 1, b, "one below a multiple"))
    cases = [c for c in cases if fits(w, c[0], c[1])]
    await check_both_modes(dut, cases, "edge cases")


@cocotb.test()
async def test_random(dut):
    """Random divisions against Python //, answers kept below 2^Q_W."""
    w = Widths(dut)
    rng = random.Random(SEED + 2)
    cases = []
    while len(cases) < NUM_RANDOM:
        b = rng.randrange(1, 1 << rng.randint(1, w.dvs))      # random size divisor
        top = min(1 << w.dvd, b << w.q)                       # keep answer in Q_W bits
        a = rng.randrange(0, top)
        cases.append((a, b, "random"))
    await check_both_modes(dut, cases, "random")


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


@cocotb.test()
async def test_golden_dumps(dut):
    """2^48/wc vs inv_w, and 2^(30+k)/area vs M, for every scene that has dumps."""
    w = Widths(dut)
    clip_files = sorted(DUMPS.rglob("01_clip.csv")) if DUMPS.is_dir() else []
    if not clip_files:
        import pytest
        pytest.skip(f"no golden dumps found under {DUMPS} (run the golden model first)")

    cases = []
    for clip_path in clip_files:
        scene = clip_path.parent.name
        screen_path = clip_path.parent / "02_screen.csv"
        tri_path = clip_path.parent / "03_tri.csv"

        # 1/W: only vertices of triangles that weren't dropped are in 02_screen
        if screen_path.exists():
            wc = {(r["tri"], r["vtx"]): int(r["wc"]) for r in read_csv(clip_path)}
            for r in read_csv(screen_path):
                key = (r["tri"], r["vtx"])
                cases.append((1 << 48, wc[key], int(r["inv_w"]),
                              f"{scene} tri {key[0]} vtx {key[1]} inv_w"))

        # 1/area: only kept (0) and too steep (5) rows have k and M filled in
        if tri_path.exists():
            for r in read_csv(tri_path):
                if int(r["status"]) in (0, 5):
                    k, area = int(r["k"]), int(r["area"])
                    cases.append((1 << (30 + k), area, int(r["M"]),
                                  f"{scene} tri {r['tri']} M"))

    # the dumps must agree with Python // too, otherwise the dump (or our
    # understanding of it) is wrong, not the divider
    bad = [c for c in cases if c[0] // c[1] != c[2]]
    if bad:
        a, b, exp, label = bad[0]
        raise AssertionError(
            f"golden dump disagrees with Python: {label}: {a} // {b} = {a // b}, dump says {exp}"
        )
    cases = [(a, b, label) for a, b, _, label in cases if fits(w, a, b)]
    await check_both_modes(dut, cases, f"golden dumps ({len(clip_files)} scene(s))")
