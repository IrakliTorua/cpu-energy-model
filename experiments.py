#!/usr/bin/env python3
"""Run all experiments and write CSV tables + PNG charts to results/.

    python experiments.py

E1  DVFS sweep (integer workload): power and energy components vs supply voltage
E2  Energy-delay curve: DVFS vs frequency-only scaling at fixed 1.0 V
E3  Energy-delay curves of four workloads (activity factor 0.05 .. 0.30) and their optima
E4  Temperature: leakage, minimum-energy voltage and energy from 25 to 100 C
E5  Race-to-idle vs DVFS under a 1 s deadline, as the always-on platform power grows
"""
from __future__ import annotations

import csv
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

from energy_model import (WORKLOADS, Processor, dvfs_curve, evaluate,  # noqa: E402
                          frequency_only_curve, optimum)

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
C1, C2, C3, C4 = "#257de0", "#f47230", "#00b894", "#f2a600"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
CPU = Processor()
INT = WORKLOADS["integer"]


def style(ax, title=None, ylabel=None, xlabel=None):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=8, length=0)
    ax.grid(color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    if title:
        ax.set_title(title, color=INK, fontsize=10, loc="left")
    if ylabel:
        ax.set_ylabel(ylabel, color=INK2, fontsize=9)
    if xlabel:
        ax.set_xlabel(xlabel, color=INK2, fontsize=9)


def save(fig, name, title):
    fig.suptitle(title, x=0.01, ha="left", color=INK, fontsize=12)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, name), dpi=150)
    plt.close(fig)


def write_csv(name, rows):
    with open(os.path.join(OUT, name), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{v:.6g}" if isinstance(v, float) else v) for k, v in r.items()})


def mark(ax, x, y, text, dy=8, color=INK, dx=0, ha="center"):
    ax.plot([x], [y], marker="D", ms=6, mfc="white", mec=color, mew=1.6, zorder=5)
    ax.annotate(text, (x, y), xytext=(dx, dy), textcoords="offset points", ha=ha,
                fontsize=8, color=color)


def log_time_axis(ax, ticks):
    ax.set_xscale("log")
    ax.set_xticks(ticks, [f"{t:g}" for t in ticks])
    ax.xaxis.set_minor_formatter(FuncFormatter(lambda x, _: ""))


# --------------------------------------------------------------------------- E1
def e1():
    pts = dvfs_curve(CPU, INT, steps=81)
    write_csv("e1_dvfs_sweep.csv", [dict(workload="integer", **p.as_dict()) for p in dvfs_curve(CPU, INT, steps=17)])
    v = [p.v for p in pts]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4))
    a1.fill_between(v, 0, [p.p_static for p in pts], color=C2, alpha=0.35, lw=0)
    a1.fill_between(v, [p.p_static for p in pts], [p.p_total for p in pts], color=C1, alpha=0.30, lw=0)
    a1.plot(v, [p.p_static for p in pts], color=C2, lw=2, label="P_static")
    a1.plot(v, [p.p_total for p in pts], color=C1, lw=2, label="P_total = P_static + P_dyn")
    ax2 = a1.twiny()
    ax2.set_xlim(a1.get_xlim())
    ticks = [0.5, 0.7, 0.9, 1.1]
    ax2.set_xticks(ticks, [f"{CPU.f_max(t) / 1e9:.2f}" for t in ticks])
    ax2.tick_params(colors=INK2, labelsize=8, length=0)
    for s in ax2.spines.values():
        s.set_visible(False)
    ax2.set_xlabel("f_max (GHz)", color=INK2, fontsize=8)
    style(a1, None, "power (W)", "supply voltage V (f = f_max(V))")
    a1.legend(frameon=False, fontsize=8, loc="upper left")

    a2.plot(v, [p.energy for p in pts], color=INK, lw=2, label="E_total")
    a2.plot(v, [p.e_dyn for p in pts], color=C1, lw=2, label="E_dyn")
    a2.plot(v, [p.e_static for p in pts], color=C2, lw=2, label="E_static")
    o = optimum(pts, "energy")
    mark(a2, o.v, o.energy, f"min E: {o.v:.2f} V", dy=10, dx=4, ha="left")
    style(a2, None, "energy for 10^9 instructions (J)", "supply voltage V (f = f_max(V))")
    a2.legend(frameon=False, fontsize=8)
    a2.set_ylim(0)
    save(fig, "e1_dvfs_sweep.png", "E1. Power and energy vs supply voltage (integer workload, alpha = 0.15, 50 C)")


