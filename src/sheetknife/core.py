from __future__ import annotations

import random
import shutil
import zipfile
from pathlib import Path
from typing import Literal

import polars as pl
from charset_normalizer import from_path
from rapidfuzz import fuzz, process


def detect_csv_params(file_path: Path) -> tuple[str, str]:
    """Определяет кодировку (включая CP1251/UTF-8) и разделитель CSV."""
    raw = file_path.read_bytes()[:65536]
    best = from_path(file_path).best()
    encoding = best.encoding if best else "utf-8"
    if encoding.lower() in {"ascii", "utf_8", "utf-8-sig"}:
        encoding = "utf8-lossy"

    sample = raw.decode("utf-8", errors="ignore")
    first_line = sample.splitlines()[0] if sample.splitlines() else ""
    candidates = {",": first_line.count(","), ";": first_line.count(";"), "\t": first_line.count("\t")}
    separator = max(candidates, key=candidates.get) if any(candidates.values()) else ","
    return encoding, separator


def load_table(file_path: Path) -> pl.DataFrame:
    """Универсальное быстрое чтение CSV / Excel / Parquet."""
    ext = file_path.suffix.lower()
    if ext == ".parquet":
        return pl.read_parquet(file_path)
    if ext in {".xlsx", ".xls"}:
        return pl.read_excel(file_path)

    encoding, sep = detect_csv_params(file_path)
    # Polars ожидает utf8 или utf8-lossy, для остальных перекодируем через Python
    if encoding in {"utf8-lossy", "utf-8", "utf_8"}:
        return pl.read_csv(
            file_path,
            separator=sep,
            encoding="utf8-lossy",
            infer_schema_length=2000,
            ignore_errors=True,
        )
    text = file_path.read_text(encoding=encoding, errors="replace")
    return pl.read_csv(
        text.encode("utf-8"),
        separator=sep,
        encoding="utf8",
        infer_schema_length=2000,
        ignore_errors=True,
    )


def save_table(df: pl.DataFrame, out_path: Path) -> Path:
    """Сохраняет результат в выбранный формат."""
    ext = out_path.suffix.lower()
    if ext == ".parquet":
        df.write_parquet(out_path)
    elif ext == ".xlsx":
        df.write_excel(out_path)
    else:
        # utf-8-sig (с BOM), чтобы русский текст сразу открывался в Excel без кракозябр
        with out_path.open("wb") as f:
            f.write(b"\xef\xbb\xbf")
            df.write_csv(f)
    return out_path


def clean_table(
    df: pl.DataFrame,
    drop_duplicates: bool = True,
    trim_whitespace: bool = True,
    drop_empty_rows: bool = True,
    mask_columns: list[str] | None = None,
    dedup_columns: list[str] | None = None,
) -> pl.DataFrame:
    """Чистка таблицы в 1 клик + опциональная маскировка конфиденциальных колонок."""
    result = df

    if trim_whitespace:
        str_cols = [c for c, dt in result.schema.items() if dt == pl.String]
        if str_cols:
            result = result.with_columns([pl.col(c).str.strip_chars() for c in str_cols])

    if drop_empty_rows:
        result = result.filter(~pl.all_horizontal(pl.all().is_null()))

    if drop_duplicates:
        subset = [c for c in (dedup_columns or []) if c in result.columns] or None
        result = result.unique(subset=subset, maintain_order=True)

    if mask_columns:
        exprs = [
            pl.col(c).cast(pl.String).str.slice(0, 2).add("***MASKED***").alias(c)
            for c in mask_columns
            if c in result.columns
        ]
        if exprs:
            result = result.with_columns(exprs)

    return result


def split_to_zip(
    file_path: Path,
    rows_per_chunk: int,
    out_zip: Path,
    output_format: Literal["csv", "xlsx", "parquet"] = "csv",
) -> tuple[Path, int]:
    """Режет большую таблицу на части и упаковывает в ZIP."""
    df = load_table(file_path)
    total_rows = df.height
    stem = file_path.stem
    chunk_dir = out_zip.parent / f"{stem}_chunks"
    chunk_dir.mkdir(parents=True, exist_ok=True)

    parts = 0
    try:
        with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for idx, start in enumerate(range(0, max(total_rows, 1), rows_per_chunk), start=1):
                chunk = df.slice(start, rows_per_chunk)
                part_path = chunk_dir / f"{stem}_part_{idx}.{output_format}"
                save_table(chunk, part_path)
                zf.write(part_path, arcname=part_path.name)
                part_path.unlink(missing_ok=True)
                parts += 1
    finally:
        shutil.rmtree(chunk_dir, ignore_errors=True)

    return out_zip, parts


def merge_tables(file_paths: list[Path]) -> pl.DataFrame:
    """Склейка множества файлов даже с отличающимися колонками."""
    frames = [load_table(p).with_columns(pl.lit(p.name).alias("_source_file")) for p in file_paths]
    if not frames:
        raise ValueError("Не выбраны файлы для склейки.")
    return pl.concat(frames, how="diagonal_relaxed")


