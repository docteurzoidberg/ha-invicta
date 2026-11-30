# Contributing

Issues and pull requests are welcome, especially reports from other Invicta stoves fitted with a WiNET Control
module: the stove model, the module product model and firmware version (on the module's web page), and what works
or not.

## Reporting a problem

Open an [issue](../../issues/new/choose) with the versions of Home Assistant and of the integration, what you did,
what you expected and what happened, and a debug log:

```yaml
logger:
  logs:
    custom_components.invicta_winet: debug
    aiopelletstove: debug
```

## Changing the code

1. Fork the repository and branch from `master`.
2. Keep the code, comments and log messages in English.
3. Run the checks the CI runs:

   ```bash
   pip install -r requirements_test.txt
   ruff check . && ruff format --check .
   pytest tests
   ```

   and, in a separate environment, the tests inside Home Assistant:

   ```bash
   pip install -r requirements_test_ha.txt
   pytest -p no:cacheprovider tests_ha
   ```

4. Try commands against the fake module (`python -m tests.fake_winet --port 18080`), never against a stove you
   are not watching.
5. Update the READMEs (English and French) when behaviour changes, then open the pull request.

The WiNET protocol itself lives in the [aiowinet](https://github.com/docteurzoidberg/aiowinet/tree/multi-dialect)
library: changes to the protocol go there.

## License

By contributing, you agree that your contributions are licensed under the [MIT License](LICENSE).
