#ifndef OPTIPRICER_MODELS_HPP
#define OPTIPRICER_MODELS_HPP

#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <string>
#include <limits>
#include "utils.hpp"

namespace optipricer
{
    namespace models
    {
        class BlackScholesModel
        {
        private:
            double strike_price;
            double volatility;
            double risk_free_rate;
            double time_to_maturity;
            double underlying_price;
            double dividend_yield;

            void validate_inputs() const
            {
                if (strike_price <= 0.0)
                {
                    throw std::invalid_argument("Strike price must be positive, got: " + std::to_string(strike_price));
                }
                if (volatility < 0.0)
                {
                    throw std::invalid_argument("Volatility must be non-negative, got: " + std::to_string(volatility));
                }
                if (volatility > 50.0)
                {
                    throw std::invalid_argument("Volatility seems unreasonably high (>5000%), got: " + std::to_string(volatility));
                }
                if (time_to_maturity <= 0.0)
                {
                    throw std::invalid_argument("Time to maturity must be positive, got: " + std::to_string(time_to_maturity));
                }
                if (time_to_maturity > 100.0)
                {
                    throw std::invalid_argument("Time to maturity seems unreasonably high (>100 years), got: " + std::to_string(time_to_maturity));
                }
                if (underlying_price <= 0.0)
                {
                    throw std::invalid_argument("Underlying price must be positive, got: " + std::to_string(underlying_price));
                }
                if (dividend_yield < 0.0)
                {
                    throw std::invalid_argument("Dividend yield must be non-negative, got: " + std::to_string(dividend_yield));
                }
                if (dividend_yield > 10.0)
                {
                    throw std::invalid_argument("Dividend yield seems unreasonably high (>1000%), got: " + std::to_string(dividend_yield));
                }
                if (std::isnan(strike_price) || std::isnan(volatility) || std::isnan(risk_free_rate) ||
                    std::isnan(time_to_maturity) || std::isnan(underlying_price) || std::isnan(dividend_yield))
                {
                    throw std::invalid_argument("Input parameters cannot be NaN");
                }
                if (std::isinf(strike_price) || std::isinf(volatility) || std::isinf(risk_free_rate) ||
                    std::isinf(time_to_maturity) || std::isinf(underlying_price) || std::isinf(dividend_yield))
                {
                    throw std::invalid_argument("Input parameters cannot be infinite");
                }
            }

        public:
            BlackScholesModel(double K, double sigma, double r, double T, double S, double q = 0.0)
                : strike_price(K), volatility(sigma), risk_free_rate(r),
                  time_to_maturity(T), underlying_price(S), dividend_yield(q)
            {
                validate_inputs();
            }

            double d1() const
            {
                // Handle edge case where volatility is very small or time to maturity is very small
                if (volatility < 1e-10 || time_to_maturity < 1e-10)
                {
                    double discounted_strike = strike_price * std::exp(-risk_free_rate * time_to_maturity);
                    double discounted_underlying = underlying_price * std::exp(-dividend_yield * time_to_maturity);
                    if (discounted_underlying > discounted_strike)
                    {
                        return 1e15; // Represents +infinity
                    }
                    else if (discounted_underlying < discounted_strike)
                    {
                        return -1e15; // Represents -infinity
                    }
                    else
                    {
                        return 0.0;
                    }
                }

                double sqrt_T = std::sqrt(time_to_maturity);
                double vol_sqrt_T = volatility * sqrt_T;

                return (std::log(underlying_price / strike_price) +
                        (risk_free_rate - dividend_yield + 0.5 * volatility * volatility) * time_to_maturity) /
                       vol_sqrt_T;
            }

            double d2() const
            {
                if (volatility < 1e-10 || time_to_maturity < 1e-10)
                {
                    return d1();
                }
                return d1() - volatility * std::sqrt(time_to_maturity);
            }

