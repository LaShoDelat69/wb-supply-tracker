"""WB Statistics API client.

Limit: WB throttles statistics endpoints to ~1 request per minute per token.
We wait between calls, retry on 429, и кешируем итог каждого фетча на диск,
чтобы повторный прогон не дёргал WB заново.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import requests

from .config import DATA_DIR, WB_API_TOKEN, WB_STATS_BASE

REQUEST_DELAY_SEC = 65
REQUEST_TIMEOUT_SEC = 120
CACHE_DIR = DATA_DIR / "cache"


def _headers() -> dict[str, str]:
    if not WB_API_TOKEN:
        raise RuntimeError(
            "WB_API_TOKEN пуст. Скопируй .env.example в .env и впиши туда токен "
            "(право Statistics, действует 180 дней)."
        )
    return {"Authorization": WB_API_TOKEN}


def _get(path: str, params: dict[str, Any]) -> list[dict]:
    url = f"{WB_STATS_BASE}{path}"
    attempt = 0
    while True:
        attempt += 1
        response = requests.get(url, headers=_headers(), params=params, timeout=REQUEST_TIMEOUT_SEC)
        if response.status_code == 401:
            raise RuntimeError("401 Unauthorized: токен невалиден или истёк (180 дней).")
        if response.status_code == 403:
            raise RuntimeError(
                "403 Forbidden: у токена нет права 'Statistics'. "
                "Перевыпусти токен в кабинете продавца с этим правом."
            )
        if response.status_code == 429:
            wait = min(120, 30 * attempt)
            print(f"  [429] WB throttled, sleeping {wait}s")
            time.sleep(wait)
            continue
        response.raise_for_status()
        return response.json() or []


def fetch_incomes(date_from: str, use_cache: bool = True) -> list[dict]:
    """Все поставки с момента date_from. ISO-формат: 'YYYY-MM-DD' или 'YYYY-MM-DDTHH:MM:SS'."""
    return _fetch_with_cache("incomes", date_from, use_cache,
                             lambda: _paginate("/api/v1/supplier/incomes", date_from))


def fetch_sales(date_from: str, use_cache: bool = True) -> list[dict]:
    """Все продажи и возвраты с момента date_from."""
    return _fetch_with_cache("sales", date_from, use_cache,
                             lambda: _paginate("/api/v1/supplier/sales", date_from, extra={"flag": 0}))


def fetch_stocks(date_from: str = "2019-06-20", use_cache: bool = True) -> list[dict]:
    """Текущие остатки. dateFrom можно ставить любую старую дату — API вернёт актуальный срез."""
    return _fetch_with_cache("stocks", date_from, use_cache,
                             lambda: _get("/api/v1/supplier/stocks", {"dateFrom": date_from}))


def _fetch_with_cache(name: str, date_from: str, use_cache: bool, fetcher) -> list[dict]:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = CACHE_DIR / f"{name}_{date_from.replace(':', '-')}.json"
    if use_cache and cache_path.exists():
        print(f"[WB API] /{name} since {date_from}  (cache hit: {cache_path.name})")
        return json.loads(cache_path.read_text(encoding="utf-8"))
    print(f"[WB API] /{name} since {date_from}")
    data = fetcher()
    cache_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print(f"  cached → {cache_path.name}")
    return data


def _paginate(path: str, date_from: str, extra: dict | None = None) -> list[dict]:
    """WB пагинирует через max(lastChangeDate) предыдущей страницы — крутим, пока не пусто."""
    all_records: list[dict] = []
    cursor = date_from
    page = 0
    while True:
        page += 1
        params = {"dateFrom": cursor}
        if extra:
            params.update(extra)
        batch = _get(path, params)
        print(f"  page {page}: +{len(batch)} records (cursor={cursor})")
        if not batch:
            break
        all_records.extend(batch)
        new_cursor = max(r["lastChangeDate"] for r in batch)
        if new_cursor == cursor:
            break
        cursor = new_cursor
        time.sleep(REQUEST_DELAY_SEC)
    return all_records
