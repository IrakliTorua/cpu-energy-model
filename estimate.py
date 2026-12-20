#!/usr/bin/env python3
"""Command-line power / energy estimator.

Examples
--------
  # one operating point: 0.8 V, fastest clock allowed at 0.8 V, integer workload
  python estimate.py --voltage 0.8

  # choose the clock yourself, a different activity factor and a hot chip
  python estimate.py --voltage 1.0 --freq 2.0 --activity 0.3 --temp 80

  # DVFS table from 0.4 V to 1.2 V with the energy / EDP / ED2P optima marked
  python estimate.py --sweep --workload float/SIMD
"""
from __future__ import annotations

import argparse
import sys

from energy_model import WORKLOADS, Processor, Workload, dvfs_curve, evaluate, optimum


def fmt_point(r) -> str:
    return (f"  V = {r.v:.3f} V   f = {r.f / 1e9:.3f} GHz   T = {r.temp_c:.0f} C"
            f"{'' if r.feasible else '   !! f exceeds f_max(V): timing violation'}\n"
            f"  P_dyn    = {r.p_dyn:8.3f} W     E_dyn    = {r.e_dyn:8.3f} J\n"
            f"  P_static = {r.p_static:8.3f} W     E_static = {r.e_static:8.3f} J\n"
            f"  P_total  = {r.p_total:8.3f} W     E_total  = {r.energy:8.3f} J\n"
            f"  time     = {r.time:8.4f} s     EDP = {r.edp:.4f} J*s   ED2P = {r.ed2p:.5f} J*s^2")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Processor dynamic + static power and energy estimator")
    ap.add_argument("--voltage", "-V", type=float, default=1.0, help="supply voltage in volts")
    ap.add_argument("--freq", "-f", type=float, help="clock in GHz (default: f_max at this voltage)")
    ap.add_argument("--activity", "-a", type=float, help="activity factor alpha (0..1)")
    ap.add_argument("--temp", "-T", type=float, default=50.0, help="die temperature in C")
    ap.add_argument("--workload", "-w", default="integer", choices=list(WORKLOADS))
    ap.add_argument("--instructions", "-n", type=float, help="instruction count (default 1e9)")
    ap.add_argument("--cpi", type=float, help="cycles per instruction")
    ap.add_argument("--sweep", action="store_true", help="DVFS sweep with optimal points")
    args = ap.parse_args(argv)

    cpu = Processor()
    base = WORKLOADS[args.workload]
    wl = Workload(base.name,
                  args.instructions or base.instructions,
                  args.cpi or base.cpi,
                  base.activity if args.activity is None else args.activity)
    print(f"Workload: {wl.name}, {wl.instructions:.3g} instructions, CPI {wl.cpi}, activity {wl.activity}")

    if args.sweep:
        pts = dvfs_curve(cpu, wl, args.temp, steps=17)
        print(f"\n{'V':>6}{'f GHz':>8}{'P_dyn':>9}{'P_stat':>9}{'time s':>9}{'E J':>9}{'EDP':>9}")
        for r in pts:
            print(f"{r.v:6.2f}{r.f / 1e9:8.2f}{r.p_dyn:9.2f}{r.p_static:9.2f}{r.time:9.3f}"
                  f"{r.energy:9.3f}{r.edp:9.3f}")
        fine = dvfs_curve(cpu, wl, args.temp)
        print()
        for m, label in (("energy", "minimum energy"), ("edp", "minimum EDP"),
                         ("ed2p", "minimum ED2P"), ("time", "fastest")):
            r = optimum(fine, m)
            print(f"  {label:<15} V = {r.v:.2f} V, f = {r.f / 1e9:.2f} GHz, "
                  f"E = {r.energy:.3f} J, t = {r.time:.3f} s")
        return 0

    f = None if args.freq is None else args.freq * 1e9
    r = evaluate(cpu, wl, args.voltage, f, args.temp)
    print(f"f_max({args.voltage:.2f} V) = {cpu.f_max(args.voltage) / 1e9:.3f} GHz\n")
    print(fmt_point(r))
    return 0 if r.feasible else 2


if __name__ == "__main__":
    sys.exit(main())
