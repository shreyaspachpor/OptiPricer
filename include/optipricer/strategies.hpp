#ifndef OPTIPRICER_STRATEGIES_HPP
#define OPTIPRICER_STRATEGIES_HPP

#include <algorithm>
#include <stdexcept>
#include <string>
#include <vector>
#include "kernel.hpp"
#include "validation.hpp"

namespace optipricer {
namespace strategies {

enum class OptionType { CALL, PUT };
enum class PositionType { LONG, SHORT };

struct Position {
    OptionType option_type;
    PositionType position_type;
    double quantity;
    double strike;

    Position(OptionType opt_type, PositionType pos_type, double qty, double K)
        : option_type(opt_type), position_type(pos_type), quantity(qty), strike(K) {}
};

// --- Base OptionsStrategy Class ---
class OptionsStrategy {
protected:
    std::vector<Position> positions;
    double underlying_price;
    double volatility;
    double risk_free_rate;
    double time_to_maturity;
    double dividend_yield;
    std::string strategy_name;

    /// Sum of f(position) over the legs, signed by long / short and weighted by quantity.
    template <typename F>
    double sum_legs(F f) const {
        double total = 0.0;
        for (const auto& pos : positions) {
            const double sign = (pos.position_type == PositionType::LONG) ? 1.0 : -1.0;
            total += sign * pos.quantity * f(pos);
        }
        return total;
    }

    /// Portfolio Greek: picks the call or the put member of kernel::Greeks per leg.
    double sum_greek(double kernel::Greeks::*call, double kernel::Greeks::*put) const {
        return sum_legs([&](const Position& pos) {
            const kernel::Greeks g = kernel::greeks(underlying_price, pos.strike, risk_free_rate,
                                                    time_to_maturity, volatility, dividend_yield);
            return g.*(pos.option_type == OptionType::CALL ? call : put);
        });
    }

public:
    OptionsStrategy(double S, double sigma, double r, double T, const std::string& name, double q = 0.0)
        : underlying_price(S), volatility(sigma), risk_free_rate(r),
          time_to_maturity(T), dividend_yield(q), strategy_name(name) {
        validation::require_market(S, sigma, r, T, q);
    }

    virtual ~OptionsStrategy() = default;


    void add_position(OptionType opt_type, PositionType pos_type, double qty, double strike) {
        validation::require_strike(strike);
        if (qty <= 0.0) {
            validation::fail("Quantity must be positive", qty);
        }
        validation::require_finite({strike, qty}, "Position parameters");
        positions.emplace_back(opt_type, pos_type, qty, strike);
    }


    double total_value() const {
        return sum_legs([&](const Position& pos) {
            return kernel::price(underlying_price, pos.strike, risk_free_rate, time_to_maturity,
                                 volatility, dividend_yield, pos.option_type == OptionType::CALL);
        });
    }

    double total_delta() const { return sum_greek(&kernel::Greeks::call_delta, &kernel::Greeks::put_delta); }
    double total_gamma() const { return sum_greek(&kernel::Greeks::gamma, &kernel::Greeks::gamma); }
    double total_vega() const { return sum_greek(&kernel::Greeks::vega, &kernel::Greeks::vega); }
    double total_theta() const { return sum_greek(&kernel::Greeks::call_theta, &kernel::Greeks::put_theta); }
    double total_rho() const { return sum_greek(&kernel::Greeks::call_rho, &kernel::Greeks::put_rho); }
    double total_vanna() const { return sum_greek(&kernel::Greeks::vanna, &kernel::Greeks::vanna); }
    double total_volga() const { return sum_greek(&kernel::Greeks::volga, &kernel::Greeks::volga); }
    double total_charm() const { return sum_greek(&kernel::Greeks::call_charm, &kernel::Greeks::put_charm); }

