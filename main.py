"""Точка входа: запуск пайплайна "поставки → продажи → остатки" → Excel.

Запуск:
    python main.py --mode mock
    python main.py --mode real
    python main.py --mode real --date-from 2026-04-01
    python main.py --mode real --no-cache         # принудительно перетянуть с WB
"""
from __future__ import annotations

import argparse
from datetime import datetime

from src import analysis, excel_export, mock_data
from src.config import DATE_FROM, OUTPUT_DIR


def run(mode: str, date_from: str, use_cache: bool) -> None:
    if mode == "mock":
        incomes, sales, stocks = mock_data.generate_all()
        today = datetime(2026, 5, 19)
    elif mode == "real":
        from src import wb_api
        incomes = wb_api.fetch_incomes(date_from, use_cache=use_cache)
        sales = wb_api.fetch_sales(date_from, use_cache=use_cache)
        stocks = wb_api.fetch_stocks(use_cache=use_cache)
        print(f"\n[real] incomes={len(incomes)} rows, sales={len(sales)} rows, stocks={len(stocks)} rows")
        today = None
    else:
        raise ValueError(f"unknown mode: {mode}")

    df = analysis.build_supply_table(incomes, sales, stocks, today=today)
    print(f"\n[result] {len(df)} rows total")
    print(f"  - stale stock flags: {int(df['flag_stale_stock'].sum())}")
    print(f"  - warehouse leak flags: {int(df['flag_warehouse_leak'].sum())}")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = OUTPUT_DIR / f"supply_tracker_{mode}_{stamp}.xlsx"
    excel_export.save(df, out_path)
    print(f"\n[saved] {out_path}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="WB FBO supply tracker")
    parser.add_argument("--mode", choices=["mock", "real"], default="mock")
    parser.add_argument("--date-from", default=DATE_FROM,
                        help="ISO-дата начала выгрузки, по умолчанию из .env")
    parser.add_argument("--no-cache", action="store_true",
                        help="игнорировать кеш и перетянуть данные с WB")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    run(args.mode, args.date_from, use_cache=not args.no_cache)
