import csv
from datetime import datetime, timedelta
from itertools import accumulate

CSV_ENCODING = "latin-1"   # the header has a '£' saved in an old Windows encoding
CSV_DELIMITER = ";"
CSV_DATE_FORMAT = "%d/%m/%Y %H:%M"


class Market:
    """Prices of one market, sorted by time, in £/MWh."""

    def __init__(self, name, interval_minutes, timestamps, prices):
        self.name = name
        self.interval_minutes = interval_minutes
        self.timestamps = timestamps
        self.prices = prices
        self._index = {ts: i for i, ts in enumerate(timestamps)}
        self._cumulative = list(accumulate(prices))

    @classmethod
    def from_csv(cls, name, path, interval_minutes):
        """Column 0 = date, column 1 = price (decimal comma)."""
        points = []
        with open(path, "r", encoding=CSV_ENCODING, newline="") as f:
            rows = csv.reader(f, delimiter=CSV_DELIMITER)
            next(rows)  # skip header
            for line_number, row in enumerate(rows, start=2):
                if not row or not row[0].strip():
                    continue
                try:
                    timestamp = datetime.strptime(row[0].strip(), CSV_DATE_FORMAT)
                    price = float(row[1].strip().replace(",", "."))
                except (ValueError, IndexError) as e:
                    raise ValueError(f"{path.name}, line {line_number}: bad row {row}") from e
                points.append((timestamp, price))
        points.sort(key=lambda p: p[0])
        return cls(name, interval_minutes, [p[0] for p in points], [p[1] for p in points])

    def index_of(self, timestamp):
        """Position of this exact timestamp, or None if the market has no price then."""
        return self._index.get(timestamp)

    def running_mean(self, index):
        """Average price from the start of the data up to and including index."""
        return self._cumulative[index] / (index + 1)

    def window_prices(self, index, hours, end=None):
        """Prices from index onwards for the next `hours`, never past `end`."""
        limit = self.timestamps[index] + timedelta(hours=hours)
        if end is not None:
            limit = min(limit, end)
        window = []
        j = index
        while j < len(self.timestamps) and self.timestamps[j] < limit:
            window.append(self.prices[j])
            j += 1
        return window or [self.prices[index]]

    def summary(self):
        if not self.prices:
            return f"{self.name}: empty"
        return (
            f"{self.name}: {len(self.prices)} rows, "
            f"{self.timestamps[0]} -> {self.timestamps[-1]}, "
            f"price min {min(self.prices):.2f} / max {max(self.prices):.2f} / avg {sum(self.prices) / float(len(self.prices)):.2f}"
        )