#include "bindings.hpp"
#include "optipricer/simd.hpp"
#include <algorithm>
#include <cstdint>
#include <pybind11/numpy.h>
#include <pybind11/stl.h>
#include <system_error>
#include <thread>
#include <vector>

namespace simd = optipricer::simd;

namespace
{
     using Array = py::array_t<double, py::array::c_style | py::array::forcecast>;
     using Shape = std::vector<py::ssize_t>;

     constexpr double NaN = std::numeric_limits<double>::quiet_NaN();
     constexpr py::ssize_t MIN_CHUNK = 16384; // options per thread, below which starting one costs more than it saves
     constexpr unsigned MAX_THREADS = 8;

     /// NumPy broadcasting: the common shape and its element count.
     struct Grid
     {
          Shape shape;
          py::ssize_t n = 1;

          explicit Grid(std::initializer_list<const Array *> arrays)
          {
               for (const Array *a : arrays)
                    shape.resize(std::max(shape.size(), static_cast<std::size_t>(a->ndim())), 1);
               for (const Array *a : arrays)
               {
                    const std::size_t skip = shape.size() - a->ndim();
                    for (py::ssize_t d = 0; d < a->ndim(); ++d)
                    {
                         py::ssize_t &have = shape[skip + d];
                         const py::ssize_t want = a->shape(d);
                         if (have == 1)
                              have = want;
                         else if (want != 1 && want != have)
                              throw std::invalid_argument("input arrays could not be broadcast together");
                    }
               }
               for (py::ssize_t s : shape)
                    n *= s;
          }
     };

     /// Input seen through the grid: one repeated value, the caller's memory, or an expanded copy.
     class Column
     {
          const double *data;
          bool repeated;
          std::vector<double> copy;

     public:
          Column(const Array &a, const Grid &grid) : data(a.data()), repeated(a.size() == 1)
          {
               if (repeated || a.size() == grid.n)
                    return; // same count under broadcasting means the same order
               copy.resize(static_cast<std::size_t>(grid.n));
               const int nd = static_cast<int>(grid.shape.size()), skip = nd - static_cast<int>(a.ndim());
               Shape step(nd, 0), at(nd, 0);
               for (int d = skip; d < nd; ++d)
                    step[d] = a.shape(d - skip) == 1 ? 0 : a.strides(d - skip) / static_cast<py::ssize_t>(sizeof(double));
               const double *p = data;
               for (double &out : copy)
               {
                    out = *p;
                    for (int d = nd - 1; d >= 0; --d)
                    {
                         p += step[d];
                         if (++at[d] < grid.shape[d])
                              break;
                         p -= step[d] * grid.shape[d];
                         at[d] = 0;
                    }
               }
               data = copy.data();
          }
          Column(const Column &) = delete;

          double operator[](py::ssize_t i) const { return data[repeated ? 0 : i]; }
          void load(py::ssize_t begin, int n, double *out) const
          {
               if (repeated)
                    std::fill(out, out + n, data[0]);
               else
                    std::copy(data + begin, data + begin + n, out);
          }
     };

     /// Run body(begin, end) over [0, n), split over threads when n is large. body must not throw.
     template <typename Body>
     void parallel_for(py::ssize_t n, py::ssize_t min_chunk, const Body &body)
     {
          static const unsigned cores = std::max(1u, std::min(MAX_THREADS, std::thread::hardware_concurrency()));
          const py::ssize_t parts = std::max<py::ssize_t>(1, std::min<py::ssize_t>(cores, n / min_chunk));
          std::vector<std::thread> pool;
          pool.reserve(static_cast<std::size_t>(parts));
          for (py::ssize_t p = 1; p < parts; ++p)
          {
               const py::ssize_t begin = n * p / parts, end = n * (p + 1) / parts;
               try
               {
                    pool.emplace_back([&body, begin, end] { body(begin, end); });
               }
               catch (const std::system_error &)
               {
                    body(begin, end); // no thread available: do the work here
               }
          }
          body(0, n / parts);
          for (auto &t : pool)
               t.join();
     }

