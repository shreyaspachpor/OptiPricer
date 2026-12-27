#ifndef OPTIPRICER_GREEKS_CALCULATOR_HPP
#define OPTIPRICER_GREEKS_CALCULATOR_HPP

#include "kernel.hpp"
#include "models.hpp"

namespace optipricer
{
    namespace models
    {
        /**
         * @brief Option Greeks of a Black-Scholes model.
         *
         * All Greeks are computed once, on construction (see kernel::greeks for
         * the formulas and units); the accessors only read them.
         */
        class GreeksCalculator
        {
        private:
            BlackScholesModel model; // by value: no lifetime coupling to the caller
            kernel::Greeks values;

        public:
            explicit GreeksCalculator(const BlackScholesModel &m)
                : model(m),
                  values(kernel::greeks(m.get_underlying_price(), m.get_strike_price(), m.get_risk_free_rate(),
                                        m.get_time_to_maturity(), m.get_volatility(), m.get_dividend_yield())) {}

            const BlackScholesModel &get_model() const { return model; }
            const kernel::Greeks &all() const { return values; }

            double call_delta() const { return values.call_delta; }
            double put_delta() const { return values.put_delta; }
            double gamma() const { return values.gamma; }
            double vega() const { return values.vega; }
            double call_theta() const { return values.call_theta; }
            double put_theta() const { return values.put_theta; }
            double call_rho() const { return values.call_rho; }
            double put_rho() const { return values.put_rho; }
            double vanna() const { return values.vanna; }
            double volga() const { return values.volga; }
            double call_charm() const { return values.call_charm; }
            double put_charm() const { return values.put_charm; }
        };
    }
}

#endif // OPTIPRICER_GREEKS_CALCULATOR_HPP
