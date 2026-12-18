#!/usr/bin/env python3
"""
Provider fail-fast tests (Dec 2026).

On 18 Dec 2026 Kimi's suspension came back as HTTP 429
exceeded_current_quota_error, was waited out like a rate limit, and was
retried on every category cycle; the run stalled for 3h16m. A provider
that cannot recover within a run (401/402/404, or a quota/suspension
429) must be dropped after one response with no waiting, and stay
dropped across cycles. Genuine rate limits and transport trouble keep
their backoff and their fresh chance each cycle. HTTP and sleep are
stubbed throughout; no real key is used.
"""
import contextlib
import io
import json
import os
import sys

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


class FakeResp:
    def __init__(self, status_code, body, headers=None):
        self.status_code = status_code
        self.text = body if isinstance(body, str) else json.dumps(body)
        self.headers = headers or {}

    def json(self):
        return json.loads(self.text)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise gen.requests.exceptions.HTTPError(f"HTTP {self.status_code}")


def err(status, message, etype=None, headers=None, code=None):
    return FakeResp(status, {"error": {"message": message, "type": etype, "code": code}}, headers)


# Kimi's body from the 18 Dec 2026 run log, with made-up account ids.
KIMI_SUSPENDED = err(
    429, "Your account org-test123 <ak-test456> is suspended due to insufficient "
         "balance, please recharge your account or check your plan and billing details",
    "exceeded_current_quota_error")
PLAIN_429 = err(429, "Rate limit reached, please try again later", "rate_limit_reached_error")
OK = FakeResp(200, {"choices": [{"message": {"content": '{"ok": true}'}}], "usage": {}})
CFG = {"id": "kimi-k3", "api": "kimi", "label": "Kimi K3"}


