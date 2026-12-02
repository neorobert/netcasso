## What and why

<!-- What this changes and why. Link the issue or the plan for multi-file changes. -->

## Checklist

- [ ] `python -m pytest -q` is green.
- [ ] `python scripts/check_clean.py` is OK.
- [ ] `python tools/check_data.py` is OK (any new allowlist entry has a reason).
- [ ] Golden diffs: none, or every changed golden file is listed below with the reason, and was
      regenerated with `--update-golden`, not edited by hand.
- [ ] All data is generic: placeholder names, documentation addresses, locally administered MACs.
- [ ] For a change to more than one file: the plan was agreed in an issue or draft PR.

## Golden diffs

<!-- "None", or each file and why it changed. -->
