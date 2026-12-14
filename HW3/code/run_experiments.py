"""
一鍵執行腳本！固定 seed=42，建立 ReceiptDrift-600 基準資料集（6 種變異情境 × 100 筆＝600 筆），執行 4 個主要系統比較、3 個消融實驗、漂移比例掃描（0%–100%）與第二軌幻覺攔截壓力測試，並自動匯出 JSON、LaTeX 巨集、LaTeX 表格與高解析度 PDF 圖表。

Usage:
    python run_experiments.py --seed 42
"""

import argparse
import json
import random
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# Ensure repo root is on sys.path
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from receipt_flow_v2 import EngineConfig, LineItem, Receipt, ReceiptEngine


# =====================================================================
# 1. Deterministic Benchmark Generator: ReceiptDrift-600
# =====================================================================
MERCHANTS = [
    "麥當勞 桃園中壢店",
    "八方雲集 中壢中山店",
    "鼎泰豐 新竹巨城店",
    "五十嵐 中壢站前店",
    "摩斯漢堡 中央店",
    "鬍鬚張 魯肉飯中壢店",
    "肯德基 內壢中華店",
    "迷客夏 中原實踐店",
    "梁社漢排骨 中壢店",
    "起家雞 桃園中壢店",
    "路易莎咖啡 中央大學店",
    "三商巧福 中壢站前店",
    "吉野家 中壢店",
    "拉亞漢堡 宵夜街店",
    "壽司郎 桃園國際路店",
]

MENU_ITEMS = [
    ("雙層牛肉吉事堡套餐", 165),
    ("麥克雞塊(6塊)", 66),
    ("招牌鍋貼(10顆)", 70),
    ("酸辣湯", 40),
    ("排骨蛋炒飯", 280),
    ("小籠包(5顆)", 130),
    ("四季春珍波椰", 50),
    ("珍珠紅茶拿鐵", 65),
    ("黃金炸蝦堡套餐", 195),
    ("和風炸雞", 85),
    ("招牌魯肉飯(大)", 65),
    ("咔啦脆雞餐", 175),
    ("滷排骨飯", 125),
    ("洋釀去骨炸雞", 240),
    ("莊園美式咖啡", 75),
    ("原汁牛肉麵", 155),
]

REGIMES = [
    "T0_Clean",
    "T1_SignFormat",
    "T2_ClassRename",
    "T3_HiddenDiscount",
    "T4_LineItemDrop",
    "T5_FullMutation",
]


@dataclass
class BenchmarkSample:
    sample_id: str
    regime: str
    html: str
    ground_truth: Receipt


def _format_date(year: int, month: int, day: int, style: int) -> str:
    if style == 0:
        return f"{year}年{month}月{day}日"
    if style == 1:
        return f"{year}/{month:02d}/{day:02d}"
    return f"{year}-{month:02d}-{day:02d}"


def _format_discount(amount: int, style: int) -> str:
    if style == 0:
        return f"-NT${amount}"
    if style == 1:
        return f"−${amount}"
    if style == 2:
        return f"-${amount}"
    return f"NT${amount}"


