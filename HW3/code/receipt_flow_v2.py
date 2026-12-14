import csv
import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Literal, Optional, Tuple

from bs4 import BeautifulSoup
from pydantic import BaseModel, Field, ValidationError, ValidationInfo, model_validator


# =====================================================================
# Configuration for Ablation & System Variants
# =====================================================================
@dataclass(frozen=True)
class EngineConfig:
    """Controls which tracks and invariants are active for controlled experiments."""
    enable_track1: bool = True
    enable_fallback: bool = True
    enable_sign_norm: bool = True
    enable_item_check: bool = True
    enable_total_check: bool = True
    validate_track2_output: bool = True
    max_track2_retries: int = 2


# =====================================================================
# Module 1: Data Contract & Algebraic Accounting Invariants
# =====================================================================
class LineItem(BaseModel):
    """Single purchased line item."""
    name: str = Field(..., min_length=1)
    quantity: int = Field(default=1, ge=1)
    price: float = Field(..., ge=0.0)


class Receipt(BaseModel):
    """Structured receipt schema guarded by configurable accounting invariants."""
    platform: str = Field(default="Uber Eats")
    merchant: str = Field(..., min_length=1)
    transaction_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    items: List[LineItem] = Field(default_factory=list)
    subtotal: float = Field(..., ge=0.0)
    fees: float = Field(default=0.0, ge=0.0)
    discount: float = Field(default=0.0)
    total_amount: float = Field(..., ge=0.0)
    parsed_by: Literal["rule", "llm_fallback"] = Field(default="rule")

    @model_validator(mode="after")
    def validate_accounting_invariant(self, info: ValidationInfo) -> "Receipt":
        ctx = info.context or {}
        enable_sign_norm: bool = ctx.get("enable_sign_norm", True)
        enable_item_check: bool = ctx.get("enable_item_check", True)
        enable_total_check: bool = ctx.get("enable_total_check", True)

        if enable_sign_norm:
            self.discount = abs(self.discount)

        # Invariant 1: Line-item sum consistency
        if enable_item_check and self.items:
            items_sum = sum(item.price for item in self.items)
            if abs(items_sum - self.subtotal) > 0.01:
                raise ValueError(
                    f"Item sum mismatch: sum(items)={items_sum:.2f} != subtotal={self.subtotal:.2f}"
                )

        # Invariant 2: Total amount accounting equation
        if enable_total_check:
            expected_total = self.subtotal + self.fees - self.discount
            if abs(expected_total - self.total_amount) > 0.01:
                raise ValueError(
                    f"Accounting invariant violated: {self.subtotal:.2f} + {self.fees:.2f} "
                    f"- {self.discount:.2f} = {expected_total:.2f} != {self.total_amount:.2f}"
                )

        return self


# =====================================================================
# Module 2: Track 1 Fast Rule-Based Parser (BeautifulSoup4 + Regex)
# =====================================================================
class UberEatsRuleParser:
    """Sub-millisecond CSS selector + Regex extractor for standard HTML templates."""

    CURRENCY_SIGNED_REGEX = re.compile(
        r"(?P<sign>[-−])?\s*(?:NT\$|\$)?\s*(?P<amount>\d+(?:,\d{3})*(?:\.\d+)?)"
    )
    DATE_REGEX = re.compile(r"(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})")

    @classmethod
    def _extract_number(cls, text: str, preserve_sign: bool = False) -> float:
        if not text:
            return 0.0
        match = cls.CURRENCY_SIGNED_REGEX.search(text)
        if not match:
            raise ValueError(f"Cannot extract currency from text: {text!r}")
        value = float(match.group("amount").replace(",", ""))
        if preserve_sign and match.group("sign") is not None:
            return -value
        return value

    @classmethod
    def parse(
        cls,
        html_content: str,
        validation_context: Optional[dict] = None,
    ) -> Receipt:
        soup = BeautifulSoup(html_content, "html.parser")

        # 1. Merchant extraction
        merchant_node = soup.select_one(".merchant-name, [data-testid='merchant']")
        if merchant_node:
            merchant = merchant_node.get_text(strip=True)
        else:
            raise ValueError("Missing required merchant selector")

        # 2. Date extraction & normalization (YYYY-MM-DD)
        date_node = soup.select_one(".order-date, [data-testid='date']")
        if not date_node:
            raise ValueError("Missing required date selector")
        date_match = cls.DATE_REGEX.search(date_node.get_text(strip=True))
        if not date_match:
            raise ValueError("Cannot parse transaction date")
        tx_date = (
            f"{int(date_match.group(1)):04d}-"
            f"{int(date_match.group(2)):02d}-"
            f"{int(date_match.group(3)):02d}"
        )

        # 3. Line-item extraction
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

        # 4. Financial totals extraction
        def get_amount(selector: str, required: bool = False, preserve_sign: bool = False) -> float:
            node = soup.select_one(selector)
            if not node:
                if required:
                    raise ValueError(f"Missing required selector: {selector}")
                return 0.0
            return cls._extract_number(node.get_text(strip=True), preserve_sign=preserve_sign)

        subtotal = get_amount(".subtotal", required=True)
        fees = get_amount(".fees", required=False)
        # Preserve raw sign so SignNorm ablation accurately measures sign-normalization impact
        discount = get_amount(".discount", required=False, preserve_sign=True)
        total_amount = get_amount(".total-amount", required=True)

        payload = {
            "platform": "Uber Eats",
            "merchant": merchant,
            "transaction_date": tx_date,
            "items": [item.model_dump() for item in items],
            "subtotal": subtotal,
            "fees": fees,
            "discount": discount,
            "total_amount": total_amount,
            "parsed_by": "rule",
        }
        return Receipt.model_validate(payload, context=validation_context or {})


