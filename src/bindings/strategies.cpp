#include "bindings.hpp"
#include "optipricer/strategies.hpp"
#include <memory>
#include <pybind11/stl.h>

namespace
{
     /// Constructor (S, volatility, r, T, ...) that warns about percentages
     template <typename Strategy, typename... Rest>
     auto strategy_init()
     {
          return py::init([](double S, double sigma, double r, double T, Rest... rest) {
               std::unique_ptr<Strategy> s(new Strategy(S, sigma, r, T, rest...));
               warn_if_percent(sigma, r, s->get_dividend_yield());
               return s;
          });
     }
}

void bind_strategies(py::module_ &m)
{
     py::module_ strategies = m.def_submodule("strategies", "Options trading strategies");

     py::enum_<optipricer::strategies::OptionType>(strategies, "OptionType")
          .value("CALL", optipricer::strategies::OptionType::CALL)
          .value("PUT", optipricer::strategies::OptionType::PUT);

     py::enum_<optipricer::strategies::PositionType>(strategies, "PositionType")
          .value("LONG", optipricer::strategies::PositionType::LONG)
          .value("SHORT", optipricer::strategies::PositionType::SHORT);

     py::class_<optipricer::strategies::Position>(strategies, "Position")
          .def(py::init<optipricer::strategies::OptionType, optipricer::strategies::PositionType, double, double>(),
               py::arg("option_type"), py::arg("position_type"), py::arg("quantity"), py::arg("strike"))
          .def_readwrite("option_type", &optipricer::strategies::Position::option_type)
          .def_readwrite("position_type", &optipricer::strategies::Position::position_type)
          .def_readwrite("quantity", &optipricer::strategies::Position::quantity)
          .def_readwrite("strike", &optipricer::strategies::Position::strike)
          .def("__repr__", [](const optipricer::strategies::Position &p) {
               std::string o_type = (p.option_type == optipricer::strategies::OptionType::CALL) ? "OptionType.CALL" : "OptionType.PUT";
               std::string p_type = (p.position_type == optipricer::strategies::PositionType::LONG) ? "PositionType.LONG" : "PositionType.SHORT";
               return "Position(option_type=" + o_type +
                      ", position_type=" + p_type +
                      ", quantity=" + format_double(p.quantity) +
                      ", strike=" + format_double(p.strike) + ")";
          });

     py::class_<optipricer::strategies::OptionsStrategy>(strategies, "OptionsStrategy")
          .def(strategy_init<optipricer::strategies::OptionsStrategy, const std::string &, double>(),
               py::arg("underlying_price"), py::arg("volatility"), py::arg("risk_free_rate"),
               py::arg("time_to_maturity"), py::arg("strategy_name"), py::arg("dividend_yield") = 0.0)
          .def("add_position", &optipricer::strategies::OptionsStrategy::add_position,
               "Add a position to the strategy",
               py::arg("option_type"), py::arg("position_type"), py::arg("quantity"), py::arg("strike"))
          .def("total_value", &optipricer::strategies::OptionsStrategy::total_value,
               "Calculate total strategy value")
          .def("total_delta", &optipricer::strategies::OptionsStrategy::total_delta,
               "Calculate total strategy delta")
          .def("total_gamma", &optipricer::strategies::OptionsStrategy::total_gamma,
               "Calculate total strategy gamma")
          .def("total_vega", &optipricer::strategies::OptionsStrategy::total_vega,
               "Calculate total strategy vega")
          .def("total_theta", &optipricer::strategies::OptionsStrategy::total_theta,
               "Calculate total strategy theta")
          .def("total_rho", &optipricer::strategies::OptionsStrategy::total_rho,
               "Calculate total strategy rho")
          .def("total_vanna", &optipricer::strategies::OptionsStrategy::total_vanna,
               "Calculate total strategy vanna")
          .def("total_volga", &optipricer::strategies::OptionsStrategy::total_volga,
               "Calculate total strategy volga")
          .def("total_charm", &optipricer::strategies::OptionsStrategy::total_charm,
               "Calculate total strategy charm")
          .def("payoff_at_expiration", &optipricer::strategies::OptionsStrategy::payoff_at_expiration,
               "Calculate payoff at expiration for given underlying price",
               py::arg("underlying_price"))
          .def("get_positions", &optipricer::strategies::OptionsStrategy::get_positions,
               "Get all positions in the strategy")
          .def("get_name", &optipricer::strategies::OptionsStrategy::get_name,
               "Get strategy name")
          .def("get_dividend_yield", &optipricer::strategies::OptionsStrategy::get_dividend_yield,
               "Get dividend yield")
          .def("get_underlying_price", &optipricer::strategies::OptionsStrategy::get_underlying_price,
               "Get underlying price (spot)")
          .def("get_volatility", &optipricer::strategies::OptionsStrategy::get_volatility,
               "Get volatility")
          .def("get_risk_free_rate", &optipricer::strategies::OptionsStrategy::get_risk_free_rate,
               "Get risk-free rate")
          .def("get_time_to_maturity", &optipricer::strategies::OptionsStrategy::get_time_to_maturity,
               "Get time to maturity in years")
          .def("__repr__", [](const optipricer::strategies::OptionsStrategy &s) {
               std::string pos_str = "[";
               const auto& positions = s.get_positions();
               for (size_t i = 0; i < positions.size(); ++i) {
                    std::string opt_type = (positions[i].option_type == optipricer::strategies::OptionType::CALL) ? "CALL" : "PUT";
                    std::string pos_type = (positions[i].position_type == optipricer::strategies::PositionType::LONG) ? "LONG" : "SHORT";
                    pos_str += "Position(" + opt_type + ", " + pos_type + ", qty=" + format_double(positions[i].quantity) + ", K=" + format_double(positions[i].strike) + ")";
                    if (i < positions.size() - 1) {
                         pos_str += ", ";
                    }
               }
               pos_str += "]";
               return "OptionsStrategy(name=\"" + s.get_name() + "\", positions=" + pos_str + ")";
          });

     // Specific strategy classes
     py::class_<optipricer::strategies::LongCall, optipricer::strategies::OptionsStrategy>(strategies, "LongCall")
          .def(strategy_init<optipricer::strategies::LongCall, double, double, double>(),
               py::arg("underlying_price"), py::arg("volatility"), py::arg("risk_free_rate"),
               py::arg("time_to_maturity"), py::arg("strike"), py::arg("quantity") = 1.0, py::arg("dividend_yield") = 0.0);

     py::class_<optipricer::strategies::ShortCall, optipricer::strategies::OptionsStrategy>(strategies, "ShortCall")
          .def(strategy_init<optipricer::strategies::ShortCall, double, double, double>(),
               py::arg("underlying_price"), py::arg("volatility"), py::arg("risk_free_rate"),
               py::arg("time_to_maturity"), py::arg("strike"), py::arg("quantity") = 1.0, py::arg("dividend_yield") = 0.0);

     py::class_<optipricer::strategies::LongPut, optipricer::strategies::OptionsStrategy>(strategies, "LongPut")
          .def(strategy_init<optipricer::strategies::LongPut, double, double, double>(),
               py::arg("underlying_price"), py::arg("volatility"), py::arg("risk_free_rate"),
               py::arg("time_to_maturity"), py::arg("strike"), py::arg("quantity") = 1.0, py::arg("dividend_yield") = 0.0);

     py::class_<optipricer::strategies::ShortPut, optipricer::strategies::OptionsStrategy>(strategies, "ShortPut")
          .def(strategy_init<optipricer::strategies::ShortPut, double, double, double>(),
               py::arg("underlying_price"), py::arg("volatility"), py::arg("risk_free_rate"),
               py::arg("time_to_maturity"), py::arg("strike"), py::arg("quantity") = 1.0, py::arg("dividend_yield") = 0.0);

     py::class_<optipricer::strategies::LongStraddle, optipricer::strategies::OptionsStrategy>(strategies, "LongStraddle")
          .def(strategy_init<optipricer::strategies::LongStraddle, double, double, double>(),
               py::arg("underlying_price"), py::arg("volatility"), py::arg("risk_free_rate"),
               py::arg("time_to_maturity"), py::arg("strike"), py::arg("quantity") = 1.0, py::arg("dividend_yield") = 0.0);

     py::class_<optipricer::strategies::ShortStraddle, optipricer::strategies::OptionsStrategy>(strategies, "ShortStraddle")
          .def(strategy_init<optipricer::strategies::ShortStraddle, double, double, double>(),
               py::arg("underlying_price"), py::arg("volatility"), py::arg("risk_free_rate"),
               py::arg("time_to_maturity"), py::arg("strike"), py::arg("quantity") = 1.0, py::arg("dividend_yield") = 0.0);

     py::class_<optipricer::strategies::LongStrangle, optipricer::strategies::OptionsStrategy>(strategies, "LongStrangle")
          .def(strategy_init<optipricer::strategies::LongStrangle, double, double, double, double>(),
               py::arg("underlying_price"), py::arg("volatility"), py::arg("risk_free_rate"),
               py::arg("time_to_maturity"), py::arg("put_strike"), py::arg("call_strike"), py::arg("quantity") = 1.0, py::arg("dividend_yield") = 0.0);

     py::class_<optipricer::strategies::ShortStrangle, optipricer::strategies::OptionsStrategy>(strategies, "ShortStrangle")
          .def(strategy_init<optipricer::strategies::ShortStrangle, double, double, double, double>(),
               py::arg("underlying_price"), py::arg("volatility"), py::arg("risk_free_rate"),
               py::arg("time_to_maturity"), py::arg("put_strike"), py::arg("call_strike"), py::arg("quantity") = 1.0, py::arg("dividend_yield") = 0.0);
}
