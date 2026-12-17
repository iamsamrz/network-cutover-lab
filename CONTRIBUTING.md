# Contributing

Use fictional data. Run the unit tests and both scenarios before opening a pull request. Use Python 3.14 to reproduce the CI coverage check.

```sh
python3 -m pip install 'coverage==7.15.4'
python3 -m coverage erase
python3 -m coverage run -m unittest discover -s tests -v
python3 -m coverage run --append lab.py --output verify-reports
python3 -m coverage report --fail-under=95
```

Both Python test jobs and the replay job are required on `main`. The replay job measures combined line and branch coverage for the lab, verifies the published reports, and requires at least 95% coverage. Use a new output directory on each run. When changing a pin, confirm both scenarios still produce the expected reports.
