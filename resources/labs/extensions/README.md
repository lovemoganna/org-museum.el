# DuckDB 官方扩展

与站点的 DuckDB-Wasm v1.4.3、wasm_mvp 对应。运行时仅从本站读取，保留官方签名校验。文件按 HTTP 内容编码解压后原样保存，随引擎使用 [DuckDB 许可](../duckdb.LICENSE)。

| 官方来源 | SHA-256 |
|---|---|
| [excel](https://extensions.duckdb.org/v1.4.3/wasm_mvp/excel.duckdb_extension.wasm) | 58503da7fbf40b714285e3a1416965c685cb49c8a24f29f43a811b28370f2750 |
| [parquet](https://extensions.duckdb.org/v1.4.3/wasm_mvp/parquet.duckdb_extension.wasm) | 0785c6c95d003eff4faa7b3b4b660f02c9c92f6d68d135ddf330d42e3a650600 |
| [json](https://extensions.duckdb.org/v1.4.3/wasm_mvp/json.duckdb_extension.wasm) | 5771b6d57335eca8e2ba4fdaacb491a53b49577bd7f1b0c39e2cd7a39b4e9313 |
| [icu](https://extensions.duckdb.org/v1.4.3/wasm_mvp/icu.duckdb_extension.wasm) | 584a02fe3d1b008ea1517c49497e84b8b736c6195094da7badee97688e8847fd |

升级前用 PRAGMA platform 和 SELECT version() 核实实际引擎。替换全部扩展文件并更新 tools/museum_pipeline.py 的 SQL_EXTENSIONS 和 test/labs_worker.cjs 的路径。运行 Node 及 Chromium 测试，确认签名验证通过、扩展能实际读写且无外站请求。
