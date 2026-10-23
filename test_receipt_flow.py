import pytest
from pydantic import ValidationError
from receipt_flow import (
    Receipt,
    ReceiptEngine,
    SAMPLE_HTML_MUTATED_LAYOUT,
    SAMPLE_HTML_NORMAL,
)


# 測試 1：驗證正常收據能否由第一軌 (rule) 正確解析出店家、日期與總金額
def test_normal_receipt_parsing():
    engine = ReceiptEngine()
    receipt = engine.process_html(SAMPLE_HTML_NORMAL)
    assert receipt.merchant == "麥當勞 桃園中壢店"
    assert receipt.transaction_date == "2026-10-10"
    assert receipt.total_amount == 241.0
    assert receipt.parsed_by == "rule"


# 測試 2：驗證當 HTML 改版時，第二軌備援機制 (llm_fallback) 能否正常抓出記帳金額
def test_mutated_layout_fallback():
    engine = ReceiptEngine()
    receipt = engine.process_html(SAMPLE_HTML_MUTATED_LAYOUT)
    assert receipt.merchant == "八方雲集"
    assert receipt.total_amount == 190.0
    assert receipt.parsed_by == "llm_fallback"


# 測試 3：驗證數學不變量防護網（當 小計 + 費用 - 折扣 != 總計 時，必須拋出 ValidationError 攔截）
def test_invalid_total_amount_check():
    with pytest.raises(ValidationError):
        Receipt(
            merchant="測試餐廳",
            transaction_date="2026-10-11",
            subtotal=200.0,
            fees=30.0,
            discount=0.0,
            total_amount=999.0,  # 故意輸入錯誤總金額 (200 + 30 != 999)
        )