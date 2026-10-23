import csv
import json
import re
from pathlib import Path
from typing import Callable, List, Literal, Optional
from bs4 import BeautifulSoup
from pydantic import BaseModel, Field, ValidationError, model_validator


# =====================================================================
# 模組 1：LineItem & Receipt (Pydantic 資料契約與數學不變量驗算)
# =====================================================================
class LineItem(BaseModel):
    """單一品項明細資料模型"""
    name: str = Field(..., min_length=1, description="餐點品項名稱")
    quantity: int = Field(default=1, ge=1, description="數量")
    price: float = Field(..., ge=0, description="該品項小計金額")


class Receipt(BaseModel):
    """收據主體資料模型（含雙重財務驗算防護網）"""
    platform: str = Field(default="Uber Eats", description="外送平台名稱")
    merchant: str = Field(..., min_length=1, description="餐廳店家名稱")
    transaction_date: str = Field(..., description="正規化交易日期 (YYYY-MM-DD)")
    items: List[LineItem] = Field(default_factory=list, description="購買品項明細")
    subtotal: float = Field(..., ge=0, description="餐點小計")
    fees: float = Field(default=0.0, ge=0, description="外送費與服務費總和")
    discount: float = Field(default=0.0, description="優惠折抵金額")
    total_amount: float = Field(..., ge=0, description="實付總金額")
    parsed_by: Literal["rule", "llm_fallback"] = Field(
        default="rule", description="實際採用的解析軌道"
    )

    @model_validator(mode="after")
    def validate_accounting_invariant(self) -> "Receipt":
        """
        數學不變量防護網 (Accounting Invariant Validation)：
        1. 自動將負數折扣（如 -30.0）正規化為絕對值（30.0）。
        2. 若有品項明細，驗證『品項金額加總 == 小計』。
        3. 強制驗算『小計 + 費用 - 折扣 == 實付總金額』。
        """
        normalized_discount = abs(self.discount)
        self.discount = normalized_discount

        # 第一重驗算：品項明細加總檢查
        if self.items:
            items_sum = sum(item.price for item in self.items)
            if abs(items_sum - self.subtotal) > 0.01:
                raise ValueError(
                    f"明細加總 ({items_sum}) 與小計 ({self.subtotal}) 不吻合"
                )

        # 第二重驗算：總金額恆等式檢查
        expected_total = self.subtotal + self.fees - normalized_discount
        if abs(expected_total - self.total_amount) > 0.01:
            raise ValueError(
                f"金額驗算失敗: 小計({self.subtotal}) + 費用({self.fees}) "
                f"- 折扣({normalized_discount}) = {expected_total} != 總計({self.total_amount})"
            )
        return self


