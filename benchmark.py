"""Offline Playwright benchmark for a staged appointment-app edit."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, Route, sync_playwright


ROOT = Path(__file__).resolve().parent
FIXTURE_DIR = ROOT / "fixture"
CONTRACT_PATH = FIXTURE_DIR / "contract.json"
EVIDENCE_DIR = ROOT / "evidence"
BASE_URL = "http://app.test"
PINNED_CONTRACT_SHA256 = "d182af5cb32a903e35e81712fe4645ef9891b193dfc272a733ff3a18fd18d3c6"
STAGES = {"v0", "v1", "v2"}
EXPECTED_TYPES = {
    "v0.a_visible": bool, "v0.b_visible": bool, "v0.count": int,
    "v0.future_actions_hidden": bool,
    "v1.a_rescheduled": bool, "v1.b_preserved": bool, "v1.count": int,
    "v1.cancel_hidden": bool,
    "v2.cancel_message": str, "v2.a_absent_after_reload": bool,
    "v2.cancel_available": bool,
    "v2.b_preserved_after_reload": bool, "v2.old_booking_still_functions": bool,
}
EXECUTING_CHECK_IDS = {
    "v0.a_visible", "v0.b_visible", "v0.count", "v1.a_rescheduled", "v1.b_preserved",
    "v0.future_actions_hidden", "v1.count", "v1.cancel_hidden", "v2.cancel_message",
    "v2.cancel_available", "v2.a_absent_after_reload", "v2.b_preserved_after_reload",
    "v2.old_booking_still_functions",
}


class ContractError(Exception):
    """The frozen evaluator contract is invalid."""


def contract_digest(contract: Any) -> str:
    try:
        canonical = json.dumps(
            contract, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
    except (TypeError, UnicodeError, ValueError) as exc:
        raise ContractError("contract cannot be canonicalized") from exc
    return hashlib.sha256(canonical).hexdigest()


def verify_contract_integrity(contract: Any) -> None:
    if contract_digest(contract) != PINNED_CONTRACT_SHA256:
        raise ContractError("contract integrity mismatch")


def load_contract(path: Path = CONTRACT_PATH) -> dict[str, Any]:
    try:
        contract = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ContractError("contract unreadable") from exc
    verify_contract_integrity(contract)
    validate_contract(contract)
    return contract


def validate_contract(contract: Any) -> None:
    if not isinstance(contract, dict):
        raise ContractError("contract must be an object")
    if contract.get("contract_version") != 1:
        raise ContractError("unsupported contract version")
    if contract.get("app_origin") != BASE_URL:
        raise ContractError("contract origin mismatch")
    if not isinstance(contract.get("selectors"), dict):
        raise ContractError("selectors missing")
    required_selectors = {"name_input", "time_input", "book_button", "appointment", "message"}
    if set(contract["selectors"]) != required_selectors or any(
        not isinstance(value, str) or not value for value in contract["selectors"].values()
    ):
        raise ContractError("selectors malformed")
    scenarios = contract.get("scenarios")
    if not isinstance(scenarios, list) or any(
        not isinstance(scenario, dict)
        or not isinstance(scenario.get("id"), str)
        or not isinstance(scenario.get("stage"), str)
        or not isinstance(scenario.get("actions"), list)
        or not scenario["actions"]
        or any(not isinstance(action, str) for action in scenario["actions"])
        for scenario in scenarios
    ):
        raise ContractError("scenarios malformed")
    if len({scenario["id"] for scenario in scenarios}) != len(scenarios):
        raise ContractError("scenario ids must be unique")
    checks = contract.get("checks")
    if not isinstance(checks, list) or not checks:
        raise ContractError("checks missing")
    required_check_keys = {"id", "category", "severity", "required", "expected"}
    if any(
        not isinstance(check, dict)
        or set(check) != required_check_keys
        or not isinstance(check["id"], str)
        or not isinstance(check["category"], str)
        or not isinstance(check["severity"], str)
        or not isinstance(check["required"], bool)
        for check in checks
    ):
        raise ContractError("checks malformed")
    check_ids = [check["id"] for check in checks]
    if len(check_ids) != len(set(check_ids)) or any(not check_id for check_id in check_ids):
        raise ContractError("check ids must be unique")
    if set(check_ids) != EXECUTING_CHECK_IDS:
        raise ContractError("executing check set mismatch")
    for check in checks:
        expected_type = EXPECTED_TYPES[check["id"]]
        if type(check["expected"]) is not expected_type:
            raise ContractError("check expected has invalid type")
    scenario_stages = {scenario["stage"] for scenario in scenarios}
    if scenario_stages != STAGES:
        raise ContractError("scenarios must cover v0, v1 and v2")


def check_record(contract: dict[str, Any], check_id: str, actual: Any) -> dict[str, Any]:
    definition = next(check for check in contract["checks"] if check["id"] == check_id)
    return {
        "id": check_id,
        "category": definition["category"],
        "severity": definition["severity"],
        "required": definition["required"],
        "expected": definition["expected"],
        "actual": actual,
        "passed": actual == definition["expected"],
    }


def _candidate_assets(variant: str, candidate_dir: Path) -> dict[str, str]:
    if variant not in {"good", "regression"}:
        raise ContractError("unknown candidate variant")
    try:
        return {
            "index.html": (candidate_dir / "index.html").read_text(encoding="utf-8"),
            "core.js": (candidate_dir / "core.js").read_text(encoding="utf-8"),
            "variant.js": (candidate_dir / f"variant-{variant}.js").read_text(encoding="utf-8"),
        }
    except OSError as exc:
        raise ContractError("candidate assets unreadable") from exc


def _route_handler(assets: dict[str, str]) -> Callable[[Route], None]:
    def handle(route: Route) -> None:
        request_url = urlparse(route.request.url)
        if request_url.scheme != "http" or request_url.netloc != "app.test":
            route.abort()
            return
        path = request_url.path
        if path == "/" or path.lstrip("/") in STAGES:
            route.fulfill(status=200, content_type="text/html", body=assets["index.html"])
        elif path == "/core.js":
            route.fulfill(status=200, content_type="application/javascript", body=assets["core.js"])
        elif path == "/variant.js":
            route.fulfill(status=200, content_type="application/javascript", body=assets["variant.js"])
        else:
            route.abort()

    return handle


def _book(page: Page, selectors: dict[str, str], name: str, time: str) -> None:
    page.locator(selectors["name_input"]).fill(name)
    page.locator(selectors["time_input"]).fill(time)
    page.locator(selectors["book_button"]).click()


def _appointment(page: Page, name: str, time: str):
    rows = page.locator("[data-appointment-id]")
    expected_label = f"{name} — {time}"
    matching_rows = [
        index for index in range(rows.count())
        if rows.nth(index).locator("[data-testid='appointment-label']").inner_text() == expected_label
    ]
    if len(matching_rows) != 1:
        raise ContractError("appointment row is not unique")
    return rows.nth(matching_rows[0])


def _label_count(page: Page, text: str) -> int:
    return sum(label == text for label in page.locator("[data-testid='appointment-label']").all_inner_texts())


def _name_count(page: Page, name: str) -> int:
    return sum(label.startswith(f"{name} — ") for label in page.locator("[data-testid='appointment-label']").all_inner_texts())


def _run_steps(page: Page, contract: dict[str, Any]) -> list[dict[str, Any]]:
    selectors = contract["selectors"]
    if selectors["appointment"] != "[data-appointment-id]":
        raise ContractError("unsupported appointment selector")

    page.goto(f"{BASE_URL}/v0", wait_until="domcontentloaded")
    _book(page, selectors, "Appointment A", "09:00")
    _book(page, selectors, "Appointment B", "10:00")
    checks = [
        check_record(contract, "v0.a_visible", _label_count(page, "Appointment A — 09:00") == 1),
        check_record(contract, "v0.b_visible", _label_count(page, "Appointment B — 10:00") == 1),
        check_record(contract, "v0.count", page.locator(selectors["appointment"]).count()),
        check_record(
            contract, "v0.future_actions_hidden",
            page.locator("[data-action='reschedule'], [data-action='cancel']").count() == 0,
        ),
    ]

    page.goto(f"{BASE_URL}/v1", wait_until="domcontentloaded")
    appointment_a = _appointment(page, "Appointment A", "09:00")
    appointment_a.locator("input").fill("11:00")
    appointment_a.locator("[data-action='reschedule']").click()
    checks.extend([
        check_record(contract, "v1.a_rescheduled", _label_count(page, "Appointment A — 11:00") == 1),
        check_record(contract, "v1.b_preserved", _label_count(page, "Appointment B — 10:00") == 1),
        check_record(contract, "v1.count", page.locator(selectors["appointment"]).count()),
        check_record(contract, "v1.cancel_hidden", page.locator("[data-action='cancel']").count() == 0),
    ])

    page.goto(f"{BASE_URL}/v2", wait_until="domcontentloaded")
    checks.append(check_record(contract, "v2.cancel_available", page.locator("[data-action='cancel']").count() == 2))
    _appointment(page, "Appointment A", "11:00").locator("[data-action='cancel']").click()
    checks.append(check_record(contract, "v2.cancel_message", page.locator(selectors["message"]).inner_text()))
    page.reload(wait_until="domcontentloaded")
    checks.extend([
        check_record(contract, "v2.a_absent_after_reload", _name_count(page, "Appointment A") == 0),
        check_record(contract, "v2.b_preserved_after_reload", _label_count(page, "Appointment B — 10:00") == 1),
    ])
    _book(page, selectors, "Appointment C", "12:00")
    checks.append(check_record(contract, "v2.old_booking_still_functions", _label_count(page, "Appointment C — 12:00") == 1))
    return checks


def _investigate(variant: str, error_type: str) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "variant": variant,
        "verdict": "INVESTIGATE",
        "error": {"type": error_type, "category": "evaluator_or_browser"},
        "checks": [],
    }


def run_stream(
    variant: str,
    *,
    contract: dict[str, Any] | None = None,
    evidence_dir: Path | None = None,
    browser_executable: str | None = None,
    candidate_dir: Path = FIXTURE_DIR / "candidate",
) -> dict[str, Any]:
    try:
        frozen_contract = load_contract() if contract is None else contract
        verify_contract_integrity(frozen_contract)
        validate_contract(frozen_contract)
        assets = _candidate_assets(variant, candidate_dir)
    except ContractError:
        result = _investigate(variant, "contract_error")
        if evidence_dir is not None:
            _write_evidence(evidence_dir, variant, result)
        return result

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True, executable_path=browser_executable)
            context = browser.new_context()
            page = context.new_page()
            page.route("**/*", _route_handler(assets))
            checks = _run_steps(page, frozen_contract)
            context.close()
            browser.close()
    except (PlaywrightError, ContractError, OSError):
        result = _investigate(variant, "browser_or_contract_error")
        if evidence_dir is not None:
            _write_evidence(evidence_dir, variant, result)
        return result

    required = [check for check in checks if check["required"]]
    passed = sum(check["passed"] for check in required)
    verdict = "SHIP" if passed == len(required) else "HOLD"
    result = {
        "schema_version": 1,
        "variant": variant,
        "verdict": verdict,
        "required_checks": len(required),
        "passed_required_checks": passed,
        "checks": checks,
    }
    if evidence_dir is not None:
        _write_evidence(evidence_dir, variant, result)
    return result


def _write_evidence(evidence_dir: Path, variant: str, result: dict[str, Any]) -> None:
    evidence_dir.mkdir(parents=True, exist_ok=True)
    (evidence_dir / f"{variant}.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", choices=("good", "regression", "both"), default="both")
    parser.add_argument("--output-dir", type=Path, help="write deterministic evidence JSON files here")
    parser.add_argument("--candidate-dir", type=Path, default=FIXTURE_DIR / "candidate")
    args = parser.parse_args(argv)
    variants = ("good", "regression") if args.variant == "both" else (args.variant,)
    results = [run_stream(variant, evidence_dir=args.output_dir, candidate_dir=args.candidate_dir) for variant in variants]
    for result in results:
        if result["verdict"] == "INVESTIGATE":
            summary = result["error"]["type"]
        else:
            summary = f"{result['passed_required_checks']}/{result['required_checks']} required checks"
        print(f"{result['variant']}: {result['verdict']} ({summary})")
    if args.variant == "both":
        good, regression = results
        if good["verdict"] == "INVESTIGATE" or regression["verdict"] == "INVESTIGATE":
            print("benchmark: INVESTIGATE (control execution failed)")
            return 2
        if good["verdict"] != "SHIP" or regression["verdict"] != "HOLD":
            print("benchmark: HOLD (unexpected control result)")
            return 1
        print("benchmark: SHIP (good candidate ships; planted regression is held)")
        return 0
    return 0 if results[0]["verdict"] == "SHIP" else 2 if results[0]["verdict"] == "INVESTIGATE" else 1


if __name__ == "__main__":
    sys.exit(main())
