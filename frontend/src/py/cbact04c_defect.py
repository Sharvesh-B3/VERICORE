from decimal import Decimal, ROUND_HALF_EVEN

CENT = Decimal("0.01")


def money(value):
    # DEFECT INJECTED: banker's rounding (ROUND_HALF_EVEN) instead of COBOL ROUNDED (half-up)
    return value.quantize(CENT, rounding=ROUND_HALF_EVEN)


def compute_interest(input_path="input.dat", output_path="output.dat"):
    with open(input_path, "r", encoding="utf-8") as fin, \
         open(output_path, "w", encoding="utf-8", newline="\n") as fout:
        for line in fin:
            line = line.rstrip("\r\n")
            if not line:
                continue
            acct_id = line[0:11]
            curr_bal = Decimal(line[11:22]) / Decimal("100")
            int_rate = Decimal(line[22:28]) / Decimal("10000")
            cycle_days = Decimal(line[28:31])
            filler = line[55:80]

            if curr_bal == 0 or int_rate == 0:
                calc_int = Decimal("0.00")
                new_bal = curr_bal
                status = "ZERO"
            else:
                raw_int = curr_bal * int_rate * cycle_days / Decimal("36000")
                calc_int = money(raw_int)
                new_bal = money(curr_bal + calc_int)
                status = "INTP"

            int_str = f"{int(calc_int * 100):09d}"
            bal_str = f"{int(new_bal * 100):011d}"
            fout.write(
                f"{acct_id}{line[11:22]}{line[22:28]}{line[28:31]}"
                f"{int_str}{bal_str}{status}{filler}\n"
            )


if __name__ == "__main__":
    compute_interest()
