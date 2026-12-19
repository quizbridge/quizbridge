# Contributing to quizbridge

Thanks for helping! Bug reports, real-world files that break quizbridge, and pull requests are all welcome.

## Set up

```bash
git clone https://github.com/quizbridge/quizbridge
cd quizbridge
pip install -e ".[test]"
pytest -q
```

## Pull requests

- One topic per pull request, on its own branch.
- Add a test that fails without your change; keep `pytest -q` green.
- Update `docs/PROGRESS.md` (what changed, known gaps) and `CHANGELOG.md` under *Unreleased*.
- Example questions must be written for this project; never add question banks you do not have the rights to share.

Coding agents: see [AGENTS.md](AGENTS.md).

## Reporting bugs

Open an issue with the command you ran, what you expected, what happened, and — if you can share it — a minimal input file. Remove personal data first.
