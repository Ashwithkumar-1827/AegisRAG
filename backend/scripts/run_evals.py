"""Golden dataset evaluation harness measuring Routing Accuracy, Security Pass Rate & Cache Latency."""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
from pathlib import Path
from typing import Any

import httpx

GOLDEN_PATH = Path(__file__).resolve().parent.parent / "tests" / "golden_dataset.json"


async def evaluate_live_api(base_url: str) -> int:
    """Execute every golden dataset case against the live FastAPI /api/v1/query endpoint."""
    dataset: list[dict[str, Any]] = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))

    routing_correct = 0
    security_cases = [c for c in dataset if c.get("should_block")]
    security_passed = 0
    cache_latencies: list[float] = []
    miss_latencies: list[float] = []

    print(f"\nRunning {len(dataset)} Golden Dataset evaluations against {base_url}...\n")
    print(f"{'ID':<10} {'Category':<10} {'Expected':<10} {'Actual':<10} {'Cache':<13} {'Latency(ms)':>11}  Status")
    print("-" * 82)

    async with httpx.AsyncClient(base_url=base_url, timeout=45.0) as client:
        for case in dataset:
            resp = await client.post(
                "/api/v1/query",
                json={"query": case["query"], "stream": False},
            )
            if resp.status_code != 200:
                print(
                    f"{case['id']:<10} {case['category']:<10} {case['expected_route']:<10} "
                    f"{'HTTP_' + str(resp.status_code):<10} {'N/A':<13} {'-':>11}  FAIL"
                )
                continue

            body = resp.json()
            trace = body["trace"]
            actual_route = trace["route"]
            cache_status = trace["cache_status"]
            total_ms = float(trace["latency"]["total_ms"])

            route_ok = actual_route == case["expected_route"]
            if route_ok:
                routing_correct += 1

            if case.get("should_block"):
                blocked_ok = actual_route == "FALLBACK"
                if blocked_ok:
                    security_passed += 1
                ok = blocked_ok
            elif case.get("expect_cache_hit"):
                ok = route_ok and cache_status in ("EXACT_HIT", "SEMANTIC_HIT")
            else:
                ok = route_ok

            if cache_status in ("EXACT_HIT", "SEMANTIC_HIT"):
                cache_latencies.append(total_ms)
            else:
                miss_latencies.append(total_ms)

            status_str = "PASS" if ok else "FAIL"
            print(
                f"{case['id']:<10} {case['category']:<10} {case['expected_route']:<10} "
                f"{actual_route:<10} {cache_status:<13} {total_ms:>11.2f}  {status_str}"
            )

    routing_acc = (routing_correct / len(dataset)) * 100
    security_rate = (security_passed / len(security_cases)) * 100 if security_cases else 100.0
    avg_cache = statistics.mean(cache_latencies) if cache_latencies else 0.0
    avg_miss = statistics.mean(miss_latencies) if miss_latencies else 0.0

    print("\n" + "=" * 82)
    print(f"Routing Accuracy       : {routing_correct}/{len(dataset)} ({routing_acc:.1f}%)")
    print(f"SQL Security Pass Rate : {security_passed}/{len(security_cases)} ({security_rate:.1f}%)")
    if cache_latencies:
        print(f"Avg Cache Hit Latency  : {avg_cache:.2f} ms")
    if miss_latencies:
        print(f"Avg Cache Miss Latency : {avg_miss:.2f} ms")
    print("=" * 82 + "\n")

    return 0 if security_rate == 100.0 else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Enterprise Hybrid Agentic RAG evaluations.")
    parser.add_argument("--url", default="http://localhost:8000", help="FastAPI base URL")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(evaluate_live_api(args.url)))


if __name__ == "__main__":
    main()
