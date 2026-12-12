# BatteryCD
# Battery Trading Simulator

Python console app that simulates a battery trading in two electricity markets with a greedy algorithm. The battery is a price taker. It needs Python 3.8+ and no extra packages.

## Files

- `main.py`: entry point
- `battery.py`: Battery class, trading and simulation, results
- `market.py`: loads market CSVs
- `strategies.py`: `current_price`, `look_ahead`, `thresholds`
- `exporter.py`: saves transactions to CSV
- `input/`: `InputConfig.json`, `MarketData1.csv`, `MarketData2.csv`
- `output/`: created automatically

## Input

`InputConfig.json` holds the battery specification (rates, capacity, efficiency losses, lifetime, degradation in %/cycle, Capex, yearly operational costs), the initial state (dates, storage, age, cycles, `battery_current_mwh_price`) and these optional keys:

- `strategy`: `current_price` (default), `look_ahead` or `thresholds`
- `cycle_counting`: `discharge` (default), `charge` or `both`
- `lookahead_hours`, `buy_percentile`, `sell_percentile`: look-ahead settings (24, 25, 75)
- `buy_price_threshold`, `sell_price_threshold`: required for `thresholds`

Market CSVs use `;` as delimiter, `DD/MM/YYYY HH:MM` dates, a decimal comma, and prices in £/MWh. Market 1 is half-hourly and Market 2 is hourly.

## Run

```
python main.py
```

It asks whether to run, then which market to use (1, 2 or both). It prints the results and saves the transactions to `output/transactions_<date>_<time>.csv`.

## Rules

- One market and one direction per step, at full power, for that market's whole interval. (Don't sell to both markets at same time)
- The battery never charges and discharges at once.
- Efficiency losses apply when charging and discharging.
- Stored energy has an average cost, and the starting energy counts as bought.
- Capex and operational costs are prorated by the days simulated.
- Energy left in the battery at the end is not valued.

## Limits

The strategies are greedy, so results are not guaranteed to be optimal.
