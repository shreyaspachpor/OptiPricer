#ifndef OPTIPRICER_VALIDATION_HPP
#define OPTIPRICER_VALIDATION_HPP

#include <cmath>
#include <initializer_list>
#include <stdexcept>
#include <string>

namespace optipricer
{
    namespace validation
    {
        constexpr double MAX_VOLATILITY = 50.0;
        constexpr double MAX_MATURITY = 100.0;
        constexpr double MAX_DIVIDEND_YIELD = 10.0;

        [[noreturn]] inline void fail(const std::string &message, double got)
        {
            throw std::invalid_argument(message + ", got: " + std::to_string(got));
        }

        /// NaN / infinity check shared by every numeric input.
        inline void require_finite(std::initializer_list<double> values, const std::string &what)
        {
            for (double v : values)
            {
                if (std::isnan(v))
                    throw std::invalid_argument(what + " cannot be NaN");
                if (std::isinf(v))
                    throw std::invalid_argument(what + " cannot be infinite");
            }
        }

        inline void require_strike(double strike)
        {
            if (strike <= 0.0)
                fail("Strike price must be positive", strike);
        }

        /// Market inputs shared by the pricing model and the strategies.
        inline void require_market(double S, double sigma, double r, double T, double q)
        {
            if (sigma < 0.0)
                fail("Volatility must be non-negative", sigma);
            if (sigma > MAX_VOLATILITY)
                fail("Volatility seems unreasonably high (>5000%)", sigma);
            if (T <= 0.0)
                fail("Time to maturity must be positive", T);
            if (T > MAX_MATURITY)
                fail("Time to maturity seems unreasonably high (>100 years)", T);
            if (S <= 0.0)
                fail("Underlying price must be positive", S);
            if (q < 0.0)
                fail("Dividend yield must be non-negative", q);
            if (q > MAX_DIVIDEND_YIELD)
                fail("Dividend yield seems unreasonably high (>1000%)", q);
            require_finite({S, sigma, r, T, q}, "Input parameters");
        }

        /**
         * Non-throwing check for the batch kernels, which report bad elements as
         * NaN. Same domain as require_market, except that T == 0 (expired) and
         * S == 0 are accepted so payoff grids can include them.
         */
        inline bool batch_inputs_ok(double S, double K, double r, double T, double sigma, double q)
        {
            return S >= 0.0 && std::isfinite(S) && K > 0.0 && std::isfinite(K) && std::isfinite(r) &&
                   T >= 0.0 && T <= MAX_MATURITY && sigma >= 0.0 && sigma <= MAX_VOLATILITY &&
                   q >= 0.0 && q <= MAX_DIVIDEND_YIELD;
        }
    }
}

#endif // OPTIPRICER_VALIDATION_HPP
