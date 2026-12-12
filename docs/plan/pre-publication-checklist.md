# Pre-publication checklist

Status: **completed 2026-12-12**. The repository is public; the CI follow-up (section 7) is the
`post-public` pull request.

Run this before the repository goes public (the last step of Phase 5). You run it and you flip
the switch; nothing here is automated. Every scan covers **all history on all refs**, not only
`HEAD`: once public, every reachable commit can be read.

Run from the repository root, in the dev venv, on an up-to-date clone (`git fetch --all`).
Record the date and the result of each step in the Phase 5 done list.

## 1. Authors and committers

```bash
git log --all --format='%ae%n%ce' | sort -u
```

Expected: only `…@users.noreply.github.com` addresses. Anything else needs a history rewrite
before going public. Ask first, because a rewrite changes every later commit ID.

## 2. Forbidden paths anywhere in history

```bash
git rev-list --all --objects | cut -d' ' -f2- | sort -u > /tmp/netcasso-paths.txt
grep -nE '\.skill$|\.tar$|(^|/)Bin(/|$)|(^|/)__pycache__(/|$)|\.layout\.json$' /tmp/netcasso-paths.txt
grep -oE '(assets|data)/icons/[^/]+' /tmp/netcasso-paths.txt | sed 's|.*/icons/||' | sort -u   # before and after m1
```

Expected:
- the first grep prints nothing;
- the second lists only `carbon`, `generic`, `manifest.json`, `netcasso`, `netcasso-glass`,
  `netcasso-mono`, `netcasso-neon` and `overlays`.

Any other icon folder is a vendor pack, and it must not be in any commit.

## 3. Personal-only markers in any commit

```bash
git grep -nE '^\s*<!--\s*/?personal-only\s*-->\s*$' $(git rev-list --all) -- '*.md'
```

Expected: nothing. This is the same rule as `tools/check_clean.py`, which only matches a marker
alone on its line, so prose that mentions the marker doesn't count.

## 4. Data and licence checks

```bash
python3 tools/check_data.py              # HEAD
python3 tools/check_data.py --history    # every blob reachable from any ref
python3 tools/check_clean.py
```

Expected: three `OK` lines. For a finding in history, `git log --all --find-object=<blob>` names
the commits.

## 5. Things to remove or decide

- [x] **Move `prompts/` out of the repository.** Keep `CLAUDE.md` and `.claude/settings.json`.
  `prompts/01-bootstrap.md` names your local working-copy path.
  - A delete commit removes it from `HEAD` only; the files stay readable in history.
  - Removing them from history too means a rewrite (`git filter-repo`, a new tool) and a force
    push of `main`. Decide which one you want; the rewrite needs your explicit go-ahead.
- [x] **Your name.** Decide whether it goes in the README and in `pyproject.toml` `authors`
  (added in m1). Today the repo says "The Netcasso authors" (NOTICE) and shows only the GitHub
  handle.
- [x] **Code of conduct contact.** Replace `[CONDUCT CONTACT: …]` in `CODE_OF_CONDUCT.md` with
  an address that receives mail. The noreply address doesn't.
- [x] **Branches.** Run `git ls-remote origin`: only branches you mean to publish. Delete any
  stale remote branch first.
  - 2026-12-12: the merged `m3-determinism` was deleted on origin.
- [x] **Open issues and pull requests.** Check that none quotes real data.

## 6. Repository settings (GitHub web UI)

- [x] Security → **Private vulnerability reporting: enable** (SECURITY.md relies on it).
- [x] **Dependabot**:
  - enable Dependabot alerts and security updates (UI);
  - `.github/dependabot.yml` is in the repo since m2: pip and GitHub Actions, weekly, one grouped
    pull request per ecosystem, `requirements-min.txt` excluded (the floors are pinned on
    purpose). For actions it updates both the SHA and the version comment.
- [x] Optional: protect `main` (pull requests only, CI required).
  - 2026-12-12: ruleset `main` active: a pull request with 0 approvals, required checks Linux
    3.10/3.14 and Windows 3.10/3.14, no force push, no deletion.
  - To fix: the required checks were saved as one entry, the four names joined by commas. No
    job reports that name, so the check never passes. Enter them as four separate checks:
    `Linux / Python 3.10`, `Linux / Python 3.14`, `Windows / Python 3.10`,
    `Windows / Python 3.14`.

## 7. Go public

- [x] Settings → General → Danger zone → **Change visibility → Public**. You do this.
- [x] Then, in a small PR, restore macOS on pull requests (the `TODO(public)` comment at the top
  of `.github/workflows/ci.yml`): remove the `if:` from the `windows` and `macos` jobs and
  replace the event switch in the `install` job's matrix with the plain list of three OSes, so
  all three OSes run on every push and pull request. The weekly schedule can stay. Check the
  pinned `macos-NN` label is still the newest image.
- [x] Open the "New issue" page: the three templates are offered and blank issues are off.
