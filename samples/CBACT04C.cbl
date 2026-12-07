       IDENTIFICATION DIVISION.
       PROGRAM-ID. CBACT04C.
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT ACCT-IN-FILE ASSIGN TO "input.dat"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-IN-STATUS.
           SELECT ACCT-OUT-FILE ASSIGN TO "output.dat"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-OUT-STATUS.

       DATA DIVISION.
       FILE SECTION.
       FD  ACCT-IN-FILE.
       01  ACCT-IN-RECORD.
           05  ACCT-ID                   PIC 9(11).
           05  ACCT-CURR-BAL             PIC 9(09)V99.
           05  ACCT-INT-RATE             PIC 9(02)V9(04).
           05  ACCT-CYCLE-DAYS           PIC 9(03).
           05  ACCT-CALC-INT             PIC 9(07)V99.
           05  ACCT-NEW-BAL              PIC 9(09)V99.
           05  ACCT-STATUS               PIC X(04).
           05  ACCT-FILLER               PIC X(25).

       FD  ACCT-OUT-FILE.
       01  ACCT-OUT-RECORD               PIC X(80).

       WORKING-STORAGE SECTION.
       01  WS-IN-STATUS                  PIC X(02) VALUE SPACES.
       01  WS-OUT-STATUS                 PIC X(02) VALUE SPACES.
       01  WS-EOF-FLAG                   PIC X(01) VALUE "N".
           88  END-OF-FILE               VALUE "Y".
       01  WS-WORK-FIELDS.
           05  WS-COMPUTED-INT           PIC 9(07)V99 VALUE ZERO.
           05  WS-UPDATED-BAL            PIC 9(09)V99 VALUE ZERO.

       PROCEDURE DIVISION.
       0000-MAIN-PARA.
           OPEN INPUT ACCT-IN-FILE
           OPEN OUTPUT ACCT-OUT-FILE
           PERFORM 1000-READ-ACCT
           PERFORM UNTIL END-OF-FILE
               PERFORM 2000-COMPUTE-INTEREST
               PERFORM 1000-READ-ACCT
           END-PERFORM
           CLOSE ACCT-IN-FILE
           CLOSE ACCT-OUT-FILE
           STOP RUN.

       1000-READ-ACCT.
           READ ACCT-IN-FILE
               AT END SET END-OF-FILE TO TRUE
           END-READ.

       2000-COMPUTE-INTEREST.
           IF ACCT-CURR-BAL = 0 OR ACCT-INT-RATE = 0
               MOVE ZERO          TO WS-COMPUTED-INT
               MOVE ACCT-CURR-BAL TO WS-UPDATED-BAL
               MOVE "ZERO"        TO ACCT-STATUS
           ELSE
               COMPUTE WS-COMPUTED-INT ROUNDED =
                   (ACCT-CURR-BAL * ACCT-INT-RATE * ACCT-CYCLE-DAYS)
                   / 36000
               COMPUTE WS-UPDATED-BAL ROUNDED =
                   ACCT-CURR-BAL + WS-COMPUTED-INT
               MOVE "INTP"        TO ACCT-STATUS
           END-IF
           MOVE WS-COMPUTED-INT TO ACCT-CALC-INT
           MOVE WS-UPDATED-BAL  TO ACCT-NEW-BAL
           MOVE ACCT-IN-RECORD  TO ACCT-OUT-RECORD
           WRITE ACCT-OUT-RECORD.
