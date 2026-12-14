       IDENTIFICATION DIVISION.
       PROGRAM-ID. INTEREST.
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT IN-FILE  ASSIGN TO "input.dat"
               ORGANIZATION IS LINE SEQUENTIAL.
           SELECT OUT-FILE ASSIGN TO "output.dat"
               ORGANIZATION IS LINE SEQUENTIAL.
       DATA DIVISION.
       FILE SECTION.
       FD  IN-FILE.
       01  IN-REC.
           05  IN-ID     PIC 9(05).
           05  IN-BAL    PIC S9(7)V99.
           05  IN-RATE   PIC 9V9(3).
       FD  OUT-FILE.
       01  OUT-REC.
           05  OUT-ID    PIC 9(05).
           05  OUT-BAL   PIC S9(7)V99.
           05  OUT-RATE  PIC 9V9(3).
           05  OUT-INT   PIC S9(7)V99.
       WORKING-STORAGE SECTION.
       01  WS-EOF        PIC X VALUE "N".
       PROCEDURE DIVISION.
           OPEN INPUT IN-FILE
           OPEN OUTPUT OUT-FILE
           PERFORM UNTIL WS-EOF = "Y"
               READ IN-FILE
                   AT END MOVE "Y" TO WS-EOF
               END-READ
               IF WS-EOF NOT = "Y"
                   MOVE IN-ID TO OUT-ID
                   MOVE IN-BAL TO OUT-BAL
                   MOVE IN-RATE TO OUT-RATE
                   COMPUTE OUT-INT ROUNDED = IN-BAL * IN-RATE
                   WRITE OUT-REC
               END-IF
           END-PERFORM
           CLOSE IN-FILE
           CLOSE OUT-FILE
           STOP RUN.
