# Примеры сырых данных WB Statistics API

Файлы сгенерированы `src/mock_data.py` и имитируют структуру ответов реального API. Для просмотра формата без обращения к WB.

| Файл | Эндпоинт | Описание |
|---|---|---|
| `incomes_sample.json` | `GET /api/v1/supplier/incomes` | Поставки на склады. Ключ для связки — `incomeId`. |
| `sales_sample.json` | `GET /api/v1/supplier/sales` | Продажи (`saleID` начинается с `S`) и возвраты (`R`). Поле `incomeID` ссылается на запись из `incomes`. |
| `stocks_sample.json` | `GET /api/v1/supplier/stocks` | Текущие остатки по `nmId`+склад. **Без** поля `incomeId`. |
