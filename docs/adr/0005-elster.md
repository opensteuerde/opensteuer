# ADR-0005: Filing: a guide first, ERiC only as a separate service

Accepted, December 2026. Point 1 is built, the others are not.

1. **Guide first.** The program shows every line of every form for typing or copying into Mein ELSTER, or prints it for
   paper. This needs no manufacturer ID and works for everybody.
2. **ERiC**, the library of the tax administration, runs in a process of its own once a manufacturer ID exists. It checks
   data before it ever sends any. ERiC is never part of this repository; whoever runs it accepts its licence themselves.
3. **Only a person files**, after seeing the values and confirming them. Neither the program nor a language model sends
   anything on its own.
4. **There is no ERiC for iOS and Android.** The phone app therefore stays with the guide.
