#ifndef OPTIPRICER_AMERICAN_HPP
#define OPTIPRICER_AMERICAN_HPP

#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <vector>
#include "kernel.hpp"
#include "validation.hpp"

namespace optipricer
{
    namespace american
    {
        /// Binomial tree whose last step is replaced by Black-Scholes values (BBS).
        inline double bbs_tree(double S, double K, double r, double T, double sigma, double q,
                               bool is_call, int steps)
        {
            const double dt = T / steps;
            const double up = sigma * std::sqrt(dt); // log of one up-move
            const double p = (std::expm1((r - q) * dt) - std::expm1(-up)) / (2.0 * std::sinh(up));
            const auto spot = [&](int moves)
            { return std::min(S * std::exp(moves * up), 1e300); };
            const double disc = std::exp(-r * dt);
            const double pu = disc * p, pd = disc * (1.0 - p);
            const double w = is_call ? 1.0 : -1.0;

            // Node j of level i has spot S * u^(2j - i). Exercise values are stored by the
            // parity of 2j - i, so each level reads one contiguous run (vectorizable).
            const int m = steps - 1;
            std::vector<double> exercise[2] = {std::vector<double>(m + 1), std::vector<double>(m + 1)};
            for (int t = 0; t <= 2 * m; ++t)
                exercise[t % 2][t / 2] = w * (spot(t - m) - K);

            std::vector<double> values(m + 1);
            double *v = values.data();
            for (int j = 0; j <= m; ++j)
            {
                const double s = spot(2 * j - m);
                v[j] = std::max(w * (s - K), kernel::price(s, K, r, dt, sigma, q, is_call));
            }
            for (int i = m - 1; i >= 0; --i)
            {
                const int t0 = m - i;
                const double *now = exercise[t0 % 2].data() + t0 / 2;
                for (int j = 0; j <= i; ++j)
                {
                    const double hold = pu * v[j + 1] + pd * v[j];
                    v[j] = now[j] > hold ? now[j] : hold;
                }
            }
            return v[0];
        }

        /// American option value: BBS tree with Richardson extrapolation (BBSR).
        inline double price(double S, double K, double r, double T, double sigma, double q,
                            bool is_call, int steps)
        {
            validation::require_strike(K);
            validation::require_market(S, sigma, r, T, q);
            validation::require_finite({K}, "Input parameters");
            if (steps < 2 || steps > 20000)
                throw std::invalid_argument("steps must be between 2 and 20000, got: " + std::to_string(steps));

            // Risk-neutral probabilities stay in (0, 1) only if sigma^2 > (r-q)^2 dt.
            const double needed = 4.0 * (r - q) * (r - q) * T / (sigma * sigma);
            if (!(needed < 20000.0))
                throw std::invalid_argument("Volatility is too small relative to the carry for the binomial tree, got: " +
                                            std::to_string(sigma));
            const int n = std::max({steps, static_cast<int>(needed) + 2, 4});
            const double intrinsic = std::max(is_call ? S - K : K - S, 0.0);
            const double floor = std::max(intrinsic, kernel::price(S, K, r, T, sigma, q, is_call));
            const double sd = sigma * std::sqrt(T);
            if (sd < 1e-9)
                return floor; // no time value left

            const int half = n / 2;
            const auto extrapolated = [&](double s, double k, double rate, double yield, bool call)
            {
                return 2.0 * bbs_tree(s, k, rate, T, sigma, yield, call, 2 * half) -
                       bbs_tree(s, k, rate, T, sigma, yield, call, half);
            };
            // With an extreme volatility the call's top nodes overflow. Put-call symmetry prices it
            // as a put, which is bounded by its strike.
            const bool overflow = std::fabs(std::log(S / K)) + sd * std::sqrt(static_cast<double>(n)) > 500.0;
            const double value = is_call && overflow ? S * extrapolated(K / S, 1.0, q, r, false)
                                 : overflow          ? K * extrapolated(S / K, 1.0, r, q, false)
                                                     : extrapolated(S, K, r, q, is_call);
            // Extrapolation noise must not break the hard bounds
            const double ceiling = is_call ? S : K * std::max(1.0, std::exp(-r * T));
            return std::min(std::max(value, floor), ceiling);
        }
    }
}

#endif // OPTIPRICER_AMERICAN_HPP