            double call_price() const
            {
                try
                {
                    double D1 = d1();
                    double D2 = d2();
                    double discount_factor = std::exp(-risk_free_rate * time_to_maturity);
                    double div_discount = std::exp(-dividend_yield * time_to_maturity);

                    // Check for overflow/underflow
                    if (std::isinf(discount_factor) || std::isnan(discount_factor) ||
                        std::isinf(div_discount) || std::isnan(div_discount))
                    {
                        throw std::runtime_error("Discount factor calculation resulted in invalid value");
                    }

                    return underlying_price * div_discount * utils::norm_cdf(D1) -
                           strike_price * discount_factor * utils::norm_cdf(D2);
                }
                catch (const std::exception &e)
                {
                    throw std::runtime_error("Error calculating call price: " + std::string(e.what()));
                }
            }

            double put_price() const
            {
                try
                {
                    double D1 = d1();
                    double D2 = d2();
                    double discount_factor = std::exp(-risk_free_rate * time_to_maturity);
                    double div_discount = std::exp(-dividend_yield * time_to_maturity);

                    // Check for overflow/underflow
                    if (std::isinf(discount_factor) || std::isnan(discount_factor) ||
                        std::isinf(div_discount) || std::isnan(div_discount))
                    {
                        throw std::runtime_error("Discount factor calculation resulted in invalid value");
                    }

                    return strike_price * discount_factor * utils::norm_cdf(-D2) -
                           underlying_price * div_discount * utils::norm_cdf(-D1);
                }
                catch (const std::exception &e)
                {
                    throw std::runtime_error("Error calculating put price: " + std::string(e.what()));
                }
            }

            // Getters for model parameters
            double get_strike_price() const { return strike_price; }
            double get_volatility() const { return volatility; }
            double get_risk_free_rate() const { return risk_free_rate; }
            double get_time_to_maturity() const { return time_to_maturity; }
            double get_underlying_price() const { return underlying_price; }
            double get_dividend_yield() const { return dividend_yield; }
        };

