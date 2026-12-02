#!/usr/bin/env python3
"""
Chain-order tests (Nov 2026).

Meta contributor first ($0.20/M out, $0.10/M in), DeepSeek
second ($1.98/M out off-peak, $3.96/M peak), MiniMax M3 third
($1.20/M out, $0.30/M in), Kimi last ($15.00/M out). DeepSeek moved
ahead of M3 on 2 Dec 2026: the last three daily runs (30 Nov-2 Dec)
show M3 is 0/4 when reached, burning 43-111 min per exhaustion,
while DeepSeek is 4/4 in 5-10 min. M3 stays in the chain as
fallback (the token-plan quota is prepaid, so near-zero marginal
cost). Order only changes which model's success is found first,
never whether a category is accepted.
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generate_daily_puzzle as gen

PASS = 0
FAIL = 0


def test(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [PASS] {name}")
    else:
        FAIL += 1
        print(f"  [FAIL] {name}")
        if detail:
            print(f"    -> {detail}")


def main():
    apis = [m["api"] for m in gen.MODEL_CHAIN]
    ids = [m["id"] for m in gen.MODEL_CHAIN]
    test("chain order is meta, deepseek, minimax_m3, kimi",
         apis == ["meta", "deepseek", "minimax_m3", "kimi"], str(apis))
    test("chain model ids in order",
         ids == ["muse-spark-1.3-contributor", "deepseek-v4-pro",
                 "MiniMax-M3", "kimi-k3"], str(ids))
    test("chain still has all four providers",
         set(apis) == {"kimi", "deepseek", "minimax_m3", "meta"})
    test("Meta contributor is first (cheapest per token)",
         apis[0] == "meta" and ids[0] == "muse-spark-1.3-contributor")
    test("DeepSeek is second (4/4 in 5-10 min, 30 Nov-2 Dec runs)",
         apis[1] == "deepseek")
    test("M3 is third (0/4 when reached, 43-111 min per exhaustion)",
         apis[2] == "minimax_m3")
    test("Kimi is last (most expensive output by far)",
         apis[-1] == "kimi")
    print(f"\n{PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
