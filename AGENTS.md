# Agent instructions

protein-pipeline: open-source toolkit that checks protein structure identity and geometry.

## Start
- Read `README.md`, then `docs/methods.md`.
- Command-line entry point: `src/protein_pipeline/cli.py`.

## Commands
- Install: `python -m pip install -e . pytest`
- Test: `python -m pytest -q`
- Demo, offline: `python examples/synthetic/run_demo.py`

## Things you would not guess
- This repository is public. Everything in a branch, commit or pull request can be read by anyone.
- It checks structures. It does not generate proteins or show that anything binds.
- The NVIDIA adapter is off by default and the tests never call it. Keep it that way.

## Limits
- Never add confidential structures, unpublished sequences, provider responses, credentials or personal data.
- Work on a branch and open a draft pull request. Do not merge.
- Ask before anything that costs money, deploys, or sends a message.
