#ifndef OPTIPRICER_MODELS_HPP
#define OPTIPRICER_MODELS_HPP

#include <stdexcept>
#include <string>
#include "kernel.hpp"
#include "validation.hpp"

namespace optipricer
{
    namespace models
    {
        /// Validated Black-Scholes-Merton inputs plus the prices they imply.
        class BlackScholesModel
        {
        private:
            double strike_price;
            double volatility;
            double risk_free_rate;
            double time_to_maturity;
            double underlying_price;
            double dividend_yield;

            kernel::Terms terms() const
            {
                return kernel::terms(underlying_price, strike_price, risk_free_rate,
                                     time_to_maturity, volatility, dividend_yield);
            }

            double price(bool is_call) const
            {
                const double value = kernel::price(terms(), is_call);
                if (!std::isfinite(value))
                {
                    throw std::runtime_error(std::string("Error calculating ") + (is_call ? "call" : "put") +
                                             " price: discount factor calculation resulted in invalid value");
                }
                return value;
            }

        public:
            BlackScholesModel(double K, double sigma, double r, double T, double S, double q = 0.0)
                : strike_price(K), volatility(sigma), risk_free_rate(r),
                  time_to_maturity(T), underlying_price(S), dividend_yield(q)
            {
                validation::require_strike(K);
                validation::require_market(S, sigma, r, T, q);
                validation::require_finite({K}, "Input parameters");
            }

            double d1() const { return terms().d1; }
            double d2() const { return terms().d2; }
            double call_price() const { return price(true); }
            double put_price() const { return price(false); }

            double get_strike_price() const { return strike_price; }
            double get_volatility() const { return volatility; }
            double get_risk_free_rate() const { return risk_free_rate; }
            double get_time_to_maturity() const { return time_to_maturity; }
            double get_underlying_price() const { return underlying_price; }
            double get_dividend_yield() const { return dividend_yield; }
        };

        /**
         * @brief Implied volatility of an option; see kernel::implied_vol.
         *
         * Throws std::invalid_argument for bad inputs, prices outside the
         * no-arbitrage bounds, or prices at a bound (no unique IV);
         * std::runtime_error if max_iter is exhausted.
         */
        inline double calculate_implied_volatility(
            double market_price,
            double strike_price,
            double risk_free_rate,
            double time_to_maturity,
            double underlying_price,
            double dividend_yield,
            bool is_call,
            double tol = 1e-6,
            int max_iter = 100)
        {
            auto positive = [](double v, const char *name, const char *note = "")
            {
                if (!std::isfinite(v) || v <= 0.0)
                    throw std::invalid_argument(std::string(name) + " must be positive and finite, got: " +
                                                std::to_string(v) + note);
            };
            positive(market_price, "Market price",
                     " (a price of zero sits at the no-arbitrage lower bound and has no unique implied volatility)");
            positive(strike_price, "Strike price");
            positive(time_to_maturity, "Time to maturity");
            positive(underlying_price, "Underlying price");
            positive(tol, "Tolerance");
            if (!std::isfinite(dividend_yield) || dividend_yield < 0.0)
                validation::fail("Dividend yield must be non-negative and finite", dividend_yield);
            if (!std::isfinite(risk_free_rate))
                validation::fail("Risk-free rate must be finite", risk_free_rate);
            if (max_iter <= 0)
                throw std::invalid_argument("max_iter must be positive, got: " + std::to_string(max_iter));

            const kernel::IvResult res = kernel::implied_vol(
                market_price, underlying_price, strike_price, risk_free_rate,
                time_to_maturity, dividend_yield, is_call, tol, max_iter);

            const std::string price = "Market price " + std::to_string(market_price);
            switch (res.status)
            {
            case kernel::IvStatus::OutOfBounds:
                throw std::invalid_argument(price + " is outside theoretical Black-Scholes bounds [" +
                                            std::to_string(res.min_price) + ", " + std::to_string(res.max_price) + "]");
            case kernel::IvStatus::AtLowerBound:
                throw std::invalid_argument(price + " is at or below the model price for the minimum volatility "
                                                    "(essentially the intrinsic/lower bound " +
                                            std::to_string(res.min_price) + "); implied volatility is not uniquely defined");
            case kernel::IvStatus::AtUpperBound:
                throw std::invalid_argument(price + " is at or above the model price for the maximum supported "
                                                    "volatility (50.0, upper bound " +
                                            std::to_string(res.max_price) + "); implied volatility is not uniquely defined");
            case kernel::IvStatus::NoConvergence:
                throw std::runtime_error("Implied volatility solver did not converge within " + std::to_string(max_iter) +
                                         " iterations (last estimate " + std::to_string(res.vol) + ", bracket [" +
                                         std::to_string(res.lo) + ", " + std::to_string(res.hi) + "])");
            case kernel::IvStatus::Ok:
                break;
            }
            return res.vol;
        }
    }
}

#endif // OPTIPRICER_MODELS_HPP