def render_receipt_html(
    gt: Receipt,
    regime: str,
    rng: random.Random,
) -> str:
    y, m, d = [int(x) for x in gt.transaction_date.split("-")]
    date_str = _format_date(y, m, d, rng.choice([0, 1, 2]) if regime != "T0_Clean" else 0)

    if regime == "T0_Clean":
        rows = "\n".join(
            f'<tr class="line-item"><td class="qty">{it.quantity}</td>'
            f'<td class="item-name">{it.name}</td>'
            f'<td class="item-price">NT${int(it.price)}</td></tr>'
            for it in gt.items
        )
        return (
            f"<html><body>\n"
            f'  <div class="merchant-name">{gt.merchant}</div>\n'
            f'  <div class="order-date">{date_str}</div>\n'
            f"  <table>{rows}</table>\n"
            f'  <div class="subtotal">小計：NT${int(gt.subtotal)}</div>\n'
            f'  <div class="fees">外送費：NT${int(gt.fees)}</div>\n'
            f'  <div class="discount">折扣：NT${int(gt.discount)}</div>\n'
            f'  <div class="total-amount">實付總金額：NT${int(gt.total_amount)}</div>\n'
            f"</body></html>"
        )

    if regime == "T1_SignFormat":
        # 75% negative sign prefixes, 25% unsigned positive
        disc_style = rng.choice([0, 1, 2, 3])
        disc_str = _format_discount(int(gt.discount), disc_style)
        rows = "\n".join(
            f'<tr class="line-item"><td class="qty">{it.quantity}</td>'
            f'<td class="item-name">{it.name}</td>'
            f'<td class="item-price">NT${int(it.price)}</td></tr>'
            for it in gt.items
        )
        return (
            f"<html><body>\n"
            f'  <div class="merchant-name">{gt.merchant}</div>\n'
            f'  <div class="order-date">{date_str}</div>\n'
            f"  <table>{rows}</table>\n"
            f'  <div class="subtotal">小計：NT${int(gt.subtotal)}</div>\n'
            f'  <div class="fees">外送費：NT${int(gt.fees)}</div>\n'
            f'  <div class="discount">優惠折抵：{disc_str}</div>\n'
            f'  <div class="total-amount">實付總金額：NT${int(gt.total_amount)}</div>\n'
            f"</body></html>"
        )

    if regime == "T2_ClassRename":
        rows = "\n".join(
            f'<tr class="order-row"><td class="q">{it.quantity}</td>'
            f'<td class="n">{it.name}</td>'
            f'<td class="p">NT${int(it.price)}</td></tr>'
            for it in gt.items
        )
        return (
            f"<html><body>\n"
            f'  <div class="store-title">餐廳：{gt.merchant}</div>\n'
            f'  <div class="tx-time">訂單日期：{date_str}</div>\n'
            f"  <table>{rows}</table>\n"
            f'  <div class="sub-amt">小計：NT${int(gt.subtotal)}</div>\n'
            f'  <div class="delivery-amt">外送費：NT${int(gt.fees)}</div>\n'
            f'  <div class="promo-amt">優惠：-NT${int(gt.discount)}</div>\n'
            f'  <div class="grand-total">總計：NT${int(gt.total_amount)}</div>\n'
            f"</body></html>"
        )

    if regime == "T3_HiddenDiscount":
        # Silent Data Corruption trap: required selectors intact, discount moved to unmapped class
        rows = "\n".join(
            f'<tr class="line-item"><td class="qty">{it.quantity}</td>'
            f'<td class="item-name">{it.name}</td>'
            f'<td class="item-price">NT${int(it.price)}</td></tr>'
            for it in gt.items
        )
        return (
            f"<html><body>\n"
            f'  <div class="merchant-name">{gt.merchant}</div>\n'
            f'  <div class="order-date">{date_str}</div>\n'
            f"  <table>{rows}</table>\n"
            f'  <div class="subtotal">小計：NT${int(gt.subtotal)}</div>\n'
            f'  <div class="fees">外送費：NT${int(gt.fees)}</div>\n'
            f'  <div class="promo-callout">滿額優惠折抵：-NT${int(gt.discount)}</div>\n'
            f'  <div class="total-amount">實付總金額：NT${int(gt.total_amount)}</div>\n'
            f"</body></html>"
        )

    if regime == "T4_LineItemDrop":
        # Item-level SDC trap: last line item uses renamed class tr.addon-item
        row_htmls = []
        for idx, it in enumerate(gt.items):
            cls_name = "addon-item" if idx == len(gt.items) - 1 else "line-item"
            row_htmls.append(
                f'<tr class="{cls_name}"><td class="qty">{it.quantity}</td>'
                f'<td class="item-name">{it.name}</td>'
                f'<td class="item-price">NT${int(it.price)}</td></tr>'
            )
        rows = "\n".join(row_htmls)
        return (
            f"<html><body>\n"
            f'  <div class="merchant-name">{gt.merchant}</div>\n'
            f'  <div class="order-date">{date_str}</div>\n'
            f"  <table>{rows}</table>\n"
            f'  <div class="subtotal">小計：NT${int(gt.subtotal)}</div>\n'
            f'  <div class="fees">外送費：NT${int(gt.fees)}</div>\n'
            f'  <div class="discount">優惠：-NT${int(gt.discount)}</div>\n'
            f'  <div class="total-amount">實付總金額：NT${int(gt.total_amount)}</div>\n'
            f"</body></html>"
        )

    # T5_FullMutation: prose-style layout with zero semantic CSS classes
    prose_items = "\n".join(
        f"  <p>品項：{it.name} x{it.quantity} NT${int(it.price)}</p>"
        for it in gt.items
    )
    return (
        f"<html><body>\n"
        f"  <h2>Uber Eats 電子發票與消費明細</h2>\n"
        f"  <p>餐廳：{gt.merchant}</p>\n"
        f"  <p>訂單時間：{date_str}</p>\n"
        f"{prose_items}\n"
        f"  <div>小計：NT${int(gt.subtotal)} | 外送費：NT${int(gt.fees)} "
        f"| 優惠：-NT${int(gt.discount)} | 總計：NT${int(gt.total_amount)}</div>\n"
        f"</body></html>"
    )


