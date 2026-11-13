# reports/

由 `make synth` / `make bit` 產生，**要 commit**（這是 PPA 證據）。

- `ppa_comparison.csv` — 每次 `make synth` 附加一列。`latency_cycles`、`throughput_samples_per_cycle` 由 simulation 結果手動填。
- `synthesis/<ip>_<tag>/` — `yosys_stat.txt`、`nextpnr_report.json`、`critical_path.txt`
- `timing/` — full-chip nextpnr report
