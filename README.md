# Network Cutover Lab

[![Tests](https://github.com/iamsamrz/network-cutover-lab/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/iamsamrz/network-cutover-lab/actions/workflows/tests.yml)
[![Latest release](https://img.shields.io/github/v/release/iamsamrz/network-cutover-lab)](https://github.com/iamsamrz/network-cutover-lab/releases/latest)
[![MIT license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue)](#one-command-two-site-replay)

Run a fictional two-site network migration across the released cutover tools. The lab checks the scenario outcomes and saves a Markdown walkthrough alongside the JSON reports.

## One-command two-site replay

Use Python 3.9 or later and Git. From the repository root, run:

```sh
python3 lab.py
```

On the first run the lab downloads the v1.0.0 tool checkouts into `.tools/` and verifies each against [the commit lock](tools.lock.json). Subsequent runs reuse clean checkouts. Use `--offline` to require existing checkouts or `--tools-dir` to point at a directory containing pinned checkouts. For another run, use `--output` with a new directory name.

## Run the lab with Docker

From a writable directory without an existing `reports/` directory, run:

```sh
docker run --rm --pull=always --network none \
  --user "$(id -u):$(id -g)" --volume "$PWD:/output" \
  ghcr.io/iamsamrz/network-cutover-lab:latest
```

Download the reports from the verified replay without signing in: [AMD64 reports ZIP](https://www.samzemeer.com/reports/docker-replay/public-replay-amd64.zip) · [ARM64 reports ZIP](https://www.samzemeer.com/reports/docker-replay/public-replay-arm64.zip).

The image bundles Python and the pinned cutover tools. Docker selects the native Linux image for AMD64 or ARM64, including ARM64 on Apple silicon with Docker Desktop. The replay itself runs offline and writes the Markdown walkthrough, JSON decisions, and evidence verification records to `reports/` in the mounted directory. Pass `--output another-directory` after the image name to keep an existing run.

Actions verifies each architecture on a native runner and compares the exported reports byte for byte before publishing. See the [container package](https://github.com/users/iamsamrz/packages/container/package/network-cutover-lab) and the [Container replay workflow](https://github.com/iamsamrz/network-cutover-lab/actions/workflows/container.yml).

## Scenarios

| Scenario | Expected result |
| --- | --- |
| Rollback to closeout | PROCEED → HOLD → ROLL BACK, three verified evidence records, a pending Site B handoff, and READY TO CLOSE after fresh recovery evidence |
| Parallel validation | Approved retry and START, a five-minute rollback shortfall after a delay, then an exact fit with parallel validation. The option that skips a required check is ineligible. |

In the fictional retry, continuing as planned finishes at 11:50 p.m. local time. Parallel validation meets the 11:45 p.m. rollback cutoff exactly. The walkthrough and JSON reports use UTC.

## Reports

Open `reports/walkthrough.md` to follow both scenarios. In `reports/rollback-to-closeout/`, `decisions.json` lists PROCEED, HOLD, and ROLL BACK in order, and `evidence.json` contains the corresponding verifier results and input hashes in the same order. `reports/summary.json` records the outcomes and pinned tool commits. The two scenario directories contain the JSON timeline, recovery and closeout reports, verified approval, start decision, progress forecast, and recovery options.

GitHub Actions tests the lab on Python 3.9 and 3.14, runs both scenarios, and enforces 95% combined line and branch coverage. The replay uploads the **cutover-lab-reports** artifact and a separate coverage report. Download it from a completed [Tests workflow run](https://github.com/iamsamrz/network-cutover-lab/actions/workflows/tests.yml). See the [changelog](CHANGELOG.md) and [contribution guide](CONTRIBUTING.md).
