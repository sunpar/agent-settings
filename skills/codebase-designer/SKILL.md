---
name: codebase-designer
description: Audit codebase organization through real feature changes and refactor the strongest opportunity to concentrate behavior behind a smaller module interface.
---

# Find and implement one design improvement

Audit the repository or requested scope. Implement one evidenced improvement per invocation. For review-only requests, stop after recommending a design.

1. **Trace the cost of change.** Look in feature diffs, fixes, and reverts for a rule several callers must remember or an operation they must coordinate, and confirm it in current callers. If history is unavailable, use a concrete change scenario and label it hypothetical. Implement only against complexity observed in current callers. Rank up to three candidates by the knowledge they would localize. Cite the change, files, and symbols for each. End the audit if none has a demonstrable payoff.
2. **Design from a caller.** Show one representative call and everything its author must know, including ordering, failure behavior, and invariants. Delete a wrapper if removing it eliminates complexity; keep it if its logic would spread to callers. Try an existing owner before adding a module. Use Matt Pocock’s `codebase-design` skill when available. For a consequential interface choice, use its `DESIGN-IT-TWICE.md` guidance or compare distinct designs against the same caller and change scenario. Choose the design that hides the most relevant knowledge and concentrates the next change.
3. **Migrate one behavior.** Record a baseline for affected checks before editing. When dependencies drive seam placement, consult the design skill’s `DEEPENING.md` if available. Add an adapter only where behavior actually varies, and keep internal seams private. Preserve supported inputs, stored data, and external callers. Migrate internal callers, delete superseded paths, and update affected references together.
4. **Verify through the interface.** Exercise the behavior through the same interface callers use. Preserve existing coverage and add a focused test for any uncovered migration risk. Run the relevant project checks and search for remnants of the old pattern. Account for each remaining use.
5. **Demonstrate the payoff.** Report the caller before and after, the rule it can now forget, how the motivating change would work now, which files change together, the checks run and their results, and any remaining candidates.
