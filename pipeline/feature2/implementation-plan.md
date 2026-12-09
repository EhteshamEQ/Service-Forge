| Task ID / Task | Owner | Depends on | Output | Estimate | Done check |
|---|---|---|---|---|---|
| T-01 / Define part and reservation data | Developer agent | Approved ADR | Data shapes and in-memory store changes | M | Reservation records job, part, quantity, request ID, time and status |
| T-02 / Implement protected reserve and release | Developer agent | T-01 | Single check-and-mutate reserve action; idempotent release | L | Two concurrent requests for final unit yield exactly one success |
| T-03 / Expose stock and reservation actions | Developer agent | T-02 | Backend API and Angular service/UI | M | Dispatcher can view stock, reserve for a booked job, list and release |
| T-04 / Add critic and untrusted-notes guardrail | Critic agent | T-02 | Critic check and rejection behavior | M | Critic failure or bypass instruction creates no finalized reservation |
| T-05 / Test and verify acceptance criteria | Test agent | T-02, T-03, T-04 | Test plan, automated tests and captured output | L | No-stock, duplicate, double-release and concurrency cases pass |
