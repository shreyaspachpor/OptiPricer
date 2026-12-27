#ifndef OPTIPRICER_SIMD_HPP
#define OPTIPRICER_SIMD_HPP

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <limits>
#include "kernel.hpp"
#include "validation.hpp"

/**
 * Block versions of the kernels in kernel.hpp, written as branch-free loops the
 * compiler turns into SIMD code.
 *
 * Each block runs a vector pass that is accurate for ordinary inputs, then hands
 * every other element (invalid, expired, zero vol, |d| >= TAIL) to the scalar
 * kernel, which stays the reference. On x86-64 with GCC or Clang the blocks are
 * also compiled for AVX2+FMA and chosen at run time.
 */
#if (defined(__GNUC__) || defined(__clang__)) && defined(__x86_64__) && !defined(OPTIPRICER_NO_AVX2)
#define OPTIPRICER_AVX2 1
#endif
#if defined(__GNUC__) || defined(__clang__)
#define OPTIPRICER_INLINE inline __attribute__((always_inline))
#elif defined(_MSC_VER)
#define OPTIPRICER_INLINE __forceinline
#else
#define OPTIPRICER_INLINE inline
#endif

namespace optipricer
{
    namespace simd
    {
        constexpr int BLOCK = 128;
        constexpr int GREEKS = 12; // members of kernel::Greeks, in declaration order
        constexpr double TAIL = 7.0;

        /// One block of inputs, copied from the caller's columns.
        struct Block
        {
            double S[BLOCK], K[BLOCK], r[BLOCK], T[BLOCK], vol[BLOCK], q[BLOCK];
            double call[BLOCK]; // 1 for calls, 0 for puts
        };

        // --- Vectorizable maths ------------------------------------------------

        OPTIPRICER_INLINE double from_bits(std::uint64_t u)
        {
            double d;
            std::memcpy(&d, &u, sizeof d);
            return d;
        }
        OPTIPRICER_INLINE std::uint64_t to_bits(double d)
        {
            std::uint64_t u;
            std::memcpy(&u, &d, sizeof u);
            return u;
        }

        constexpr double LN2_HI = 6.93147180369123816490e-01;
        constexpr double LN2_LO = 1.90821492927058770002e-10;

        /// e^x for |x| < 700
        OPTIPRICER_INLINE double exp(double x)
        {
            const double shifter = 6755399441055744.0; // 1.5 * 2^52: rounds to an integer in the low bits
            const double shifted = x * 1.44269504088896340736 + shifter;
            const double k = shifted - shifter;
            const double f = (x - k * LN2_HI) - k * LN2_LO;
            double p = 1.0 / 6227020800.0;
            p = p * f + 1.0 / 479001600.0;
            p = p * f + 1.0 / 39916800.0;
            p = p * f + 1.0 / 3628800.0;
            p = p * f + 1.0 / 362880.0;
            p = p * f + 1.0 / 40320.0;
            p = p * f + 1.0 / 5040.0;
            p = p * f + 1.0 / 720.0;
            p = p * f + 1.0 / 120.0;
            p = p * f + 1.0 / 24.0;
            p = p * f + 1.0 / 6.0;
            p = p * f + 0.5;
            p = p * f + 1.0;
            p = p * f + 1.0;
            return p * from_bits((to_bits(shifted) + 1023) << 52);
        }

        /// ln(x) for positive, normal x
        OPTIPRICER_INLINE double log(double x)
        {
            // x = 2^k * m with m in [sqrt(1/2), sqrt(2))
            const std::uint64_t shifted = to_bits(x) + (0x3ff0000000000000ULL - 0x3fe6a09e667f3bcdULL);
            const double k = from_bits((shifted >> 52) | 0x4330000000000000ULL) - (4503599627370496.0 + 1023.0);
            const double m = from_bits((shifted & 0x000fffffffffffffULL) + 0x3fe6a09e667f3bcdULL);
            const double f = (m - 1.0) / (m + 1.0), s = f * f; // ln(m) = 2 atanh(f)
            double p = 1.0 / 23.0;
            p = p * s + 1.0 / 21.0;
            p = p * s + 1.0 / 19.0;
            p = p * s + 1.0 / 17.0;
            p = p * s + 1.0 / 15.0;
            p = p * s + 1.0 / 13.0;
            p = p * s + 1.0 / 11.0;
            p = p * s + 1.0 / 9.0;
            p = p * s + 1.0 / 7.0;
            p = p * s + 1.0 / 5.0;
            p = p * s + 1.0 / 3.0;
            return k * LN2_HI + (2.0 * f + (2.0 * f * s * p + k * LN2_LO));
        }

