# Reusable prompt templates

## Start of a phase or milestone
```
Read CLAUDE.md and docs/plan/<latest approved doc>.
We are on <Phase N / milestone Mx: name>. Goal: <one sentence>.
Out of scope: <list>.
Start in plan mode. Show the plan and the files you will touch, wait for my OK,
then work on branch <mx-topic>. Commit in small steps; do not push.
Done when: <checks, e.g. tests pass, doc written>.
End with done / decided / open, then stop.
```

## Resume after a break or /clear
```
Read CLAUDE.md, docs/plan/<current doc>, and `git log --oneline -15` on this branch.
Summarise where we are in five lines, then continue with <next step>.
```

## Review before merging a milestone
```
Review branch <mx-topic> against docs/plan/phase-2-requirements.md and the milestone's
definition of done. Run the tests and scripts/check_clean.py. List gaps, risky code and
anything that broke a fixed decision in CLAUDE.md. Change nothing.
```
