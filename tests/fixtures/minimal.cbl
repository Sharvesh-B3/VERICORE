      * VERICORE sample fixture (Person 2 smoke test)
      * Record width: ID 9(03) + AMT 9(05)V99 + NAME X(10) = 20 bytes
       IDENTIFICATION DIVISION.
       PROGRAM-ID. MINIMAL.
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
           05  IN-ID      PIC 9(03).
           05  IN-AMT     PIC 9(05)V99.
           05  IN-NAME    PIC X(10).
       FD  OUT-FILE.
       01  OUT-REC.
           05  OUT-ID     PIC 9(03).
           05  OUT-AMT    PIC 9(05)V99.
           05  OUT-NAME   PIC X(10).
       WORKING-STORAGE SECTION.
       01  WS-EOF         PIC X VALUE "N".
       PROCEDURE DIVISION.
           OPEN INPUT IN-FILE
           OPEN OUTPUT OUT-FILE
           PERFORM UNTIL WS-EOF = "Y"
               READ IN-FILE
                   AT END MOVE "Y" TO WS-EOF
               END-READ
               IF WS-EOF NOT = "Y"
                   MOVE IN-ID   TO OUT-ID
                   MOVE IN-AMT  TO OUT-AMT
                   MOVE IN-NAME TO OUT-NAME
                   WRITE OUT-REC
               END-IF
           END-PERFORM
           CLOSE IN-FILE
           CLOSE OUT-FILE
           STOP RUN.
