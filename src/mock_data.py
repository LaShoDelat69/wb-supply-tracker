"""Генератор моков, имитирующих ответы WB Statistics API.

Сценарий специально сконструирован, чтобы в выходной таблице были все интересные случаи:
- Поставка, которая распродана почти полностью и активно продаётся → норма
- Поставка с давним последним заказом и остатком → флаг "зависший остаток"
- SKU, у которого расчётный остаток по поставкам > текущий /stocks → флаг "потеря на складе"
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta

random.seed(42)

WAREHOUSES = ["Коледино", "Электросталь", "Казань", "Подольск", "Тула"]
ARTICLES = [
    ("ART-001", "Футболка базовая", ["S", "M", "L", "XL"]),
    ("ART-002", "Джинсы прямые", ["42", "44", "46", "48"]),
    ("ART-003", "Кроссовки беговые", ["39", "40", "41", "42"]),
    ("ART-004", "Худи оверсайз", ["S", "M", "L"]),
    ("ART-005", "Платье летнее", ["42", "44", "46"]),
]
TODAY = datetime(2026, 5, 19)


def _nm_id(article_idx: int, size_idx: int) -> int:
    return 100_000_000 + article_idx * 1000 + size_idx


def _barcode(nm_id: int) -> str:
    return f"200000{nm_id}"


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def generate_incomes() -> list[dict]:
    """8 поставок за последние 6 месяцев, на разные склады."""
    incomes = []
    for i in range(8):
        income_id = 9_000_000 + i
        number = f"WB-{2026000 + i}"
        date_ship = TODAY - timedelta(days=180 - i * 22)
        date_close = date_ship + timedelta(days=random.randint(2, 5))
        warehouse = random.choice(WAREHOUSES)
        # 2-4 артикула в поставке, по 2-3 размера каждого
        articles_in_supply = random.sample(ARTICLES, k=random.randint(2, 4))
        for art_idx, (article, _name, sizes) in enumerate(articles_in_supply):
            for size_idx, size in enumerate(random.sample(sizes, k=min(3, len(sizes)))):
                global_art_idx = next(i for i, a in enumerate(ARTICLES) if a[0] == article)
                nm_id = _nm_id(global_art_idx, size_idx)
                qty = random.randint(20, 120)
                incomes.append({
                    "incomeId": income_id,
                    "number": number,
                    "date": _iso(date_ship),
                    "lastChangeDate": _iso(date_close),
                    "dateClose": _iso(date_close),
                    "warehouseName": warehouse,
                    "nmId": nm_id,
                    "supplierArticle": article,
                    "techSize": size,
                    "barcode": _barcode(nm_id),
                    "quantity": qty,
                    "totalPrice": qty * random.randint(500, 3000),
                    "status": "Принято",
                })
    return incomes


def generate_sales(incomes: list[dict]) -> list[dict]:
    """Для каждой партии — продаём 20-95% (но одну партию намеренно тормозим)."""
    sales = []
    sale_counter = 0
    # партия №2 и №5 — "зависшие": продавались только в начале, потом стоп
    stalled_income_ids = {9_000_002, 9_000_005}

    for inc in incomes:
        income_id = inc["incomeId"]
        accepted_qty = inc["quantity"]
        date_close = datetime.strptime(inc["dateClose"], "%Y-%m-%dT%H:%M:%S")
        days_since_close = (TODAY - date_close).days

        if income_id in stalled_income_ids:
            sell_share = random.uniform(0.25, 0.55)
            # Продажи только в первые 30 дней после приёмки
            max_sale_offset = min(30, days_since_close)
        else:
            sell_share = random.uniform(0.55, 0.95)
            max_sale_offset = days_since_close

        sold_qty = int(accepted_qty * sell_share)
        for _ in range(sold_qty):
            sale_counter += 1
            sale_date = date_close + timedelta(days=random.randint(1, max(1, max_sale_offset)))
            price = random.randint(500, 3000)
            sales.append({
                "saleID": f"S{sale_counter:010d}",
                "srid": f"srid-{sale_counter:012d}",
                "date": _iso(sale_date),
                "lastChangeDate": _iso(sale_date),
                "incomeID": income_id,
                "nmId": inc["nmId"],
                "supplierArticle": inc["supplierArticle"],
                "techSize": inc["techSize"],
                "barcode": inc["barcode"],
                "warehouseName": inc["warehouseName"],
                "totalPrice": price,
                "priceWithDisc": price * 0.7,
                "forPay": price * 0.6,
                "finishedPrice": price * 0.7,
            })

        # ~5% возвраты
        returns_qty = max(0, int(sold_qty * 0.05))
        for _ in range(returns_qty):
            sale_counter += 1
            ret_date = date_close + timedelta(days=random.randint(2, max(2, max_sale_offset + 5)))
            sales.append({
                "saleID": f"R{sale_counter:010d}",
                "srid": f"srid-{sale_counter:012d}",
                "date": _iso(ret_date),
                "lastChangeDate": _iso(ret_date),
                "incomeID": income_id,
                "nmId": inc["nmId"],
                "supplierArticle": inc["supplierArticle"],
                "techSize": inc["techSize"],
                "barcode": inc["barcode"],
                "warehouseName": inc["warehouseName"],
                "totalPrice": 0,
                "priceWithDisc": 0,
                "forPay": 0,
                "finishedPrice": 0,
            })
    return sales


def generate_stocks(incomes: list[dict], sales: list[dict]) -> list[dict]:
    """Текущий /stocks = accepted − sold + returned (агрегировано по nmId+склад).

    На одном nmId искусственно занижаем quantity → имитируем потерю на складе.
    """
    from collections import defaultdict
    accepted = defaultdict(int)
    sold = defaultdict(int)
    returned = defaultdict(int)

    sku_meta: dict[tuple, dict] = {}
    for inc in incomes:
        key = (inc["nmId"], inc["warehouseName"])
        accepted[key] += inc["quantity"]
        sku_meta[key] = inc

    for s in sales:
        key = (s["nmId"], s["warehouseName"])
        if s["saleID"].startswith("S"):
            sold[key] += 1
        elif s["saleID"].startswith("R"):
            returned[key] += 1

    stocks = []
    leak_target = None
    for key, inc in sku_meta.items():
        qty = accepted[key] - sold[key] + returned[key]
        # один SKU "теряем" — занижаем остаток на 30%
        if leak_target is None and qty > 20:
            qty = int(qty * 0.7)
            leak_target = key
        stocks.append({
            "lastChangeDate": _iso(TODAY),
            "warehouseName": inc["warehouseName"],
            "supplierArticle": inc["supplierArticle"],
            "nmId": inc["nmId"],
            "barcode": inc["barcode"],
            "techSize": inc["techSize"],
            "quantity": max(0, qty),
            "inWayToClient": 0,
            "inWayFromClient": 0,
            "quantityFull": max(0, qty),
            "Price": 1500,
            "Discount": 30,
        })
    return stocks


def generate_all() -> tuple[list[dict], list[dict], list[dict]]:
    incomes = generate_incomes()
    sales = generate_sales(incomes)
    stocks = generate_stocks(incomes, sales)
    print(f"[mock] incomes={len(incomes)} rows, sales={len(sales)} rows, stocks={len(stocks)} rows")
    return incomes, sales, stocks