def generate_benchmark(seed: int = 42, per_regime: int = 100) -> List[BenchmarkSample]:
    rng = random.Random(seed)
    samples: List[BenchmarkSample] = []

    for regime in REGIMES:
        for i in range(per_regime):
            merchant = rng.choice(MERCHANTS)
            month = rng.randint(1, 12)
            day = rng.randint(1, 28)
            tx_date = f"2026-{month:02d}-{day:02d}"

            n_items = rng.randint(2, 4)
            chosen = rng.sample(MENU_ITEMS, k=n_items)
            items = []
            for name, unit_price in chosen:
                qty = rng.choice([1, 1, 2])
                items.append(LineItem(name=name, quantity=qty, price=float(unit_price * qty)))

            subtotal = sum(it.price for it in items)
            fees = float(rng.choice([15, 20, 25, 30, 35, 45]))
            # Non-zero discount ensures T1/T3 perturbations create real accounting differences
            discount = float(rng.choice([10, 15, 20, 25, 30, 40, 50]))
            total_amount = subtotal + fees - discount

            gt = Receipt(
                platform="Uber Eats",
                merchant=merchant,
                transaction_date=tx_date,
                items=items,
                subtotal=subtotal,
                fees=fees,
                discount=discount,
                total_amount=total_amount,
                parsed_by="rule",
            )
            html = render_receipt_html(gt, regime, rng)
            samples.append(
                BenchmarkSample(
                    sample_id=f"{regime}_{i:03d}",
                    regime=regime,
                    html=html,
                    ground_truth=gt,
                )
            )
    return samples


# =====================================================================
# 2. Evaluation Metrics
# =====================================================================
def is_financial_match(pred: Receipt, gt: Receipt) -> bool:
    return (
        abs(pred.subtotal - gt.subtotal) <= 0.01
        and abs(pred.fees - gt.fees) <= 0.01
        and abs(pred.discount - gt.discount) <= 0.01
        and abs(pred.total_amount - gt.total_amount) <= 0.01
    )


def is_full_exact_match(pred: Receipt, gt: Receipt) -> bool:
    return (
        pred.merchant == gt.merchant
        and pred.transaction_date == gt.transaction_date
        and is_financial_match(pred, gt)
        and len(pred.items) == len(gt.items)
        and abs(sum(i.price for i in pred.items) - sum(i.price for i in gt.items)) <= 0.01
    )