     /// parallel_for in steps of simd::BLOCK: body(begin, count)
     template <typename Body>
     void for_blocks(py::ssize_t n, py::ssize_t min_chunk, const Body &body)
     {
          parallel_for(n, min_chunk, [&body](py::ssize_t begin, py::ssize_t end) {
               for (py::ssize_t i = begin; i < end; i += simd::BLOCK)
                    body(i, static_cast<int>(std::min<py::ssize_t>(simd::BLOCK, end - i)));
          });
     }

     Shape stacked(int rows, const Shape &shape)
     {
          Shape out{rows};
          out.insert(out.end(), shape.begin(), shape.end());
          return out;
     }

     /// Checks the first element only: arrays given in percent are so throughout
     double first(const Array &a) { return a.size() ? *a.data() : 0.0; }

     Array price(Array S_, Array K_, Array r_, Array T_, Array vol_, Array q_, Array call_)
     {
          warn_if_percent(first(vol_), first(r_), first(q_));
          const Grid grid{&S_, &K_, &r_, &T_, &vol_, &q_, &call_};
          const Column S(S_, grid), K(K_, grid), r(r_, grid), T(T_, grid), vol(vol_, grid), q(q_, grid), call(call_, grid);
          Array out(grid.shape);
          double *o = out.mutable_data();
          py::gil_scoped_release nogil;
          for_blocks(grid.n, MIN_CHUNK, [&](py::ssize_t i, int n) {
               simd::Block b;
               S.load(i, n, b.S), K.load(i, n, b.K), r.load(i, n, b.r), T.load(i, n, b.T);
               vol.load(i, n, b.vol), q.load(i, n, b.q), call.load(i, n, b.call);
               simd::price(b, n, o + i);
          });
          return out;
     }

     Array greeks(Array S_, Array K_, Array r_, Array T_, Array vol_, Array q_)
     {
          warn_if_percent(first(vol_), first(r_), first(q_));
          const Grid grid{&S_, &K_, &r_, &T_, &vol_, &q_};
          const Column S(S_, grid), K(K_, grid), r(r_, grid), T(T_, grid), vol(vol_, grid), q(q_, grid);
          Array out(stacked(simd::GREEKS, grid.shape));
          double *o = out.mutable_data();
          py::gil_scoped_release nogil;
          for_blocks(grid.n, MIN_CHUNK / 2, [&](py::ssize_t i, int n) {
               simd::Block b;
               double g[simd::GREEKS][simd::BLOCK];
               S.load(i, n, b.S), K.load(i, n, b.K), r.load(i, n, b.r), T.load(i, n, b.T);
               vol.load(i, n, b.vol), q.load(i, n, b.q);
               simd::greeks(b, n, g);
               for (int j = 0; j < simd::GREEKS; ++j)
                    std::copy(g[j], g[j] + n, o + j * grid.n + i);
          });
          return out;
     }

     Array implied_vol(Array price_, Array S_, Array K_, Array r_, Array T_, Array q_, Array call_)
     {
          warn_if_percent(0.0, first(r_), first(q_));
          const Grid grid{&price_, &S_, &K_, &r_, &T_, &q_, &call_};
          const Column market(price_, grid), S(S_, grid), K(K_, grid), r(r_, grid), T(T_, grid), q(q_, grid), call(call_, grid);
          Array out(grid.shape);
          double *o = out.mutable_data();
          py::gil_scoped_release nogil;
          for_blocks(grid.n, MIN_CHUNK / 4, [&](py::ssize_t i, int n) {
               simd::Block b;
               S.load(i, n, b.S), K.load(i, n, b.K), r.load(i, n, b.r), T.load(i, n, b.T);
               market.load(i, n, b.vol), q.load(i, n, b.q), call.load(i, n, b.call);
               simd::implied_vol(b, n, o + i);
          });
          return out;
     }

     // --- Portfolios ---------------------------------------------------------

     constexpr int POSITION_GREEKS = 8; // rows returned by portfolio_greeks
     enum Kind { PUT = 0, CALL = 1, UNDERLYING = 2 };
     struct Leg
     {
          int kind;
          double quantity, strike, T, vol;
     };

