# Future Event v4 Human Calibration

Human labels are not available yet. After annotation, compute:

- Ordinal metrics: weighted Cohen's kappa, Spearman correlation.
- Binary metrics: precision, recall, F1, Cohen kappa, confusion matrix.

Primary comparisons:

- Trigger: worry_potential.
- Current worry: trigger_sufficiency, personalization, overall_usable.
- Event type fit: requested/best-matching event type vs human fit.

Do not tune synthetic judge prompts again before this calibration pass.
