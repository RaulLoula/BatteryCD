import json
from datetime import datetime
from pathlib import Path

from battery import Battery
from market import Market
from strategies import create_strategy
from exporter import export_transactions


INPUT_DIR = Path(__file__).parent / "input"
PARAMS_FILE = INPUT_DIR / "InputConfig.json"

# key -> (csv file, interval in minutes)
MARKET_FILES = {"1": ("MarketData1.csv", 30), "2": ("MarketData2.csv", 60)}
MARKET_CHOICES = {"1": ("1",), "2": ("2",), "3": ("1", "2")}

JSON_DATE_FORMAT = "%Y-%m-%d %H:%M"
JSON_DATE_KEYS = ("initial_date", "final_date")


def read_parameters(path):
    with open(path, "r", encoding="utf-8") as f:
        params = json.load(f)
    for key in JSON_DATE_KEYS:
        params[key] = datetime.strptime(params[key], JSON_DATE_FORMAT)
    return params


def read_markets():
    return {
        key: Market.from_csv(f"Market {key}", INPUT_DIR / file_name, interval)
        for key, (file_name, interval) in MARKET_FILES.items()
    }


def print_parameters(params):
    width = max(len(key) for key in params)
    for key, value in params.items():
        print(f"{key:<{width}} : {value}")


def ask_to_proceed():
    while True:
        answer = input("Run the simulation? [y/n]: ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please answer 'y' or 'n'.")


def ask_market_choice():
    print("Which market(s) should the battery operate in?")
    print("  1 - Market 1 (half-hourly)")
    print("  2 - Market 2 (hourly)")
    print("  3 - Both")
    while True:
        answer = input("Option [1/2/3]: ").strip()
        if answer in MARKET_CHOICES:
            return MARKET_CHOICES[answer]
        print("Please answer 1, 2 or 3.")


def main():
    params = read_parameters(PARAMS_FILE)
    markets = read_markets()
    strategy = create_strategy(params)

    print_parameters(params)
    print()
    for market in markets.values():
        print(market.summary())
    print(f"Strategy: {strategy.description}")
    print()

    if not ask_to_proceed():
        print("Simulation skipped.")
        return

    chosen_keys = ask_market_choice()
    selected = [markets[key] for key in chosen_keys]

    battery = Battery(params)
    result = battery.simulate(selected, strategy)
    print()
    print(result)

    if result.transactions:
        if input("Save the log transaction in the output dir ? [y/n]: ").strip().lower()=="y":
            path = export_transactions(result.transactions)
            print(f"\nTransactions saved to: {path}")
    else:
        print("\nNo transactions were made, so no file was saved.")


if __name__ == "__main__":
    main()