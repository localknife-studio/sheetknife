import marimo

app = marimo.App(width="medium")


@app.cell
def _():
    import io
    import random
    import marimo as mo
    import polars as pl
    return io, mo, pl, random


@app.cell
def _(mo):
    mo.md(
        """
        # 🔪 SheetKnife Web Demo (100% Browser WASM)
        **Ваши данные не покидают ваш браузер.** Работает на WebAssembly + Polars.  
        *Нужны файлы 1–5 ГБ, склейка папок и Fuzzy VLOOKUP?* 👉 **[Скачать Desktop Pro ($19)](https://polar.sh/localknife)**
        """
    )
    return


@app.cell
def _(mo):
    file_upload = mo.ui.file(filetypes=[".csv"], label="Загрузите свой CSV (до 30 МБ)")
    use_sample = mo.ui.checkbox(value=True, label="Использовать встроенный демо-файл (10 000 строк), если файл не загружен")
    drop_dups = mo.ui.checkbox(value=True, label="Удалить дубликаты")
    sql_box = mo.ui.text(
        value="SELECT * FROM data WHERE amount_usd > 150",
        label="SQL фильтр (таблица называется `data`, очистите поле чтобы отключить)",
        full_width=True,
    )
    mo.vstack([file_upload, use_sample, drop_dups, sql_box])
    return drop_dups, file_upload, sql_box, use_sample


@app.cell
def _(drop_dups, file_upload, io, mo, pl, random, sql_box, use_sample):
    if file_upload.value:
        df = pl.read_csv(io.BytesIO(file_upload.contents()), encoding="utf8-lossy", ignore_errors=True)
    elif use_sample.value:
        n = 10_000
        df = pl.DataFrame({
            "order_id": [1000 + (i % 9500) for i in range(n)],
            "category": [["Electronics", "Office", "Home"][i % 3] for i in range(n)],
            "amount_usd": [round(random.uniform(10.0, 500.0), 2) for _ in range(n)],
            "status": [["paid", "pending"][i % 2] for i in range(n)],
        })
    else:
        mo.stop(True, mo.md("👆 Загрузите CSV или включите демо-файл."))

    if drop_dups.value:
        df = df.unique(maintain_order=True)

    if sql_box.value.strip():
        try:
            df = pl.SQLContext(data=df, eager=True).execute(sql_box.value.strip())
        except Exception as exc:
            mo.stop(True, mo.md(f"⚠️ Ошибка SQL: `{exc}`"))

    out_buf = io.BytesIO()
    df.write_csv(out_buf)
    mo.vstack([
        mo.md(f"**Результат:** `{df.height:,}` строк × `{df.width}` колонок"),
        mo.ui.table(df.head(15).to_dicts()),
        mo.download(data=out_buf.getvalue(), filename="sheetknife_result.csv", label="⬇️ Скачать результат (CSV)"),
    ])
    return