# --------------------------------------------------------------------------- E2
def e2():
    dv = dvfs_curve(CPU, INT, steps=161)
    fo = frequency_only_curve(CPU, INT, 1.0, steps=41)
    rows = [dict(scaling="DVFS", **p.as_dict()) for p in dv[::10]] + \
           [dict(scaling="freq-only@1.0V", **p.as_dict()) for p in fo[::5]]
    write_csv("e2_energy_delay.csv", rows)
    fig, ax = plt.subplots(figsize=(8, 4.6))
    ax.plot([p.time for p in dv], [p.energy for p in dv], color=C1, lw=2.2, label="DVFS: V and f lowered together")
    ax.plot([p.time for p in fo], [p.energy for p in fo], color=C2, lw=2.2, ls="--",
            label="frequency only, V fixed at 1.0 V")
    for m, lab, dx, dy, ha in (("energy", "min E", 0, 10, "center"), ("edp", "min EDP", 8, 6, "left"),
                               ("ed2p", "min ED²P", 10, -4, "left")):
        o = optimum(dv, m)
        mark(ax, o.time, o.energy, f"{lab}: {o.v:.2f} V, {o.f / 1e9:.2f} GHz", dy=dy, dx=dx, ha=ha)
    nom = evaluate(CPU, INT, 1.0)
    mark(ax, nom.time, nom.energy, "nominal: 1.0 V, 3 GHz", dy=4, dx=-10, ha="right", color=C2)
    log_time_axis(ax, [0.3, 0.5, 1, 2, 4])
    style(ax, None, "energy (J)", "execution time for 10^9 instructions (s, log scale)")
    ax.set_ylim(0, 14)
    ax.legend(frameon=False, fontsize=8, loc="upper right")
    save(fig, "e2_energy_delay.png", "E2. Energy-delay trade-off: DVFS vs frequency-only scaling")


# --------------------------------------------------------------------------- E3
def e3():
    colors = [C3, C1, C4, C2]
    rows = []
    fig, ax = plt.subplots(figsize=(8, 4.6))
    for (name, wl), col in zip(WORKLOADS.items(), colors):
        pts = dvfs_curve(CPU, wl, steps=161)
        ax.plot([p.time for p in pts], [p.energy for p in pts], color=col, lw=2,
                label=f"{name} (alpha {wl.activity}, CPI {wl.cpi})")
        for m in ("energy", "edp", "ed2p", "time"):
            o = optimum(pts, m)
            rows.append(dict(workload=name, activity=wl.activity, cpi=wl.cpi, criterion=m, **o.as_dict()))
        o = optimum(pts, "energy")
        ax.plot([o.time], [o.energy], marker="D", ms=6, mfc="white", mec=col, mew=1.6, zorder=5)
        o = optimum(pts, "edp")
        ax.plot([o.time], [o.energy], marker="s", ms=6, mfc="white", mec=col, mew=1.6, zorder=5)
    ax.plot([], [], marker="D", ls="", mfc="white", mec=INK, label="min energy")
    ax.plot([], [], marker="s", ls="", mfc="white", mec=INK, label="min EDP")
    log_time_axis(ax, [0.2, 0.5, 1, 2, 5, 10])
    style(ax, None, "energy (J)", "execution time for 10^9 instructions (s, log scale)")
    ax.set_ylim(0)
    ax.legend(frameon=False, fontsize=8, loc="upper right")
    write_csv("e3_workload_optima.csv", rows)
    save(fig, "e3_workloads.png", "E3. Energy-delay curves for four workloads (DVFS, 50 C)")


