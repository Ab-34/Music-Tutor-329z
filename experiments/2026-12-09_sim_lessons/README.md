# Simulated lessons (2026-12-09): a negative result

Seven systems on the feedback-responsive simulated learner (`eval/sim/learner.py`), 3 levels × 3 seeds, up to
4 sessions × 8 attempts. `report.md` and `metrics.csv` are copied from `runs/sim/report/midi_seeds0-2/`. The
full-memory agent did not beat fixed rules, and we stopped trusting the simulator for learning-outcome claims:
the ranking changed with the model, and a one-call open-loop plan beat every adaptive tutor.
