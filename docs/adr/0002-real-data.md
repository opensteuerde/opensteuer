# ADR-0002: Real tax data stays out

Accepted, December 2026.

Tax data is among the most sensitive data of a household: income, health, religion, trade union, family.

1. **Nothing real in the repository**: no names, tax numbers, IBANs, amounts or documents of real people in code, tests,
   fixtures, commits, issues, logs or screenshots. Test cases are invented (`example.org`, round amounts).
2. **Comparing with a real tax notice happens on your own computer.** `scripts/calibrate.py CASE.yaml` reads a case from
   outside the repository, refuses files inside it and prints only which nodes differ and by how much.
3. **An error that only shows in a real case** is rebuilt as an invented case and added as a test.
4. **The CI needs no secrets.**
