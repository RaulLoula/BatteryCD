from dataclasses import dataclass, field
from datetime import datetime, timedelta

BUY = "buy"
SELL = "sell"
IDLE = "idle"
EPS = 1e-9 # short for epsilon,0.000000001 to avoid issues in the comparison

# Share of the stored energy moved that counts towards a cycle, per action.
CYCLE_FACTORS = {
    "discharge": {BUY: 0.0, SELL: 1.0},
    "charge": {BUY: 1.0, SELL: 0.0},
    "both": {BUY: 0.5, SELL: 0.5}, # I'm not sure if should 1 or 0.5...
}


@dataclass
class Transaction:
    timestamp: datetime
    market: str
    action: str          # "buy" or "sell"
    energy_mwh: float    # grid side
    price: float         # £/MWh
    cash_flow: float     # negative when buying, positive when selling
    storage_after: float


@dataclass
class SimulationResult:
    start_date: datetime
    end_date: datetime
    total_days: float
    total_cycles: float
    remaining_lifetime_years: float
    remaining_lifetime_cycles: float
    storage_degradation_pct: float
    current_max_capacity: float
    current_storage: float
    current_mwh_price: float
    capex_cost: float
    operational_costs: float
    total_energy_bought_mwh: float
    total_energy_bought_gbp: float
    total_energy_sold_mwh: float
    total_energy_sold_gbp: float
    transactions: list = field(default_factory=list)

    @property
    def fixed_ops_total_cost(self):
        return self.capex_cost + self.operational_costs

    @property
    def raw_profit(self):
        return self.total_energy_sold_gbp - self.total_energy_bought_gbp

    @property
    def net_profit(self):
        return self.raw_profit - self.fixed_ops_total_cost

    def _price_text(self):
        # With an empty battery there is no stored energy, so the average cost has no meaning.
        if self.current_storage <= 1e-9:
            return "n/a"
        return f"£{self.current_mwh_price:.2f}"

    def __str__(self):
        lines = [
            "=== Simulation results ===",
            f"Start date                    : {self.start_date}",
            f"End date                      : {self.end_date}",
            f"Total number of days          : {self.total_days:.2f}",
            f"Transactions                  : {len(self.transactions)}",
            f"Total number of cycles        : {self.total_cycles:.4f}",
            f"Remaining lifetime years      : {self.remaining_lifetime_years:.4f}",
            f"Remaining lifetime cycles     : {self.remaining_lifetime_cycles:.4f}",
            f"Storage degradation           : {self.storage_degradation_pct:.6f} %",
            f"Current storage max capacity  : {self.current_max_capacity:.6f} MWh",
            f"Current storage               : {self.current_storage:.4f} MWh",
            f"Current MWh price             : {self._price_text()}",
            f"Capex (1)                     : £{self.capex_cost:,.2f}",
            f"Operational costs (2)         : £{self.operational_costs:,.2f}",
            f"A - Fix/Ops total cost (1+2)  : £{self.fixed_ops_total_cost:,.2f}",
            f"Total energy bought           : {self.total_energy_bought_mwh:.4f} MWh",
            f"Total energy bought (3)       : £{self.total_energy_bought_gbp:,.2f}",
            f"Total energy sold             : {self.total_energy_sold_mwh:.4f} MWh",
            f"Total energy sold (4)         : £{self.total_energy_sold_gbp:,.2f}",
            f"B - Raw profit (4-3)          : £{self.raw_profit:,.2f}",
            f"Net profit (B-A)              : £{self.net_profit:,.2f}",
        ]
        return "\n".join(lines)


