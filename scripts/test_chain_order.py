#!/usr/bin/env python3
"""
Chain-order tests (Nov 2026).

Meta first (Muse Ember 1.1, then Muse Spark 1.3 as the Meta fallback;
user direction, 29 Dec 2026), DeepSeek Flash via MiniMax third, direct
DeepSeek V4 Pro fourth, Kimi last (18 Dec 2026): plan-covered/working
models first; direct DeepSeek (402 until topped up) and Kimi
(suspended) are last-resort only. Order only changes which model's
success is found first, never whether a category is accepted.

18 Dec 2026: the MiniMax slot (minimax_m3 api branch) now runs
DeepSeek-Flash on MiniMax's endpoint instead of MiniMax-M3, which
timed out and failed validation that day. DeepSeek-Flash beat
MiniMax-M4 (reasoning_effort low) on real Connections + Harf prompts.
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
    test("chain order is meta, meta, minimax_m3, deepseek, kimi",
         apis == ["meta", "meta", "minimax_m3", "deepseek", "kimi"], str(apis))
    test("chain model ids in order",
         ids == ["muse-ember-1.1", "muse-spark-1.3", "DeepSeek-Flash",
                 "deepseek-v4-pro", "kimi-k3"], str(ids))
    test("chain still has all four providers",
         set(apis) == {"kimi", "deepseek", "minimax_m3", "meta"})
    test("Muse Ember 1.1 (Meta) is first",
         apis[0] == "meta" and ids[0] == "muse-ember-1.1"
         and gen.MODEL_CHAIN[0]["label"] == "Muse Ember 1.1")
    test("standard Muse Spark 1.3 is second (Meta fallback)",
         apis[1] == "meta" and ids[1] == "muse-spark-1.3"
         and gen.MODEL_CHAIN[1]["label"] == "Muse Spark 1.3")
    test("DeepSeek Flash via MiniMax is third (plan-covered)",
         apis[2] == "minimax_m3" and ids[2] == "DeepSeek-Flash"
         and gen.MODEL_CHAIN[2]["label"] == "DeepSeek Flash via MiniMax")
    test("direct DeepSeek is fourth (last resort, 402 until topped up)",
         apis[3] == "deepseek")
    test("Kimi is last (last resort, suspended)",
         apis[-1] == "kimi")
    print(f"\n{PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
