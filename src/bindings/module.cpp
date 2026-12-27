#include "bindings.hpp"
#include "optipricer/utils.hpp"

PYBIND11_MODULE(_core, m)
{
     m.doc() = "OptiPricer: A comprehensive options pricing and analysis library";

     py::register_exception_translator([](std::exception_ptr p)
                                       {
        try {
            if (p) std::rethrow_exception(p);
        } catch (const std::invalid_argument &e) {
            PyErr_SetString(PyExc_ValueError, e.what());
        } catch (const std::runtime_error &e) {
            PyErr_SetString(PyExc_RuntimeError, e.what());
        } });

     // Utility functions
     m.def("norm_cdf", &optipricer::utils::norm_cdf, "Standard normal cumulative distribution function",
           py::arg("x"));
     m.def("norm_pdf", &optipricer::utils::norm_pdf, "Standard normal probability density function",
           py::arg("x"));

     bind_models(m);
     bind_strategies(m);
     bind_batch(m);
}