        /**
         * @brief Calculates the implied volatility for an option.
         *
         * Safeguarded Newton-Raphson (vega derivative) inside a bisection bracket
         * [1e-6, 50.0]. The bracket is always maintained, so convergence is
         * guaranteed for any price strictly between the model prices at the
         * bracket ends. Converges on the volatility step / bracket width
         * (|d sigma| < min(tol, 1e-10)), not on absolute price error.
         *
         * Throws std::invalid_argument for bad inputs, prices outside the
         * no-arbitrage bounds, or prices at the lower/upper bound (no unique
         * IV); std::runtime_error if max_iter is exhausted.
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
            if (!std::isfinite(market_price) || market_price <= 0.0)
            {
                throw std::invalid_argument("Market price must be positive and finite, got: " + std::to_string(market_price) +
                                            " (a price of zero sits at the no-arbitrage lower bound and has no unique implied volatility)");
            }
            if (!std::isfinite(strike_price) || strike_price <= 0.0)
            {
                throw std::invalid_argument("Strike price must be positive and finite, got: " + std::to_string(strike_price));
            }
            if (!std::isfinite(time_to_maturity) || time_to_maturity <= 0.0)
            {
                throw std::invalid_argument("Time to maturity must be positive and finite, got: " + std::to_string(time_to_maturity));
            }
            if (!std::isfinite(underlying_price) || underlying_price <= 0.0)
            {
                throw std::invalid_argument("Underlying price must be positive and finite, got: " + std::to_string(underlying_price));
            }
            if (!std::isfinite(dividend_yield) || dividend_yield < 0.0)
            {
                throw std::invalid_argument("Dividend yield must be non-negative and finite, got: " + std::to_string(dividend_yield));
            }
            if (!std::isfinite(risk_free_rate))
            {
                throw std::invalid_argument("Risk-free rate must be finite, got: " + std::to_string(risk_free_rate));
            }
            if (!std::isfinite(tol) || tol <= 0.0)
            {
                throw std::invalid_argument("Tolerance must be positive and finite, got: " + std::to_string(tol));
            }
            if (max_iter <= 0)
            {
                throw std::invalid_argument("max_iter must be positive, got: " + std::to_string(max_iter));
            }

            const double discount_factor = std::exp(-risk_free_rate * time_to_maturity);
            const double div_discount = std::exp(-dividend_yield * time_to_maturity);

            // No-arbitrage bounds
            double min_price = 0.0;
            double max_price = 0.0;
            if (is_call)
            {
                min_price = std::max(underlying_price * div_discount - strike_price * discount_factor, 0.0);
                max_price = underlying_price * div_discount;
            }
            else
            {
                min_price = std::max(strike_price * discount_factor - underlying_price * div_discount, 0.0);
                max_price = strike_price * discount_factor;
            }

            // Small slack so prices computed by the model itself (rounding) are not rejected
            const double slack = 1e-12 * std::max(1.0, max_price);
            if (market_price < min_price - slack || market_price > max_price + slack)
            {
                throw std::invalid_argument("Market price " + std::to_string(market_price) +
                                            " is outside theoretical Black-Scholes bounds [" +
                                            std::to_string(min_price) + ", " + std::to_string(max_price) + "]");
            }

            auto price_at = [&](double sig, double &vega)
            {
                BlackScholesModel m(strike_price, sig, risk_free_rate, time_to_maturity, underlying_price, dividend_yield);
                vega = underlying_price * div_discount * utils::norm_pdf(m.d1()) * std::sqrt(time_to_maturity);
                return is_call ? m.call_price() : m.put_price();
            };

            double lo = 1e-6;
            double hi = 50.0; // matches BlackScholesModel's maximum volatility
            double vega = 0.0;

            if (price_at(lo, vega) - market_price >= 0.0)
            {
                throw std::invalid_argument("Market price " + std::to_string(market_price) +
                                            " is at or below the model price for the minimum volatility (essentially the intrinsic/lower bound " +
                                            std::to_string(min_price) + "); implied volatility is not uniquely defined");
            }
            if (price_at(hi, vega) - market_price <= 0.0)
            {
                throw std::invalid_argument("Market price " + std::to_string(market_price) +
                                            " is at or above the model price for the maximum supported volatility (50.0, upper bound " +
                                            std::to_string(max_price) + "); implied volatility is not uniquely defined");
            }

            const double sigma_tol = std::max(std::min(tol, 1e-10), 1e-14);

            // Safeguarded Newton (rtsafe): f(lo) < 0 < f(hi) with f = model - market
            double sigma = 0.5;
            double dxold = hi - lo;
            double dx = dxold;
            for (int i = 0; i < max_iter; ++i)
            {
                double f = price_at(sigma, vega) - market_price;
                if (f == 0.0)
                {
                    return sigma;
                }
                if (f < 0.0)
                {
                    lo = sigma;
                }
                else
                {
                    hi = sigma;
                }
                if (hi - lo < sigma_tol)
                {
                    return 0.5 * (lo + hi);
                }

                double newton = (vega > 0.0) ? sigma - f / vega : -1.0;
                if (vega > 0.0 && newton > lo && newton < hi && std::abs(2.0 * f) <= std::abs(dxold * vega))
                {
                    dxold = dx;
                    dx = f / vega;
                    sigma = newton;
                    if (std::abs(dx) < sigma_tol)
                    {
                        return sigma;
                    }
                }
                else
                {
                    dxold = dx;
                    dx = 0.5 * (hi - lo);
                    sigma = lo + dx;
                }
            }

            throw std::runtime_error("Implied volatility solver did not converge within " + std::to_string(max_iter) +
                                     " iterations (last estimate " + std::to_string(sigma) + ", bracket [" +
                                     std::to_string(lo) + ", " + std::to_string(hi) + "])");
        }
    }
}

#endif // OPTIPRICER_MODELS_HPP