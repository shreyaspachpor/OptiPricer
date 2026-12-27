#include "bindings.hpp"
#include "optipricer/utils.hpp"

PYBIND11_MODULE(_core, m)
{
     m.doc() = "OptiPricer: A comprehensive options pricing and analysis library";

     // No exception translator here: pybind11 already maps std::invalid_argument to
     // ValueError and std::runtime_error to RuntimeError, and a global one would also
     // intercept the exceptions of every other pybind11 module (it broke matplotlib).

     // Utility functions
     m.def("norm_cdf", &optipricer::utils::norm_cdf, "Standard normal cumulative distribution function",
           py::arg("x"));
     m.def("norm_pdf", &optipricer::utils::norm_pdf, "Standard normal probability density function",
           py::arg("x"));

     bind_models(m);
     bind_strategies(m);
     bind_batch(m);
}
