"""Run the synthetic reference workflow against the local HTTP API."""
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE = "http://127.0.0.1:8000"


def request(path, payload=None):
    body = None if payload is None else json.dumps(payload).encode()
    headers = {} if body is None else {"Content-Type": "application/json"}
    with urlopen(Request(BASE + path, data=body, headers=headers), timeout=10) as response:
        return json.load(response)


def main():
    runs = [request("/api/demo", {"sample": item}) for item in ("seeded", "one_fix", "clean", "excel")]
    for name, result, expected in zip(("Seeded CSV", "One-fix CSV", "Clean CSV", "Seeded Excel"), runs, (6, 5, 0, 6)):
        summary = result["summary"]
        if summary["rows"] != 30 or summary["findings"] != expected:
            raise SystemExit(f"Unexpected result for {name}: {summary}")
        print(f"{name:12} {summary['rows']} records | {summary['findings']} findings | {summary['pass_rate']:g}% pass")
    query = urlencode({"before": runs[0]["id"], "after": runs[1]["id"]})
    comparison = request("/api/compare?" + query)
    closed = [(item["row"], item["rule_id"]) for item in comparison["closed"]]
    if closed != [(11, "date-order")] or len(comparison["persistent"]) != 5 or comparison["opened"]:
        raise SystemExit("Unexpected comparison result")
    print("Comparison   closed=1 (record 11, date-order) | persistent=5 | opened=0")


if __name__ == "__main__":
    main()
