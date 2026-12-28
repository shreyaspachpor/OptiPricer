#include "bindings.hpp"
#include "optipricer/american.hpp"
#include "optipricer/greeks.hpp"
#include "optipricer/models.hpp"

void bind_models(py::module_ &m)
{
     py::module_ models = m.def_submodule("models", "Options pricing models");

     py::class_<optipricer::models::BlackScholesModel>(models, "BlackScholesModel")
          .def(py::init([](double K, double sigma, double r, double T, double S, double q) {
                    const optipricer::models::BlackScholesModel model(K, sigma, r, T, S, q);
                    warn_if_percent(sigma, r, q);
                    return model;
               }),
               "Initialize Black-Scholes model\n\n"
               "Parameters:\n"
               "  strike_price: Option strike price (K) - must be positive\n"
               "  volatility: Annualized volatility (sigma) - must be non-negative\n"
               "  risk_free_rate: Risk-free interest rate (r) - annualized\n"
               "  time_to_maturity: Time to expiration (T) in years - must be positive\n"
               "  underlying_price: Current underlying asset price (S) - must be positive\n"
               "  dividend_yield: Annual dividend yield (q) - must be non-negative (defaults to 0.0)\n\n"
               "Raises:\n"
               "  ValueError: If any parameter is invalid (negative, zero, NaN, or infinite)",
               py::arg("strike_price"), py::arg("volatility"), py::arg("risk_free_rate"),
               py::arg("time_to_maturity"), py::arg("underlying_price"), py::arg("dividend_yield") = 0.0)
          .def("d1", &optipricer::models::BlackScholesModel::d1,
               "Calculate d1 parameter")
          .def("d2", &optipricer::models::BlackScholesModel::d2,
               "Calculate d2 parameter")
          .def("call_price", &optipricer::models::BlackScholesModel::call_price,
               "Calculate call option price")
          .def("put_price", &optipricer::models::BlackScholesModel::put_price,
               "Calculate put option price")
          .def("get_strike_price", &optipricer::models::BlackScholesModel::get_strike_price,
               "Get strike price")
          .def("get_volatility", &optipricer::models::BlackScholesModel::get_volatility,
               "Get volatility")
          .def("get_risk_free_rate", &optipricer::models::BlackScholesModel::get_risk_free_rate,
               "Get risk-free rate")
          .def("get_time_to_maturity", &optipricer::models::BlackScholesModel::get_time_to_maturity,
               "Get time to maturity")
          .def("get_underlying_price", &optipricer::models::BlackScholesModel::get_underlying_price,
               "Get underlying price")
          .def("get_dividend_yield", &optipricer::models::BlackScholesModel::get_dividend_yield,
               "Get dividend yield")
          .def("__repr__", [](const optipricer::models::BlackScholesModel &model) {
               return "BlackScholesModel(strike_price=" + format_double(model.get_strike_price()) +
                      ", volatility=" + format_double(model.get_volatility()) +
                      ", risk_free_rate=" + format_double(model.get_risk_free_rate()) +
                      ", time_to_maturity=" + format_double(model.get_time_to_maturity()) +
                      ", underlying_price=" + format_double(model.get_underlying_price()) +
                      ", dividend_yield=" + format_double(model.get_dividend_yield()) + ")";
          });

     models.def("calculate_implied_volatility",
                [](double market, double K, double r, double T, double S, double q, bool is_call, double tol, int max_iter) {
                     const double vol = optipricer::models::calculate_implied_volatility(market, K, r, T, S, q, is_call, tol, max_iter);
                     warn_if_percent(0.0, r, q);
                     return vol;
                },
                "Calculate implied volatility for an option",
                py::arg("market_price"), py::arg("strike_price"), py::arg("risk_free_rate"),
                py::arg("time_to_maturity"), py::arg("underlying_price"), py::arg("dividend_yield") = 0.0,
                py::arg("is_call") = true, py::arg("tol") = 1e-6, py::arg("max_iter") = 100);

     py::class_<optipricer::models::GreeksCalculator>(models, "GreeksCalculator")
          .def(py::init<const optipricer::models::BlackScholesModel &>(),
               "Initialize Greeks calculator with Black-Scholes model",
               py::arg("model"))
          .def("call_delta", &optipricer::models::GreeksCalculator::call_delta,
               "Calculate call option delta")
          .def("put_delta", &optipricer::models::GreeksCalculator::put_delta,
               "Calculate put option delta")
          .def("gamma", &optipricer::models::GreeksCalculator::gamma,
               "Calculate gamma")
          .def("vega", &optipricer::models::GreeksCalculator::vega,
               "Calculate vega")
          .def("call_theta", &optipricer::models::GreeksCalculator::call_theta,
               "Calculate call option theta")
          .def("put_theta", &optipricer::models::GreeksCalculator::put_theta,
               "Calculate put option theta")
          .def("call_rho", &optipricer::models::GreeksCalculator::call_rho,
               "Calculate call option rho")
          .def("put_rho", &optipricer::models::GreeksCalculator::put_rho,
               "Calculate put option rho")
          .def("vanna", &optipricer::models::GreeksCalculator::vanna,
               "Calculate vanna (dDelta/dVol)")
          .def("volga", &optipricer::models::GreeksCalculator::volga,
               "Calculate volga/vomma (d²Price/dVol²)")
          .def("call_charm", &optipricer::models::GreeksCalculator::call_charm,
               "Calculate call charm (delta decay per day)")
          .def("put_charm", &optipricer::models::GreeksCalculator::put_charm,
               "Calculate put charm (delta decay per day)")
          .def("__repr__", [](const optipricer::models::GreeksCalculator &calc) {
               const auto& model = calc.get_model();
               return "GreeksCalculator(model=BlackScholesModel(S=" + format_double(model.get_underlying_price()) +
                      ", K=" + format_double(model.get_strike_price()) +
                      ", vol=" + format_double(model.get_volatility()) +
                      ", r=" + format_double(model.get_risk_free_rate()) +
                      ", T=" + format_double(model.get_time_to_maturity()) +
                      ", q=" + format_double(model.get_dividend_yield()) + "))";  
          });

     models.def("american_price",
                [](double S, double K, double r, double T, double sigma, double q, bool is_call, int steps) {
                     const double value = optipricer::american::price(S, K, r, T, sigma, q, is_call, steps);
                     warn_if_percent(sigma, r, q);
                     return value;
                },
                "American option value (BBSR binomial tree)",
                py::arg("underlying_price"), py::arg("strike_price"), py::arg("risk_free_rate"),
                py::arg("time_to_maturity"), py::arg("volatility"), py::arg("dividend_yield"),
                py::arg("is_call"), py::arg("steps"));

     // Same as BlackScholesModel(...).call_price() without creating a Python object
     models.def("european_price", [](double S, double K, double r, double T, double sigma, double q, bool is_call) {
               const optipricer::models::BlackScholesModel model(K, sigma, r, T, S, q);
               warn_if_percent(sigma, r, q);
               return is_call ? model.call_price() : model.put_price();
          },
          py::arg("underlying_price"), py::arg("strike_price"), py::arg("risk_free_rate"),
          py::arg("time_to_maturity"), py::arg("volatility"), py::arg("dividend_yield"), py::arg("is_call"));

     models.def("european_greeks", [](double S, double K, double r, double T, double sigma, double q) {
               const optipricer::models::BlackScholesModel model(K, sigma, r, T, S, q);
               warn_if_percent(sigma, r, q);
               const auto g = optipricer::models::GreeksCalculator(model).all();
               py::dict out;
               out["call_delta"] = g.call_delta;
               out["put_delta"] = g.put_delta;
               out["gamma"] = g.gamma;
               out["vega"] = g.vega;
               out["call_theta"] = g.call_theta;
               out["put_theta"] = g.put_theta;
               out["call_rho"] = g.call_rho;
               out["put_rho"] = g.put_rho;
               out["vanna"] = g.vanna;
               out["volga"] = g.volga;
               out["call_charm"] = g.call_charm;
               out["put_charm"] = g.put_charm;
               return out;
          },
          py::arg("underlying_price"), py::arg("strike_price"), py::arg("risk_free_rate"),
          py::arg("time_to_maturity"), py::arg("volatility"), py::arg("dividend_yield"));
}
