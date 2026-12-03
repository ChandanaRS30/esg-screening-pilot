"""Writes the fictitious sample portfolio used by the demo (data/issuers.csv).

All companies and figures are invented. Some records contain deliberate data
problems (missing values, duplicates, out-of-range numbers, stale dates) so the
quality checks and the human-review path have something to find.
"""
import csv
from pathlib import Path

COLUMNS = [
    "issuer_id", "issuer_name", "country", "sector", "thermal_coal_revenue_pct",
    "tobacco_revenue_pct", "controversial_weapons", "ungc_violation",
    "scope1_2_tco2e", "revenue_eur_m", "esg_score", "data_as_of", "portfolio_weight_pct",
]

ROWS = [
    ["ISS001", "Nordwind Energie AG", "DE", "Utilities", 2.0, 0, "no", "no", 410000, 5200, 71, "2026-09-30", 4.0],
    ["ISS002", "Kohlegrund Power SE", "DE", "Utilities", 34.5, 0, "no", "no", 9800000, 7400, 38, "2026-09-30", 3.5],
    ["ISS003", "Alpina Tabakwerke AG", "AT", "Consumer Staples", 0, 61.0, "no", "no", 52000, 2900, 45, "2026-08-31", 2.0],
    ["ISS004", "Helix Defence Systems plc", "GB", "Industrials", 0, 0, "yes", "no", 130000, 4100, 40, "2026-09-30", 1.5],
    ["ISS005", "Rheinbahn Logistik GmbH", "DE", "Industrials", 0, 0, "no", "no", 220000, 3300, 66, "2026-09-30", 5.0],
    ["ISS006", "Solaris Grid NV", "NL", "Utilities", 0, 0, "no", "no", 35000, 1800, 82, "2026-09-30", 6.0],
    ["ISS007", "Baltic Shipping AB", "SE", "Industrials", 0, 0, "no", "yes", 1450000, 2600, 29, "2026-07-31", 1.0],
    ["ISS008", "Mediterra Pharma SpA", "IT", "Health Care", 0, 0, "no", "no", 41000, 6100, 74, "2026-09-30", 7.0],
    ["ISS009", "Vertex Software AG", "DE", "Information Technology", 0, 0, "no", "no", 8000, 3900, 79, "2026-09-30", 8.0],
    ["ISS010", "Carbonia Mining Ltd", "AU", "Materials", "", 0, "no", "no", 2100000, 4800, 33, "2026-09-30", 2.5],
    ["ISS011", "Lumen Retail SE", "FR", "Consumer Discretionary", 0, 0, "", "no", 97000, 8800, 62, "2026-09-30", 4.5],
    ["ISS012", "Ostsee Wind GmbH", "DE", "Utilities", 0, 0, "no", "no", 12000, 950, 88, "2026-09-30", 5.5],
    ["ISS013", "Atlas Cement SA", "ES", "Materials", 6.0, 0, "no", "no", 3600000, 3100, 41, "2026-09-30", 2.0],
    ["ISS014", "Nova Bank AG", "CH", "Financials", 0, 0, "no", "no", 9000, 4400, 70, "2026-09-30", 9.0],
    ["ISS015", "Polar Foods ASA", "NO", "Consumer Staples", 0, 3.0, "no", "no", 64000, 2200, 68, "2026-09-30", 3.0],
    ["ISS016", "Iberia Steel SA", "ES", "Materials", 12.5, 0, "no", "no", 5100000, 6300, 36, "2026-09-30", 2.0],
    ["ISS017", "Quantum Chips BV", "NL", "Information Technology", 0, 0, "no", "no", 150000, 9100, 77, "2026-09-30", 6.5],
    ["ISS018", "Danube Telecom AG", "AT", "Communication Services", 0, 0, "no", "no", 42000, 3700, 72, "2025-06-30", 4.0],
    ["ISS019", "Greenfield REIT plc", "GB", "Real Estate", 0, 0, "no", "no", 23000, 1100, 140, "2026-09-30", 3.0],
    ["ISS020", "Saxonia Chemie AG", "DE", "Materials", 0, 0, "no", "no", -5000, 2700, 52, "2026-09-30", 3.5],
    ["ISS009", "Vertex Software AG", "DE", "Information Technology", 0, 0, "no", "no", 8000, 3900, 79, "2026-09-30", 0.0],
    ["ISS021", "Aurora Health plc", "IE", "Health Care", 0, 0, "no", "no", 18000, 2400, 75, "2026-09-30", 5.0],
    ["ISS022", "Tatra Energy as", "SK", "Utilities", "", 0, "no", "no", 3900000, 2100, 31, "2026-09-30", 1.5],
]

if __name__ == "__main__":
    out = Path(__file__).with_name("issuers.csv")
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(COLUMNS)
        w.writerows(ROWS)
    print(f"wrote {len(ROWS)} rows to {out}")
