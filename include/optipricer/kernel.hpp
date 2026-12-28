#ifndef OPTIPRICER_KERNEL_HPP
#define OPTIPRICER_KERNEL_HPP

#include <algorithm>
#include <cmath>
#include <limits>
#include "utils.hpp"

/**
 * Black-Scholes-Merton formulas as free functions of plain doubles.
 *
 * This is the only place the closed forms live: the object API
 * (BlackScholesModel, GreeksCalculator, strategies) and the array API both call
 * it. Nothing here validates or throws.
 */
namespace optipricer
{
    namespace kernel
    {
        struct Terms
        {
            double fwd_spot;     // S * exp(-qT)
            double disc_strike;  // K * exp(-rT)
            double div_discount; // exp(-qT)
            double sqrt_T;
            double d1, d2;
            bool degenerate; // no diffusion left: value is discounted intrinsic
        };

        inline Terms terms(double S, double K, double r, double T, double sigma, double q)
        {
            Terms t;
            t.div_discount = std::exp(-q * T);
            t.fwd_spot = S * t.div_discount;
            t.disc_strike = K * std::exp(-r * T);
            t.sqrt_T = std::sqrt(T);
            t.degenerate = sigma < 1e-10 || T < 1e-10 || S <= 0.0;
            if (t.degenerate)
            {
                // +-1e15 stands in for +-infinity
                t.d1 = t.fwd_spot > t.disc_strike ? 1e15 : (t.fwd_spot < t.disc_strike ? -1e15 : 0.0);
                t.d2 = t.d1;
            }
            else
            {
                const double sd = sigma * t.sqrt_T;
                t.d1 = (std::log(S / K) + (r - q + 0.5 * sigma * sigma) * T) / sd;
                t.d2 = t.d1 - sd;
            }
            return t;
        }

        inline double price(const Terms &t, bool is_call)
        {
            const double w = is_call ? 1.0 : -1.0;
            return w * (t.fwd_spot * utils::norm_cdf(w * t.d1) - t.disc_strike * utils::norm_cdf(w * t.d2));
        }

        inline double price(double S, double K, double r, double T, double sigma, double q, bool is_call)
        {
            return price(terms(S, K, r, T, sigma, q), is_call);
        }

        /**
         * Units: vega and rho per 1 percentage point, theta and charm per
         * calendar day, volga and vanna per unit of volatility.
         */
        struct Greeks
        {
            double call_delta, put_delta, gamma, vega;
            double call_theta, put_theta, call_rho, put_rho;
            double vanna, volga, call_charm, put_charm;
        };

        inline Greeks greeks(double S, double K, double r, double T, double sigma, double q)
        {
            const Terms t = terms(S, K, r, T, sigma, q);
            const double Nd1 = utils::norm_cdf(t.d1), Nmd1 = utils::norm_cdf(-t.d1);
            const double Nd2 = utils::norm_cdf(t.d2), Nmd2 = utils::norm_cdf(-t.d2);
            const double carry_s = q * t.fwd_spot, carry_k = r * t.disc_strike;

            Greeks g{};
            g.call_delta = t.div_discount * Nd1;
            g.put_delta = -t.div_discount * Nmd1;
            g.call_theta = carry_s * Nd1 - carry_k * Nd2;
            g.put_theta = carry_k * Nmd2 - carry_s * Nmd1;
            g.call_rho = t.disc_strike * T * Nd2 / utils::PERCENTAGE_DIVISOR;
            g.put_rho = -t.disc_strike * T * Nmd2 / utils::PERCENTAGE_DIVISOR;

            const double pdf = t.degenerate ? 0.0 : utils::norm_pdf(t.d1);
            double dd1 = 0.0;
            if (pdf > 0.0) // else every term below is zero, though its factors may be infinite
            {
                const double sd = sigma * t.sqrt_T;
                const double raw_vega = t.fwd_spot * pdf * t.sqrt_T;
                const double decay = -t.fwd_spot * pdf * sigma / (2.0 * t.sqrt_T);

                g.gamma = t.div_discount * pdf / (S * sd);
                g.vega = raw_vega / utils::PERCENTAGE_DIVISOR;
                g.call_theta += decay;
                g.put_theta += decay;
                g.vanna = -t.div_discount * pdf * t.d2 / sigma;
                g.volga = raw_vega * t.d1 * t.d2 / sigma;

                dd1 = pdf * (2.0 * (r - q) * T - t.d2 * sd) / (2.0 * T * sd);
            }
            // Charm = -d(delta)/dT
            g.call_charm = -t.div_discount * (dd1 - q * Nd1) / utils::DAYS_PER_YEAR;
            g.put_charm = -t.div_discount * (dd1 + q * Nmd1) / utils::DAYS_PER_YEAR;
            g.call_theta /= utils::DAYS_PER_YEAR;
            g.put_theta /= utils::DAYS_PER_YEAR;
            return g;
        }

