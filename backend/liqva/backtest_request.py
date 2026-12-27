"""What a backtest is asked for. Every number is written into the request, also one left as it was."""

from decimal import Decimal
from typing import Annotated, Any, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    SerializeAsAny,
    ValidationInfo,
    create_model,
    field_validator,
    model_validator,
)

from liqva.domain.backtest.engine import Rules
from liqva.domain.backtest.money import CONTRACT, Costs, Lots, Pair, Sizing, Swap
from liqva.domain.backtest.account import Terms
from liqva.domain.backtest.ways import WAYS
from liqva.domain.backtest.ways.base import Way
from liqva.domain.trade import MINUTE

USUAL_WAY = "market-one-target-v1"


def _shortest(value: str) -> str:
    """The same number is always the same text: 3.50 and 3.5 are one request."""
    number = Decimal(value)
    return format(number.normalize(), "f") if number else "0"


# Text, because a binary fraction is not the number that was written.
Amount = Annotated[
    str, Field(pattern=r"^(0|[1-9][0-9]{0,8})(\.[0-9]{1,6})?$"), AfterValidator(_shortest)
]
Signed = Annotated[
    str, Field(pattern=r"^-?(0|[1-9][0-9]{0,5})(\.[0-9]{1,6})?$"), AfterValidator(_shortest)
]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Unknown(Strict):
    """The numbers of a way that does not exist."""


def parameters(way: Way) -> type[BaseModel]:
    fields: dict[str, Any] = {
        item.name: (int, Field(default=item.usual, ge=item.minimum, le=item.maximum))
        for item in way.parameters
    }
    return create_model("WayRules", __base__=Strict, **fields)


class WayChoice(Strict):
    """How a trade is entered and led."""

    id: str = USUAL_WAY
    parameters: SerializeAsAny[BaseModel] = Field(default={}, validate_default=True)

    @field_validator("id")
    @classmethod
    def known_way(cls, value: str) -> str:
        if value not in WAYS:
            raise ValueError("unknown_backtest_way")
        return value

    @field_validator("parameters", mode="plain")
    @classmethod
    def way_parameters(cls, value: object, info: ValidationInfo) -> BaseModel:
        known = info.data.get("id")
        if known is None:
            return Unknown()  # A wrong way is reported by its own name.
        return parameters(WAYS[known]).model_validate(
            value.model_dump() if isinstance(value, BaseModel) else value
        )

    @property
    def way(self) -> Way:
        return WAYS[self.id]


class SizingChoice(Strict):
    """A percent of the balance at risk, a sum of USD at risk, or always the same lot."""

    kind: Literal["risk", "sum", "lot"] = "risk"
    value: Amount = "1"

    @model_validator(mode="after")
    def possible(self) -> Self:
        if not Decimal(self.value) or (self.kind == "risk" and Decimal(self.value) > 100):
            raise ValueError("backtest_sizing")
        return self


class LotChoice(Strict):
    contract: Annotated[int, Field(ge=1, le=10**7)] = CONTRACT
    step: Amount = "0.01"
    least: Amount = "0.01"
    most: Amount = "100"

    @model_validator(mode="after")
    def possible(self) -> Self:
        rules = self.rules
        if (self.contract * rules.step) % 1:
            raise ValueError("backtest_lot_rules")
        return self

    @property
    def rules(self) -> Lots:
        return Lots(Decimal(self.step), Decimal(self.least), Decimal(self.most))


class SwapChoice(Strict):
    """Points of one night at 17:00 New York; what is received is above zero."""

    long: Signed
    short: Signed


class DayChoice(Strict):
    """When a new day of the account begins."""

    zone: Literal["America/New_York", "Europe/London", "Europe/Athens", "Asia/Tokyo"] = (
        "America/New_York"
    )
    time: Annotated[str, Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")] = "17:00"

    @property
    def minute(self) -> int:
        return int(self.time[:2]) * 60 + int(self.time[3:])


class AccountChoice(Strict):
    """An account in USD, what it pays and how its orders are filled."""

    balance: Amount = "10000"
    sizing: SizingChoice = SizingChoice()
    lots: LotChoice = LotChoice()
    places: Annotated[int, Field(ge=1, le=100)] = 1  # Trades at once.
    leverage: Annotated[int, Field(ge=1, le=1000)] = 100
    commission: Amount = "3.5"  # USD for a lot, on each side.
    slippage_pips: Amount = "0.3"
    # Unknown until it is told; then it is not taken, and the result says so.
    swap: SwapChoice | None = None
    limit_through_points: Annotated[int, Field(ge=0, le=1000)] = 1
    # On some Fridays the last quote comes five to ten minutes before the closure.
    close_buffer_minutes: Annotated[int, Field(ge=1, le=1440)] = 10
    day: DayChoice = DayChoice()

    @model_validator(mode="after")
    def possible(self) -> Self:
        balance, lot = Decimal(self.balance), Decimal(self.sizing.value)
        if not balance or balance % Decimal("0.01"):
            raise ValueError("backtest_balance_not_in_cents")
        rules = self.lots.rules
        if self.sizing.kind == "lot" and (not rules.least <= lot <= rules.most or lot % rules.step):
            raise ValueError("backtest_lot_rules")
        return self

    def terms(self) -> Terms:
        told = self.swap
        swap = None if told is None else Swap(Decimal(told.long), Decimal(told.short))
        return Terms(
            Decimal(self.balance),
            Sizing(self.sizing.kind, Decimal(self.sizing.value)),
            Costs(Decimal(self.commission), swap),
            self.places,
            self.leverage,
        )

    def rules(self, pip_points: int) -> Rules:
        slippage = Decimal(self.slippage_pips) * pip_points
        if slippage % 1:
            raise ValueError("backtest_slippage_between_points")
        return Rules(
            "account",
            int(slippage),
            self.limit_through_points,
            self.close_buffer_minutes * MINUTE,
        )

    def pair(self, symbol: str, digits: int, pip_points: int) -> Pair:
        return Pair(symbol, digits, pip_points, self.lots.contract, self.lots.rules)


class BacktestRequest(Strict):
    """A saved run and what is done with its entries."""

    run_id: Annotated[str, Field(pattern=r"^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$")]
    # As research counts trades, every one apart and without costs, or as an account would.
    mode: Literal["account", "research"] = "account"
    way: WayChoice = Field(default=WayChoice(), validate_default=True)
    account: AccountChoice | None = None

    @model_validator(mode="after")
    def account_of_mode(self) -> Self:
        if self.mode == "research":
            if self.account is not None:
                raise ValueError("research_has_no_account")
        elif self.account is None:
            object.__setattr__(self, "account", AccountChoice())
        return self