# =====================================================================
# 模組 2：UberEatsRuleParser (第一軌：BeautifulSoup4 + Regex 高速解析)
# =====================================================================
class UberEatsRuleParser:
    """針對標準版面進行毫秒級、零成本欄位提取的規則解析器"""

    # 匹配台幣金額（支援負號、NT$、$、千分位逗號與小數點）
    CURRENCY_REGEX = re.compile(r"[-−]?\s*(?:NT\$|\$)?\s*(\d+(?:,\d{3})*(?:\.\d+)?)")
    # 匹配西元年月日（支援 2026-10-10、2026/10/10、2026年10月10日）
    DATE_REGEX = re.compile(r"(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})")

    @classmethod
    def _extract_number(cls, text: str) -> float:
        if not text:
            return 0.0
        match = cls.CURRENCY_REGEX.search(text)
        if not match:
            raise ValueError(f"無法從文字中提取金額: {text}")
        return float(match.group(1).replace(",", ""))

    @classmethod
    def parse(cls, html_content: str) -> Receipt:
        soup = BeautifulSoup(html_content, "html.parser")

        # 1. 提取店家名稱（優先使用 CSS Selector，備用使用 Regex）
        merchant_node = soup.select_one(".merchant-name, [data-testid='merchant']")
        if merchant_node:
            merchant = merchant_node.get_text(strip=True)
        else:
            full_text = soup.get_text(" ", strip=True)
            m = re.search(r"感謝您向\s*([^\s，,！!]+)\s*訂購", full_text)
            merchant = m.group(1) if m else ""

        # 2. 提取並正規化交易日期 (YYYY-MM-DD)
        date_node = soup.select_one(".order-date, [data-testid='date']")
        raw_date_str = date_node.get_text(strip=True) if date_node else soup.get_text()
        date_match = cls.DATE_REGEX.search(raw_date_str)
        if not date_match:
            raise ValueError("無法從 HTML 提取交易日期")
        tx_date = (
            f"{int(date_match.group(1)):04d}-"
            f"{int(date_match.group(2)):02d}-"
            f"{int(date_match.group(3)):02d}"
        )

        # 3. 提取購買明細 (.line-item)
        items: List[LineItem] = []
        for row in soup.select(".item-row, tr.line-item"):
            qty_node = row.select_one(".qty")
            name_node = row.select_one(".item-name")
            price_node = row.select_one(".item-price")
            if name_node and price_node:
                qty = int(qty_node.get_text(strip=True)) if qty_node else 1
                items.append(
                    LineItem(
                        name=name_node.get_text(strip=True),
                        quantity=qty,
                        price=cls._extract_number(price_node.get_text(strip=True)),
                    )
                )

        # 4. 提取帳務金額（小計、費用、折扣、總金額）
        def get_amount(selector: str, required: bool = False) -> float:
            node = soup.select_one(selector)
            if not node:
                if required:
                    raise ValueError(f"缺少必要 HTML 欄位: {selector}")
                return 0.0
            return cls._extract_number(node.get_text(strip=True))

        subtotal = get_amount(".subtotal", required=True)
        fees = get_amount(".fees", required=False)
        discount = get_amount(".discount", required=False)
        total_amount = get_amount(".total-amount", required=True)

        return Receipt(
            merchant=merchant,
            transaction_date=tx_date,
            items=items,
            subtotal=subtotal,
            fees=fees,
            discount=discount,
            total_amount=total_amount,
            parsed_by="rule",
        )


# =====================================================================
# 模組 3：ReceiptEngine (雙軌調度引擎與 CSV 自動記帳匯出)
# =====================================================================
class ReceiptEngine:
    """
    負責調度雙軌解析流程：
    先執行第一軌 UberEatsRuleParser；若因 HTML 改版或漏抓折扣導致驗算失敗，
    自動攔截錯誤並切換至第二軌 AI 語意解析器提取 JSON，最後匯出 CSV。
    """

    def __init__(self, llm_client: Optional[Callable[[str], str]] = None):
        # 支援依賴注入 (Dependency Injection) 自訂的 llm_client
        self.llm_client = llm_client or self._default_ai_fallback_extractor

    @staticmethod
    def _default_ai_fallback_extractor(clean_text: str) -> str:
        """
        第二軌預設語意提取器（免 API Key 即可離線運作）：
        對清理後的純文字進行全篇語意關鍵字掃描，輸出結構化 JSON 字串。
        """
        merchant_m = re.search(r"(?:餐廳|店家|向)\s*[:：]?\s*([^\s\n]+)", clean_text)
        date_m = re.search(r"(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})", clean_text)
        sub_m = re.search(r"小計\s*[:：]?\s*(?:NT\$|\$)?\s*(\d+)", clean_text)
        fee_m = re.search(r"(?:外送費|服務費|費用)\s*[:：]?\s*(?:NT\$|\$)?\s*(\d+)", clean_text)
        disc_m = re.search(
            r"(?:折扣|優惠|折抵)\s*[:：]?\s*[-−]?\s*(?:NT\$|\$)?\s*(\d+)", clean_text
        )
        tot_m = re.search(r"(?:總計|實付|總金額)\s*[:：]?\s*(?:NT\$|\$)?\s*(\d+)", clean_text)

        payload = {
            "merchant": merchant_m.group(1) if merchant_m else "未知名稱店家",
            "transaction_date": (
                f"{int(date_m.group(1)):04d}-{int(date_m.group(2)):02d}-{int(date_m.group(3)):02d}"
                if date_m
                else "2026-10-01"
            ),
            "items": [],
            "subtotal": float(sub_m.group(1)) if sub_m else 0.0,
            "fees": float(fee_m.group(1)) if fee_m else 0.0,
            "discount": float(disc_m.group(1)) if disc_m else 0.0,
            "total_amount": float(tot_m.group(1)) if tot_m else 0.0,
            "parsed_by": "llm_fallback",
        }
        return json.dumps(payload, ensure_ascii=False)

    def process_html(self, html_content: str) -> Receipt:
        """雙軌解析主入口：第一軌失敗時自動無縫降級至第二軌"""
        try:
            return UberEatsRuleParser.parse(html_content)
        except (ValueError, ValidationError):
            # 清理 HTML 標籤，交由第二軌提取 JSON 並再次通過 Pydantic 驗算
            soup = BeautifulSoup(html_content, "html.parser")
            clean_text = soup.get_text("\n", strip=True)
            llm_json_str = self.llm_client(clean_text)
            data = json.loads(llm_json_str)
            data["parsed_by"] = "llm_fallback"
            return Receipt(**data)

    @staticmethod
    def export_to_csv(receipts: List[Receipt], output_path: str | Path) -> Path:
        """將解析並驗算完成的收據清單匯出為標準 CSV 記帳報表"""
        path = Path(output_path)
        fieldnames = [
            "日期",
            "平台",
            "店家",
            "商品價格",
            "外送費",
            "折扣",
            "總金額",
            "輸出軌道",
        ]
        # 使用 utf-8-sig 編碼，確保用 Excel 直接打開不會中文亂碼
        with path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for r in receipts:
                writer.writerow({
                    "日期": r.transaction_date,
                    "平台": r.platform,
                    "店家": r.merchant,
                    "商品價格": r.subtotal,
                    "外送費": r.fees,
                    "折扣": r.discount,
                    "總金額": r.total_amount,
                    "輸出軌道": r.parsed_by,
                })
        return path