def fuzzy_vlookup(
    left_df: pl.DataFrame,
    right_df: pl.DataFrame,
    left_key: str,
    right_key: str,
    threshold: int = 80,
    exact_first: bool = True,
) -> pl.DataFrame:
    """
    Убийца ВПР: соединяет две таблицы по точному или похожему тексту (RapidFuzz).
    Идеально для сверки прайсов, номенклатуры и баз клиентов.
    """
    if exact_first and threshold == 100:
        return left_df.join(right_df, left_on=left_key, right_on=right_key, how="left")

    right_choices = (
        right_df.select(pl.col(right_key).cast(pl.String).fill_null(""))
        .to_series()
        .to_list()
    )
    unique_right = [v for v in dict.fromkeys(right_choices) if v]
    left_vals = left_df.select(pl.col(left_key).cast(pl.String).fill_null("")).to_series().to_list()

    matched_keys: list[str | None] = []
    scores: list[float] = []
    cache: dict[str, tuple[str | None, float]] = {}

    for val in left_vals:
        if not val:
            matched_keys.append(None)
            scores.append(0.0)
            continue
        if val in cache:
            m_key, sc = cache[val]
        else:
            hit = process.extractOne(val, unique_right, scorer=fuzz.WRatio, score_cutoff=threshold)
            if hit:
                m_key, sc = hit[0], round(float(hit[1]), 1)
            else:
                m_key, sc = None, 0.0
            cache[val] = (m_key, sc)
        matched_keys.append(m_key)
        scores.append(sc)

    enriched_left = left_df.with_columns([
        pl.Series("_matched_key", matched_keys),
        pl.Series("_match_score", scores),
    ])
    right_dedup = right_df.with_columns(
        pl.col(right_key).cast(pl.String).alias("_right_join_key")
    ).unique(subset=["_right_join_key"], keep="first")

    return enriched_left.join(
        right_dedup,
        left_on="_matched_key",
        right_on="_right_join_key",
        how="left",
        suffix="_right",
    )


def run_sql_or_search(df: pl.DataFrame, query_text: str) -> pl.DataFrame:
    """
    Если ввод начинается с SELECT — выполняет SQL-запрос к таблице `data`.
    Иначе — ищет подстроку во всех текстовых колонках (поиск как в Excel).
    """
    q = query_text.strip()
    if not q:
        return df

    if q.upper().startswith("SELECT"):
        ctx = pl.SQLContext(data=df, eager=True)
        return ctx.execute(q)

    pattern = q.lower()
    str_exprs = [
        pl.col(c).cast(pl.String).str.to_lowercase().str.contains(pattern, literal=True).fill_null(False)
        for c in df.columns
    ]
    return df.filter(pl.any_horizontal(str_exprs))


def generate_sample_dirty_csv(rows: int = 40_000) -> pl.DataFrame:
    """Генерирует реалистичную 'грязную' таблицу (дубли, пробелы, пропуски, телефоны)."""
    categories = ["Electronics", "Home & Garden", "Office", "Accessories"]
    statuses = ["paid", "pending", "refunded", "  paid  "]
    data = {
        "order_id": [1000 + (i % max(rows - 500, 1)) for i in range(rows)],
        "customer_email": [
            None if i % 25 == 0 else f"user{i % 8000}@example.com" for i in range(rows)
        ],
        "phone": [f"+1-555-{1000 + (i % 9000)}" for i in range(rows)],
        "category": [categories[i % len(categories)] for i in range(rows)],
        "amount_usd": [round(random.uniform(12.5, 490.0), 2) for _ in range(rows)],
        "status": [statuses[i % len(statuses)] for i in range(rows)],
    }
    return pl.DataFrame(data)


def generate_sample_price_lists() -> tuple[pl.DataFrame, pl.DataFrame]:
    """Генерирует 2 прайс-листа с опечатками и разным написанием для теста 'Убийцы ВПР'."""
    my_stock = pl.DataFrame({
        "sku": ["A-101", "A-102", "A-103", "A-104", "A-105"],
        "product_name": [
            "Apple MacBook Air 13 M3 16GB",
            "Logitech MX Master 3S Wireless Mouse",
            "Samsung 990 PRO NVMe SSD 2TB",
            "Keychron K2 Mechanical Keyboard",
            "Sony WH-1000XM5 Noise Canceling",
        ],
        "stock_qty": [4, 19, 7, 12, 3],
    })
    supplier_price = pl.DataFrame({
        "supplier_title": [
            "MacBook Air 13\" M3 16/256 (Apple)",
            "Мышь Logitech MX Master 3S беспроводная",
            "SSD Samsung 990 Pro 2 TB NVMe",
            "Клавиатура Keychron K2 Mech",
            "Наушники Sony WH1000XM5 Black",
        ],
        "supplier_price_usd": [1099, 89, 159, 79, 329],
        "in_stock": ["Yes", "Yes", "Low", "Yes", "Yes"],
    })
    return my_stock, supplier_price