def evaluate_system(
    engine: ReceiptEngine,
    samples: List[BenchmarkSample],
    sim_llm_cost_per_call_usd: float = 0.00045,  # ~1500 in / 200 out tokens on lightweight LLM
    sim_llm_latency_ms: float = 420.0,
) -> Dict:
    n = len(samples)
    exact_match = 0
    fin_match = 0
    sdc_count = 0
    fin_sdc_count = 0
    crash_or_reject = 0
    fallback_count = 0
    total_track2_calls = 0
    local_latencies_ms: List[float] = []

    per_regime: Dict[str, Dict[str, int]] = {
        r: {"n": 0, "em": 0, "fin_em": 0, "sdc": 0, "fin_sdc": 0, "fallback": 0, "err": 0}
        for r in REGIMES
    }

    for sample in samples:
        res = engine.process_html_detailed(sample.html)
        local_latencies_ms.append(res.latency_ms)
        total_track2_calls += res.track2_calls
        reg = per_regime[sample.regime]
        reg["n"] += 1

        if res.track_used == "llm_fallback":
            fallback_count += 1
            reg["fallback"] += 1

        if res.status != "ok" or res.receipt is None:
            crash_or_reject += 1
            reg["err"] += 1
            continue

        em = is_full_exact_match(res.receipt, sample.ground_truth)
        fem = is_financial_match(res.receipt, sample.ground_truth)

        if em:
            exact_match += 1
            reg["em"] += 1
        else:
            # Returned status="ok" yet produced wrong record => Silent Data Corruption
            sdc_count += 1
            reg["sdc"] += 1

        if fem:
            fin_match += 1
            reg["fin_em"] += 1
        else:
            fin_sdc_count += 1
            reg["fin_sdc"] += 1

    mean_local_ms = sum(local_latencies_ms) / n
    # Hybrid simulated latency if Track 2 calls a commercial lightweight LLM
    mean_sim_llm_ms = mean_local_ms + (total_track2_calls / n) * sim_llm_latency_ms
    cost_per_10k_usd = (total_track2_calls / n) * 10000.0 * sim_llm_cost_per_call_usd

    per_regime_rates = {}
    for r, d in per_regime.items():
        rn = max(1, d["n"])
        per_regime_rates[r] = {
            "em_pct": round(100.0 * d["em"] / rn, 2),
            "fin_em_pct": round(100.0 * d["fin_em"] / rn, 2),
            "sdc_pct": round(100.0 * d["sdc"] / rn, 2),
            "fin_sdc_pct": round(100.0 * d["fin_sdc"] / rn, 2),
            "fallback_pct": round(100.0 * d["fallback"] / rn, 2),
            "err_pct": round(100.0 * d["err"] / rn, 2),
        }

    return {
        "n": n,
        "em_pct": round(100.0 * exact_match / n, 2),
        "fin_em_pct": round(100.0 * fin_match / n, 2),
        "sdc_pct": round(100.0 * sdc_count / n, 2),
        "fin_sdc_pct": round(100.0 * fin_sdc_count / n, 2),
        "crash_or_reject_pct": round(100.0 * crash_or_reject / n, 2),
        "fallback_pct": round(100.0 * fallback_count / n, 2),
        "mean_local_ms": round(mean_local_ms, 3),
        "mean_sim_llm_ms": round(mean_sim_llm_ms, 2),
        "cost_per_10k_usd": round(cost_per_10k_usd, 2),
        "per_regime": per_regime_rates,
    }


# =====================================================================
# 3. Experiment 3: Drift-Rate Mixture Sweep (0% to 100% Mutated)
# =====================================================================
def run_drift_sweep(samples: List[BenchmarkSample], seed: int) -> List[Dict]:
    rng = random.Random(seed + 101)
    clean_pool = [s for s in samples if s.regime in ("T0_Clean", "T1_SignFormat")]
    mutated_pool = [
        s for s in samples
        if s.regime in ("T2_ClassRename", "T3_HiddenDiscount", "T4_LineItemDrop", "T5_FullMutation")
    ]

    ours = ReceiptEngine(EngineConfig())
    semantic_only = ReceiptEngine(EngineConfig(enable_track1=False, enable_fallback=True))

    sweep_results = []
    for drift_pct in [0, 10, 20, 30, 50, 75, 100]:
        total_eval = 200
        n_mut = int(total_eval * drift_pct / 100)
        n_clean = total_eval - n_mut
        batch = rng.sample(clean_pool, k=n_clean) + rng.sample(mutated_pool, k=n_mut)

        r_ours = evaluate_system(ours, batch)
        r_sem = evaluate_system(semantic_only, batch)
        cost_saving_pct = round(
            100.0 * (1.0 - r_ours["cost_per_10k_usd"] / max(1e-9, r_sem["cost_per_10k_usd"])),
            2,
        )
        sweep_results.append(
            {
                "drift_pct": drift_pct,
                "ours_fallback_pct": r_ours["fallback_pct"],
                "ours_cost_10k": r_ours["cost_per_10k_usd"],
                "sem_cost_10k": r_sem["cost_per_10k_usd"],
                "ours_sim_ms": r_ours["mean_sim_llm_ms"],
                "sem_sim_ms": r_sem["mean_sim_llm_ms"],
                "cost_saving_pct": cost_saving_pct,
            }
        )
    return sweep_results