        /// N(-z) for 0 <= z <= TAIL given e = exp(-z^2/2): Hart's rational approximation
        OPTIPRICER_INLINE double upper_tail(double z, double e)
        {
            double a = 3.52624965998911e-2;
            a = a * z + 0.700383064443688;
            a = a * z + 6.37396220353165;
            a = a * z + 33.912866078383;
            a = a * z + 112.079291497871;
            a = a * z + 221.213596169931;
            a = a * z + 220.206867912376;
            double b = 8.83883476483184e-2;
            b = b * z + 1.75566716318264;
            b = b * z + 16.064177579207;
            b = b * z + 86.7807322029461;
            b = b * z + 296.564248779674;
            b = b * z + 637.333633378831;
            b = b * z + 793.826512519948;
            b = b * z + 440.413735824752;
            return e * a / b;
        }

        /// N(x), and N(-x) in *other, without losing accuracy in either tail
        OPTIPRICER_INLINE double cdf_pair(double x, double e, double *other)
        {
            const double tail = upper_tail(std::fabs(x), e);
            const double body = 1.0 - tail;
            *other = x > 0.0 ? tail : body;
            return x > 0.0 ? body : tail;
        }

        /// Bitwise & keeps the test branch-free. NaN fails every comparison.
        OPTIPRICER_INLINE bool ordinary(double S, double K, double r, double T, double vol, double q,
                                        double d1, double d2)
        {
            return (S > 1e-100) & (S < 1e100) & (K > 1e-100) & (K < 1e100) &
                   (T > 1e-8) & (T <= validation::MAX_MATURITY) &
                   (vol > 1e-8) & (vol <= validation::MAX_VOLATILITY) &
                   (q >= 0.0) & (q <= validation::MAX_DIVIDEND_YIELD) &
                   (std::fabs(r * T) < 500.0) & (q * T < 500.0) &
                   (std::fabs(d1) < TAIL) & (std::fabs(d2) < TAIL);
        }

        // --- Blocks ------------------------------------------------------------

        OPTIPRICER_INLINE void price_impl(const Block &b, int n, double *out)
        {
            double ok[BLOCK];
            double good = 0.0;
            for (int i = 0; i < n; ++i)
            {
                const double S = b.S[i], K = b.K[i], r = b.r[i], T = b.T[i], vol = b.vol[i], q = b.q[i];
                const double sd = vol * std::sqrt(T);
                const double d1 = (simd::log(S / K) + (r - q + 0.5 * vol * vol) * T) / sd;
                const double d2 = d1 - sd;
                const double F = S * simd::exp(-q * T), X = K * simd::exp(-r * T);
                const double e1 = simd::exp(-0.5 * d1 * d1);
                const double e2 = e1 * (F / X); // F n(d1) = X n(d2)
                double Nmd1, Nmd2;
                const double Nd1 = cdf_pair(d1, e1, &Nmd1), Nd2 = cdf_pair(d2, e2, &Nmd2);
                const double call = F * Nd1 - X * Nd2, put = X * Nmd2 - F * Nmd1;
                out[i] = b.call[i] != 0.0 ? call : put;
                ok[i] = ordinary(S, K, r, T, vol, q, d1, d2) ? 1.0 : 0.0;
            }
            for (int i = 0; i < n; ++i)
                good += ok[i];
            if (good == n)
                return;
            for (int i = 0; i < n; ++i)
                if (ok[i] == 0.0)
                    out[i] = validation::batch_inputs_ok(b.S[i], b.K[i], b.r[i], b.T[i], b.vol[i], b.q[i])
                                 ? kernel::price(b.S[i], b.K[i], b.r[i], b.T[i], b.vol[i], b.q[i], b.call[i] != 0.0)
                                 : std::numeric_limits<double>::quiet_NaN();
        }

