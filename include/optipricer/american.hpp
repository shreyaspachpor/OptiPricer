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
            const double u = std::exp(sigma * std::sqrt(dt));
            const double p = (std::exp((r - q) * dt) - 1.0 / u) / (u - 1.0 / u);
            const double disc = std::exp(-r * dt);
            const double pu = disc * p, pd = disc * (1.0 - p);
            const double w = is_call ? 1.0 : -1.0;

            // Node j of level i has spot S * u^(2j - i). Exercise values are stored by the
            // parity of 2j - i, so each level reads one contiguous run (vectorizable).
            const int m = steps - 1;
            const double up = sigma * std::sqrt(dt);
            std::vector<double> exercise[2] = {std::vector<double>(m + 1), std::vector<double>(m + 1)};
            for (int t = 0; t <= 2 * m; ++t)
                exercise[t % 2][t / 2] = w * (S * std::exp((t - m) * up) - K);

            std::vector<double> values(m + 1);
            double *v = values.data();
            for (int j = 0; j <= m; ++j)
            {
                const double s = S * std::exp((2 * j - m) * up);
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
            const int half = n / 2;
            const double extrapolated = 2.0 * bbs_tree(S, K, r, T, sigma, q, is_call, 2 * half) -
                                        bbs_tree(S, K, r, T, sigma, q, is_call, half);
            // Extrapolation noise must not break the hard lower bounds
            const double intrinsic = std::max(is_call ? S - K : K - S, 0.0);
            return std::max({extrapolated, intrinsic, kernel::price(S, K, r, T, sigma, q, is_call)});
        }
    }
}

#endif // OPTIPRICER_AMERICAN_HPP