class Battery:
    """Holds the battery specification and state, and runs the simulation.
    simulate() changes the battery's state, so create a new Battery for each run."""

    def __init__(self, params):
        # Specification
        self.max_charging_rate = params["max_charging_rate"]                  # MW
        self.max_discharging_rate = params["max_discharging_rate"]            # MW
        self.max_storage_volume = params["max_storage_volume"]                # MWh, original capacity
        self.charging_efficiency_loss = params["battery_charging_efficiency"]        # fraction lost
        self.discharging_efficiency_loss = params["battery_discharging_efficiency"]  # fraction lost
        self.lifetime_years = params["lifetime_years"]
        self.lifetime_cycles = params["lifetime_cycles"]
        self.degradation_rate = params["storage_volume_degradation_rate"]    # % of capacity per cycle
        self.capex = params["capex"]                                          # £
        self.fixed_operational_costs = params["fixed_operational_costs"]     # £/year

        # Initial simulation state
        self.initial_date = params["initial_date"]
        self.final_date = params["final_date"]
        self.storage_volume = params["initial_storage_volume"]               # MWh
        self.age = params["battery_actual_age"]                              # years
        self.number_of_cycles = params["battery_actual_number_of_cycles"]
        self.current_mwh_price = params["battery_current_mwh_price"]         # £ per stored MWh

        self.cycle_counting = params.get("cycle_counting", "discharge")
        if self.cycle_counting not in CYCLE_FACTORS:
            raise ValueError(f"cycle_counting must be one of {list(CYCLE_FACTORS)}")
        for loss in (self.charging_efficiency_loss, self.discharging_efficiency_loss):
            if not 0 <= loss < 1:
                raise ValueError("Efficiency losses must be between 0 and 1.")

        # The energy already stored counts as bought at the start.
        self.total_energy_bought_mwh = self.storage_volume
        self.total_energy_bought_gbp = self.storage_volume * self.current_mwh_price
        self.total_energy_sold_mwh = 0.0
        self.total_energy_sold_gbp = 0.0
        self.transactions = []

    # ---- state helpers -------------------------------------------------
    @property
    def current_max_storage_volume(self):
        loss = self.degradation_rate / 100 * self.number_of_cycles
        return self.max_storage_volume * max(0.0, 1 - loss)

    @property
    def free_space(self):
        return max(0.0, self.current_max_storage_volume - self.storage_volume)

    @property
    def has_energy(self):
        return self.storage_volume > EPS

    @property
    def has_space(self):
        return self.free_space > EPS

    def is_operational(self):
        return self.age < self.lifetime_years and self.number_of_cycles < self.lifetime_cycles

    def sell_is_profitable(self, price):
        """Selling beats the stored cost once the discharge loss is taken into account."""
        return (1 - self.discharging_efficiency_loss) * price > self.current_mwh_price

    # ---- trading -------------------------------------------------------
    def buy(self, timestamp, market_name, price, hours):
        grid_energy = min(
            self.max_charging_rate * hours,
            self.free_space / (1 - self.charging_efficiency_loss),
        )
        if grid_energy <= EPS:
            return None
        stored = grid_energy * (1 - self.charging_efficiency_loss)
        cost = grid_energy * price  # negative price: the battery gets paid

        # Average cost per stored MWh
        self.current_mwh_price = (self.storage_volume * self.current_mwh_price + cost) / (self.storage_volume + stored)
        self.storage_volume += stored
        self.total_energy_bought_mwh += grid_energy
        self.total_energy_bought_gbp += cost
        self._count_cycles(BUY, stored)
        return self._record(timestamp, market_name, BUY, grid_energy, price, -cost)

    def sell(self, timestamp, market_name, price, hours):
        grid_energy = min(
            self.max_discharging_rate * hours,
            self.storage_volume * (1 - self.discharging_efficiency_loss),
        )
        if grid_energy <= EPS:
            return None
        stored_used = grid_energy / (1 - self.discharging_efficiency_loss)
        revenue = grid_energy * price

        self.storage_volume = max(0.0, self.storage_volume - stored_used)
        if self.storage_volume < EPS:
            self.storage_volume = 0.0
        self.total_energy_sold_mwh += grid_energy
        self.total_energy_sold_gbp += revenue
        self._count_cycles(SELL, stored_used)
        return self._record(timestamp, market_name, SELL, grid_energy, price, revenue)

    def _count_cycles(self, action, stored_energy):
        capacity = self.current_max_storage_volume
        if capacity > EPS:
            self.number_of_cycles += CYCLE_FACTORS[self.cycle_counting][action] * stored_energy / capacity
        # Degradation may have shrunk the capacity below what is stored.
        self.storage_volume = min(self.storage_volume, self.current_max_storage_volume)

    def _record(self, timestamp, market_name, action, energy, price, cash_flow):
        transaction = Transaction(timestamp, market_name, action, energy, price, cash_flow, self.storage_volume)
        self.transactions.append(transaction)
        return transaction

    # ---- simulation ----------------------------------------------------
    def simulate(self, markets, strategy):
        """Greedy simulation between initial_date and final_date.

        markets:  list of Market objects the battery may trade in.
        strategy: object with decide(battery, market, index) -> BUY / SELL / IDLE.
        One market and one direction is committed per step, for that market's whole interval.
        """
        idle_minutes = min(m.interval_minutes for m in markets)
        current = self.initial_date

        while current < self.final_date and self.is_operational():
            best = None  # (score, action, market, index)
            for market in markets:
                index = market.index_of(current)
                if index is None:
                    continue
                action = strategy.decide(self, market, index)
                if action == IDLE:
                    continue
                price = market.prices[index]
                deviation = price - market.running_mean(index)
                score = deviation if action == SELL else -deviation
                if best is None or score > best[0]:
                    best = (score, action, market, index)

            trade = None
            step_minutes = idle_minutes
            if best is not None:
                _, action, market, index = best
                price = market.prices[index]
                hours = market.interval_minutes / 60
                if action == BUY:
                    trade = self.buy(current, market.name, price, hours)
                else:
                    trade = self.sell(current, market.name, price, hours)
                if trade is not None:
                    step_minutes = market.interval_minutes

            current += timedelta(minutes=step_minutes)
            self.age += step_minutes / 60 / 24 / 365

        return self._build_result(min(current, self.final_date))

    def _build_result(self, end_date):
        days = (end_date - self.initial_date).total_seconds() / 86400
        capex_cost = self.capex * days / (self.lifetime_years * 365)
        operational_costs = self.fixed_operational_costs * days / 365
        capacity = self.current_max_storage_volume
        return SimulationResult(
            start_date=self.initial_date,
            end_date=end_date,
            total_days=days,
            total_cycles=self.number_of_cycles,
            remaining_lifetime_years=max(0.0, self.lifetime_years - self.age),
            remaining_lifetime_cycles=max(0.0, self.lifetime_cycles - self.number_of_cycles),
            storage_degradation_pct=(1 - capacity / self.max_storage_volume) * 100,
            current_max_capacity=capacity,
            current_storage=self.storage_volume,
            current_mwh_price=self.current_mwh_price,
            capex_cost=capex_cost,
            operational_costs=operational_costs,
            total_energy_bought_mwh=self.total_energy_bought_mwh,
            total_energy_bought_gbp=self.total_energy_bought_gbp,
            total_energy_sold_mwh=self.total_energy_sold_mwh,
            total_energy_sold_gbp=self.total_energy_sold_gbp,
            transactions=self.transactions,
        )