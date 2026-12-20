"""Unit tests: physical laws the model must obey.  Run:  python -m unittest discover -s tests -v"""
import json
import math
import os
import shutil
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from energy_model import (WORKLOADS, Processor, Workload, dvfs_curve,  # noqa: E402
                          evaluate, frequency_only_curve, optimum)

CPU = Processor()
WL = WORKLOADS["integer"]


class Power(unittest.TestCase):
    def test_nominal_point(self):
        r = evaluate(CPU, WL, 1.0)
        self.assertAlmostEqual(r.f, 3.0e9, delta=1)                    # calibration
        self.assertAlmostEqual(r.p_dyn, 0.15 * 44e-9 * 1.0 * 3e9)      # 19.8 W
        self.assertAlmostEqual(r.p_static, 5.0)
        self.assertAlmostEqual(r.time, 1e9 / 3e9)

    def test_dynamic_power_is_quadratic_in_voltage(self):
        a = evaluate(CPU, WL, 0.6, 1e9).p_dyn
        b = evaluate(CPU, WL, 1.2, 1e9).p_dyn
        self.assertAlmostEqual(b / a, 4.0)

    def test_dynamic_power_is_linear_in_f_and_alpha(self):
        a = evaluate(CPU, WL, 1.0, 1e9).p_dyn
        self.assertAlmostEqual(evaluate(CPU, WL, 1.0, 2e9).p_dyn / a, 2.0)
        wl2 = Workload("x", 1e9, 1.0, 0.30)
        self.assertAlmostEqual(evaluate(CPU, wl2, 1.0, 1e9).p_dyn / a, 2.0)

    def test_leakage_doubles_with_temperature(self):
        self.assertAlmostEqual(CPU.i_leak(1.0, 70.0) / CPU.i_leak(1.0, 50.0), 2.0)

    def test_fmax_monotonic_and_zero_below_vth(self):
        fs = [CPU.f_max(0.40 + 0.05 * i) for i in range(17)]
        self.assertTrue(all(x < y for x, y in zip(fs, fs[1:])))
        self.assertEqual(CPU.f_max(0.3), 0.0)


class Energy(unittest.TestCase):
    def test_dynamic_energy_independent_of_frequency(self):
        # E_dyn = alpha C V^2 * cycles: halving f doubles t but halves P_dyn
        a = evaluate(CPU, WL, 1.0, 3e9)
        b = evaluate(CPU, WL, 1.0, 1e9)
        self.assertAlmostEqual(a.e_dyn, b.e_dyn)
        self.assertGreater(b.e_static, a.e_static)       # running longer only adds leakage

    def test_frequency_only_scaling_never_saves_energy(self):
        pts = frequency_only_curve(CPU, WL, 1.0)
        es = [r.energy for r in pts]                     # f increasing
        self.assertTrue(all(x >= y for x, y in zip(es, es[1:])))

    def test_infeasible_point_flagged(self):
        self.assertFalse(evaluate(CPU, WL, 0.6, 3e9).feasible)
        self.assertTrue(evaluate(CPU, WL, 0.6).feasible)

    def test_optima_ordering(self):
        # stronger weight on delay -> higher optimal voltage
        pts = dvfs_curve(CPU, WL)
        v_e, v_edp, v_ed2p = (optimum(pts, m).v for m in ("energy", "edp", "ed2p"))
        self.assertLess(v_e, v_edp)
        self.assertLess(v_edp, v_ed2p)
        self.assertGreater(v_e, CPU.v_min)               # interior minimum, not the edge

    def test_energy_identity(self):
        r = evaluate(CPU, WL, 0.8, None, 65)
        self.assertTrue(math.isclose(r.energy, r.e_dyn + r.e_static))
        self.assertTrue(math.isclose(r.edp, r.energy * r.time))


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebModelMatchesPython(unittest.TestCase):
    """The browser app (web/model.js) must give the same numbers as the Python model."""

    def test_same_numbers(self):
        cases = [(0.5, None, 0.15, 50), (0.8, 1.5e9, 0.3, 80), (1.2, None, 0.05, 25)]
        js = ("const M=require(process.argv[1]);const c=JSON.parse(process.argv[2]);"
              "console.log(JSON.stringify(c.map(([v,f,a,t])=>M.evaluate(M.DEFAULT_CPU,"
              "{instructions:1e9,cpi:1,activity:a},v,f,t))))")
        out = subprocess.run(["node", "-e", js, os.path.join(ROOT, "web", "model.js"),
                              json.dumps(cases)], capture_output=True, text=True, check=True)
        got = json.loads(out.stdout)
        for (v, f, a, t), g in zip(cases, got):
            r = evaluate(CPU, Workload("x", 1e9, 1.0, a), v, f, t)
            for key, py in (("pDyn", r.p_dyn), ("pStatic", r.p_static), ("time", r.time),
                            ("energy", r.energy)):
                self.assertAlmostEqual(g[key], py, places=9, msg=f"{key} at V={v}")


if __name__ == "__main__":
    unittest.main()