        // --- Implied volatility ------------------------------------------------

        enum class IvStatus
        {
            Ok,
            OutOfBounds,  // violates the no-arbitrage bounds
            AtLowerBound, // no time value: any small vol fits
            AtUpperBound,
            NoConvergence
        };

        struct IvResult
        {
            IvStatus status;
            double vol;
            double min_price, max_price; // no-arbitrage bounds
            double lo, hi;               // final bracket
        };

        constexpr double IV_MIN = 1e-6;
        constexpr double IV_MAX = 50.0;

        /**
         * Safeguarded Newton inside a bisection bracket [IV_MIN, IV_MAX].
         * Converges on the volatility step or bracket width, not on price error.
         * Inputs must already be finite and in range.
         */
        inline IvResult implied_vol(double market, double S, double K, double r, double T, double q,
                                    bool is_call, double tol = 1e-6, int max_iter = 100)
        {
            const double nan = std::numeric_limits<double>::quiet_NaN();
            const double F = S * std::exp(-q * T), X = K * std::exp(-r * T);
            const double sqrt_T = std::sqrt(T);
            const double log_fx = std::log(S / K) + (r - q) * T;
            const double w = is_call ? 1.0 : -1.0;

            IvResult res{IvStatus::Ok, nan, std::max(w * (F - X), 0.0), is_call ? F : X, IV_MIN, IV_MAX};

            // Slack so prices computed by the model itself (rounding) are not rejected
            const double slack = 1e-12 * std::max(1.0, res.max_price);
            if (market < res.min_price - slack || market > res.max_price + slack)
            {
                res.status = IvStatus::OutOfBounds;
                return res;
            }

            double vega = 0.0;
            auto error_at = [&](double sigma)
            {
                const double sd = sigma * sqrt_T;
                double d1, d2;
                if (T < 1e-10)
                    d1 = d2 = log_fx > 0.0 ? 1e15 : (log_fx < 0.0 ? -1e15 : 0.0);
                else
                {
                    d1 = log_fx / sd + 0.5 * sd;
                    d2 = d1 - sd;
                }
                vega = F * utils::norm_pdf(d1) * sqrt_T;
                return w * (F * utils::norm_cdf(w * d1) - X * utils::norm_cdf(w * d2)) - market;
            };

            if (error_at(IV_MIN) >= 0.0)
            {
                res.status = IvStatus::AtLowerBound;
                return res;
            }
            if (error_at(IV_MAX) <= 0.0)
            {
                res.status = IvStatus::AtUpperBound;
                return res;
            }

            // Start at the vega peak (Manaster-Koehler), from which Newton is
            // monotone; near the money use the Brenner-Subrahmanyam estimate.
            const double peak = std::sqrt(2.0 * std::abs(log_fx) / T);
            const double time_value = market - res.min_price;
            const double atm = time_value * utils::SQRT_2PI / (std::sqrt(F * X) * sqrt_T);
            double sigma = std::min(std::max(std::max(peak, atm), 1e-3), 5.0);

            const double sigma_tol = std::max(std::min(tol, 1e-10), 1e-14);
            double dxold = res.hi - res.lo;
            double dx = dxold;
            for (int i = 0; i < max_iter; ++i)
            {
                const double f = error_at(sigma);
                res.vol = sigma;
                if (f == 0.0)
                    return res;
                (f < 0.0 ? res.lo : res.hi) = sigma;
                if (res.hi - res.lo < sigma_tol)
                {
                    res.vol = 0.5 * (res.lo + res.hi);
                    return res;
                }

                const double newton = vega > 0.0 ? sigma - f / vega : -1.0;
                if (vega > 0.0 && newton > res.lo && newton < res.hi &&
                    std::abs(2.0 * f) <= std::abs(dxold * vega))
                {
                    dxold = dx;
                    dx = f / vega;
                    sigma = newton;
                    if (std::abs(dx) < sigma_tol)
                    {
                        res.vol = sigma;
                        return res;
                    }
                }
                else
                {
                    dxold = dx;
                    dx = 0.5 * (res.hi - res.lo);
                    sigma = res.lo + dx;
                }
            }
            res.vol = sigma;
            res.status = IvStatus::NoConvergence;
            return res;
        }
    }
}

#endif // OPTIPRICER_KERNEL_HPP
