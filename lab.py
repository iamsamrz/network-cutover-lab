"""Run two fictional network cutover scenarios using pinned released tools."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parent
COMPLETED = "2026-12-19T22:38:00-05:00"


def command(args, expected=0, timeout=30):
    result = subprocess.run(args, capture_output=True, timeout=timeout)
    if result.returncode != expected:
        error = result.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(f"{args[0]} exited {result.returncode}, expected {expected}. {error}")
    return result.stdout


def checkout(root, repo, commit, offline):
    path = root / repo
    if not path.exists():
        if offline:
            raise ValueError(f"missing pinned checkout: {path}")
        with tempfile.TemporaryDirectory(dir=root, prefix=".checkout-") as temp:
            clone = Path(temp) / "repo"
            command(["git", "clone", "--quiet", "--depth", "1", "--branch", "v1.0.0",
                     f"https://github.com/iamsamrz/{repo}.git", str(clone)], timeout=120)
            verify_checkout(clone, commit)
            clone.rename(path)
    verify_checkout(path, commit)
    return path


def verify_checkout(path, commit):
    head = command(["git", "-C", str(path), "rev-parse", "HEAD"]).decode().strip()
    if head != commit or command(["git", "-C", str(path), "status", "--porcelain", "--untracked-files=no"]):
        raise ValueError(f"expected clean pinned commit {commit} in {path}")


def prepare_tools(directory, offline):
    lock = json.loads((ROOT / "tools.lock.json").read_text(encoding="utf-8"))
    directory.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = {name: pool.submit(checkout, directory, name, sha, offline)
                   for name, sha in lock.items()}
        return {name: future.result() for name, future in futures.items()}, lock


def run_tool(script, output, *args, expected=0):
    try:
        raw = command([sys.executable, "-I", str(script), *map(str, args)], expected)
        report = json.loads(raw)
    except (ValueError, subprocess.TimeoutExpired) as exc:
        raise ValueError(f"{script.name} did not produce {output.name}: {exc}") from exc
    output.write_bytes(raw)
    return report


def require(condition, message):
    if not condition:
        raise ValueError(message)


def rollback_scenario(tools, folder):
    folder.mkdir()
    replay = tools["network-cutover-timeline-replayer"]
    evaluator = tools["network-cutover-check-evaluator"] / "evaluator.py"
    decision = tools["network-cutover-go-no-go"] / "cutover.py"
    evidence = tools["network-cutover-evidence-verifier"] / "verifier.py"
    outcome = tools["network-cutover-rollback-outcome-checker"]
    handoff = tools["network-cutover-handoff-pack"] / "handoff.py"
    closeout = tools["network-cutover-closeout-checker"]
    timeline_path = folder / "timeline.json"
    timeline = run_tool(
        replay / "timeline.py", timeline_path,
        "--timeline", replay / "examples/timeline.json",
        "--rules", replay / "examples/rules.json",
        "--plan", replay / "examples/planner-report.json",
        "--rollback", replay / "examples/rollback-report.json",
        "--evaluator", evaluator, "--engine", decision, "--verifier", evidence,
    )
    decisions = [step["decision"]["decision"] for step in timeline["steps"]]
    require(decisions == ["proceed", "hold", "roll_back"]
            and all(step["verification"]["status"] == "verified" for step in timeline["steps"]),
            "expected three verified cutover decisions")

    for filename, section in (("decisions.json", "decision"), ("evidence.json", "verification")):
        records = [step[section] for step in timeline["steps"]]
        (folder / filename).write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")

    common = ("--timeline", timeline_path, "--baseline", outcome / "examples/baseline.json",
              "--evaluator", evaluator, "--completed-at", COMPLETED)
    pending_path = folder / "pending-recovery.json"
    pending = run_tool(outcome / "outcome.py", pending_path, *common,
                       "--observations", outcome / "examples/pending.json",
                       "--at", "2026-12-19T22:42:00-05:00", expected=3)
    handoff_path = folder / "handoff.json"
    open_items = run_tool(handoff, handoff_path, "--timeline", timeline_path,
                          "--recovery", pending_path, "--format", "json")
    recovery_path = folder / "fresh-recovery.json"
    recovered = run_tool(outcome / "outcome.py", recovery_path, *common,
                         "--observations", closeout / "examples/recovered-observations.json",
                         "--at", "2026-12-19T22:46:00-05:00")
    closeout_path = folder / "closeout.json"
    closed = run_tool(closeout / "closeout.py", closeout_path, "--handoff", handoff_path,
                      "--followup", recovery_path, "--format", "json")
    require(pending["outcome"] == "pending" and recovered["outcome"] == "recovered",
            "expected pending and then recovered evidence")
    require(closed["status"] == "ready_to_close" and not closed["open_items"]
            and [item["check"] for item in open_items["open_items"]] == ["Site B routing neighbor"]
            and [item["check"] for item in closed["resolved_items"]] == ["Site B routing neighbor"],
            "expected fresh Site B evidence to resolve the handoff and clear closeout")
    return closeout_path


def parallel_scenario(tools, folder, closeout):
    folder.mkdir()
    retry = tools["network-cutover-retry-readiness-checker"]
    diff = tools["network-cutover-retry-plan-diff"] / "plan_diff.py"
    approval_tool = tools["network-cutover-retry-approval-guard"] / "approval.py"
    progress = tools["network-cutover-progress-guard"]
    recovery = tools["network-cutover-recovery-options"]
    bundle = folder / "retry-bundle"
    bundle.mkdir()
    plan = bundle / "plan.json"
    rules = bundle / "check-rules.json"
    shutil.copyfile(retry / "examples/corrected-plan.json", plan)
    shutil.copyfile(retry / "examples/check-rules.json", rules)
    planner = bundle / "planner-report.json"
    checks = bundle / "checks.json"
    readiness = bundle / "readiness-report.json"
    rehearsal = folder / "rollback-rehearsal.json"
    run_tool(tools["network-change-window-planner"] / "planner.py", planner, plan)
    rollback = tools["network-rollback-rehearsal"]
    run_tool(rollback / "rehearsal.py", rehearsal, rollback / "examples/restored.json")
    run_tool(tools["network-cutover-check-evaluator"] / "evaluator.py", checks,
             "--rules", rules, "--observations", retry / "examples/check-observations.json",
             "--at", "2026-12-19T22:59:00-05:00")
    ready = run_tool(retry / "retry.py", readiness, "--closeout", closeout, "--plan", planner,
                     "--rollback", rehearsal, "--checks", checks, "--format", "json")
    require(ready["status"] == "ready_for_retry", "expected the corrected retry to be ready")

    record = folder / "approval-record.json"
    verdict = folder / "approval-verdict.json"
    run_tool(approval_tool, record, "record", "--bundle", bundle, "--plan-diff", diff,
             "--reviewer", "Fictional lab change lead")
    approval = run_tool(approval_tool, verdict, "check", "--bundle", bundle, "--plan-diff", diff,
                        "--approval", record, "--format", "json")
    require(approval["status"] == "approved", "expected the reviewed retry to pass approval")
    start = folder / "start.json"
    gate = run_tool(tools["network-cutover-start-gate"] / "start_gate.py", start,
                    "--planner", planner, "--approval", verdict,
                    "--start-at", "2026-12-19T23:00:00-05:00", "--format", "json")
    require(gate["status"] == "start", "expected the approved retry to start")
    forecast_path = folder / "progress.json"
    forecast = run_tool(progress / "progress_guard.py", forecast_path,
                        "--plan", plan, "--start-gate", start,
                        "--progress", progress / "examples/shortfall.json", "--format", "json", expected=1)
    require(forecast["status"] == "at_risk" and forecast["rollback_slack_seconds"] == -300,
            "expected a five-minute forecast shortfall")

    options = run_tool(recovery / "recovery_options.py", folder / "recovery-options.json",
                       "--plan", plan, "--progress", forecast_path,
                       "--options", recovery / "examples/options.json", "--format", "json")
    indexed = {option["id"]: option for option in options["options"]}
    parallel = indexed["parallel-validation"]
    skipped = indexed["skip-site-b"]
    require(parallel["status"] == "exact_fit" and parallel["rollback_slack_seconds"] == 0
            and skipped["status"] == "ineligible" and skipped["missing_checks"] == ["site-b-routing-neighbor"],
            "expected an exact fit with parallel validation and rejection of skipped checks")
    return {"progress": forecast, "recovery": options}


def walkthrough(summary):
    retry = summary["parallel_validation"]
    lines = [
        "# Network Cutover Lab walkthrough", "",
        "## Rollback to closeout", "",
        "1. Replayed **PROCEED → HOLD → ROLL BACK**. Evidence Verifier accepted all three decisions.",
        "2. Assessed recovery. Site B had only a stale reading, so the handoff kept its routing neighbor open.",
        "3. Rechecked with a fresh passing observation. Closeout resolved Site B and reported **READY TO CLOSE**.", "",
        "Reports: [timeline](rollback-to-closeout/timeline.json), "
        "[decisions](rollback-to-closeout/decisions.json), "
        "[evidence verification](rollback-to-closeout/evidence.json), "
        "[handoff](rollback-to-closeout/handoff.json), and [closeout](rollback-to-closeout/closeout.json).", "",
        "## Parallel validation", "",
        "1. Prepared and recorded approval for the corrected retry. Start Gate reported **START**.",
        f"2. Site B fell behind. The forecast finished at {retry['projected_finish']} "
        f"with a **{-retry['shortfall_seconds'] // 60}-minute shortfall**.",
        f"3. Parallel validation fit exactly by {retry['latest_rollback_start']}. "
        "The option that dropped Site B’s required check was ineligible.", "",
        "Reports: [approval](parallel-validation/approval-verdict.json), "
        "[start](parallel-validation/start.json), [progress](parallel-validation/progress.json), "
        "and [recovery options](parallel-validation/recovery-options.json).", "",
        "Timestamps above use UTC. See [summary.json](summary.json) for pinned tool commits.", "",
    ]
    return "\n".join(lines)


def run_lab(tools, lock, output):
    with tempfile.TemporaryDirectory() as temp:
        reports = Path(temp)
        closeout = rollback_scenario(tools, reports / "rollback-to-closeout")
        parallel = parallel_scenario(tools, reports / "parallel-validation", closeout)
        summary = {
            "rollback_to_closeout": {"status": "ready_to_close", "verified_decisions": 3},
            "parallel_validation": {
                "status": "exact_fit", "shortfall_seconds": parallel["progress"]["rollback_slack_seconds"],
                "projected_finish": parallel["progress"]["projected_finish"],
                "latest_rollback_start": parallel["recovery"]["latest_rollback_start"],
            },
            "tool_commits": lock,
        }
        (reports / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        (reports / "walkthrough.md").write_text(walkthrough(summary), encoding="utf-8")
        output.mkdir()
        shutil.copytree(reports, output, dirs_exist_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("reports"), help="new report directory")
    parser.add_argument("--tools-dir", type=Path, default=Path(".tools"), help="pinned tool checkouts")
    parser.add_argument("--offline", action="store_true", help="require existing pinned checkouts")
    args = parser.parse_args(argv)
    try:
        if args.output.exists():
            raise ValueError(f"output already exists: {args.output}")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        tools, lock = prepare_tools(args.tools_dir.resolve(), args.offline)
        run_lab(tools, lock, args.output)
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        print(f"Lab failed: {exc}", file=sys.stderr)
        return 2
    print(f"Verified both scenarios. Reports: {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
