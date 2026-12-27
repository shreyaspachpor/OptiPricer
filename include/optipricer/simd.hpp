#ifndef OPTIPRICER_SIMD_HPP
#define OPTIPRICER_SIMD_HPP

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <initializer_list>
#include <limits>
#include "kernel.hpp"
#include "validation.hpp"

/**
 * Block versions of the kernels in kernel.hpp, free of branches so that they run
 * as SIMD code.
 *
 * Each block runs a vector pass that is accurate for ordinary inputs, then hands
 * every other element (invalid, expired, zero vol, |d| >= TAIL) to the scalar
 * kernel, which stays the reference.
 *
 * The vector pass is written once, for any number type V:
 *  - V = double: a plain loop that the compiler vectorizes. GCC and Clang on x86-64
 *    also compile it for AVX2+FMA.
 *  - V = Avx: four doubles through intrinsics. MSVC needs this, as it can neither
 *    target AVX2 for single functions nor be relied on to vectorize these loops.
 * AVX2 code is only run if the CPU supports it.
 */
#if !defined(OPTIPRICER_NO_AVX2)
#if defined(_MSC_VER) && !defined(__clang__) && defined(_M_X64) && !defined(_M_ARM64EC)
#define OPTIPRICER_AVX2 1
#define OPTIPRICER_AVX2_INTRINSICS 1
#define OPTIPRICER_TARGET_AVX2
#include <intrin.h>
#elif (defined(__GNUC__) || defined(__clang__)) && defined(__x86_64__)
#define OPTIPRICER_AVX2 1
#define OPTIPRICER_TARGET_AVX2 __attribute__((target("avx2,fma")))
#endif
// With GCC or Clang and -mavx2 -mfma, OPTIPRICER_AVX2_INTRINSICS selects the MSVC code
#if defined(OPTIPRICER_AVX2_INTRINSICS)
#include <immintrin.h>
#endif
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

        // --- Number types ------------------------------------------------------

        template <typename V>
        struct Width
        {
            static constexpr int value = 1;
        };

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

        OPTIPRICER_INLINE void load(const double *p, double &v) { v = *p; }
        OPTIPRICER_INLINE void store(double *p, double v) { *p = v; }
        OPTIPRICER_INLINE double sqrt(double x) { return std::sqrt(x); }
        OPTIPRICER_INLINE double fabs(double x) { return std::fabs(x); }
        OPTIPRICER_INLINE double select(bool mask, double a, double b) { return mask ? a : b; }
        /// a * b + c, fused where the hardware can
        OPTIPRICER_INLINE double madd(double a, double b, double c) { return a * b + c; }
        /// 2^k from k + 1.5 * 2^52
        OPTIPRICER_INLINE double pow2(double shifted) { return from_bits((to_bits(shifted) + 1023) << 52); }

        constexpr std::uint64_t ONE_BITS = 0x3ff0000000000000ULL, SQRT_HALF_BITS = 0x3fe6a09e667f3bcdULL;
        constexpr std::uint64_t MANTISSA = 0x000fffffffffffffULL, TWO52_BITS = 0x4330000000000000ULL;

        /// x = 2^k * m with m in [sqrt(1/2), sqrt(2)); returns k + 2^52 + 1023
        OPTIPRICER_INLINE double split(double x, double *m)
        {
            const std::uint64_t shifted = to_bits(x) + (ONE_BITS - SQRT_HALF_BITS);
            *m = from_bits((shifted & MANTISSA) + SQRT_HALF_BITS);
            return from_bits((shifted >> 52) | TWO52_BITS);
        }

