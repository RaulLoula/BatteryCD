from battery import BUY, SELL, IDLE


class Strategy:
    """Decides what to do in one market at one timestamp."""

    description = ""

    def decide(self, battery, market, index):
        raise NotImplementedError


class CurrentPriceStrategy(Strategy):
    """Option B: uses only prices seen so far.
    Sell: price at or above the running average AND the price after losses beats the stored cost.
    Buy: price below the running average."""

    description = "current_price (running average of prices seen so far)"

    def decide(self, battery, market, index):
        price = market.prices[index]
        mean = market.running_mean(index)
        if battery.has_energy and price >= mean and battery.sell_is_profitable(price):
            return SELL
        if battery.has_space and price < mean:
            return BUY
        return IDLE


class LookAheadStrategy(Strategy):
    """Uses the known prices of the next N hours (never past the final date).
    Buy: price is in the cheapest buy_percentile % of the window AND a later price in the window can recover the losses.
    Sell: price is in the top (100 - sell_percentile) % of the window AND it beats the stored cost."""

    def __init__(self, hours, buy_percentile, sell_percentile):
        self.hours = hours
        self.buy_percentile = buy_percentile
        self.sell_percentile = sell_percentile
        self.description = (
            f"look_ahead ({hours}h window, buy <= {buy_percentile}th, sell >= {sell_percentile}th percentile)"
        )

    def decide(self, battery, market, index):
        price = market.prices[index]
        window = market.window_prices(index, self.hours, end=battery.final_date)
        rank = sum(1 for x in window if x < price) / len(window)

        if battery.has_energy and rank >= self.sell_percentile / 100 and battery.sell_is_profitable(price):
            return SELL
        if battery.has_space and rank <= self.buy_percentile / 100:
            round_trip = (1 - battery.charging_efficiency_loss) * (1 - battery.discharging_efficiency_loss)
            if max(window) * round_trip > price:
                return BUY
        return IDLE


class ThresholdStrategy(Strategy):
    """Buy at or below a fixed price, sell at or above a fixed price (never below the stored cost)."""

    def __init__(self, buy_price, sell_price):
        self.buy_price = buy_price
        self.sell_price = sell_price
        self.description = f"thresholds (buy <= {buy_price}, sell >= {sell_price} £/MWh)"

    def decide(self, battery, market, index):
        price = market.prices[index]
        if battery.has_energy and price >= self.sell_price and battery.sell_is_profitable(price):
            return SELL
        if battery.has_space and price <= self.buy_price:
            return BUY
        return IDLE


def create_strategy(params):
    name = params.get("strategy", "current_price")
    if name == "current_price":
        return CurrentPriceStrategy()
    if name == "look_ahead":
        return LookAheadStrategy(
            params.get("lookahead_hours", 24),
            params.get("buy_percentile", 25),
            params.get("sell_percentile", 75),
        )
    if name == "thresholds":
        if "buy_price_threshold" not in params or "sell_price_threshold" not in params:
            raise ValueError("The 'thresholds' strategy needs buy_price_threshold and sell_price_threshold.")
        return ThresholdStrategy(params["buy_price_threshold"], params["sell_price_threshold"])
    raise ValueError(f"Unknown strategy '{name}'. Use current_price, look_ahead or thresholds.")