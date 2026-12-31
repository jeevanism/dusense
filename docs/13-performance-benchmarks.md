# 13 — Performance Benchmarks

## 1. Release `0.1` — Measured Results (Synthetic 1M-Row Dataset)

**Measured on `2026-12-28`** using:
```bash
DUSENSE_DATA_DIR=/tmp/dusense_bench_1m uv run python -m dusense.worker synthetic --sales-lines 1000000
DUSENSE_DATA_DIR=/tmp/dusense_bench_1m uv run python -m dusense.worker benchmark --threads 4
```

### Environment & Storage
| Metric | Measured Value |
| :--- | :--- |
| **Platform** | `Linux-7.3.11-300.fc45.x86_64-x86_64-with-glibc2.44` |
| **DuckDB Version** | `2.0.1` (`read_only=True`, `enable_external_access=false`, `threads=4`) |
| **Dataset** | `1,000,000` `sale_order_line` · `250,000` `sale_order` · `50,000` `mrp_production` · `100,000` `mrp_workorder` · `150,000` `stock_move` · `50,000` `res_partner` · `2,000` `product_product` |
| **Bronze ZSTD Parquet Size** | **19.29 MB** |
| **Gold `marts.duckdb` Size** | **77.76 MB** (`81,539,072` bytes, 17 materialized tables) |
| **Synthetic Bronze Gen Time** | **~3.4 s** |
| **Mart Build + Publish Time** | **~1.8 s** (incl. validation + SHA-256) |

### Query Latency (Single-User)
| Query | Cold (ms) | Warm (ms) |
| :--- | :---: | :---: |
| Executive Sales Summary (`mart_sales_daily` rollup) | **2.05 ms** | **3.74 ms** |
| Monthly Sales Trend (`1M`-row `fact_sales_order_line` scan) | **64.52 ms** | **54.80 ms** |
| Top 20 Customers (`1M`-row `fact_sales_order_line` scan) | **34.00 ms** | **30.36 ms** |
| DataGrid Slice (filter + sort + `LIMIT 100 OFFSET 5000`) | **17.30 ms** | **17.50 ms** |
| MRP Performance by Company (`50k`-row `fact_mrp_production`) | **3.77 ms** | **2.88 ms** |

---

## 2. Pending Benchmark Matrix (Not Tested Yet)

- [ ] `1M` rows × 10 concurrent users (API load test)
- [ ] `10M` rows × 1 & 10 concurrent users
- [ ] `50M` rows × 20 concurrent users
- [ ] Side-by-side comparison vs. Odoo 20 PostgreSQL executing identical aggregations
- [ ] Record CPU model & RAM capacity alongside future runs
