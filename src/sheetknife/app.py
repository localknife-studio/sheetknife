from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

import polars as pl
from nicegui import events, run, ui

from sheetknife.core import (
    clean_table,
    fuzzy_vlookup,
    generate_sample_dirty_csv,
    generate_sample_price_lists,
    load_table,
    merge_tables,
    run_sql_or_search,
    save_table,
    split_to_zip,
)
from sheetknife.license import activate_license_key, is_pro_unlocked

WORK_DIR = Path(tempfile.gettempdir()) / "sheetknife_work"
WORK_DIR.mkdir(parents=True, exist_ok=True)
FREE_ROW_LIMIT = 50_000


def _kpi_card(title: str, value: str, accent: str = "text-sky-400"):
    with ui.card().classes("flex-1 p-3 bg-slate-900 border border-slate-800"):
        ui.label(title).classes("text-xs text-slate-400")
        lbl = ui.label(value).classes(f"text-xl font-bold {accent}")
    return lbl


def build_ui() -> None:
    ui.dark_mode().enable()
    state: dict = {
        "pro": is_pro_unlocked(),
        "main_file": None,
        "raw_df": None,
        "main_df": None,
        "merge_files": [],
        "left_df": None,
        "right_df": None,
    }

    with ui.dialog() as license_dialog, ui.card().classes("w-96 p-6"):
        ui.label("Активация SheetKnife Pro").classes("text-lg font-bold")
        ui.label("Снимает лимит в 50 000 строк, открывает склейку папок и Убийцу ВПР.").classes(
            "text-xs text-gray-400 mb-2"
        )
        key_input = ui.input("Лицензионный ключ (Polar.sh)").classes("w-full")

        def handle_activate() -> None:
            ok, msg = activate_license_key(key_input.value or "")
            ui.notify(msg, type="positive" if ok else "negative")
            if ok:
                state["pro"] = True
                status_badge.set_text("PRO ACTIVE")
                status_badge.props("color=positive")
                license_dialog.close()

        with ui.row().classes("w-full justify-between mt-4"):
            ui.link("Купить ключ ($19)", "https://polar.sh/localknife", new_tab=True).classes(
                "text-sm text-sky-400 self-center"
            )
            ui.button("Активировать", on_click=handle_activate).props("color=primary")

    with ui.header().classes("items-center justify-between px-6 py-3 bg-slate-900 border-b border-slate-800"):
        with ui.row().classes("items-center gap-3"):
            ui.icon("content_cut", size="28px").classes("text-sky-400")
            ui.label("SheetKnife").classes("text-xl font-bold tracking-tight")
            ui.label("Local Data Studio").classes("text-xs text-slate-400")

        with ui.row().classes("items-center gap-3"):
            status_badge = ui.badge(
                "PRO ACTIVE" if state["pro"] else "FREE (≤50k rows)",
                color="positive" if state["pro"] else "warning",
            )
            ui.button("Pro Ключ", icon="vpn_key", on_click=license_dialog.open).props("outline size=sm")

    with ui.tabs().classes("w-full bg-slate-900/50") as tabs:
        tab_clean = ui.tab("Нарезка и Чистка", icon="cleaning_services")
        tab_merge = ui.tab("Склейка файлов (Pro)", icon="merge_type")
        tab_vlookup = ui.tab("Убийца ВПР (Pro)", icon="join_inner")

    with ui.tab_panels(tabs, value=tab_clean).classes("w-full max-w-6xl mx-auto p-6"):
        # ==================== ВКЛАДКА 1: SPLIT & CLEAN ====================
        with ui.tab_panel(tab_clean):
            with ui.row().classes("w-full items-center justify-between mb-3"):
                info_label = ui.label("Перетащите CSV, Excel (.xlsx) или Parquet файл").classes("text-sm text-slate-300")
                busy_spinner = ui.spinner(size="sm", color="sky").classes("hidden")

            with ui.row().classes("w-full gap-3 mb-4"):
                kpi_rows = _kpi_card("Строк в таблице", "0", "text-sky-400")
                kpi_cols = _kpi_card("Колонок", "0", "text-slate-200")
                kpi_delta = _kpi_card("Удалено / Отфильтровано", "0", "text-emerald-400")

            preview_container = ui.column().classes("w-full mt-4")

            def set_busy(active: bool) -> None:
                busy_spinner.classes(remove="hidden" if active else "", add="" if active else "hidden")

            def render_preview(df: pl.DataFrame, delta: int = 0) -> None:
                kpi_rows.set_text(f"{df.height:,}")
                kpi_cols.set_text(f"{df.width}")
                kpi_delta.set_text(f"{delta:,}")
                preview_container.clear()
                with preview_container:
                    ui.label(f"Предпросмотр (показано 20 из {df.height:,} строк):").classes("text-xs text-slate-400")
                    cols = [{"name": c, "label": c, "field": c} for c in df.columns[:12]]
                    rows = df.head(20).to_dicts()
                    ui.table(columns=cols, rows=rows).classes("w-full").props("dense flat bordered")

            async def on_main_upload(e: events.UploadEventArguments) -> None:
                set_busy(True)
                try:
                    dest = WORK_DIR / e.file.name
                    await e.file.save(dest)
                    state["main_file"] = dest
                    info_label.set_text(f"Читаем {e.file.name}...")
                    df = await run.io_bound(load_table, dest)
                    state["raw_df"] = df
                    state["main_df"] = df
                    info_label.set_text(f"Файл: {e.file.name}")
                    mask_select.options = df.columns
                    mask_select.update()
                    dedup_select.options = df.columns
                    dedup_select.update()
                    render_preview(df, 0)
                finally:
                    set_busy(False)

            ui.upload(
                label="Загрузить таблицу (CSV / XLSX / Parquet)",
                auto_upload=True,
                on_upload=on_main_upload,
            ).props('accept=".csv,.xlsx,.xls,.parquet"').classes("w-full mb-4")

            async def load_demo_sample() -> None:
                set_busy(True)
                try:
                    df = await run.io_bound(generate_sample_dirty_csv, 40_000)
                    demo_path = WORK_DIR / "sample_dirty_40k.csv"
                    await run.io_bound(save_table, df, demo_path)
                    state["main_file"] = demo_path
                    state["raw_df"] = df
                    state["main_df"] = df
                    info_label.set_text("Демо-набор: sample_dirty_40k.csv")
                    mask_select.options = df.columns
                    mask_select.update()
                    dedup_select.options = df.columns
                    dedup_select.update()
                    render_preview(df, 0)
                    ui.notify("Загружен грязный демо-файл (40k строк)!", type="positive")
                finally:
                    set_busy(False)

            with ui.row().classes("w-full items-center gap-3 mb-4"):
                ui.button(
                    "Загрузить демо-таблицу (40k строк)",
                    icon="science",
                    on_click=load_demo_sample,
                ).props("outline size=sm color=accent")
                filter_input = ui.input(
                    placeholder="Поиск текста или SQL: SELECT * FROM data WHERE amount_usd > 300"
                ).classes("flex-1")

                async def apply_filter() -> None:
                    if state["raw_df"] is None:
                        ui.notify("Сначала загрузите файл или демо-таблицу!", type="warning")
                        return
                    set_busy(True)
                    try:
                        filtered = await run.io_bound(run_sql_or_search, state["raw_df"], filter_input.value or "")
                        state["main_df"] = filtered
                        removed = max(0, state["raw_df"].height - filtered.height)
                        info_label.set_text("Применен SQL / текстовый фильтр")
                        render_preview(filtered, removed)
                    except Exception as exc:
                        ui.notify(f"Ошибка SQL/фильтра: {exc}", type="negative")
                    finally:
                        set_busy(False)

                def reset_filter() -> None:
                    if state["raw_df"] is None:
                        return
                    filter_input.set_value("")
                    state["main_df"] = state["raw_df"]
                    info_label.set_text("Фильтр сброшен")
                    render_preview(state["raw_df"], 0)

                ui.button("Применить", icon="filter_alt", on_click=apply_filter).props("size=sm")
                ui.button("Сбросить", icon="restart_alt", on_click=reset_filter).props("outline size=sm")

            with ui.row().classes("w-full gap-6 items-start"):
                with ui.card().classes("flex-1 p-4 bg-slate-900 border border-slate-800"):
                    ui.label("1-Click Очистка").classes("font-bold mb-2")
                    chk_dups = ui.checkbox("Удалить дубликаты", value=True)
                    chk_trim = ui.checkbox("Убрать лишние пробелы", value=True)
                    chk_empty = ui.checkbox("Удалить пустые строки", value=True)
                    dedup_select = ui.select([], multiple=True, label="Искать дубли по колонкам (пусто = вся строка)").classes("w-full mt-2")
                    mask_select = ui.select([], multiple=True, label="Замаскировать PII колонки").classes("w-full mt-2")
                    out_fmt = ui.select(["csv", "xlsx", "parquet"], value="csv", label="Формат экспорта").classes("w-full mt-2")

                    async def run_clean() -> None:
                        if state["main_df"] is None:
                            ui.notify("Сначала загрузите файл!", type="warning")
                            return
                        df = state["main_df"]
                        if not state["pro"] and df.height > FREE_ROW_LIMIT:
                            ui.notify(f"Лимит Free: {FREE_ROW_LIMIT:,} строк. Активируйте Pro!", type="warning")
                            license_dialog.open()
                            return
                        set_busy(True)
                        try:
                            cleaned = await run.io_bound(
                                clean_table,
                                df,
                                chk_dups.value,
                                chk_trim.value,
                                chk_empty.value,
                                mask_select.value,
                                dedup_select.value,
                            )
                            removed = max(0, df.height - cleaned.height)
                            state["main_df"] = cleaned
                            render_preview(cleaned, removed)
                            out_path = WORK_DIR / f"cleaned_{state['main_file'].stem}.{out_fmt.value}"
                            await run.io_bound(save_table, cleaned, out_path)
                            ui.notify(f"Очищено! Удалено строк: {removed:,}", type="positive")
                            ui.download(out_path)
                        finally:
                            set_busy(False)

                    ui.button("Очистить и Скачать", icon="download", on_click=run_clean).classes("mt-4 w-full")

                with ui.card().classes("flex-1 p-4 bg-slate-900 border border-slate-800"):
                    ui.label("Нарезка гиганта (Split -> ZIP)").classes("font-bold mb-2")
                    chunk_rows = ui.number("Строк в одном файле", value=100_000, min=100, step=10_000).classes("w-full")
                    split_fmt = ui.select(["csv", "xlsx", "parquet"], value="csv", label="Формат кусков").classes("w-full mt-2")

                    async def run_split() -> None:
                        if state["main_file"] is None:
                            ui.notify("Сначала загрузите файл!", type="warning")
                            return
                        if not state["pro"] and state["main_df"].height > FREE_ROW_LIMIT:
                            ui.notify("Для файлов >50k строк нужна Pro-лицензия", type="warning")
                            license_dialog.open()
                            return
                        set_busy(True)
                        try:
                            zip_path = WORK_DIR / f"{state['main_file'].stem}_split.zip"
                            _, parts = await run.io_bound(
                                split_to_zip,
                                state["main_file"],
                                int(chunk_rows.value),
                                zip_path,
                                split_fmt.value,
                            )
                            ui.notify(f"Нарезано на {parts} частей!", type="positive")
                            ui.download(zip_path)
                        finally:
                            set_busy(False)

                    ui.button("Разбить и Скачать ZIP", icon="folder_zip", on_click=run_split).classes("mt-4 w-full")

        # ==================== ВКЛАДКА 2: BATCH MERGE ====================
        with ui.tab_panel(tab_merge):
            ui.label("Склейте десятки CSV/XLSX файлов в одну чистую таблицу").classes("text-sm text-slate-300 mb-3")
            merge_list_lbl = ui.label("Файлов в очереди: 0").classes("text-xs text-slate-400 mb-2")

            async def on_merge_upload(e: events.UploadEventArguments) -> None:
                dest = WORK_DIR / f"merge_{e.file.name}"
                await e.file.save(dest)
                state["merge_files"].append(dest)
                merge_list_lbl.set_text(f"Файлов в очереди: {len(state['merge_files'])}")

            ui.upload(
                label="Выберите сразу несколько файлов",
                multiple=True,
                auto_upload=True,
                on_upload=on_merge_upload,
            ).props('accept=".csv,.xlsx,.xls,.parquet"').classes("w-full mb-4")

            merge_fmt = ui.select(["csv", "xlsx", "parquet"], value="xlsx", label="Формат результата").classes("w-60")

            async def run_merge() -> None:
                if not state["pro"] and len(state["merge_files"]) > 2:
                    ui.notify("Склейка >2 файлов доступна в Pro-версии!", type="warning")
                    license_dialog.open()
                    return
                if not state["merge_files"]:
                    ui.notify("Загрузите файлы!", type="warning")
                    return
                merged = await run.io_bound(merge_tables, state["merge_files"])
                out_path = WORK_DIR / f"merged_result.{merge_fmt.value}"
                await run.io_bound(save_table, merged, out_path)
                ui.notify(f"Склеено строк: {merged.height:,}", type="positive")
                ui.download(out_path)

            with ui.row().classes("gap-3 mt-4"):
                ui.button("Склеить и Скачать", icon="merge_type", on_click=run_merge)
                ui.button(
                    "Очистить список",
                    on_click=lambda: (state["merge_files"].clear(), merge_list_lbl.set_text("Файлов в очереди: 0")),
                ).props("outline")

        # ==================== ВКЛАДКА 3: FUZZY VLOOKUP ====================
        with ui.tab_panel(tab_vlookup):
            ui.label("Соедините 2 таблицы (например: Ваши остатки + Прайс поставщика) без формул ВПР").classes(
                "text-sm text-slate-300 mb-4"
            )

            async def load_demo_prices() -> None:
                left_df, right_df = await run.io_bound(generate_sample_price_lists)
                state["left_df"], state["right_df"] = left_df, right_df
                left_col_select.options, left_col_select.value = left_df.columns, "product_name"
                right_col_select.options, right_col_select.value = right_df.columns, "supplier_title"
                left_col_select.update()
                right_col_select.update()
                ui.notify("Загружены 2 тестовых прайса с разными названиями товаров!", type="positive")

            ui.button(
                "Загрузить тестовые прайсы (Мой склад + Поставщик)",
                icon="science",
                on_click=load_demo_prices,
            ).props("outline size=sm color=accent").classes("mb-3")

            with ui.row().classes("w-full gap-4"):
                with ui.card().classes("flex-1 p-4 bg-slate-900 border border-slate-800"):
                    ui.label("1. Основная таблица (Left)").classes("font-bold mb-2")
                    left_col_select = ui.select([], label="Колонка для поиска").classes("w-full mt-2")

                    async def on_left_upload(e: events.UploadEventArguments) -> None:
                        dest = WORK_DIR / f"left_{e.file.name}"
                        await e.file.save(dest)
                        df = await run.io_bound(load_table, dest)
                        state["left_df"] = df
                        left_col_select.options = df.columns
                        left_col_select.value = df.columns[0] if df.columns else None
                        left_col_select.update()

                    ui.upload(auto_upload=True, on_upload=on_left_upload).props('accept=".csv,.xlsx,.parquet"').classes("w-full")

                with ui.card().classes("flex-1 p-4 bg-slate-900 border border-slate-800"):
                    ui.label("2. Справочник / Прайс (Right)").classes("font-bold mb-2")
                    right_col_select = ui.select([], label="Колонка для сравнения").classes("w-full mt-2")

                    async def on_right_upload(e: events.UploadEventArguments) -> None:
                        dest = WORK_DIR / f"right_{e.file.name}"
                        await e.file.save(dest)
                        df = await run.io_bound(load_table, dest)
                        state["right_df"] = df
                        right_col_select.options = df.columns
                        right_col_select.value = df.columns[0] if df.columns else None
                        right_col_select.update()

                    ui.upload(auto_upload=True, on_upload=on_right_upload).props('accept=".csv,.xlsx,.parquet"').classes("w-full")

            threshold_slider = ui.slider(min=50, max=100, value=85).props("label-always").classes("mt-6 w-96")
            ui.label("Порог похожести (%) — 100% для точного совпадения, 80-85% для опечаток").classes(
                "text-xs text-slate-400"
            )

            vlookup_preview = ui.column().classes("w-full mt-4")

            async def run_fuzzy() -> None:
                if not state["pro"]:
                    ui.notify("Убийца ВПР (Fuzzy Match) доступен в Pro-версии!", type="warning")
                    license_dialog.open()
                    return
                if state["left_df"] is None or state["right_df"] is None:
                    ui.notify("Загрузите обе таблицы!", type="warning")
                    return
                if not left_col_select.value or not right_col_select.value:
                    ui.notify("Выберите колонки для сравнения!", type="warning")
                    return
                joined = await run.io_bound(
                    fuzzy_vlookup,
                    state["left_df"],
                    state["right_df"],
                    left_col_select.value,
                    right_col_select.value,
                    int(threshold_slider.value),
                )
                vlookup_preview.clear()
                with vlookup_preview:
                    ui.label(f"Результат сшивки (первые 20 из {joined.height:,} строк):").classes("text-xs text-emerald-400")
                    cols = [{"name": c, "label": c, "field": c} for c in joined.columns[:12]]
                    ui.table(columns=cols, rows=joined.head(20).to_dicts()).classes("w-full").props("dense flat bordered")

                out_path = WORK_DIR / "vlookup_result.xlsx"
                await run.io_bound(save_table, joined, out_path)
                ui.notify(f"Соединено! Итого строк: {joined.height:,}", type="positive")
                ui.download(out_path)

            ui.button("Соединить таблицы и Скачать XLSX", icon="bolt", on_click=run_fuzzy).classes("mt-4")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--native", action="store_true", help="Запуск как десктопное окно")
    parser.add_argument("--web", action="store_true", help="Принудительно запустить в браузере")
    args, _ = parser.parse_known_args()

    is_frozen = getattr(sys, "frozen", False)
    use_native = (args.native or is_frozen) and not args.web

    build_ui()
    ui.run(
        title="SheetKnife — Local Data Studio",
        native=use_native,
        window_size=(1240, 840) if use_native else None,
        reload=False,
    )


if __name__ in {"__main__", "__mp_main__"}:
    main()
