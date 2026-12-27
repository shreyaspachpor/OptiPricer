"use strict";
// Black-Scholes-Merton in the browser; mirrors include/optipricer/kernel.hpp.
const Model = (() => {
  // Hart's double-precision normal CDF (as given by G. West)
  function cdf(x) {
    const z = Math.abs(x);
    let c = 0;
    if (z <= 37) {
      const e = Math.exp(-z * z / 2);
      if (z < 7.07106781186547) {
        let a = 3.52624965998911e-2 * z + 0.700383064443688;
        a = a * z + 6.37396220353165;
        a = a * z + 33.912866078383;
        a = a * z + 112.079291497871;
        a = a * z + 221.213596169931;
        a = a * z + 220.206867912376;
        let b = 8.83883476483184e-2 * z + 1.75566716318264;
        b = b * z + 16.064177579207;
        b = b * z + 86.7807322029461;
        b = b * z + 296.564248779674;
        b = b * z + 637.333633378831;
        b = b * z + 793.826512519948;
        b = b * z + 440.413735824752;
        c = e * a / b;
      } else {
        c = e / (z + 1 / (z + 2 / (z + 3 / (z + 4 / (z + 0.65))))) / 2.506628274631;
      }
    }
    return x > 0 ? 1 - c : c;
  }
  const pdf = (x) => Math.exp(-0.5 * x * x) / 2.5066282746310002;

  // out = [price, delta, gamma, vega, theta]; units as in optipricer.greeks
  function option(isCall, S, K, r, T, vol, q, out) {
    const w = isCall ? 1 : -1, dq = Math.exp(-q * T), F = S * dq, X = K * Math.exp(-r * T);
    const live = vol >= 1e-10 && T >= 1e-10 && S > 0;
    let d1, d2, sd = 0;
    if (live) {
      sd = vol * Math.sqrt(T);
      d1 = (Math.log(S / K) + (r - q + 0.5 * vol * vol) * T) / sd;
      d2 = d1 - sd;
    } else {
      d1 = d2 = F > X ? 1e15 : F < X ? -1e15 : 0;
    }
    const N1 = cdf(w * d1), N2 = cdf(w * d2);
    out[0] = w * (F * N1 - X * N2);
    out[1] = w * dq * N1;
    out[2] = out[3] = 0;
    out[4] = w * (q * F * N1 - r * X * N2);
    if (live) {
      const p = pdf(d1);
      out[2] = dq * p / (S * sd);
      out[3] = F * p * Math.sqrt(T) / 100;
      out[4] -= F * p * vol / (2 * Math.sqrt(T));
    }
    out[4] /= 365;
    return out;
  }

  // Net [pnl, delta, gamma, vega, theta] of all legs
  const leg = new Float64Array(5);
  function position(legs, r, q, S, days, volShift, out) {
    out.fill(0);
    for (const l of legs) {
      if (l.kind === "underlying") {
        out[0] += l.quantity * (S - l.entry);
        out[1] += l.quantity;
        continue;
      }
      option(l.kind === "call", S, l.strike, r, Math.max(l.T - days / 365, 0), Math.max(l.vol + volShift, 0), q, leg);
      out[0] += l.quantity * (leg[0] - l.entry);
      for (let i = 1; i < 5; i++) out[i] += l.quantity * leg[i];
    }
    return out;
  }
  return { cdf, option, position };
})();
if (typeof module !== "undefined") module.exports = Model;
