"""Analytical power / energy model of a simple processor.

Equations (Weste & Harris; Rabaey; Hennessy & Patterson ch. 1):

  Dynamic power   P_dyn  = alpha * C_eff * V^2 * f
  Leakage current I_leak = I_leak0 * exp(lambda * (V - V0)) * 2^((T - T0) / T_double)
  Static power    P_stat = V * I_leak
  Max frequency   f_max  = K * (V - Vth)^a / V          (Sakurai-Newton alpha-power law)
  Execution time  t      = N_instr * CPI / f
  Energy          E      = (P_dyn + P_stat) * t = E_dyn + E_stat
                  E_dyn  = alpha * C_eff * V^2 * N * CPI   (does NOT depend on f)
                  E_stat = V * I_leak * t                 (grows when the program runs longer)
  Metrics         EDP = E * t,   ED2P = E * t^2

K is calibrated so that f_max(V_nominal) = f_nominal.
Default numbers describe a laptop-class core: 3 GHz at 1.0 V, ~20 W dynamic and
5 W leakage at nominal voltage and 50 C.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Processor:
    c_eff: float = 44e-9          # effective switched capacitance per cycle [F]
    vth: float = 0.35             # threshold voltage [V]
    alpha_power: float = 1.3      # velocity-saturation exponent "a" of the alpha-power law
    v_nominal: float = 1.0        # nominal supply voltage [V]
    f_nominal: float = 3.0e9      # max frequency at nominal voltage [Hz]
    i_leak0: float = 5.0          # leakage current at v_nominal and t0 [A]
    leak_lambda: float = 3.0      # leakage growth with voltage (DIBL) [1/V]
    t0: float = 50.0              # reference temperature [C]
    t_double: float = 20.0        # leakage doubles every t_double degrees [C]
    v_min: float = 0.40
    v_max: float = 1.20

    @property
    def k(self) -> float:
        return self.f_nominal * self.v_nominal / (self.v_nominal - self.vth) ** self.alpha_power

    def f_max(self, v: float) -> float:
        """Highest clock the circuit can run at supply v (alpha-power law)."""
        if v <= self.vth:
            return 0.0
        return self.k * (v - self.vth) ** self.alpha_power / v

    def i_leak(self, v: float, temp_c: float = 50.0) -> float:
        return (self.i_leak0 * math.exp(self.leak_lambda * (v - self.v_nominal))
                * 2 ** ((temp_c - self.t0) / self.t_double))


@dataclass(frozen=True)
class Workload:
    name: str = "integer"
    instructions: float = 1e9     # dynamic instruction count
    cpi: float = 1.0              # cycles per instruction
    activity: float = 0.15        # activity factor alpha (fraction of C_eff switched per cycle)

    @property
    def cycles(self) -> float:
        return self.instructions * self.cpi


# Typical activity factors (fraction of the chip's capacitance that switches each cycle)
WORKLOADS = {
    "idle-loop": Workload("idle-loop", 1e9, 1.0, 0.05),
    "integer":   Workload("integer",   1e9, 1.0, 0.15),
    "memory":    Workload("memory",    1e9, 2.5, 0.10),
    "float/SIMD": Workload("float/SIMD", 1e9, 0.8, 0.30),
}


@dataclass(frozen=True)
class Result:
    v: float
    f: float
    temp_c: float
    p_dyn: float
    p_static: float
    time: float
    feasible: bool        # f <= f_max(V)

    @property
    def p_total(self) -> float:
        return self.p_dyn + self.p_static

    @property
    def e_dyn(self) -> float:
        return self.p_dyn * self.time

    @property
    def e_static(self) -> float:
        return self.p_static * self.time

    @property
    def energy(self) -> float:
        return self.p_total * self.time

    @property
    def edp(self) -> float:
        return self.energy * self.time

    @property
    def ed2p(self) -> float:
        return self.energy * self.time ** 2

    def as_dict(self) -> dict:
        return {
            "V": round(self.v, 4), "f_GHz": round(self.f / 1e9, 4), "T_C": self.temp_c,
            "P_dyn_W": self.p_dyn, "P_static_W": self.p_static, "P_total_W": self.p_total,
            "time_s": self.time, "E_dyn_J": self.e_dyn, "E_static_J": self.e_static,
            "E_total_J": self.energy, "EDP_Js": self.edp, "ED2P_Js2": self.ed2p,
            "feasible": self.feasible,
        }


def evaluate(cpu: Processor, wl: Workload, v: float, f: float | None = None,
             temp_c: float = 50.0) -> Result:
    """Run workload wl at supply v and clock f (default: the fastest clock v allows)."""
    fmax = cpu.f_max(v)
    if f is None:
        f = fmax
    if f <= 0:
        raise ValueError("frequency must be positive (V must exceed Vth)")
    p_dyn = wl.activity * cpu.c_eff * v * v * f
    p_static = v * cpu.i_leak(v, temp_c)
    t = wl.cycles / f
    return Result(v, f, temp_c, p_dyn, p_static, t, f <= fmax * (1 + 1e-9))


def dvfs_curve(cpu: Processor, wl: Workload, temp_c: float = 50.0, steps: int = 81) -> list[Result]:
    """Voltage/frequency scaling: every V runs at f_max(V)."""
    vs = [cpu.v_min + i * (cpu.v_max - cpu.v_min) / (steps - 1) for i in range(steps)]
    return [evaluate(cpu, wl, v, None, temp_c) for v in vs]


def frequency_only_curve(cpu: Processor, wl: Workload, v: float, temp_c: float = 50.0,
                         steps: int = 41) -> list[Result]:
    """Frequency scaling at a fixed supply voltage (no voltage reduction)."""
    fmax = cpu.f_max(v)
    fs = [fmax * (0.1 + 0.9 * i / (steps - 1)) for i in range(steps)]
    return [evaluate(cpu, wl, v, f, temp_c) for f in fs]


def optimum(points: list[Result], metric: str) -> Result:
    """Point minimising 'energy', 'edp', 'ed2p' or 'time'."""
    return min(points, key=lambda r: getattr(r, metric))


def with_params(cpu: Processor, **kw) -> Processor:
    return replace(cpu, **kw)
