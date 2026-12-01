"""Pydantic schemas for LLM extraction from order forms.

The field descriptions below are sent to Gemini as part of the structured-output
schema, so they double as extraction instructions. Values are normalised
(ISO dates, plain numbers, ISO currency codes); quotes stay exactly as written.
Python (verify.py) later checks that each value really follows from its quote.
"""

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class ExtractionStatus(str, Enum):
    FOUND = "found"
    NOT_FOUND = "not_found"
    UNREADABLE = "unreadable"
    AMBIGUOUS = "ambiguous"


class AmountBasis(str, Enum):
    TOTAL = "total"
    ANNUAL = "annual"
    MONTHLY = "monthly"
    OTHER = "other"


class RenewalType(str, Enum):
    AUTO_RENEW = "auto_renew"
    NO_AUTO_RENEW = "no_auto_renew"


class FieldEvidence(BaseModel):
    """Extracted field with status and traceable source evidence."""

    value: Optional[str] = Field(
        default=None,
        description="Normalised value (format given per field). Null unless status is 'found'.",
    )
    status: ExtractionStatus = Field(
        description=(
            "found: value clearly stated; "
            "not_found: field absent from the document; "
            "unreadable: the text exists but cannot be read reliably (e.g. OCR noise); "
            "ambiguous: conflicting or unclear evidence."
        )
    )
    source_quote: Optional[str] = Field(
        default=None,
        description=(
            "Exact text copied from the document, without the [n] line markers. "
            "For ambiguous fields, quote the confusing text. Null if not_found."
        ),
    )
    line_start: Optional[int] = Field(
        default=None, description="Line number where the quote starts."
    )
    line_end: Optional[int] = Field(
        default=None,
        description="Line number where the quote ends (same as line_start for one line).",
    )


class ContractAmountEvidence(FieldEvidence):
    """Contract amount and the basis on which it is stated."""

    basis: Optional[AmountBasis] = Field(
        default=None,
        description=(
            "What the stated amount covers: total (whole term), annual, monthly, or other. "
            "Never calculate a total; report the amount as stated with its basis."
        ),
    )


class RenewalEvidence(FieldEvidence):
    """Renewal terms with field-level status and evidence."""

    value: Optional[RenewalType] = Field(
        default=None,
        description=(
            "auto_renew if the contract renews unless someone gives notice; "
            "no_auto_renew if it expires or needs a new agreement. Null unless status is 'found'."
        ),
    )
    renewal_period_months: Optional[int] = Field(
        default=None,
        description="Length of each renewal period in months, only if explicitly stated.",
    )


class OrderFormExtraction(BaseModel):
    """Structured extraction from a signed order form."""

    order_form_number: FieldEvidence = Field(
        description="Order form / contract reference number exactly as printed, e.g. 'OF-2025-118'."
    )

    customer_name: FieldEvidence = Field(
        description=(
            "Name of the BUYING company exactly as written, including legal suffixes and any "
            "typos. Never the seller/provider."
        )
    )
    provider_name: FieldEvidence = Field(
        description="Name of the SELLING company (the vendor providing the service) exactly as written."
    )

    customer_email: FieldEvidence = Field(
        description="An email address of the customer organisation (not the provider), if printed."
    )
    customer_signer_name: FieldEvidence = Field(
        description="Full name of the person who signed on behalf of the customer."
    )
    customer_signer_email: FieldEvidence = Field(
        description="Email address of the customer signer, if printed."
    )

    contract_value: ContractAmountEvidence = Field(
        description=(
            "The contract amount as a plain number without currency symbols or thousands "
            "separators, e.g. '120000.00'. Prefer an amount labelled as the total for the "
            "whole term. If only a periodic fee is stated, return that fee with its basis. "
            "Do not add, multiply or otherwise compute."
        )
    )
    currency: FieldEvidence = Field(
        description="ISO 4217 code (e.g. USD, EUR, GBP), only if stated in the document."
    )

    start_date: FieldEvidence = Field(
        description=(
            "Subscription / contract start date as YYYY-MM-DD. If the day/month order cannot be "
            "determined from the document (e.g. '03/04/2026' with no format hint), status is ambiguous."
        )
    )
    term_months: FieldEvidence = Field(
        description="Length of the INITIAL term in whole months, e.g. '24'. Not the renewal period."
    )
    end_date: FieldEvidence = Field(
        description="End date as YYYY-MM-DD, only if explicitly printed. Never compute it."
    )

    renewal: RenewalEvidence = Field(
        description=(
            "Whether the contract renews automatically. If the clause contradicts itself, status "
            "is ambiguous. On forms with checkboxes, status is found only if the selected box is "
            "clearly identifiable; option text alone is not a selection."
        )
    )
    notice_period_days: FieldEvidence = Field(
        description="Days of written notice needed to stop renewal, as a whole number, e.g. '60'."
    )
    payment_terms: FieldEvidence = Field(
        description=(
            "Payment terms normalised as 'Net N' where possible (e.g. 'within thirty (30) days' "
            "becomes 'Net 30'). On forms with checkboxes, status is found only if the selected "
            "option is clearly identifiable."
        )
    )