     std::vector<Leg> read_legs(const Array &table)
     {
          if (table.ndim() != 2 || table.shape(1) != 5)
               throw std::invalid_argument("legs must have 5 columns: kind, quantity, strike, T, vol");
          std::vector<Leg> legs;
          for (py::ssize_t i = 0; i < table.shape(0); ++i)
               legs.push_back({static_cast<int>(table.at(i, 0)), table.at(i, 1), table.at(i, 2), table.at(i, 3), table.at(i, 4)});
          return legs;
     }

     /// Market inputs of one option leg over the block, after the time and vol shifts
     void load_leg(const Leg &leg, const double *elapsed, const double *shift, int n, simd::Block &b)
     {
          std::fill(b.K, b.K + n, leg.strike);
          std::fill(b.call, b.call + n, leg.kind == CALL ? 1.0 : 0.0);
          for (int j = 0; j < n; ++j)
          {
               b.T[j] = leg.T - elapsed[j] < 0.0 ? 0.0 : leg.T - elapsed[j];
               b.vol[j] = leg.vol + shift[j] < 0.0 ? 0.0 : leg.vol + shift[j];
          }
     }

     Array portfolio_value(Array legs_, double r, double q, Array S_, Array elapsed_, Array shift_)
     {
          const std::vector<Leg> legs = read_legs(legs_);
          const Grid grid{&S_, &elapsed_, &shift_};
          const Column S(S_, grid), elapsed(elapsed_, grid), shift(shift_, grid);
          Array out(grid.shape);
          double *o = out.mutable_data();
          py::gil_scoped_release nogil;
          for_blocks(grid.n, MIN_CHUNK / static_cast<py::ssize_t>(legs.size() + 1), [&](py::ssize_t i, int n) {
               simd::Block b;
               double days[simd::BLOCK], dv[simd::BLOCK], value[simd::BLOCK], total[simd::BLOCK] = {};
               S.load(i, n, b.S), elapsed.load(i, n, days), shift.load(i, n, dv);
               std::fill(b.r, b.r + n, r);
               std::fill(b.q, b.q + n, q);
               for (const Leg &leg : legs)
               {
                    if (leg.kind == UNDERLYING)
                         std::copy(b.S, b.S + n, value);
                    else
                    {
                         load_leg(leg, days, dv, n, b);
                         simd::price(b, n, value);
                    }
                    for (int j = 0; j < n; ++j)
                         total[j] += leg.quantity * value[j];
               }
               std::copy(total, total + n, o + i);
          });
          return out;
     }

     /// Rows: delta, gamma, vega, theta, rho, vanna, volga, charm
     Array portfolio_greeks(Array legs_, double r, double q, Array S_, Array elapsed_, Array shift_)
     {
          // Row of kernel::Greeks behind each output, for calls and for puts
          static const int source[2][POSITION_GREEKS] = {{1, 2, 3, 5, 7, 8, 9, 11}, {0, 2, 3, 4, 6, 8, 9, 10}};
          const std::vector<Leg> legs = read_legs(legs_);
          const Grid grid{&S_, &elapsed_, &shift_};
          const Column S(S_, grid), elapsed(elapsed_, grid), shift(shift_, grid);
          Array out(stacked(POSITION_GREEKS, grid.shape));
          double *o = out.mutable_data();
          py::gil_scoped_release nogil;
          for_blocks(grid.n, MIN_CHUNK / 2 / static_cast<py::ssize_t>(legs.size() + 1), [&](py::ssize_t i, int n) {
               simd::Block b;
               double days[simd::BLOCK], dv[simd::BLOCK], g[simd::GREEKS][simd::BLOCK], total[POSITION_GREEKS][simd::BLOCK] = {};
               S.load(i, n, b.S), elapsed.load(i, n, days), shift.load(i, n, dv);
               std::fill(b.r, b.r + n, r);
               std::fill(b.q, b.q + n, q);
               for (const Leg &leg : legs)
               {
                    if (leg.kind == UNDERLYING)
                    {
                         for (int j = 0; j < n; ++j)
                              total[0][j] += leg.quantity;
                         continue;
                    }
                    load_leg(leg, days, dv, n, b);
                    simd::greeks(b, n, g);
                    for (int k = 0; k < POSITION_GREEKS; ++k)
                         for (int j = 0; j < n; ++j)
                              total[k][j] += leg.quantity * g[source[leg.kind][k]][j];
               }
               for (int k = 0; k < POSITION_GREEKS; ++k)
                    std::copy(total[k], total[k] + n, o + k * grid.n + i);
          });
          return out;
     }

