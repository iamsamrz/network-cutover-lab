# Contributing

Use fictional data. Run the unit tests and the two scenarios before opening a pull request.

```sh
python3 -m unittest discover -s tests -v
python3 lab.py --output verify-reports
```

Use a new output directory for each run. When changing a pin, confirm both scenarios still agree with the expected reports and update the [changelog](CHANGELOG.md#unreleased) for user-facing changes.
