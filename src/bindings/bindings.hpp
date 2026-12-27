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
