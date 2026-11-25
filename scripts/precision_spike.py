"""Qualification-only checked casts; domain types belong to DEV-02."""

from decimal import Decimal, Inexact, Rounded, localcontext
import re


def checked_decimal(text: str, scale: int) -> Decimal:
    if re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", text, flags=re.ASCII) is None:
        raise ValueError("invalid decimal grammar")
    with localcontext() as context:
        context.prec = 100
        context.traps[Inexact] = True
        value = Decimal(text)
        # Redundant trailing zeroes are allowed; significant extra digits are not.
        quantized = value.quantize(Decimal(1).scaleb(-scale))
        if abs(quantized) >= Decimal(10) ** (38 - scale):
            raise ValueError("decimal overflow")
        return quantized


def exact_product(left: Decimal, right: Decimal) -> Decimal:
    with localcontext() as context:
        context.prec = 100
        context.traps[Inexact] = True
        context.traps[Rounded] = True
        return checked_decimal(format(left * right, "f"), 16)
