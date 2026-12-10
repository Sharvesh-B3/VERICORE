from decimal import Decimal, ROUND_HALF_EVEN

# DEFECT INJECTED: Uses ROUND_HALF_EVEN (Banker's rounding) instead of COBOL ROUND_HALF_UP
def compute_interest(input_path="input.dat", output_path="output.dat"):
    with open(input_path, "r", encoding="utf-8") as fin, open(output_path, "w", encoding="utf-8", newline="\n") as fout:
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
                raw_int = (curr_bal * (int_rate / Decimal("100"))) * (cycle_days / Decimal("360"))
                calc_int = raw_int.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)
                new_bal = (curr_bal + calc_int).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)
                status = "INTP"

            int_str = f"{int(calc_int * 100):09d}"
            bal_str = f"{int(new_bal * 100):011d}"
            out_line = f"{acct_id}{line[11:22]}{line[22:28]}{line[28:31]}{int_str}{bal_str}{status}{filler}"
            fout.write(out_line + "\n")

if __name__ == "__main__":
    compute_interest()