# =====================================================================
# 內建測試收據樣本與直接執行展示 (CLI Demo)
# =====================================================================
SAMPLE_HTML_NORMAL = """
<html><body>
  <div class="merchant-name">麥當勞 桃園中壢店</div>
  <div class="order-date">2026年10月10日</div>
  <table>
    <tr class="line-item">
      <td class="qty">1</td>
      <td class="item-name">雙層牛肉吉事堡套餐</td>
      <td class="item-price">NT$165</td>
    </tr>
    <tr class="line-item">
      <td class="qty">1</td>
      <td class="item-name">麥克雞塊(6塊)</td>
      <td class="item-price">NT$66</td>
    </tr>
  </table>
  <div class="subtotal">NT$231</div>
  <div class="fees">NT$30</div>
  <div class="discount">-NT$20</div>
  <div class="total-amount">NT$241</div>
</body></html>
"""

SAMPLE_HTML_MUTATED_LAYOUT = """
<html><body>
  <h2>Uber Eats 電子發票與明細 (平台改版無 CSS Class 版面)</h2>
  <p>餐廳：八方雲集 中壢中山店</p>
  <p>訂單時間：2026/10/12</p>
  <div>小計：NT$180 | 外送費：NT$25 | 優惠：-NT$15 | 總計：NT$190</div>
</body></html>
"""

if __name__ == "__main__":
    engine = ReceiptEngine()

    # 測試第一軌（標準格式）與第二軌（改版格式自動備援）
    receipt_1 = engine.process_html(SAMPLE_HTML_NORMAL)
    receipt_2 = engine.process_html(SAMPLE_HTML_MUTATED_LAYOUT)

    csv_path = engine.export_to_csv([receipt_1, receipt_2], "expenses_report.csv")

    print("=== ReceiptFlow 自動記帳解析完成 ===")
    for idx, r in enumerate([receipt_1, receipt_2], start=1):
        print(
            f"[{idx}] 日期: {r.transaction_date} | 店家: {r.merchant} | "
            f"小計: ${r.subtotal:.0f} | 費用: ${r.fees:.0f} | 折扣: -${r.discount:.0f} | "
            f"實付總計: ${r.total_amount:.0f} (解析軌道: {r.parsed_by})"
        )
    print(f"\n已匯出 CSV 記帳報表至：{csv_path.resolve()}")