import csv
from datetime import datetime
from pathlib import Path

OUTPUT_DIR = Path(__file__).parent / "output"
DATE_FORMAT = "%d/%m/%Y %H:%M"
HEADER = (
    "Date(DD/MM/YYYY HH:MM)",
    "Market",
    "Action",
    "Energy [MWh]",
    "Price [GBP/MWh]",
    "Cash flow [GBP]",
    "Storage after [MWh]",
)


def _number(value):
    """Format a float with a decimal comma, as in the input files."""
    return f"{value:.4f}".replace(".", ",")


def export_transactions(transactions):
    """Write the transactions to output/transactions_<run time>.csv and return the path."""
    OUTPUT_DIR.mkdir(exist_ok=True)
    path = OUTPUT_DIR / f"transactions_{datetime.now():%Y%m%d_%H%M%S}.csv"
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(HEADER)
        for t in transactions:
            writer.writerow((
                t.timestamp.strftime(DATE_FORMAT),
                t.market,
                t.action,
                _number(t.energy_mwh),
                _number(t.price),
                _number(t.cash_flow),
                _number(t.storage_after),
            ))
    return path