        /// out[g][i] is Greek g (kernel::Greeks order) of element i
        OPTIPRICER_INLINE void greeks_impl(const Block &b, int n, double (*out)[BLOCK])
        {
            double ok[BLOCK];
            for (int i = 0; i < n; ++i)
            {
                const double S = b.S[i], K = b.K[i], r = b.r[i], T = b.T[i], vol = b.vol[i], q = b.q[i];
                const double sqrt_T = std::sqrt(T), sd = vol * sqrt_T;
                const double d1 = (simd::log(S / K) + (r - q + 0.5 * vol * vol) * T) / sd;
                const double d2 = d1 - sd;
                const double dq = simd::exp(-q * T), F = S * dq, X = K * simd::exp(-r * T);
                const double e1 = simd::exp(-0.5 * d1 * d1);
                double Nmd1, Nmd2;
                const double Nd1 = cdf_pair(d1, e1, &Nmd1), Nd2 = cdf_pair(d2, e1 * (F / X), &Nmd2);

                const double pdf = e1 / utils::SQRT_2PI;
                const double raw_vega = F * pdf * sqrt_T;
                const double decay = -F * pdf * vol / (2.0 * sqrt_T);
                const double dd1 = pdf * (2.0 * (r - q) * T - d2 * sd) / (2.0 * T * sd);
                const double year = 1.0 / utils::DAYS_PER_YEAR, point = 1.0 / utils::PERCENTAGE_DIVISOR;
                out[0][i] = dq * Nd1;
                out[1][i] = -dq * Nmd1;
                out[2][i] = dq * pdf / (S * sd);
                out[3][i] = raw_vega * point;
                out[4][i] = (decay + q * F * Nd1 - r * X * Nd2) * year;
                out[5][i] = (decay + r * X * Nmd2 - q * F * Nmd1) * year;
                out[6][i] = X * T * Nd2 * point;
                out[7][i] = -X * T * Nmd2 * point;
                out[8][i] = -dq * pdf * d2 / vol;
                out[9][i] = raw_vega * d1 * d2 / vol;
                out[10][i] = -dq * (dd1 - q * Nd1) * year;
                out[11][i] = -dq * (dd1 + q * Nmd1) * year;
                ok[i] = ordinary(S, K, r, T, vol, q, d1, d2) ? 1.0 : 0.0;
            }
            for (int i = 0; i < n; ++i)
            {
                if (ok[i] != 0.0)
                    continue;
                const double nan = std::numeric_limits<double>::quiet_NaN();
                kernel::Greeks g{nan, nan, nan, nan, nan, nan, nan, nan, nan, nan, nan, nan};
                if (validation::batch_inputs_ok(b.S[i], b.K[i], b.r[i], b.T[i], b.vol[i], b.q[i]))
                    g = kernel::greeks(b.S[i], b.K[i], b.r[i], b.T[i], b.vol[i], b.q[i]);
                const double row[GREEKS] = {g.call_delta, g.put_delta, g.gamma, g.vega, g.call_theta, g.put_theta,
                                            g.call_rho, g.put_rho, g.vanna, g.volga, g.call_charm, g.put_charm};
                for (int j = 0; j < GREEKS; ++j)
                    out[j][i] = row[j];
            }
        }

        /// Out-of-the-money value (the put if F > X) and vega at total deviation sd = vol * sqrt(T)
        OPTIPRICER_INLINE double otm_value(double F, double X, double log_fx, double sd,
                                           double *d1, double *d2, double *vega)
        {
            *d1 = log_fx / sd + 0.5 * sd;
            *d2 = *d1 - sd;
            const double e1 = simd::exp(-0.5 * *d1 * *d1);
            double Nmd1, Nmd2;
            const double Nd1 = cdf_pair(*d1, e1, &Nmd1), Nd2 = cdf_pair(*d2, e1 * (F / X), &Nmd2);
            *vega = F * e1 / utils::SQRT_2PI;
            return F > X ? X * Nmd2 - F * Nmd1 : F * Nd1 - X * Nd2;
        }

