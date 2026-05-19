"""Запись итоговой таблицы в .xlsx с минимальным форматированием."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HEADERS_RU = {
    "income_number": "№ поставки",
    "incomeId": "incomeId",
    "date_close": "Дата приёмки",
    "warehouseName": "Склад",
    "nmId": "nmId",
    "supplierArticle": "Артикул",
    "techSize": "Размер",
    "barcode": "Баркод",
    "accepted_qty": "Принято, шт",
    "sold_qty": "Продано, шт",
    "returns_qty": "Возвраты, шт",
    "calc_stock": "Расчётный остаток",
    "revenue_rub": "Выручка, ₽",
    "last_sale_date": "Дата последней продажи",
    "days_since_last_sale": "Дней без продаж",
    "supply_age_days": "Возраст партии, дней",
    "flag_stale_stock": "Зависший остаток",
    "flag_warehouse_leak": "Потеря на складе",
}

HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
HEADER_FONT = Font(bold=True, color="FFFFFF")
STALE_FILL = PatternFill("solid", fgColor="FFD966")
LEAK_FILL = PatternFill("solid", fgColor="F4B084")


def save(df: pd.DataFrame, path: Path) -> None:
    out = df.copy()
    out["date_close"] = pd.to_datetime(out["date_close"]).dt.strftime("%Y-%m-%d")
    out["last_sale_date"] = pd.to_datetime(out["last_sale_date"]).dt.strftime("%Y-%m-%d")
    out = out.rename(columns=HEADERS_RU)

    path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        out.to_excel(writer, index=False, sheet_name="Партии")
        ws = writer.sheets["Партии"]

        # шапка
        for col_idx, _ in enumerate(out.columns, start=1):
            cell = ws.cell(row=1, column=col_idx)
            cell.fill = HEADER_FILL
            cell.font = HEADER_FONT
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.row_dimensions[1].height = 32
        ws.freeze_panes = "A2"

        # подсветка флагов
        stale_col = out.columns.get_loc(HEADERS_RU["flag_stale_stock"]) + 1
        leak_col = out.columns.get_loc(HEADERS_RU["flag_warehouse_leak"]) + 1
        for row_idx in range(2, len(out) + 2):
            if ws.cell(row=row_idx, column=stale_col).value is True:
                ws.cell(row=row_idx, column=stale_col).fill = STALE_FILL
            if ws.cell(row=row_idx, column=leak_col).value is True:
                ws.cell(row=row_idx, column=leak_col).fill = LEAK_FILL

        # ширина столбцов
        widths = {
            "№ поставки": 14, "incomeId": 12, "Дата приёмки": 13, "Склад": 14,
            "nmId": 12, "Артикул": 12, "Размер": 8, "Баркод": 16,
            "Принято, шт": 11, "Продано, шт": 11, "Возвраты, шт": 11,
            "Расчётный остаток": 14, "Выручка, ₽": 12,
            "Дата последней продажи": 16, "Дней без продаж": 12,
            "Возраст партии, дней": 14, "Зависший остаток": 14, "Потеря на складе": 14,
        }
        for col_idx, name in enumerate(out.columns, start=1):
            ws.column_dimensions[get_column_letter(col_idx)].width = widths.get(name, 14)
