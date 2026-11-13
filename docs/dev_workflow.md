# Development Workflow (Engineer-driven, AI-assisted)

每個 IP 走一次這個流程：

| Step | 誰 | 產出 |
|------|----|------|
| 1. Spec | **自己** | `docs/ip/<ip>/spec.md`：介面、Q-format、latency、verification plan |
| 2. Microarchitecture | **自己** | `microarch.md`：block diagram、FSM、pipeline、資源預測 |
| 3. AI review（選用） | AI | 對 spec / microarch 提問，找漏洞 — 不改決策 |
| 4. Golden model | 自己（AI 可協助） | `models/psp_models/<ip>.py` 的 `*_bitexact` |
| 5. RTL | AI 協助 | `rtl/...`；`ips.toml` status → `rtl` |
| 6. Testbench | 自己定義 case，AI 協助寫 | `tb/.../test_<ip>.py` |
| 7. Review | **自己** | `review_questions.md` 全部回答 |
| 8. Synthesis / PPA | **自己分析** | `make synth` → `synthesis_report.md` |
| 9. Optimize | 自己決策，AI 提方案 | 每次改動附 before/after 數據 |
| 10. Reconstruction | **自己，無 AI** | `reconstruction_log.md` |

## 開始一個 IP 時跟 Claude Code 說什麼
- ✅「review 我的 `docs/ip/fir_filter/spec.md`，列出沒定義清楚的地方」
- ✅「spec 和 microarch 已確認，照它實作 fir_filter.sv，並解釋每個 always_ff」
- ✅「給我 3 種降低 FIR critical path 的方案與 trade-off，不要改 code」
- ❌「幫我寫一個 FIR」— CLAUDE.md 會讓它先反問 spec

## 時間分配（建議）
60% RTL 設計與驗證 · 25% synthesis / PPA / timing · 15% Python / ROS 2 / 整合