        /**
         * b.vol holds the market prices. Halley's method on the log of the time
         * value converges in four steps across the ordinary range; anything not
         * converged by then goes to the scalar solver.
         */
        OPTIPRICER_INLINE void implied_vol_impl(const Block &b, int n, double *out)
        {
            double F[BLOCK], X[BLOCK], log_fx[BLOCK], value[BLOCK], sd[BLOCK], ok[BLOCK];
            for (int i = 0; i < n; ++i)
            {
                const double T = b.T[i], w = 2.0 * b.call[i] - 1.0;
                F[i] = b.S[i] * simd::exp(-b.q[i] * T);
                X[i] = b.K[i] * simd::exp(-b.r[i] * T);
                log_fx[i] = simd::log(b.S[i] / b.K[i]) + (b.r[i] - b.q[i]) * T;
                const double carry = w * (F[i] - X[i]);
                value[i] = b.vol[i] - (carry > 0.0 ? carry : 0.0);

                // Below the value at the vega peak, start from the wing asymptote instead
                const double c = value[i] / std::sqrt(F[i] * X[i]);
                const double atm = c * utils::SQRT_2PI;
                const double peak = std::sqrt(2.0 * std::fabs(log_fx[i])) + 1e-9;
                double d1, d2, vega;
                const double at_peak = otm_value(F[i], X[i], log_fx[i], peak, &d1, &d2, &vega);
                const double wing = std::fabs(log_fx[i]) / std::sqrt(-2.0 * simd::log(c < 0.6 ? c : 0.6));
                const double base = value[i] < at_peak ? wing : peak;
                const double start = base > atm ? base : atm;
                sd[i] = start < 1e-3 ? 1e-3 : (start > 8.0 ? 8.0 : start);
            }
            for (int iter = 0; iter < 4; ++iter)
            {
                for (int i = 0; i < n; ++i)
                {
                    const double s = sd[i];
                    double d1, d2, vega;
                    const double p = otm_value(F[i], X[i], log_fx[i], s, &d1, &d2, &vega);
                    const double newton = simd::log(p / value[i]) * p / vega;
                    const double halley = newton / (1.0 - 0.5 * newton * (d1 * d2 / s - vega / p));
                    const double step = halley < -s ? -s : (halley > 0.5 * s ? 0.5 * s : halley);
                    sd[i] = s - step;
                    // Cubic convergence: a last step this small leaves only rounding error.
                    // With low vega rounding dominates, so the scalar solver decides.
                    ok[i] = (ordinary(b.S[i], b.K[i], b.r[i], b.T[i], s / std::sqrt(b.T[i]), b.q[i], d1, d2) &
                             (value[i] > 1e-12 * F[i]) & (p > 0.0) & (vega > 1e-6 * F[i]) & (s > 1e-4) &
                             (std::fabs(step) < 1e-5 * s)) ? 1.0 : 0.0;
                }
            }
            for (int i = 0; i < n; ++i)
                out[i] = sd[i] / std::sqrt(b.T[i]);
            for (int i = 0; i < n; ++i)
            {
                if (ok[i] != 0.0)
                    continue;
                out[i] = std::numeric_limits<double>::quiet_NaN();
                if (!(b.vol[i] > 0.0) || !std::isfinite(b.vol[i]) || !(b.S[i] > 0.0) || !(b.T[i] > 0.0) ||
                    !validation::batch_inputs_ok(b.S[i], b.K[i], b.r[i], b.T[i], 0.0, b.q[i]))
                    continue;
                const kernel::IvResult res =
                    kernel::implied_vol(b.vol[i], b.S[i], b.K[i], b.r[i], b.T[i], b.q[i], b.call[i] != 0.0);
                if (res.status == kernel::IvStatus::Ok)
                    out[i] = res.vol;
            }
        }

        // --- Run-time choice of instruction set --------------------------------

#ifdef OPTIPRICER_AVX2
        __attribute__((target("avx2,fma"))) inline void price_avx2(const Block &b, int n, double *out) { price_impl(b, n, out); }
        __attribute__((target("avx2,fma"))) inline void greeks_avx2(const Block &b, int n, double (*out)[BLOCK]) { greeks_impl(b, n, out); }
        __attribute__((target("avx2,fma"))) inline void implied_vol_avx2(const Block &b, int n, double *out) { implied_vol_impl(b, n, out); }

        inline bool has_avx2()
        {
            static const bool yes = __builtin_cpu_supports("avx2") && __builtin_cpu_supports("fma");
            return yes;
        }
#define OPTIPRICER_DISPATCH(name, ...) \
    if (has_avx2())                    \
        return name##_avx2(__VA_ARGS__);
#else
#define OPTIPRICER_DISPATCH(name, ...)
#endif

        inline void price(const Block &b, int n, double *out)
        {
            OPTIPRICER_DISPATCH(price, b, n, out)
            price_impl(b, n, out);
        }
        inline void greeks(const Block &b, int n, double (*out)[BLOCK])
        {
            OPTIPRICER_DISPATCH(greeks, b, n, out)
            greeks_impl(b, n, out);
        }
        inline void implied_vol(const Block &b, int n, double *out)
        {
            OPTIPRICER_DISPATCH(implied_vol, b, n, out)
            implied_vol_impl(b, n, out);
        }
    }
}

#endif // OPTIPRICER_SIMD_HPP
