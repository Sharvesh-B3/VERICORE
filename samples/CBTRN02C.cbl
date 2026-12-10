       IDENTIFICATION DIVISION.
       PROGRAM-ID. CBTRN02C.
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT DALYTRAN-FILE ASSIGN TO "input.dat"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-IN-STATUS.
           SELECT OUTTRAN-FILE ASSIGN TO "output.dat"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-OUT-STATUS.

       DATA DIVISION.
       FILE SECTION.
       FD  DALYTRAN-FILE.
       01  DALYTRAN-RECORD.
           05  DALYTRAN-ID               PIC X(16).
           05  DALYTRAN-TYPE-CD          PIC X(02).
           05  DALYTRAN-CAT-CD           PIC 9(04).
           05  DALYTRAN-SOURCE           PIC X(10).
           05  DALYTRAN-DESC             PIC X(100).
           05  DALYTRAN-AMT              PIC 9(09)V99.
           05  DALYTRAN-MERCHANT-ID      PIC 9(09).
           05  DALYTRAN-MERCHANT-NAME    PIC X(50).
           05  DALYTRAN-MERCHANT-CITY    PIC X(50).
           05  DALYTRAN-MERCHANT-ZIP     PIC X(10).
           05  DALYTRAN-CARD-NUM         PIC X(16).
           05  DALYTRAN-ORIG-TS          PIC X(26).
           05  DALYTRAN-PROC-TS          PIC X(26).
           05  DALYTRAN-STATUS           PIC X(04).
           05  DALYTRAN-FILLER           PIC X(16).

       FD  OUTTRAN-FILE.
       01  OUTTRAN-RECORD                PIC X(350).

       WORKING-STORAGE SECTION.
       01  WS-IN-STATUS                  PIC X(02) VALUE SPACES.
       01  WS-OUT-STATUS                 PIC X(02) VALUE SPACES.
       01  WS-EOF-FLAG                   PIC X(01) VALUE "N".
           88  END-OF-FILE               VALUE "Y".
       01  WS-BATCH-TS                   PIC X(26)
           VALUE "2026-12-07-12.00.00.000000".

       PROCEDURE DIVISION.
       0000-MAIN-PARA.
           OPEN INPUT DALYTRAN-FILE
           OPEN OUTPUT OUTTRAN-FILE
           PERFORM 1000-READ-NEXT
           PERFORM UNTIL END-OF-FILE
               PERFORM 2000-VALIDATE-AND-POST
               PERFORM 1000-READ-NEXT
           END-PERFORM
           CLOSE DALYTRAN-FILE
           CLOSE OUTTRAN-FILE
           STOP RUN.

       1000-READ-NEXT.
           READ DALYTRAN-FILE
               AT END SET END-OF-FILE TO TRUE
           END-READ.

       2000-VALIDATE-AND-POST.
           MOVE DALYTRAN-RECORD TO OUTTRAN-RECORD
           IF DALYTRAN-CARD-NUM = SPACES
               MOVE "RJ01" TO OUTTRAN-RECORD(331:4)
           ELSE
               IF DALYTRAN-AMT = 0
                   MOVE "RJ02" TO OUTTRAN-RECORD(331:4)
               ELSE
                   MOVE WS-BATCH-TS TO OUTTRAN-RECORD(305:26)
                   MOVE "APPR"      TO OUTTRAN-RECORD(331:4)
               END-IF
           END-IF
           WRITE OUTTRAN-RECORD.
