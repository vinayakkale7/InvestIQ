from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, field_validator, model_validator

from app.schemas.ledger import Category, LedgerDate, LedgerId, LedgerMoney, PositiveLedgerMoney

_UNSUPPORTED_CATEGORIES = {"refund", "refunds", "transfer", "transfers", "internal transfer", "internal transfers"}


def is_emi_category(category: str) -> bool:
    return category.casefold() == "emi"


class Transaction(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: LedgerId
    transaction_date: LedgerDate
    kind: Literal["Income", "Expense"]
    category: Category
    amount_inr: PositiveLedgerMoney
    loan_id: LedgerId | None = None

    @field_validator("category")
    @classmethod
    def supported_category(cls, category: str) -> str:
        if category.casefold() in _UNSUPPORTED_CATEGORIES:
            raise ValueError("Refund and transfer categories require explicit transaction handling.")
        return category

    @model_validator(mode="after")
    def check_loan_link(self) -> Self:
        if self.loan_id is not None and (self.kind != "Expense" or not is_emi_category(self.category)):
            raise ValueError("Only an EMI expense can reference a loan.")
        return self


def _unique_transaction_ids(transactions: tuple[Transaction, ...]) -> tuple[Transaction, ...]:
    if len({transaction.id for transaction in transactions}) != len(transactions):
        raise ValueError("Each transaction ID must be unique, including transactions linked to loans.")
    return transactions


TransactionLedger = Annotated[tuple[Transaction, ...], AfterValidator(_unique_transaction_ids)]


class ReportingMonth(BaseModel):
    """Calendar month and reporting cutoff in the Asia/Kolkata calendar."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    month_start: LedgerDate
    as_of_date: LedgerDate

    @field_validator("month_start")
    @classmethod
    def first_day_of_month(cls, day: date) -> date:
        if day.day != 1:
            raise ValueError("The reporting month must start on the first calendar day.")
        return day

    @model_validator(mode="after")
    def check_reporting_cutoff(self) -> Self:
        if self.as_of_date < self.month_start:
            raise ValueError("The reporting month cannot start after the as-of date.")
        return self


class CashFlowRequest(ReportingMonth):
    """Dated transactions and a reporting cutoff in the Asia/Kolkata calendar."""

    transactions: TransactionLedger


class ReportingPeriod(BaseModel):
    start_date: date
    end_date: date
    through_date: date
    is_partial: bool
    timezone: Literal["Asia/Kolkata"] = "Asia/Kolkata"


class ExpenseCategoryTotal(BaseModel):
    total_inr: Decimal
    share_pct: Decimal


CashFlowDataFlag = Literal["partial_month", "no_transactions", "no_recorded_income", "no_recorded_expenses"]


class CashFlowResult(BaseModel):
    as_of_date: date
    reporting_period: ReportingPeriod
    currency: Literal["INR"] = "INR"
    input_basis: Literal["dated_transactions"] = "dated_transactions"
    assumptions: tuple[str, ...] = (
        "The transaction date determines the reporting month.",
        "Recorded EMI expenses are counted once, including when linked to a loan.",
        "The supplied ledger does not establish that all transactions were recorded.",
    )
    transaction_count: int
    data_completeness: Literal["no_records", "partial_month", "unverified"]
    insufficient_data: tuple[CashFlowDataFlag, ...]
    total_income: Decimal
    total_expenses: Decimal
    net_cash_flow: Decimal
    savings_rate_pct: Decimal | None
    income_by_category: dict[str, Decimal]
    expenses_by_category: dict[str, ExpenseCategoryTotal]


class FutureIncomeProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    salary: LedgerMoney
    additional: LedgerMoney
    bonus: LedgerMoney | None = None


class FutureIncomeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    as_of_date: LedgerDate
    profile: FutureIncomeProfile
    assumed_monthly_expenses_inr: LedgerMoney | None = None


class FutureIncomeResult(BaseModel):
    as_of_date: date
    currency: Literal["INR"] = "INR"
    input_basis: Literal["profile_income_estimate"] = "profile_income_estimate"
    assumptions: tuple[str, ...] = (
        "Recurring income uses profile salary and additional monthly income.",
        "Annual bonus is excluded from the recurring estimate.",
    )
    insufficient_data: tuple[Literal["no_future_expense_assumption"], ...]
    estimated_recurring_monthly_income: Decimal
    assumed_monthly_expenses_inr: Decimal | None
    estimated_monthly_surplus: Decimal | None