# --------------------------------------------------------------------------- E4
def e4():
    temps = list(range(25, 101, 5))
    rows = []
    for t in temps:
        pts = dvfs_curve(CPU, INT, t, steps=161)
        o = optimum(pts, "energy")
        nom = evaluate(CPU, INT, 1.0, None, t)
        rows.append(dict(T_C=t, I_leak_A_at_1V=CPU.i_leak(1.0, t), P_static_W_at_1V=nom.p_static,
                         E_nominal_J=nom.energy, static_share_nominal=nom.e_static / nom.energy,
                         V_min_energy=o.v, f_min_energy_GHz=o.f / 1e9, E_min_J=o.energy))
    write_csv("e4_temperature.csv", rows)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4))
    a1.plot(temps, [r["E_nominal_J"] for r in rows], color=C2, lw=2, marker="o", ms=4, label="nominal 1.0 V / 3 GHz")
    a1.plot(temps, [r["E_min_J"] for r in rows], color=C1, lw=2, marker="o", ms=4, label="at minimum-energy voltage")
    style(a1, None, "energy (J)", "die temperature (C)")
    a1.set_ylim(0)
    a1.legend(frameon=False, fontsize=8)
    a2.plot(temps, [r["V_min_energy"] for r in rows], color=C1, lw=2, marker="o", ms=4)
    style(a2, None, "minimum-energy supply voltage (V)", "die temperature (C)")
    save(fig, "e4_temperature.png", "E4. Effect of temperature (leakage doubles every 20 C), integer workload")


# --------------------------------------------------------------------------- E5
def e5():
    """A 10^9-instruction task must finish within D = 1 s. While the task runs, the rest of the
    platform (memory, uncore, I/O) draws P_platform; after the task the chip and platform are
    power-gated (sleep power ~ 0). Strategy 'race-to-idle' = run at 1.2 V and sleep.
    Strategy 'DVFS' = choose the voltage that minimises total energy and still meets D."""
    deadline = 1.0
    pts = [p for p in dvfs_curve(CPU, INT, steps=801) if p.time <= deadline]
    race = max(pts, key=lambda p: p.v)
    rows = []
    for pp in range(0, 81, 2):
        total = lambda p: p.energy + pp * p.time
        best = min(pts, key=total)
        rows.append(dict(P_platform_W=pp, race_V=race.v, race_E_J=total(race), dvfs_V=best.v,
                         dvfs_f_GHz=best.f / 1e9, dvfs_E_J=total(best), saving_pct=100 * (1 - total(best) / total(race))))
    write_csv("e5_race_to_idle.csv", rows)
    x = [r["P_platform_W"] for r in rows]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4))
    a1.plot(x, [r["race_E_J"] for r in rows], color=C2, lw=2, label="race-to-idle (1.2 V, then sleep)")
    a1.plot(x, [r["dvfs_E_J"] for r in rows], color=C1, lw=2, label="best DVFS point meeting 1 s deadline")
    style(a1, None, "total energy (J)", "always-on platform power while active (W)")
    a1.legend(frameon=False, fontsize=8)
    a1.set_ylim(0)
    a2.plot(x, [r["dvfs_V"] for r in rows], color=C1, lw=2)
    a2.axhline(CPU.v_max, color=C2, lw=1, ls="--")
    a2.annotate("race-to-idle voltage", (x[-1], CPU.v_max), xytext=(0, -12), textcoords="offset points",
                ha="right", fontsize=8, color=C2)
    style(a2, None, "energy-optimal supply voltage (V)", "always-on platform power while active (W)")
    save(fig, "e5_race_to_idle.png", "E5. Race-to-idle vs DVFS: deadline 1 s, integer workload")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for f in (e1, e2, e3, e4, e5):
        f()
        print(f.__name__, "done")
