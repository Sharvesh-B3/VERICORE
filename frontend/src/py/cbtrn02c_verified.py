from decimal import Decimal

WIDTH = 350
BATCH_TS = "2026-12-07-12.00.00.000000"  # WS-BATCH-TS (X(26))


def post_transaction(rec):
    """2000-VALIDATE-AND-POST: stamp status (and batch TS when approved)."""
    amt = Decimal(rec[132:143]) / Decimal("100")  # DALYTRAN-AMT 9(09)V99
    card = rec[262:278]                           # DALYTRAN-CARD-NUM X(16)
    if card.strip() == "":
        status = "RJ01"
    elif amt == 0:
        status = "RJ02"
    else:
        rec = rec[:304] + BATCH_TS + rec[330:]    # OUTTRAN-RECORD(305:26)
        status = "APPR"
    return rec[:330] + status + rec[334:]         # OUTTRAN-RECORD(331:4)


def main(input_path="input.dat", output_path="output.dat"):
    with open(input_path, "r", encoding="utf-8") as fin, \
         open(output_path, "w", encoding="utf-8", newline="\n") as fout:
        for line in fin:
            rec = line.rstrip("\r\n")
            if not rec:
                continue
            rec = rec.ljust(WIDTH)[:WIDTH]
            fout.write(post_transaction(rec) + "\n")


if __name__ == "__main__":
    main()