#ifdef OPTIPRICER_AVX2_INTRINSICS
        struct AvxMask
        {
            __m256d v;
        };
        struct Avx
        {
            __m256d v;
            Avx() = default;
            OPTIPRICER_INLINE Avx(__m256d x) : v(x) {}
            OPTIPRICER_INLINE Avx(double x) : v(_mm256_set1_pd(x)) {}
        };
        template <>
        struct Width<Avx>
        {
            static constexpr int value = 4;
        };

        OPTIPRICER_INLINE Avx operator+(Avx a, Avx b) { return _mm256_add_pd(a.v, b.v); }
        OPTIPRICER_INLINE Avx operator-(Avx a, Avx b) { return _mm256_sub_pd(a.v, b.v); }
        OPTIPRICER_INLINE Avx operator*(Avx a, Avx b) { return _mm256_mul_pd(a.v, b.v); }
        OPTIPRICER_INLINE Avx operator/(Avx a, Avx b) { return _mm256_div_pd(a.v, b.v); }
        OPTIPRICER_INLINE Avx operator-(Avx a) { return _mm256_xor_pd(a.v, _mm256_set1_pd(-0.0)); }
        // Ordered comparisons: false for NaN, as in scalar code
        OPTIPRICER_INLINE AvxMask operator<(Avx a, Avx b) { return {_mm256_cmp_pd(a.v, b.v, _CMP_LT_OQ)}; }
        OPTIPRICER_INLINE AvxMask operator>(Avx a, Avx b) { return {_mm256_cmp_pd(a.v, b.v, _CMP_GT_OQ)}; }
        OPTIPRICER_INLINE AvxMask operator<=(Avx a, Avx b) { return {_mm256_cmp_pd(a.v, b.v, _CMP_LE_OQ)}; }
        OPTIPRICER_INLINE AvxMask operator>=(Avx a, Avx b) { return {_mm256_cmp_pd(a.v, b.v, _CMP_GE_OQ)}; }
        OPTIPRICER_INLINE AvxMask operator&(AvxMask a, AvxMask b) { return {_mm256_and_pd(a.v, b.v)}; }

        OPTIPRICER_INLINE void load(const double *p, Avx &v) { v.v = _mm256_loadu_pd(p); }
        OPTIPRICER_INLINE void store(double *p, Avx v) { _mm256_storeu_pd(p, v.v); }
        OPTIPRICER_INLINE Avx sqrt(Avx x) { return _mm256_sqrt_pd(x.v); }
        OPTIPRICER_INLINE Avx fabs(Avx x) { return _mm256_andnot_pd(_mm256_set1_pd(-0.0), x.v); }
        OPTIPRICER_INLINE Avx select(AvxMask mask, Avx a, Avx b) { return _mm256_blendv_pd(b.v, a.v, mask.v); }
        OPTIPRICER_INLINE Avx madd(Avx a, Avx b, Avx c) { return _mm256_fmadd_pd(a.v, b.v, c.v); }
        OPTIPRICER_INLINE __m256i all_bits(std::uint64_t u) { return _mm256_set1_epi64x(static_cast<long long>(u)); }
        OPTIPRICER_INLINE Avx pow2(Avx shifted)
        {
            return _mm256_castsi256_pd(_mm256_slli_epi64(_mm256_add_epi64(_mm256_castpd_si256(shifted.v), all_bits(1023)), 52));
        }
        OPTIPRICER_INLINE Avx split(Avx x, Avx *m)
        {
            const __m256i shifted = _mm256_add_epi64(_mm256_castpd_si256(x.v), all_bits(ONE_BITS - SQRT_HALF_BITS));
            *m = _mm256_castsi256_pd(_mm256_add_epi64(_mm256_and_si256(shifted, all_bits(MANTISSA)), all_bits(SQRT_HALF_BITS)));
            return _mm256_castsi256_pd(_mm256_or_si256(_mm256_srli_epi64(shifted, 52), all_bits(TWO52_BITS)));
        }
