import asyncio

from app.modules.proxies.checker import CheckResult, CheckRun, run_checks


def test_run_respects_the_concurrency_limit_and_counts_results() -> None:
    saved: dict[int, bool] = {}

    async def fake_check(url: str) -> CheckResult:
        await asyncio.sleep(0.01)
        return CheckResult(ok=url.endswith("ok"))

    async def save(proxy_id: int, result: CheckResult) -> None:
        saved[proxy_id] = result.ok

    items = [(i, f"http://p{i}/{'ok' if i % 3 else 'bad'}") for i in range(30)]
    run = CheckRun(total=len(items))

    asyncio.run(run_checks(run, items, check_one=fake_check, save=save, concurrency=4))

    assert run.finished and run.done == 30
    assert run.max_running <= 4
    assert (run.ok, run.failed) == (20, 10)
    assert len(saved) == 30


def test_a_failing_save_still_finishes_the_run() -> None:
    async def fake_check(url: str) -> CheckResult:
        return CheckResult(ok=True)

    async def save(proxy_id: int, result: CheckResult) -> None:
        raise RuntimeError("database is gone")

    run = CheckRun(total=2)

    asyncio.run(
        run_checks(run, [(1, "a"), (2, "b")], check_one=fake_check, save=save, concurrency=2)
    )

    assert run.finished and run.done == 2 and run.failed == 2