# =====================================================================
# 4. Experiment 4: Track-2 Arithmetic Hallucination Stress Test
# =====================================================================
def run_hallucination_stress_test(samples: List[BenchmarkSample], seed: int) -> List[Dict]:
    mutated_samples = [
        s for s in samples
        if s.regime in ("T2_ClassRename", "T3_HiddenDiscount", "T4_LineItemDrop", "T5_FullMutation")
    ]
    rows = []
    for noise_rate in [0.0, 0.05, 0.10, 0.20]:
        def make_noisy_client(p: float, local_seed: int):
            rng = random.Random(local_seed)

            def _client(clean_text: str, attempt: int) -> str:
                raw = ReceiptEngine._default_semantic_extractor(clean_text, attempt)
                if rng.random() < p:
                    data = json.loads(raw)
                    # Inject realistic LLM arithmetic hallucination (misread discount or subtotal)
                    data["discount"] = data["discount"] + rng.choice([10.0, 15.0, 20.0])
                    return json.dumps(data, ensure_ascii=False)
                return raw

            return _client

        unvalidated = ReceiptEngine(
            EngineConfig(enable_track1=False, validate_track2_output=False, max_track2_retries=1),
            llm_client=make_noisy_client(noise_rate, seed + int(noise_rate * 1000)),
        )
        guarded = ReceiptEngine(
            EngineConfig(enable_track1=True, validate_track2_output=True, max_track2_retries=2),
            llm_client=make_noisy_client(noise_rate, seed + int(noise_rate * 1000)),
        )

        res_unval = evaluate_system(unvalidated, mutated_samples)
        res_guard = evaluate_system(guarded, mutated_samples)
        rows.append(
            {
                "noise_pct": int(noise_rate * 100),
                "unvalidated_em_pct": res_unval["em_pct"],
                "unvalidated_sdc_pct": res_unval["sdc_pct"],
                "guarded_em_pct": res_guard["em_pct"],
                "guarded_sdc_pct": res_guard["sdc_pct"],
                "guarded_rejected_pct": res_guard["crash_or_reject_pct"],
            }
        )
    return rows


