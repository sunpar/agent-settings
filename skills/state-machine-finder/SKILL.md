---
name: state-machine-finder
description: Audit an app for implicit state machines and build runnable, project-local pstack verification skills for their owning subsystems.
---

# Find and verify implicit state machines

Cover the whole repository unless the request names a narrower scope. For discovery-only requests, return the inventory. For verification, limit edits to verification artifacts and local reproductions.

1. **Trace ownership.** Enumerate apps, workers, and shared packages from entry points and runtime configuration. Follow each user action or background event through callers, persistence, and callbacks. Look for states encoded across flags, nullable fields, timers, pending requests, and multiple clients. For each machine record the entity, owner, storage, transitions, source symbols, and a plausible sequence of events that could go wrong. Include subsystems inspected where you found no machine.
2. **Specify intent.** For each property, cite a requirement, contract, test, or user-visible promise. Record observed transitions separately from intended behavior. Express the property over a sequence of events (for example, a late response for account A cannot replace the displayed result for account B). Mark ambiguous intent as a product question and proceed with supported properties.
3. **Build by subsystem.** Use pstack’s `create-formal-verification-skill` to create or extend one project-local verification skill per owner. Start with the highest-consequence machine and account for every inventoried machine. Include both sides when a property spans subsystems. Model retries, event reordering, concurrency, or restarts wherever the implementation permits them. Use pstack’s `statechart` to render the most important user flows. If a dependency is unavailable, complete independent work and identify exactly which checks or charts remain blocked.
4. **Challenge the model.** Run each generated skill. Check that its important states are reachable. Where feasible, break a transition in a disposable copy, observe the expected property fail, then rerun the clean model. Record checker commands, results, assumptions, and exploration bounds. For a counterexample, reduce the event trace, map it to implementation symbols, and try it through a local app entry point or test. Distinguish reproduced app bugs, model errors, and unresolved traces.
5. **Return a coverage table.** Link each subsystem and its machines to the verification skill, chart where applicable, rerun command, and observed result. Account for exclusions, missing evidence, and unfinished checks. A passing model check supports only the stated properties under the recorded assumptions.