#endif

        // --- Vectorizable maths ------------------------------------------------

        constexpr double LN2_HI = 6.93147180369123816490e-01;
        constexpr double LN2_LO = 1.90821492927058770002e-10;

        /// e^x for |x| < 700
        template <typename V>
        OPTIPRICER_INLINE V exp(V x)
        {
            const double shifter = 6755399441055744.0; // 1.5 * 2^52: rounds to an integer in the low bits
            const V shifted = madd(x, V(1.44269504088896340736), V(shifter));
            const V k = shifted - shifter;
            const V f = (x - k * LN2_HI) - k * LN2_LO;
            V p = 1.0 / 6227020800.0;
            p = madd(p, f, V(1.0 / 479001600.0));
            p = madd(p, f, V(1.0 / 39916800.0));
            p = madd(p, f, V(1.0 / 3628800.0));
            p = madd(p, f, V(1.0 / 362880.0));
            p = madd(p, f, V(1.0 / 40320.0));
            p = madd(p, f, V(1.0 / 5040.0));
            p = madd(p, f, V(1.0 / 720.0));
            p = madd(p, f, V(1.0 / 120.0));
            p = madd(p, f, V(1.0 / 24.0));
            p = madd(p, f, V(1.0 / 6.0));
            p = madd(p, f, V(0.5));
            p = madd(p, f, V(1.0));
            p = madd(p, f, V(1.0));
            return p * pow2(shifted);
        }

        /// ln(x) for positive, normal x
        template <typename V>
        OPTIPRICER_INLINE V log(V x)
        {
            V m;
            const V k = split(x, &m) - (4503599627370496.0 + 1023.0);
            const V f = (m - 1.0) / (m + 1.0), s = f * f; // ln(m) = 2 atanh(f)
            V p = 1.0 / 23.0;
            p = madd(p, s, V(1.0 / 21.0));
            p = madd(p, s, V(1.0 / 19.0));
            p = madd(p, s, V(1.0 / 17.0));
            p = madd(p, s, V(1.0 / 15.0));
            p = madd(p, s, V(1.0 / 13.0));
            p = madd(p, s, V(1.0 / 11.0));
            p = madd(p, s, V(1.0 / 9.0));
            p = madd(p, s, V(1.0 / 7.0));
            p = madd(p, s, V(1.0 / 5.0));
            p = madd(p, s, V(1.0 / 3.0));
            return k * LN2_HI + (2.0 * f + (2.0 * f * s * p + k * LN2_LO));
        }

        /// N(-z) for 0 <= z <= TAIL given e = exp(-z^2/2): Hart's rational approximation
        template <typename V>
        OPTIPRICER_INLINE V upper_tail(V z, V e)
        {
            V a = 3.52624965998911e-2;
            a = madd(a, z, V(0.700383064443688));
            a = madd(a, z, V(6.37396220353165));
            a = madd(a, z, V(33.912866078383));
            a = madd(a, z, V(112.079291497871));
            a = madd(a, z, V(221.213596169931));
            a = madd(a, z, V(220.206867912376));
            V b = 8.83883476483184e-2;
            b = madd(b, z, V(1.75566716318264));
            b = madd(b, z, V(16.064177579207));
            b = madd(b, z, V(86.7807322029461));
            b = madd(b, z, V(296.564248779674));
            b = madd(b, z, V(637.333633378831));
            b = madd(b, z, V(793.826512519948));
            b = madd(b, z, V(440.413735824752));
            return e * a / b;
        }

        /// N(x), and N(-x) in *other, without losing accuracy in either tail
        template <typename V>
        OPTIPRICER_INLINE V cdf_pair(V x, V e, V *other)
        {
            const V tail = upper_tail(simd::fabs(x), e);
            const V body = 1.0 - tail;
            *other = select(x > 0.0, tail, body);
            return select(x > 0.0, body, tail);
        }

        /// 1 for inputs the vector pass handles, else 0. Bitwise & keeps the test
        /// branch-free. NaN fails every comparison.
        template <typename V>
        OPTIPRICER_INLINE V ordinary(V S, V K, V r, V T, V vol, V q, V d1, V d2)
        {
            return select((S > 1e-100) & (S < 1e100) & (K > 1e-100) & (K < 1e100) &
                   (T > 1e-8) & (T <= validation::MAX_MATURITY) &
                   (vol > 1e-8) & (vol <= validation::MAX_VOLATILITY) &
                   (q >= 0.0) & (q <= validation::MAX_DIVIDEND_YIELD) &
                   (simd::fabs(r * T) < 500.0) & (q * T < 500.0) &
                   (simd::fabs(d1) < TAIL) & (simd::fabs(d2) < TAIL),
                          V(1.0), V(0.0));
        }

        // --- Blocks ------------------------------------------------------------

        /// Element i, or i to i + 3, of each input
        template <typename V>
        struct Inputs
        {
            V S, K, r, T, vol, q, call;
            OPTIPRICER_INLINE Inputs(const Block &b, int i)
            {
                load(b.S + i, S), load(b.K + i, K), load(b.r + i, r), load(b.T + i, T);
                load(b.vol + i, vol), load(b.q + i, q), load(b.call + i, call);
            }
        };

        template <typename V>
        OPTIPRICER_INLINE void price_impl(const Block &b, int n, double *result)
        {
            double out[BLOCK], ok[BLOCK];
            double good = 0.0;
            for (int i = 0; i < n; i += Width<V>::value)
            {
                const Inputs<V> in(b, i);
                const V S = in.S, K = in.K, r = in.r, T = in.T, vol = in.vol, q = in.q;
                const V sd = vol * simd::sqrt(T);
                const V d1 = (simd::log(S / K) + (r - q + 0.5 * vol * vol) * T) / sd;
                const V d2 = d1 - sd;
                const V F = S * simd::exp(-q * T), X = K * simd::exp(-r * T);
                const V e1 = simd::exp(-0.5 * d1 * d1);
                const V e2 = e1 * (F / X); // F n(d1) = X n(d2)
                V Nmd1, Nmd2;
                const V Nd1 = cdf_pair(d1, e1, &Nmd1), Nd2 = cdf_pair(d2, e2, &Nmd2);
                const V call = F * Nd1 - X * Nd2, put = X * Nmd2 - F * Nmd1;
                store(out + i, select(in.call > 0.5, call, put));
                store(ok + i, ordinary(S, K, r, T, vol, q, d1, d2));
            }
            for (int i = 0; i < n; ++i)
                good += ok[i];
            for (int i = 0; good != n && i < n; ++i)
                if (ok[i] == 0.0)
                    out[i] = validation::batch_inputs_ok(b.S[i], b.K[i], b.r[i], b.T[i], b.vol[i], b.q[i])
                                 ? kernel::price(b.S[i], b.K[i], b.r[i], b.T[i], b.vol[i], b.q[i], b.call[i] != 0.0)
                                 : std::numeric_limits<double>::quiet_NaN();
            std::copy(out, out + n, result);
        }

        /// out[g][i] is Greek g (kernel::Greeks order) of element i
        template <typename V>
        OPTIPRICER_INLINE void greeks_impl(const Block &b, int n, double (*out)[BLOCK])
        {
            double ok[BLOCK];
            for (int i = 0; i < n; i += Width<V>::value)
            {
                const Inputs<V> in(b, i);
                const V S = in.S, K = in.K, r = in.r, T = in.T, vol = in.vol, q = in.q;
                const V sqrt_T = simd::sqrt(T), sd = vol * sqrt_T;
                const V d1 = (simd::log(S / K) + (r - q + 0.5 * vol * vol) * T) / sd;
                const V d2 = d1 - sd;
                const V dq = simd::exp(-q * T), F = S * dq, X = K * simd::exp(-r * T);
                const V e1 = simd::exp(-0.5 * d1 * d1);
                V Nmd1, Nmd2;
                const V Nd1 = cdf_pair(d1, e1, &Nmd1), Nd2 = cdf_pair(d2, e1 * (F / X), &Nmd2);

                const V pdf = e1 / utils::SQRT_2PI;
                const V raw_vega = F * pdf * sqrt_T;
                const V decay = -F * pdf * vol / (2.0 * sqrt_T);
                const V dd1 = pdf * (2.0 * (r - q) * T - d2 * sd) / (2.0 * T * sd);
                const double year = 1.0 / utils::DAYS_PER_YEAR, point = 1.0 / utils::PERCENTAGE_DIVISOR;
                store(out[0] + i, dq * Nd1);
                store(out[1] + i, -dq * Nmd1);
                store(out[2] + i, dq * pdf / (S * sd));
                store(out[3] + i, raw_vega * point);
                store(out[4] + i, (decay + q * F * Nd1 - r * X * Nd2) * year);
                store(out[5] + i, (decay + r * X * Nmd2 - q * F * Nmd1) * year);
                store(out[6] + i, X * T * Nd2 * point);
                store(out[7] + i, -X * T * Nmd2 * point);
                store(out[8] + i, -dq * pdf * d2 / vol);
                store(out[9] + i, raw_vega * d1 * d2 / vol);
                store(out[10] + i, -dq * (dd1 - q * Nd1) * year);
                store(out[11] + i, -dq * (dd1 + q * Nmd1) * year);
                store(ok + i, ordinary(S, K, r, T, vol, q, d1, d2));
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
        template <typename V>
        OPTIPRICER_INLINE V otm_value(V F, V X, V log_fx, V sd, V *d1, V *d2, V *vega)
        {
            *d1 = log_fx / sd + 0.5 * sd;
            *d2 = *d1 - sd;
            const V e1 = simd::exp(-0.5 * *d1 * *d1);
            V Nmd1, Nmd2;
            const V Nd1 = cdf_pair(*d1, e1, &Nmd1), Nd2 = cdf_pair(*d2, e1 * (F / X), &Nmd2);
            *vega = F * e1 / utils::SQRT_2PI;
            return select(F > X, X * Nmd2 - F * Nmd1, F * Nd1 - X * Nd2);
        }

        /**
         * b.vol holds the market prices. Halley's method on the log of the time
         * value converges in four steps across the ordinary range; anything not
         * converged by then goes to the scalar solver.
         */
        template <typename V>
        OPTIPRICER_INLINE void implied_vol_impl(const Block &b, int n, double *result)
        {
            double F_[BLOCK], X_[BLOCK], log_fx_[BLOCK], value_[BLOCK], sd_[BLOCK], out[BLOCK], ok[BLOCK];
            for (int i = 0; i < n; i += Width<V>::value)
            {
                const Inputs<V> in(b, i);
                const V w = 2.0 * in.call - 1.0;
                const V F = in.S * simd::exp(-in.q * in.T), X = in.K * simd::exp(-in.r * in.T);
                const V log_fx = simd::log(in.S / in.K) + (in.r - in.q) * in.T;
                const V carry = w * (F - X);
                const V value = in.vol - select(carry > 0.0, carry, V(0.0));

                // Below the value at the vega peak, start from the wing asymptote instead
                const V c = value / simd::sqrt(F * X);
                const V atm = c * utils::SQRT_2PI;
                const V peak = simd::sqrt(2.0 * simd::fabs(log_fx)) + 1e-9;
                V d1, d2, vega;
                const V at_peak = otm_value(F, X, log_fx, peak, &d1, &d2, &vega);
                const V wing = simd::fabs(log_fx) / simd::sqrt(-2.0 * simd::log(select(c < 0.6, c, V(0.6))));
                const V base = select(value < at_peak, wing, peak);
                const V start = select(base > atm, base, atm);
                store(sd_ + i, select(start < 1e-3, V(1e-3), select(start > 8.0, V(8.0), start)));
                store(F_ + i, F), store(X_ + i, X), store(log_fx_ + i, log_fx), store(value_ + i, value);
            }
            for (int iter = 0; iter < 4; ++iter)
            {
                for (int i = 0; i < n; i += Width<V>::value)
                {
                    const Inputs<V> in(b, i);
                    V F, X, log_fx, value, s, d1, d2, vega;
                    load(F_ + i, F), load(X_ + i, X), load(log_fx_ + i, log_fx), load(value_ + i, value), load(sd_ + i, s);
                    const V p = otm_value(F, X, log_fx, s, &d1, &d2, &vega);
                    const V newton = simd::log(p / value) * p / vega;
                    const V halley = newton / (1.0 - 0.5 * newton * (d1 * d2 / s - vega / p));
                    const V step = select(halley < -s, -s, select(halley > 0.5 * s, 0.5 * s, halley));
                    store(sd_ + i, s - step);
                    // Cubic convergence: a last step this small leaves only rounding error.
                    // With low vega rounding dominates, so the scalar solver decides.
                    const V converged = select((value > 1e-12 * F) & (p > 0.0) & (vega > 1e-6 * F) & (s > 1e-4) &
                                                   (simd::fabs(step) < 1e-5 * s),
                                               V(1.0), V(0.0));
                    store(ok + i, converged * ordinary(in.S, in.K, in.r, in.T, s / simd::sqrt(in.T), in.q, d1, d2));
                }
            }
            for (int i = 0; i < n; i += Width<V>::value)
            {
                V s, T;
                load(sd_ + i, s), load(b.T + i, T);
                store(out + i, s / simd::sqrt(T));
            }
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
            std::copy(out, out + n, result);
        }

        // --- Run-time choice of instruction set --------------------------------

#ifdef OPTIPRICER_AVX2
        inline bool cpu_has_avx2()
        {
#ifdef _MSC_VER
            int id[4];
            __cpuid(id, 0);
            if (id[0] < 7)
                return false;
            __cpuid(id, 1);
            const int needed = (1 << 12) | (1 << 27) | (1 << 28); // FMA, OSXSAVE, AVX
            if ((id[2] & needed) != needed || (_xgetbv(0) & 6) != 6) // the OS saves ymm registers
                return false;
            __cpuidex(id, 7, 0);
            return (id[1] & (1 << 5)) != 0;
#else
            return __builtin_cpu_supports("avx2") && __builtin_cpu_supports("fma");
#endif
        }
#else
        inline bool cpu_has_avx2() { return false; }
#endif

        inline std::atomic<bool> &avx2_flag()
        {
            static std::atomic<bool> flag{cpu_has_avx2()};
            return flag;
        }

        /// Turn the AVX2 code on (if the CPU has it) or off; returns the new state.
        /// Meant for tests and benchmarks.
        inline bool use_avx2(bool on)
        {
            avx2_flag() = on && cpu_has_avx2();
            return avx2_flag();
        }

#ifdef OPTIPRICER_AVX2_INTRINSICS
        /// Repeat the last element so that whole vectors can be read
        inline void pad(Block &b, int n)
        {
            for (int i = n; i % Width<Avx>::value != 0; ++i)
                for (double *column : {b.S, b.K, b.r, b.T, b.vol, b.q, b.call})
                    column[i] = column[n - 1];
        }
#define OPTIPRICER_AVX2_BODY(name) \
    pad(b, n);                     \
    name##_impl<Avx>(b, n, out);   \
    _mm256_zeroupper();
#else
#define OPTIPRICER_AVX2_BODY(name) name##_impl<double>(b, n, out);
#endif

#ifdef OPTIPRICER_AVX2
#define OPTIPRICER_BLOCK_KERNEL(name, Out)                                                        \
    OPTIPRICER_TARGET_AVX2 inline void name##_avx2(Block &b, int n, Out) { OPTIPRICER_AVX2_BODY(name) } \
    inline void name(Block &b, int n, Out)                                                        \
    {                                                                                             \
        if (avx2_flag().load(std::memory_order_relaxed))                                          \
            name##_avx2(b, n, out);                                                               \
        else                                                                                      \
            name##_impl<double>(b, n, out);                                                       \
    }
#else
#define OPTIPRICER_BLOCK_KERNEL(name, Out) \
    inline void name(Block &b, int n, Out) { name##_impl<double>(b, n, out); }
#endif

        // Each takes 0 < n <= BLOCK elements
        OPTIPRICER_BLOCK_KERNEL(price, double *out)
        OPTIPRICER_BLOCK_KERNEL(greeks, double (*out)[BLOCK])
        OPTIPRICER_BLOCK_KERNEL(implied_vol, double *out)

#undef OPTIPRICER_BLOCK_KERNEL
#undef OPTIPRICER_AVX2_BODY
    }
}

#endif // OPTIPRICER_SIMD_HPP
