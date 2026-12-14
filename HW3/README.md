# ReceiptFlow（HW3）：不變量閘控雙軌解析——防範半結構化 HTML 電子收據中的靜默資料毀損

本儲存庫（Repository）為 HW3 AI 輔助小論文之可重現實驗專案：  
**《Invariant-Gated Dual-Track Parsing: Preventing Silent Data Corruption in Semi-Structured HTML Receipt Extraction》**  
作者：邱翊銨（Yi-An Chiu，學號：114526012）

## 1. 環境建置（Environment Setup）

本專案於 Python 3.10+ 環境測試通過。請先建立虛擬環境並安裝相依套件：

```bash
python -m venv .venv
# Windows 啟動指令：
.venv\Scripts\activate
# macOS / Linux 啟動指令：
source .venv/bin/activate

pip install -r requirements.txt
```

## 2. 一鍵完整重現實驗（One-Command Full Reproduction）

論文中的所有實驗數據、LaTeX 表格（`paper/tables/*.tex`）、內文數據巨集（`paper/tables/macros.tex`）以及統計圖表（`paper/figures/*.pdf`），皆透過固定隨機種子 `seed=42` 決定性生成。執行以下指令即可一鍵重現所有結果：

```bash
python experiments/run_experiments.py --seed 42
```

執行自動化單元測試與決定性驗證（確認相同隨機種子產生完全一致的測試資料，並驗證不變量攔截邏輯）：

```bash
pytest -v
```

## 3. 自動化論文品質稽核（Automated Paper Quality Audits）

確認 `paper/main.tex` 中引用的所有數據巨集、表格與圖檔皆與 `results/summary_metrics.json` 完全一致：

```bash
python scripts/audit_results.py
```

確認 `paper/main.tex` 中所有的 `\cite{...}` 引用鍵值皆存在於 `paper/references.bib`，且具備完整的書目欄位：

```bash
python scripts/check_citations.py
```