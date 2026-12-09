"""Token/cost estimate for one ServiceForge dispatch (Session B4). ~4 chars/token is a planning heuristic, not billing.
Run: python pipeline/feature2/token_cost_estimate.py   (exact figures; asserts the ceiling outcomes the design relies on)"""
CPT = 4                                  # characters per token
SYSTEM, PROMPT = 232, 1172               # server instructions, prep-job-dispatch prompt (measured after the B4 build)
TOOLS = 4598                             # 3 tool schemas+descriptions incl. jobNotes/notesScreened (measured after the B4 build)
OUTPUT_SCHEMAS = 1498                    # outputSchema JSON inside TOOLS (measured after the B4 build)
USER, NOTES = 200, 500                   # dispatcher question; job notes at the 500-char cap (pinned verbatim, never summarised)
RESULTS = [2048, 495, 220, 91, 182, 0]   # per-step result: brief (cap), 3x availability, catalog, stock, reservation, final answer
SUMMARY = 150                            # summary size (tokens); the model writes it in its step-2 output, after reading results 1-2
OUT = [150, 150, 150, 150, 150 + NOTES // CPT, 150]   # output tokens per step; step 5 also forwards the notes in jobNotes
OUT_SUMMARIZED = OUT[:1] + [OUT[1] + SUMMARY] + OUT[2:]   # summarised design pays the summary as extra step-2 output
DAILY, IN_RATE, OUT_RATE = 1000, 3e-6, 15e-6   # dispatches/day (assumption), $ per input token, $ per output token
SOFT, HARD = 12_000, 15_000              # per-dispatch cumulative input-token ceilings (guardrail 1, host-side)

def naive(tools=TOOLS):                  # full history resent at every step
    history, steps = USER + NOTES, []
    for result, out in zip(RESULTS, OUT):
        history += result
        steps.append((SYSTEM + tools + PROMPT + history) / CPT)
        history += out * CPT             # the model's own output joins the history
    return steps

def summarized(tools=TOOLS):             # after step 2: ~150-token summary + the notes pinned verbatim
    steps = naive(tools)[:2]             # steps 1-2 inputs do not depend on step-2 output
    for result in RESULTS[2:]:
        steps.append((SYSTEM + tools + PROMPT + SUMMARY * CPT + NOTES + result) / CPT)
    return steps

def cost(steps, out):                    # dollars per day: input tokens + output tokens of every step
    return DAILY * (sum(steps) * IN_RATE + sum(out) * OUT_RATE)

if __name__ == "__main__":
    designs = (("naive", naive(), OUT), ("summarized", summarized(), OUT_SUMMARIZED), ("summarized+lean", summarized(TOOLS - OUTPUT_SCHEMAS), OUT_SUMMARIZED))
    for name, steps, out in designs:
        print(f"{name:16} per-step {[round(s, 2) for s in steps]} total {sum(steps):.2f} in-tokens, {sum(out)} out-tokens, ${cost(steps, out):.3f}/day")
    print(f"static prefix {(SYSTEM + TOOLS + PROMPT) / CPT:.2f} tokens/step; ceilings soft {SOFT}, hard {HARD}")
    assert sum(naive()) > HARD, "naive design should trip the hard stop"
    assert sum(summarized()) <= SOFT and sum(summarized(TOOLS - OUTPUT_SCHEMAS)) <= SOFT, "summarised designs should pass both ceilings"
    print("ceiling assertions passed: naive trips the hard stop; summarised and lean stay within soft and hard")
