"""Python candidates for the rounding-defect demo.

Both candidates are valid standalone scripts that read ``input.dat`` and write
``output.dat`` in the current working directory.

- ``FIXED``     uses ``ROUND_HALF_UP`` and matches GnuCOBOL's ``ROUNDED``.
- ``DEFECTIVE`` uses ``ROUND_HALF_EVEN``, which differs only on exact half-cent
  ties. That is the subtle 1-cent class of drift VERICORE is designed to catch.
"""

from __future__ import annotations

_TEMPLATE = '''
from decimal import Decimal, {rounding}
from pathlib import Path

WIDTH = 27


def scaled_str(value: Decimal, int_digits: int, decimals: int) -> str:
    scaled = int((value * (10 ** decimals)).to_integral_value())
    return str(scaled).rjust(int_digits + decimals, "0")


def main() -> None:
    rows = []
    for raw in Path("input.dat").read_bytes().split(b"\\n"):
        if not raw:
            continue
        text = raw.decode("ascii").ljust(WIDTH)
        acct = text[0:5]
        balance = Decimal(text[5:14]) / 100
        rate = Decimal(text[14:18]) / 1000
        interest = (balance * rate).quantize(Decimal("0.01"), rounding={rounding})
        rows.append(
            acct
            + scaled_str(balance, 7, 2)
            + scaled_str(rate, 1, 3)
            + scaled_str(interest, 7, 2)
        )
    Path("output.dat").write_bytes(("\\n".join(rows) + "\\n").encode("ascii"))


main()
'''

FIXED = _TEMPLATE.format(rounding="ROUND_HALF_UP")
DEFECTIVE = _TEMPLATE.format(rounding="ROUND_HALF_EVEN")
