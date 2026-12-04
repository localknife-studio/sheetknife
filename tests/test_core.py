from __future__ import annotations

import tempfile
from pathlib import Path

from sheetknife.core import (
    clean_table,
    fuzzy_vlookup,
    generate_sample_dirty_csv,
    generate_sample_price_lists,
    run_sql_or_search,
    save_table,
    split_to_zip,
)


def test_clean_and_search() -> None:
    df = generate_sample_dirty_csv(200)
    cleaned = clean_table(df, drop_duplicates=True, trim_whitespace=True, drop_empty_rows=True)
    assert cleaned.height <= df.height

    filtered = run_sql_or_search(cleaned, "SELECT * FROM data WHERE amount_usd > 100")
    assert all(v > 100 for v in filtered["amount_usd"].to_list())


def test_fuzzy_vlookup() -> None:
    left_df, right_df = generate_sample_price_lists()
    joined = fuzzy_vlookup(left_df, right_df, "product_name", "supplier_title", threshold=60)
    assert joined.height == left_df.height
    assert "_match_score" in joined.columns


def test_split_to_zip() -> None:
    df = generate_sample_dirty_csv(50)
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "data.csv"
        out_zip = Path(tmp) / "out.zip"
        save_table(df, src)
        _, parts = split_to_zip(src, rows_per_chunk=20, out_zip=out_zip)
        assert parts == 3
        assert out_zip.exists()
        assert not (Path(tmp) / "data_chunks").exists()
