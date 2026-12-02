---
name: codebase-designer
description: Audit codebase organization through real feature changes and refactor the strongest opportunity to concentrate behavior behind a smaller module interface.
---

# Find and implement one design improvement

Audit the repository or requested scope. Implement one evidenced improvement per invocation. For review-only requests, stop after recommending a design.

1. **Trace the cost of change.** Map the main user flows and jobs from entry points to owning modules. Inspect feature diffs, fixes, and reverts for a rule several callers must remember or an operation they must coordinate. Confirm the cause in current callers. If history is unavailable, use a concrete change scenario and label it hypothetical. Ground any implementation in complexity observed in current callers. Rank up to three candidates by the knowledge they would localize. Cite the change, files, and symbols for each. End the audit if none has a demonstrable payoff.
2. **Design from a caller.** Show one representative call and spell out everything its author must know, including ordering, failure behavior, and invariants. Apply the deletion test: if removing a wrapper eliminates complexity, delete it. If its logic would spread to callers, keep that behavior together. Try relocating it to an existing owner before adding a module. Use Matt Pocock’s `codebase-design` skill when available. For a consequential interface choice, use its `DESIGN-IT-TWICE.md` guidance or compare distinct designs against the same caller and change scenario. Choose the design that hides the most relevant knowledge and concentrates the next change.
3. **Migrate one behavior.** Record a baseline for affected checks before editing. When dependencies drive seam placement, consult the design skill’s `DEEPENING.md` if available. Keep internal seams private and introduce an adapter where behavior actually varies. Preserve supported inputs, stored data, and external callers. Migrate internal callers, delete superseded paths, and update affected references together.
4. **Verify through the interface.** Exercise the behavior through the same interface callers use. Preserve existing coverage and add a focused test for any uncovered migration risk. Run the relevant project checks and search for remnants of the old pattern. Account for each remaining use.
5. **Demonstrate the payoff.** Show the caller before and after, name the rule it can now forget, and describe how the motivating change would work under the new design. Identify the files that change together now, the checks run and their results, and any remaining candidates worth revisiting.