     // --- Volatility surface -------------------------------------------------

     struct Slice
     {
          double T;
          std::vector<double> strikes, vols; // valid quotes only

          double at(double K) const // linear inside, flat outside
          {
               const std::size_t hi = std::upper_bound(strikes.begin(), strikes.end(), K) - strikes.begin();
               if (hi == 0)
                    return vols.front();
               if (hi == strikes.size())
                    return vols.back();
               const double k0 = strikes[hi - 1], k1 = strikes[hi];
               return vols[hi - 1] + (vols[hi] - vols[hi - 1]) * (K - k0) / (k1 - k0);
          }
     };

     Array surface_iv(Array strikes, Array expiries, Array ivs, Array K_, Array T_)
     {
          std::vector<Slice> slices;
          for (py::ssize_t e = 0; e < expiries.size(); ++e)
          {
               Slice s;
               s.T = expiries.at(e);
               for (py::ssize_t k = 0; k < strikes.size(); ++k)
               {
                    if (!std::isnan(ivs.at(e, k)))
                    {
                         s.strikes.push_back(strikes.at(k));
                         s.vols.push_back(ivs.at(e, k));
                    }
               }
               if (!s.vols.empty())
                    slices.push_back(std::move(s));
          }
          if (slices.empty())
               throw std::invalid_argument("surface contains no valid implied volatilities.");

          const Grid grid{&K_, &T_};
          const Column K(K_, grid), T(T_, grid);
          Array out(grid.shape);
          double *o = out.mutable_data();
          py::gil_scoped_release nogil;
          parallel_for(grid.n, MIN_CHUNK, [&](py::ssize_t begin, py::ssize_t end) {
               for (py::ssize_t i = begin; i < end; ++i)
               {
                    const double k = K[i], t = T[i];
                    if (std::isnan(k) || std::isnan(t))
                    {
                         o[i] = NaN;
                         continue;
                    }
                    // First slice with expiry >= t
                    const auto far = std::lower_bound(slices.begin(), slices.end(), t,
                                                      [](const Slice &s, double x) { return s.T < x; });
                    if (far == slices.end())
                         o[i] = slices.back().at(k);
                    else if (far == slices.begin() || far->T == t)
                         o[i] = far->at(k);
                    else
                    {
                         const Slice &near = *(far - 1);
                         const double v0 = near.at(k), v1 = far->at(k);
                         const double w0 = v0 * v0 * near.T, w1 = v1 * v1 * far->T;
                         const double w = w0 + (w1 - w0) * (t - near.T) / (far->T - near.T);
                         o[i] = std::sqrt(std::max(w, 0.0) / t);
                    }
               }
          });
          return out;
     }
}

void bind_batch(py::module_ &m)
{
     m.def("_use_avx2", &simd::use_avx2, "Turn AVX2 code on or off (for tests and benchmarks); returns whether it is on.",
           py::arg("on"));

     py::module_ batch = m.def_submodule("batch", "Array kernels behind optipricer.batch, Portfolio and VolatilitySurface");
     batch.def("price", &price);
     batch.def("greeks", &greeks, "Rows follow the declaration order of kernel::Greeks");
     batch.def("implied_vol", &implied_vol);
     batch.def("portfolio_value", &portfolio_value);
     batch.def("portfolio_greeks", &portfolio_greeks);
     batch.def("surface_iv", &surface_iv);
}
