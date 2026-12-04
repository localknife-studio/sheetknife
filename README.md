<div align="center">

# 🔪 SheetKnife
### Open, Clean, Split & Fuzzy-VLOOKUP Giant CSV/Excel Files — Locally.

[![Try Web Demo](https://img.shields.io/badge/Web_Demo-Try_Free_in_Browser-0ea5e9?style=for-the-badge)](https://localknife-studio.github.io/sheetknife/)
[![Download Desktop](https://img.shields.io/badge/Desktop_Pro-Windows_&_macOS-10b981?style=for-the-badge)](https://polar.sh/localknife)
[![Built with Polars](https://img.shields.io/badge/Engine-Polars_&_RapidFuzz-f59e0b?style=for-the-badge)](https://pola.rs)

**Excel crashes on 500MB+ CSVs? Garbled Cyrillic/UTF-8 encodings? VLOOKUP takes forever?**  
SheetKnife processes millions of rows locally in seconds — zero cloud uploads.

<!-- Снимите 15-секундную GIF-ку работы программы, положите в assets/demo.gif и раскомментируйте строку ниже -->
<!-- ![SheetKnife Demo](assets/demo.gif) -->

</div>

---

## ⚡ Что умеет SheetKnife

* **🚀 Нарезка гигантов (Split & Preview):** Открывает CSV/Parquet любого размера за секунду и режет на удобные части для Excel/CRM.
* **🔍 Поиск и SQL-фильтр:** Мгновенный поиск по всей таблице или SQL-запросы (`SELECT * FROM data WHERE ...`) на движке Polars SQL.
* **🧹 Чистка в 1 клик (1-Click Clean):** Удаляет дубликаты, пустые строки, лишние пробелы, лечит битые кодировки (`UTF-8` / `Windows-1251`) и маскирует PII-колонки.
* **📂 Склейка папок (Batch Merge):** Объединяет десятки разных CSV и `.xlsx` файлов в одну таблицу, даже если порядок колонок не совпадает.
* **⚡ Убийца ВПР (Fuzzy VLOOKUP):** Соединяет 2 таблицы (например, *«Склад»* + *«Прайс поставщика»*) по точному артикулу или похожему названию без формул Excel.

---

## 🆓 Free vs 💎 Pro Desktop

| Возможность | Free (Web Demo / Open Core) | Pro Desktop ($19 One-Time) |
| :--- | :---: | :---: |
| Работа в браузере без установки (WebAssembly) | ✅ *(до 30 МБ)* | ✅ *(безлимит офлайн)* |
| Предпросмотр, чистка, SQL-фильтр и нарезка CSV/Excel | ✅ *(до 50 000 строк)* | ✅ *(1–10+ ГБ)* |
| Автолечение кодировок и экспорт с BOM для Excel | ✅ | ✅ |
| Пакетная склейка десятков файлов (Batch Merge) | ❌ *(до 2 файлов)* | ✅ **Безлимит** |
| **Убийца ВПР (Fuzzy VLOOKUP)** с порогом схожести | ❌ | ✅ **Полный доступ** |
| Лицензия на 3 устройства + единый ключ Bundle ($49) | — | ✅ |

👉 **[Попробовать бесплатно в браузере](https://localknife-studio.github.io/sheetknife/)** | 👉 **[Купить Pro-версию ($19)](https://polar.sh/localknife)**

---

## 🛠️ Запуск из исходников (для разработчиков)

```bash
git clone https://github.com/localknife-studio/sheetknife.git
cd sheetknife
uv sync

# Запуск как Web-интерфейс:
uv run sheetknife

# Запуск как нативное Desktop-окно:
uv run sheetknife --native

# Экспорт WASM-демки для GitHub Pages:
uv sync --extra demo
uv run marimo export html-wasm web_demo/demo_marimo.py -o docs --mode run
```
