# Evals

One folder per skill, `evals/<skill-name>/`, with at least three scenarios and a recorded baseline from a run without the skill (docs/ARCHITECTURE.md, Skill authoring rules).

Each scenario has an input, an expected result and an assertion type that both `claude plugin eval` and Foundry evaluations support (`contains`, `json_validation`, `llm_judge`), so the same scenarios can run on Claude through the plugin and on other models through Foundry (D20). The exact file format is fixed when the first skill's evals are written.
