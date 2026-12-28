#ifndef OPTIPRICER_BINDINGS_HPP
#define OPTIPRICER_BINDINGS_HPP

#include <iomanip>
#include <pybind11/pybind11.h>
#include <sstream>
#include <string>

namespace py = pybind11;

void bind_models(py::module_ &m);
void bind_strategies(py::module_ &m);
void bind_batch(py::module_ &m);

/// Volatility above 500%, or rates above 100%, are most likely percentages: warn, in Python's way.
inline void warn_if_percent(double vol, double r, double q) {
    if (!(vol > 5.0 || r > 1.0 || r < -1.0 || q > 1.0))
        return;
    const py::object warn = py::module_::import("optipricer._checks").attr("warn_percent");
    if (vol > 5.0) warn("vol", vol);
    if (r > 1.0 || r < -1.0) warn("r", r);
    if (q > 1.0) warn("q", q);
}

/// Fixed-point number without trailing zeros, for __repr__.
inline std::string format_double(double val, int precision = 4) {
    std::ostringstream out;
    out << std::fixed << std::setprecision(precision) << val;
    std::string str = out.str();
    size_t dot = str.find('.');
    if (dot != std::string::npos) {
        while (str.back() == '0') {
            str.pop_back();
        }
        if (str.back() == '.') {
            str.pop_back();
        }
    }
    return str;
}

#endif // OPTIPRICER_BINDINGS_HPP
