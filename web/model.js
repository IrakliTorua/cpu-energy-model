/* Same equations as energy_model/model.py (checked by tests/test_model.py).
 * Works in the browser (window.EnergyModel) and in Node (module.exports). */
(function (root) {
  const DEFAULT_CPU = {
    cEff: 44e-9, vth: 0.35, alphaPower: 1.3, vNominal: 1.0, fNominal: 3.0e9,
    iLeak0: 5.0, leakLambda: 3.0, t0: 50, tDouble: 20, vMin: 0.40, vMax: 1.20,
  };

  const k = (c) => c.fNominal * c.vNominal / Math.pow(c.vNominal - c.vth, c.alphaPower);

  function fMax(c, v) {
    return v <= c.vth ? 0 : k(c) * Math.pow(v - c.vth, c.alphaPower) / v;
  }

  function iLeak(c, v, temp) {
    return c.iLeak0 * Math.exp(c.leakLambda * (v - c.vNominal)) * Math.pow(2, (temp - c.t0) / c.tDouble);
  }

  function evaluate(c, wl, v, f, temp) {
    const fm = fMax(c, v);
    if (f === null || f === undefined) f = fm;
    const pDyn = wl.activity * c.cEff * v * v * f;
    const pStatic = v * iLeak(c, v, temp);
    const time = wl.instructions * wl.cpi / f;
    const energy = (pDyn + pStatic) * time;
    return {
      v, f, temp, pDyn, pStatic, pTotal: pDyn + pStatic, time,
      eDyn: pDyn * time, eStatic: pStatic * time, energy,
      edp: energy * time, ed2p: energy * time * time, feasible: f <= fm * (1 + 1e-9),
    };
  }

  function dvfsCurve(c, wl, temp, steps = 81) {
    const out = [];
    for (let i = 0; i < steps; i++) {
      const v = c.vMin + i * (c.vMax - c.vMin) / (steps - 1);
      out.push(evaluate(c, wl, v, null, temp));
    }
    return out;
  }

  const optimum = (pts, key) => pts.reduce((a, b) => (b[key] < a[key] ? b : a));

  const api = { DEFAULT_CPU, fMax, iLeak, evaluate, dvfsCurve, optimum };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.EnergyModel = api;
})(this);