# =====================================================================
# 5. Export LaTeX Tables, Macros, and Figures
# =====================================================================
def write_latex_tables_and_macros(summary: Dict, tables_dir: Path) -> None:
    tables_dir.mkdir(parents=True, exist_ok=True)
    main = summary["main_systems"]
    ablation = summary["ablations"]
    sweep = {row["drift_pct"]: row for row in summary["drift_sweep"]}
    stress = {row["noise_pct"]: row for row in summary["hallucination_stress"]}

    # --- macros.tex: guarantees 100% prose-to-experiment numeric consistency ---
    macros = [
        "% Auto-generated by experiments/run_experiments.py — DO NOT EDIT MANUALLY",
        f"\\newcommand{{\\BenchSeed}}{{{summary['seed']}}}",
        f"\\newcommand{{\\BenchTotalN}}{{{summary['dataset_size']}}}",
        f"\\newcommand{{\\BOneEM}}{{{main['B1_RuleOnly']['em_pct']:.1f}\\%}}",
        f"\\newcommand{{\\BOneSDC}}{{{main['B1_RuleOnly']['sdc_pct']:.1f}\\%}}",
        f"\\newcommand{{\\BOneFinSDC}}{{{main['B1_RuleOnly']['fin_sdc_pct']:.1f}\\%}}",
        f"\\newcommand{{\\BTwoEM}}{{{main['B2_ExceptionCascade']['em_pct']:.1f}\\%}}",
        f"\\newcommand{{\\BTwoSDC}}{{{main['B2_ExceptionCascade']['sdc_pct']:.1f}\\%}}",
        f"\\newcommand{{\\BTwoFinSDC}}{{{main['B2_ExceptionCascade']['fin_sdc_pct']:.1f}\\%}}",
        f"\\newcommand{{\\BThreeEM}}{{{main['B3_SemanticOnly']['em_pct']:.1f}\\%}}",
        f"\\newcommand{{\\BThreeCost}}{{\\${main['B3_SemanticOnly']['cost_per_10k_usd']:.2f}}}",
        f"\\newcommand{{\\BThreeSimMs}}{{{main['B3_SemanticOnly']['mean_sim_llm_ms']:.1f}}}",
        f"\\newcommand{{\\OursEM}}{{{main['Ours_ReceiptFlow']['em_pct']:.1f}\\%}}",
        f"\\newcommand{{\\OursSDC}}{{{main['Ours_ReceiptFlow']['sdc_pct']:.1f}\\%}}",
        f"\\newcommand{{\\OursFallback}}{{{main['Ours_ReceiptFlow']['fallback_pct']:.1f}\\%}}",
        f"\\newcommand{{\\OursLocalMs}}{{{main['Ours_ReceiptFlow']['mean_local_ms']:.2f}}}",
        f"\\newcommand{{\\OursSimMs}}{{{main['Ours_ReceiptFlow']['mean_sim_llm_ms']:.1f}}}",
        f"\\newcommand{{\\OursCost}}{{\\${main['Ours_ReceiptFlow']['cost_per_10k_usd']:.2f}}}",
        f"\\newcommand{{\\SavingDriftTen}}{{{sweep[10]['cost_saving_pct']:.1f}\\%}}",
        f"\\newcommand{{\\SavingDriftTwenty}}{{{sweep[20]['cost_saving_pct']:.1f}\\%}}",
        f"\\newcommand{{\\StressTwentyUnvalSDC}}{{{stress[20]['unvalidated_sdc_pct']:.1f}\\%}}",
        f"\\newcommand{{\\StressTwentyGuardEM}}{{{stress[20]['guarded_em_pct']:.1f}\\%}}",
        f"\\newcommand{{\\StressTwentyGuardSDC}}{{{stress[20]['guarded_sdc_pct']:.1f}\\%}}",
        f"\\newcommand{{\\StressTwentyGuardRej}}{{{stress[20]['guarded_rejected_pct']:.1f}\\%}}",
    ]
    (tables_dir / "macros.tex").write_text("\n".join(macros) + "\n", encoding="utf-8")

    # --- table_main.tex ---
    display_names = [
        ("B1_RuleOnly", "B1: Rule-Only (No Invariant)"),
        ("B2_ExceptionCascade", "B2: Exception-Only Cascade"),
        ("B3_SemanticOnly", "B3: Semantic-Only (Always Track 2)"),
        ("Ours_ReceiptFlow", "\\textbf{ReceiptFlow (Ours, Invariant-Gated)}"),
    ]
    lines = [
        "\\begin{table}[t]",
        "\\centering",
        "\\caption{Overall performance on \\textsc{ReceiptDrift-600} ($N=600$, seed=42). "
        "SDC denotes Silent Data Corruption (exiting without error while returning incorrect fields). "
        "Sim.~Lat. and Cost assume a lightweight LLM Track~2 (420\\,ms/call, \\$0.00045/call).}",
        "\\label{tab:main_results}",
        "\\begin{tabular}{lrrrrrr}",
        "\\toprule",
        "Method & EM (\\%)$\\uparrow$ & Fin-EM (\\%)$\\uparrow$ & SDC (\\%)$\\downarrow$ & Fallback (\\%) & Sim.~Lat. (ms)$\\downarrow$ & Cost/10k (\\$)$\\downarrow$ \\\\",
        "\\midrule",
    ]
    for key, label in display_names:
        m = main[key]
        lines.append(
            f"{label} & {m['em_pct']:.1f} & {m['fin_em_pct']:.1f} & {m['sdc_pct']:.1f} "
            f"& {m['fallback_pct']:.1f} & {m['mean_sim_llm_ms']:.1f} & {m['cost_per_10k_usd']:.2f} \\\\"
        )
    lines += ["\\bottomrule", "\\end{tabular}", "\\end{table}"]
    (tables_dir / "table_main.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # --- table_perturbations.tex ---
    regime_labels = [
        ("T0_Clean", "T0: Clean DOM"),
        ("T1_SignFormat", "T1: Sign/Date Format"),
        ("T2_ClassRename", "T2: CSS Class Rename"),
        ("T3_HiddenDiscount", "T3: Hidden Discount"),
        ("T4_LineItemDrop", "T4: Line-Item Drop"),
        ("T5_FullMutation", "T5: Full Prose Layout"),
    ]
    plines = [
        "\\begin{table}[t]",
        "\\centering",
        "\\caption{Per-regime Exact Match (EM) and Silent Data Corruption (SDC) rates (\\%, $n=100$ per regime).}",
        "\\label{tab:perturbations}",
        "\\begin{tabular}{lrrrrrrrr}",
        "\\toprule",
        "& \\multicolumn{2}{c}{B1: Rule-Only} & \\multicolumn{2}{c}{B2: Exc.-Cascade} & \\multicolumn{2}{c}{B3: Semantic-Only} & \\multicolumn{2}{c}{\\textbf{ReceiptFlow}} \\\\",
        "\\cmidrule(lr){2-3}\\cmidrule(lr){4-5}\\cmidrule(lr){6-7}\\cmidrule(lr){8-9}",
        "Regime & EM & SDC & EM & SDC & EM & SDC & EM & SDC \\\\",
        "\\midrule",
    ]
    for rkey, rlabel in regime_labels:
        b1 = main["B1_RuleOnly"]["per_regime"][rkey]
        b2 = main["B2_ExceptionCascade"]["per_regime"][rkey]
        b3 = main["B3_SemanticOnly"]["per_regime"][rkey]
        ou = main["Ours_ReceiptFlow"]["per_regime"][rkey]
        plines.append(
            f"{rlabel} & {b1['em_pct']:.0f} & {b1['sdc_pct']:.0f} "
            f"& {b2['em_pct']:.0f} & {b2['sdc_pct']:.0f} "
            f"& {b3['em_pct']:.0f} & {b3['sdc_pct']:.0f} "
            f"& \\textbf{{{ou['em_pct']:.0f}}} & \\textbf{{{ou['sdc_pct']:.0f}}} \\\\"
        )
    plines += ["\\bottomrule", "\\end{tabular}", "\\end{table}"]
    (tables_dir / "table_perturbations.tex").write_text("\n".join(plines) + "\n", encoding="utf-8")

    # --- table_ablation.tex ---
    abl_labels = [
        ("Full_ReceiptFlow", "\\textbf{Full ReceiptFlow (All 3 Guards)}"),
        ("No_SignNorm", "w/o Discount Sign Normalization"),
        ("No_ItemCheck", "w/o Line-Item Sum Invariant"),
        ("No_TotalCheck", "w/o Total Equation Invariant"),
    ]
    alines = [
        "\\begin{table}[t]",
        "\\centering",
        "\\caption{Ablation study of accounting invariant components on \\textsc{ReceiptDrift-600}.}",
        "\\label{tab:ablation}",
        "\\begin{tabular}{lrrrr}",
        "\\toprule",
        "Variant & EM (\\%)$\\uparrow$ & Fin-EM (\\%)$\\uparrow$ & SDC (\\%)$\\downarrow$ & Fallback (\\%) \\\\",
        "\\midrule",
    ]
    for akey, alabel in abl_labels:
        m = ablation[akey]
        alines.append(
            f"{alabel} & {m['em_pct']:.1f} & {m['fin_em_pct']:.1f} & {m['sdc_pct']:.1f} & {m['fallback_pct']:.1f} \\\\"
        )
    alines += ["\\bottomrule", "\\end{tabular}", "\\end{table}"]
    (tables_dir / "table_ablation.tex").write_text("\n".join(alines) + "\n", encoding="utf-8")


def generate_figures(summary: Dict, figures_dir: Path) -> None:
    figures_dir.mkdir(parents=True, exist_ok=True)
    main = summary["main_systems"]
    sweep = summary["drift_sweep"]
    stress = summary["hallucination_stress"]

    # --- Figure 1: Per-Regime SDC Comparison ---
    short_names = ["T0\nClean", "T1\nSign", "T2\nRename", "T3\nHiddenDisc", "T4\nItemDrop", "T5\nFullMut"]
    x = list(range(len(REGIMES)))
    w = 0.25

    b1_sdc = [main["B1_RuleOnly"]["per_regime"][r]["sdc_pct"] for r in REGIMES]
    b2_sdc = [main["B2_ExceptionCascade"]["per_regime"][r]["sdc_pct"] for r in REGIMES]
    ours_sdc = [main["Ours_ReceiptFlow"]["per_regime"][r]["sdc_pct"] for r in REGIMES]

    fig, ax = plt.subplots(figsize=(7.6, 3.6))
    ax.bar([i - w for i in x], b1_sdc, width=w, label="B1: Rule-Only", color="#94a3b8")
    ax.bar(x, b2_sdc, width=w, label="B2: Exception-Only Cascade", color="#f59e0b")
    ax.bar([i + w for i in x], ours_sdc, width=w, label="ReceiptFlow (Ours)", color="#0f766e")
    ax.set_ylabel("Silent Data Corruption Rate (%)")
    ax.set_title("Silent Data Corruption (SDC) Across Perturbation Regimes")
    ax.set_xticks(x)
    ax.set_xticklabels(short_names)
    ax.set_ylim(0, 115)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.legend(frameon=False, loc="upper left")
    fig.tight_layout()
    fig.savefig(figures_dir / "fig_sdc_breakdown.pdf", dpi=300, bbox_inches="tight")
    plt.close(fig)

    # --- Figure 2: Cost-Drift Trade-off & Hallucination Stress Test (2-panel) ---
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.2, 3.6))

    drifts = [r["drift_pct"] for r in sweep]
    ax1.plot(drifts, [r["sem_cost_10k"] for r in sweep], "o--", color="#64748b", label="Semantic-Only")
    ax1.plot(drifts, [r["ours_cost_10k"] for r in sweep], "s-", color="#0f766e", linewidth=2, label="ReceiptFlow (Ours)")
    ax1.set_xlabel("DOM Drift Rate (% Mutated Receipts)")
    ax1.set_ylabel("Estimated Cost / 10k Receipts (USD)")
    ax1.set_title("(a) Cost Scaling Under DOM Drift")
    ax1.grid(True, linestyle="--", alpha=0.4)
    ax1.legend(frameon=False)

    noises = [r["noise_pct"] for r in stress]
    ax2.plot(noises, [r["unvalidated_sdc_pct"] for r in stress], "o--", color="#dc2626", label="Unvalidated Track 2")
    ax2.plot(noises, [r["guarded_sdc_pct"] for r in stress], "s-", color="#0f766e", linewidth=2, label="ReceiptFlow (Post-Validated)")
    ax2.set_xlabel("Injected Track-2 Hallucination Rate (%)")
    ax2.set_ylabel("Silent Data Corruption Rate (%)")
    ax2.set_title("(b) Hallucination Interception Stress Test")
    ax2.set_ylim(-1, 25)
    ax2.grid(True, linestyle="--", alpha=0.4)
    ax2.legend(frameon=False)

    fig.tight_layout()
    fig.savefig(figures_dir / "fig_drift_tradeoff.pdf", dpi=300, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run reproducible ReceiptFlow HW3 experiments.")
    parser.add_argument("--seed", type=int, default=42, help="Global random seed (default: 42)")
    parser.add_argument("--per-regime", type=int, default=100, help="Receipts per regime (default: 100)")
    args = parser.parse_args()

    samples = generate_benchmark(seed=args.seed, per_regime=args.per_regime)

    # Main 4 systems
    systems = {
        "B1_RuleOnly": EngineConfig(
            enable_track1=True, enable_fallback=False,
            enable_sign_norm=False, enable_item_check=False, enable_total_check=False,
        ),
        "B2_ExceptionCascade": EngineConfig(
            enable_track1=True, enable_fallback=True,
            enable_sign_norm=True, enable_item_check=False, enable_total_check=False,
        ),
        "B3_SemanticOnly": EngineConfig(
            enable_track1=False, enable_fallback=True,
            enable_sign_norm=True, enable_item_check=True, enable_total_check=True,
        ),
        "Ours_ReceiptFlow": EngineConfig(
            enable_track1=True, enable_fallback=True,
            enable_sign_norm=True, enable_item_check=True, enable_total_check=True,
        ),
    }

    # Ablation variants
    ablations = {
        "Full_ReceiptFlow": EngineConfig(True, True, True, True, True),
        "No_SignNorm": EngineConfig(True, True, False, True, True),
        "No_ItemCheck": EngineConfig(True, True, True, False, True),
        "No_TotalCheck": EngineConfig(True, True, True, True, False),
    }

    main_results = {name: evaluate_system(ReceiptEngine(cfg), samples) for name, cfg in systems.items()}
    ablation_results = {name: evaluate_system(ReceiptEngine(cfg), samples) for name, cfg in ablations.items()}
    drift_sweep = run_drift_sweep(samples, seed=args.seed)
    hallucination_stress = run_hallucination_stress_test(samples, seed=args.seed)

    summary = {
        "seed": args.seed,
        "dataset_size": len(samples),
        "per_regime_count": args.per_regime,
        "main_systems": main_results,
        "ablations": ablation_results,
        "drift_sweep": drift_sweep,
        "hallucination_stress": hallucination_stress,
    }

    results_dir = REPO_ROOT / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    summary_path = results_dir / "summary_metrics.json"
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    write_latex_tables_and_macros(summary, REPO_ROOT / "paper" / "tables")
    generate_figures(summary, REPO_ROOT / "paper" / "figures")

    print("=== ReceiptFlow HW3 Benchmark Complete ===")
    print(f"Seed: {args.seed} | Samples: {len(samples)}")
    for name, m in main_results.items():
        print(
            f"  {name:22s} | EM={m['em_pct']:5.1f}% | Fin-EM={m['fin_em_pct']:5.1f}% "
            f"| SDC={m['sdc_pct']:5.1f}% | Fallback={m['fallback_pct']:5.1f}% "
            f"| Local={m['mean_local_ms']:.3f}ms | Cost/10k=${m['cost_per_10k_usd']:.2f}"
        )
    print(f"\nSaved metrics -> {summary_path}")
    print("Generated LaTeX tables/macros -> paper/tables/")
    print("Generated PDF figures         -> paper/figures/")


if __name__ == "__main__":
    main()