class Env:
    """Stub HTTP and sleep. The last response repeats once the list runs out."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.posts = 0
        self.sleeps = []
        self.log = io.StringIO()

    def _post(self, *a, **k):
        self.posts += 1
        r = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        if isinstance(r, Exception):
            raise r
        return r

    def __enter__(self):
        self.saved = (gen.requests.post, gen.time.sleep, gen.KIMI_API_KEY)
        gen.requests.post = self._post
        gen.time.sleep = self.sleeps.append
        gen.KIMI_API_KEY = "test-key"
        gen._PROVIDER_FAILURES.clear()
        gen._DEAD_PROVIDERS.clear()
        self.redirect = contextlib.redirect_stdout(self.log)
        self.redirect.__enter__()
        return self

    def __exit__(self, *exc):
        self.redirect.__exit__(*exc)
        gen.requests.post, gen.time.sleep, gen.KIMI_API_KEY = self.saved
        gen._PROVIDER_FAILURES.clear()
        gen._DEAD_PROVIDERS.clear()


def test_classification():
    fatal = [
        ("Kimi suspension", KIMI_SUSPENDED),
        ("OpenAI insufficient_quota", err(429, "You exceeded your current quota", "insufficient_quota")),
        ("insufficient_quota as code", err(429, "Quota", "error", code="insufficient_quota")),
        ("insufficient balance wording", err(429, "insufficient balance (1008)", "rate_limit_error")),
        ("non-JSON suspension body", FakeResp(429, "Account has been suspended")),
        ("401", err(401, "bad key")),
        ("402", err(402, "Insufficient Balance")),
        ("404", err(404, "model_not_found")),
    ]
    for name, resp in fatal:
        test(f"fatal: {name}", gen._fatal_provider_reason(resp) is not None)
    transient = [
        ("plain rate limit", PLAIN_429),
        ("requests-per-minute quota", err(429, "Quota exceeded for requests per minute", "rate_limit_error")),
        ("overloaded", err(429, "The engine is currently overloaded", "engine_overloaded_error")),
        ("empty 429 body", FakeResp(429, "")),
        ("error is a string", FakeResp(429, {"error": "slow down"})),
        ("400", err(400, "insufficient balance")),
        ("500", err(500, "insufficient balance")),
        ("200", OK),
    ]
    for name, resp in transient:
        test(f"not fatal: {name}", gen._fatal_provider_reason(resp) is None)


def test_fatal_calls():
    for name, resp in [("quota 429", KIMI_SUSPENDED), ("401", err(401, "bad key")),
                       ("402", err(402, "Insufficient Balance")), ("404", err(404, "gone"))]:
        with Env([resp]) as env:
            first = gen.call_model("hi", CFG)
            gen._reset_transient_provider_failures()
            second = gen.call_model("hi", CFG)
        test(f"{name}: one request, no waiting, dead across cycles",
             (first, second, env.posts, env.sleeps) == ("SKIP", "SKIP", 1, []),
             repr((first, second, env.posts, env.sleeps)))
        if resp is KIMI_SUSPENDED:
            test("account and key ids are masked in the log",
                 "test123" not in env.log.getvalue() and "test456" not in env.log.getvalue())

    with Env([PLAIN_429, KIMI_SUSPENDED]) as env:
        out = gen.call_model("hi", CFG)
    test("429 that turns into a suspension mid-backoff stops waiting",
         (out, env.posts, env.sleeps) == ("SKIP", 2, [30]), repr((out, env.posts, env.sleeps)))


def test_transient_calls():
    with Env([PLAIN_429]) as env:
        out = gen.call_model("hi", CFG)
        dead = dict(gen._DEAD_PROVIDERS)
    test("plain 429 keeps the 30/60/120s backoff and is not dead",
         (out, env.posts, env.sleeps, dead) == ("RATE_LIMITED", 4, [30, 60, 120], {}),
         repr((out, env.posts, env.sleeps, dead)))

    with Env([err(429, "slow down", "rate_limit_error", {"Retry-After": "7"}), OK]) as env:
        out = gen.call_model("hi", CFG)
    test("plain 429 honours Retry-After and recovers",
         (out, env.sleeps) == ('{"ok": true}', [7]), repr((out, env.sleeps)))

    with Env([gen.requests.exceptions.ConnectionError("down")]) as env:
        gen.call_model("hi", CFG)
        gen.call_model("hi", CFG)
        sidelined = gen._provider_is_unhealthy(CFG["label"])
        gen._reset_transient_provider_failures()
        revived = not gen._provider_is_unhealthy(CFG["label"])
    test("transport failures sideline a provider until the next cycle",
         sidelined and revived, repr((sidelined, revived)))


def test_callers():
    """The category loop's own cycle reset must not revive a dead provider."""
    names = ("MODEL_CHAIN", "build_single_category_prompt", "_write_bug_report")
    saved = {n: getattr(gen, n) for n in names}
    saved_cfg = gen.GAME_CONFIGS
    try:
        gen.MODEL_CHAIN = [CFG]
        gen.build_single_category_prompt = lambda *a, **k: "hi"
        gen._write_bug_report = lambda *a, **k: None
        with Env([KIMI_SUSPENDED]) as env:
            out = gen._generate_single_category(0, [], {}, "2026-12-18")
        cooldowns = [gen._SECOND_PASS_COOLDOWN_S] * (gen._MAX_CATEGORY_PASSES - 1)
        test("category loop: one request over all cycles",
             (out, env.posts, env.sleeps) == (None, 1, cooldowns),
             repr((out, env.posts, env.sleeps)))

        gen.GAME_CONFIGS = {"g": {"label": "G", "build_prompt": lambda *a: "hi"}}
        with Env([err(402, "Insufficient Balance")]) as env:
            gen.generate_game("g", {}, "2026-12-18")
            gen.generate_game("g", {}, "2026-12-18")
        test("game loop: one request over two games, no waiting",
             (env.posts, env.sleeps) == (1, []), repr((env.posts, env.sleeps)))
    finally:
        for n, v in saved.items():
            setattr(gen, n, v)
        gen.GAME_CONFIGS = saved_cfg


def test_workflow_timeout():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                        ".github", "workflows", "generate-daily-puzzle.yml")
    with open(path, encoding="utf-8") as fh:
        test("workflow job has a 90-minute timeout", "\n    timeout-minutes: 90\n" in fh.read())


def main():
    test_classification()
    test_fatal_calls()
    test_transient_calls()
    test_callers()
    test_workflow_timeout()
    print(f"\n{PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
