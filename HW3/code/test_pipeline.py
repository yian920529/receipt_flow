import pytest
from pydantic import ValidationError

from experiments.run_experiments import generate_benchmark
from src.receipt_flow_v2 import EngineConfig, Receipt, ReceiptEngine


def test_accounting_invariant_rejects_mismatch():
    with pytest.raises(ValidationError):
        Receipt(
            merchant="測試餐廳",
            transaction_date="2026-10-11",
            subtotal=200.0,
            fees=30.0,
            discount=0.0,
            total_amount=999.0,
        )


def test_deterministic_benchmark_generation():
    s1 = generate_benchmark(seed=42, per_regime=10)
    s2 = generate_benchmark(seed=42, per_regime=10)
    assert len(s1) == 60
    assert [x.html for x in s1] == [x.html for x in s2]


def test_hidden_discount_triggers_invariant_fallback():
    samples = generate_benchmark(seed=42, per_regime=5)
    t3_sample = [s for s in samples if s.regime == "T3_HiddenDiscount"][0]

    # Exception-only cascade silently corrupts discount=0.0
    exc_engine = ReceiptEngine(EngineConfig(True, True, True, False, False))
    exc_res = exc_engine.process_html_detailed(t3_sample.html)
    assert exc_res.status == "ok"
    assert exc_res.track_used == "rule"
    assert exc_res.receipt.discount == 0.0  # Silent Data Corruption!

    # ReceiptFlow detects invariant violation and recovers exact discount
    ours = ReceiptEngine(EngineConfig())
    our_res = ours.process_html_detailed(t3_sample.html)
    assert our_res.status == "ok"
    assert our_res.track_used == "llm_fallback"
    assert our_res.receipt.discount == t3_sample.ground_truth.discount


def test_line_item_drop_triggers_item_sum_invariant():
    samples = generate_benchmark(seed=42, per_regime=5)
    t4_sample = [s for s in samples if s.regime == "T4_LineItemDrop"][0]

    ours = ReceiptEngine(EngineConfig())
    res = ours.process_html_detailed(t4_sample.html)
    assert res.status == "ok"
    assert res.track_used == "llm_fallback"
    assert len(res.receipt.items) == len(t4_sample.ground_truth.items)