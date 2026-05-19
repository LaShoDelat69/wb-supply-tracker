"""Логика расчёта мер по поставкам.

Гранулярность итоговой таблицы: (incomeId, nmId, techSize, warehouseName).
Дополнительно считаем по nmId флаг "потеря на складе" — сравнение суммы
расчётных остатков по поставкам с фактическим /stocks.
"""
from __future__ import annotations

from datetime import datetime

import pandas as pd

from .config import STALE_DAYS_THRESHOLD

KEY_COLS = ["incomeId", "nmId", "techSize", "warehouseName"]


def build_supply_table(
    incomes: list[dict],
    sales: list[dict],
    stocks: list[dict],
    today: datetime | None = None,
) -> pd.DataFrame:
    today = today or datetime.now()

    incomes_df = _aggregate_incomes(incomes)
    sales_agg = _aggregate_sales(sales)

    df = incomes_df.merge(sales_agg, on=KEY_COLS, how="left")

    # пустые продажи/возвраты у новых партий → нули
    for col in ["sold_qty", "returns_qty", "revenue_rub"]:
        df[col] = df[col].fillna(0)
    df["last_sale_date"] = df["last_sale_date"].astype("object")

    df["calc_stock"] = df["accepted_qty"] - df["sold_qty"] + df["returns_qty"]
    df["days_since_last_sale"] = df["last_sale_date"].apply(
        lambda d: (today - d).days if pd.notna(d) else None
    )
    df["supply_age_days"] = df["date_close"].apply(lambda d: (today - d).days)

    df["flag_stale_stock"] = (
        (df["calc_stock"] > 0)
        & (
            df["days_since_last_sale"].isna()
            | (df["days_since_last_sale"] > STALE_DAYS_THRESHOLD)
        )
    )

    df = _add_warehouse_leak_flag(df, stocks)

    column_order = [
        "income_number",
        "incomeId",
        "date_close",
        "warehouseName",
        "nmId",
        "supplierArticle",
        "techSize",
        "barcode",
        "accepted_qty",
        "sold_qty",
        "returns_qty",
        "calc_stock",
        "revenue_rub",
        "last_sale_date",
        "days_since_last_sale",
        "supply_age_days",
        "flag_stale_stock",
        "flag_warehouse_leak",
    ]
    return df[column_order].sort_values(
        ["flag_stale_stock", "supply_age_days"], ascending=[False, False]
    ).reset_index(drop=True)


def _aggregate_incomes(incomes: list[dict]) -> pd.DataFrame:
    """В исходном /incomes одна строка = одна позиция в поставке. Группируем по ключу."""
    df = pd.DataFrame(incomes)
    if df.empty:
        return pd.DataFrame(columns=KEY_COLS + ["income_number", "date_close", "supplierArticle", "barcode", "accepted_qty"])
    df["date_close"] = pd.to_datetime(df["dateClose"])
    df = df.rename(columns={"number": "income_number", "quantity": "accepted_qty"})
    agg = (
        df.groupby(KEY_COLS, as_index=False)
        .agg(
            income_number=("income_number", "first"),
            date_close=("date_close", "min"),
            supplierArticle=("supplierArticle", "first"),
            barcode=("barcode", "first"),
            accepted_qty=("accepted_qty", "sum"),
        )
    )
    return agg


def _aggregate_sales(sales: list[dict]) -> pd.DataFrame:
    """Считаем продажи и возвраты по той же грануляции, что и поставки."""
    df = pd.DataFrame(sales)
    cols = KEY_COLS + ["sold_qty", "returns_qty", "revenue_rub", "last_sale_date"]
    if df.empty:
        return pd.DataFrame(columns=cols)

    df["incomeId"] = df["incomeID"]  # выравниваем имя ключа с /incomes
    df["date"] = pd.to_datetime(df["date"])
    df["is_sale"] = df["saleID"].str.startswith("S")
    df["is_return"] = df["saleID"].str.startswith("R")
    # выручка считается ТОЛЬКО по продажам (S), не по возвратам
    df["sale_revenue"] = df["forPay"].where(df["is_sale"], 0)
    df["sale_date_only"] = df["date"].where(df["is_sale"])

    return (
        df.groupby(KEY_COLS, as_index=False)
        .agg(
            sold_qty=("is_sale", "sum"),
            returns_qty=("is_return", "sum"),
            revenue_rub=("sale_revenue", "sum"),
            last_sale_date=("sale_date_only", "max"),
        )
    )


def _add_warehouse_leak_flag(df: pd.DataFrame, stocks: list[dict]) -> pd.DataFrame:
    """Сверка: SUM(calc_stock по nmId+склад) vs /stocks.quantity по тому же ключу.

    Если расчётный остаток > фактического → возможна потеря/пересортица на складе WB.
    """
    stocks_df = pd.DataFrame(stocks)
    if stocks_df.empty:
        df["flag_warehouse_leak"] = False
        return df

    actual = (
        stocks_df.groupby(["nmId", "warehouseName"], as_index=False)["quantity"]
        .sum()
        .rename(columns={"quantity": "actual_stock"})
    )
    calc = (
        df.groupby(["nmId", "warehouseName"], as_index=False)["calc_stock"]
        .sum()
        .rename(columns={"calc_stock": "calc_stock_sum"})
    )
    merged = calc.merge(actual, on=["nmId", "warehouseName"], how="left")
    merged["actual_stock"] = merged["actual_stock"].fillna(0)
    # допускаем небольшое расхождение в 1 шт (округления, товары в пути)
    merged["leak"] = merged["calc_stock_sum"] - merged["actual_stock"] > 1
    leak_map = merged.set_index(["nmId", "warehouseName"])["leak"].to_dict()

    df["flag_warehouse_leak"] = df.apply(
        lambda r: leak_map.get((r["nmId"], r["warehouseName"]), False),
        axis=1,
    )
    return df