# =====================================================================
# Module 3: Dual-Track Orchestrator & Deterministic Track-2 Extractor
# =====================================================================
@dataclass
class ParseResult:
    """Execution trace for experimental evaluation."""
    receipt: Optional[Receipt]
    status: Literal["ok", "parse_error", "rejected_invariant"]
    track_used: Literal["rule", "llm_fallback", "none"]
    track1_failed_reason: Optional[str]
    track2_calls: int
    latency_ms: float


class ReceiptEngine:
    """
    Invariant-Gated Dual-Track Receipt Parsing Engine.
    Track 1 attempts fast CSS/Regex parsing. Any structural error or accounting
    invariant violation routes cleaned text to Track 2 (semantic/LLM extractor),
    followed by post-fallback invariant verification.
    """

    def __init__(
        self,
        config: Optional[EngineConfig] = None,
        llm_client: Optional[Callable[[str, int], str]] = None,
    ):
        self.config = config or EngineConfig()
        self.llm_client = llm_client or self._default_semantic_extractor

    @staticmethod
    def html_to_clean_text(html_content: str) -> str:
        """Converts HTML into structured plain text while preserving table row boundaries."""
        soup = BeautifulSoup(html_content, "html.parser")
        for tr in soup.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
            if cells:
                tr.replace_with(soup.new_string(" | ".join(cells) + "\n"))
        return soup.get_text("\n", strip=True)

    @staticmethod
    def _default_semantic_extractor(clean_text: str, attempt: int = 0) -> str:
        """
        Deterministic offline semantic fallback extractor (zero API dependency).
        Extracts merchant, date, line items, and financial fields from layout-free text.
        """
        # Merchant
        merchant = "Unknown Merchant"
        m_match = re.search(r"(?:餐廳|店家|商家)\s*[:：]\s*([^\n|]+)", clean_text)
        if m_match:
            merchant = m_match.group(1).strip()
        else:
            # First non-header line fallback for clean/semi-clean DOMs stripped of tags
            for line in clean_text.splitlines():
                line_s = line.strip()
                if line_s and not any(
                    k in line_s
                    for k in ("Uber Eats", "電子發票", "訂單", "日期", "小計", "總計", "|")
                ):
                    merchant = line_s
                    break

        # Date
        date_m = re.search(r"(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})", clean_text)
        tx_date = (
            f"{int(date_m.group(1)):04d}-{int(date_m.group(2)):02d}-{int(date_m.group(3)):02d}"
            if date_m
            else "2026-01-01"
        )

        # Line items: match table rows "qty | name | NT$price" OR prose "品項：name xqty NT$price"
        items = []
        for line in clean_text.splitlines():
            line_s = line.strip()
            t_match = re.match(
                r"^(\d+)\s*\|\s*([^|]+?)\s*\|\s*(?:NT\$|\$)?\s*(\d+(?:,\d{3})*(?:\.\d+)?)$",
                line_s,
            )
            if t_match:
                items.append(
                    {
                        "quantity": int(t_match.group(1)),
                        "name": t_match.group(2).strip(),
                        "price": float(t_match.group(3).replace(",", "")),
                    }
                )
                continue

            p_match = re.search(
                r"(?:品項|餐點)\s*[:：]\s*(.+?)\s*[xX×](\d+)\s*(?:NT\$|\$)\s*(\d+(?:,\d{3})*(?:\.\d+)?)",
                line_s,
            )
            if p_match:
                items.append(
                    {
                        "name": p_match.group(1).strip(),
                        "quantity": int(p_match.group(2)),
                        "price": float(p_match.group(3).replace(",", "")),
                    }
                )

        # Financial summary fields
        def find_field(pattern: str, default: float = 0.0) -> float:
            m = re.search(pattern, clean_text)
            if not m:
                return default
            return float(m.group(1).replace(",", ""))

        subtotal = find_field(r"(?:餐點小計|小計)\s*[:：]?\s*(?:NT\$|\$)?\s*(\d+(?:,\d{3})*(?:\.\d+)?)")
        fees = find_field(r"(?:外送費|服務費|外送服務費|費用)\s*[:：]?\s*(?:NT\$|\$)?\s*(\d+(?:,\d{3})*(?:\.\d+)?)")
        discount = find_field(
            r"(?:滿額優惠折抵|優惠折抵|折扣|優惠|折抵)\s*[:：]?\s*[-−(]?\s*(?:NT\$|\$)?\s*(\d+(?:,\d{3})*(?:\.\d+)?)"
        )
        total = find_field(r"(?:實付總金額|實付總計|總金額|總計|實付)\s*[:：]?\s*(?:NT\$|\$)?\s*(\d+(?:,\d{3})*(?:\.\d+)?)")

        payload = {
            "platform": "Uber Eats",
            "merchant": merchant,
            "transaction_date": tx_date,
            "items": items,
            "subtotal": subtotal,
            "fees": fees,
            "discount": discount,
            "total_amount": total,
            "parsed_by": "llm_fallback",
        }
        return json.dumps(payload, ensure_ascii=False)

    def _validation_context(self, enforce_invariants: bool = True) -> dict:
        if not enforce_invariants:
            return {
                "enable_sign_norm": self.config.enable_sign_norm,
                "enable_item_check": False,
                "enable_total_check": False,
            }
        return {
            "enable_sign_norm": self.config.enable_sign_norm,
            "enable_item_check": self.config.enable_item_check,
            "enable_total_check": self.config.enable_total_check,
        }

    def process_html_detailed(self, html_content: str) -> ParseResult:
        """Processes HTML receipt and returns full diagnostic trace."""
        t0 = time.perf_counter()
        track1_reason: Optional[str] = None

        # --- Track 1: Rule Parser ---
        if self.config.enable_track1:
            try:
                receipt = UberEatsRuleParser.parse(
                    html_content, validation_context=self._validation_context(True)
                )
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                return ParseResult(
                    receipt=receipt,
                    status="ok",
                    track_used="rule",
                    track1_failed_reason=None,
                    track2_calls=0,
                    latency_ms=elapsed_ms,
                )
            except (ValueError, ValidationError) as exc:
                track1_reason = type(exc).__name__
                if not self.config.enable_fallback:
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                    return ParseResult(
                        receipt=None,
                        status="parse_error",
                        track_used="none",
                        track1_failed_reason=track1_reason,
                        track2_calls=0,
                        latency_ms=elapsed_ms,
                    )

        # --- Track 2: Semantic / LLM Fallback with Optional Post-Validation ---
        clean_text = self.html_to_clean_text(html_content)
        max_attempts = max(1, self.config.max_track2_retries)
        calls = 0

        for attempt in range(max_attempts):
            calls += 1
            raw_json = self.llm_client(clean_text, attempt)
            try:
                data = json.loads(raw_json)
                data["parsed_by"] = "llm_fallback"
                receipt = Receipt.model_validate(
                    data,
                    context=self._validation_context(self.config.validate_track2_output),
                )
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                return ParseResult(
                    receipt=receipt,
                    status="ok",
                    track_used="llm_fallback",
                    track1_failed_reason=track1_reason,
                    track2_calls=calls,
                    latency_ms=elapsed_ms,
                )
            except (json.JSONDecodeError, ValidationError, ValueError):
                if attempt == max_attempts - 1:
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                    return ParseResult(
                        receipt=None,
                        status="rejected_invariant",
                        track_used="llm_fallback",
                        track1_failed_reason=track1_reason,
                        track2_calls=calls,
                        latency_ms=elapsed_ms,
                    )

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return ParseResult(None, "parse_error", "none", track1_reason, calls, elapsed_ms)

    def process_html(self, html_content: str) -> Receipt:
        """Backward-compatible entry point returning a validated Receipt or raising ValueError."""
        res = self.process_html_detailed(html_content)
        if res.receipt is None:
            raise ValueError(f"Failed to parse receipt (status={res.status})")
        return res.receipt

    @staticmethod
    def export_to_csv(receipts: List[Receipt], output_path: str | Path) -> Path:
        path = Path(output_path)
        fieldnames = ["日期", "平台", "店家", "商品價格", "外送費", "折扣", "總金額", "輸出軌道"]
        with path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for r in receipts:
                writer.writerow(
                    {
                        "日期": r.transaction_date,
                        "平台": r.platform,
                        "店家": r.merchant,
                        "商品價格": r.subtotal,
                        "外送費": r.fees,
                        "折扣": r.discount,
                        "總金額": r.total_amount,
                        "輸出軌道": r.parsed_by,
                    }
                )
        return path