    /// Gross payoff at expiration (premium not deducted).
    double payoff_at_expiration(double S_T) const {
        if (S_T < 0.0) {
            validation::fail("Stock price at expiration must be non-negative", S_T);
        }
        validation::require_finite({S_T}, "Stock price at expiration");
        return sum_legs([&](const Position& pos) {
            const double moneyness = S_T - pos.strike;
            return std::max(pos.option_type == OptionType::CALL ? moneyness : -moneyness, 0.0);
        });
    }

    const std::vector<Position>& get_positions() const { return positions; }
    const std::string& get_name() const { return strategy_name; }
    double get_dividend_yield() const { return dividend_yield; }
    double get_underlying_price() const { return underlying_price; }
    double get_volatility() const { return volatility; }
    double get_risk_free_rate() const { return risk_free_rate; }
    double get_time_to_maturity() const { return time_to_maturity; }
};

// --- Atomic Option Classes ---
class LongCall : public OptionsStrategy {
public:
    LongCall(double S, double sigma, double r, double T, double K, double qty = 1.0, double q = 0.0)
        : OptionsStrategy(S, sigma, r, T, "Long Call", q) {
        add_position(OptionType::CALL, PositionType::LONG, qty, K);
    }
};

class ShortCall : public OptionsStrategy {
public:
    ShortCall(double S, double sigma, double r, double T, double K, double qty = 1.0, double q = 0.0)
        : OptionsStrategy(S, sigma, r, T, "Short Call", q) {
        add_position(OptionType::CALL, PositionType::SHORT, qty, K);
    }
};

class LongPut : public OptionsStrategy {
public:
    LongPut(double S, double sigma, double r, double T, double K, double qty = 1.0, double q = 0.0)
        : OptionsStrategy(S, sigma, r, T, "Long Put", q) {
        add_position(OptionType::PUT, PositionType::LONG, qty, K);
    }
};

class ShortPut : public OptionsStrategy {
public:
    ShortPut(double S, double sigma, double r, double T, double K, double qty = 1.0, double q = 0.0)
        : OptionsStrategy(S, sigma, r, T, "Short Put", q) {
        add_position(OptionType::PUT, PositionType::SHORT, qty, K);
    }
};


// --- Composed Strategies ---
class LongStraddle : public OptionsStrategy {
public:
    LongStraddle(double S, double sigma, double r, double T, double K, double qty = 1.0, double q = 0.0)
        : OptionsStrategy(S, sigma, r, T, "Long Straddle", q) {
        add_position(OptionType::CALL, PositionType::LONG, qty, K);
        add_position(OptionType::PUT, PositionType::LONG, qty, K);
    }
};

class ShortStraddle : public OptionsStrategy {
public:
    ShortStraddle(double S, double sigma, double r, double T, double K, double qty = 1.0, double q = 0.0)
        : OptionsStrategy(S, sigma, r, T, "Short Straddle", q) {
        add_position(OptionType::CALL, PositionType::SHORT, qty, K);
        add_position(OptionType::PUT, PositionType::SHORT, qty, K);
    }
};

class LongStrangle : public OptionsStrategy {
public:
    LongStrangle(double S, double sigma, double r, double T, double K_put, double K_call, double qty = 1.0, double q = 0.0)
        : OptionsStrategy(S, sigma, r, T, "Long Strangle", q) {
        if (K_put >= K_call) throw std::invalid_argument("Put strike must be < Call strike");
        add_position(OptionType::PUT, PositionType::LONG, qty, K_put);
        add_position(OptionType::CALL, PositionType::LONG, qty, K_call);
    }
};

class ShortStrangle : public OptionsStrategy {
public:
    ShortStrangle(double S, double sigma, double r, double T, double K_put, double K_call, double qty = 1.0, double q = 0.0)
        : OptionsStrategy(S, sigma, r, T, "Short Strangle", q) {
        if (K_put >= K_call) throw std::invalid_argument("Put strike must be < Call strike");
        add_position(OptionType::PUT, PositionType::SHORT, qty, K_put);
        add_position(OptionType::CALL, PositionType::SHORT, qty, K_call);
    }
};

} // namespace strategies
} // namespace optipricer

#endif // OPTIPRICER_STRATEGIES_HPP
