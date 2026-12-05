# Spec rubric

Grade the spec (the Design brief for M, the Spec for L) against each claim before the decision gate and again before the Completion Signal. Mark each claim met or unmet. List every unmet claim, with the fix, in the message that presents the spec. Each claim is a check you can run on the file, not a matter of taste.

1. The spec has exactly one **Goal** line, and it is one sentence.
2. Every requirement or acceptance criterion is a single bullet that a test or a manual check can prove. No bullet uses "should be fast", "user-friendly" or "robust" without a number or an observable result.
3. Every requirement or acceptance criterion maps to at least one entry in **Components** or **Testing Strategy**.
4. Every path in **Components** either exists in the repository or is marked new, with one responsibility per path.
5. An L spec names, in **Error Handling**, at least one failure case per external call or user input in the requirements.
6. An L spec names, in **Testing Strategy**, the test command or framework the project already uses.
7. **Approaches** holds 2 or 3 approaches with the recommended one first and its reason. For L work a decision record for the chosen approach exists under `.workspace/shared/decisions/`. It is written after the approval, so grade this part only before the Completion Signal, not before the decision gate.
8. When a mockup was approved, **Design Artifacts** names the screens folder and the approved file, that file exists, and the **Deviations** line is present.
9. The spec has no `TBD`, `TODO` or `?` placeholder. **Assumptions** lists every product default this session chose without asking, one line each with the fact it rests on, or the one line `none`. A default that appears elsewhere in the spec and not in this list fails the claim.
10. When `.workspace/shared/north-star.md` exists, the spec has one `**North star:**` line: `fits`, or `conflicts because <reason>`.
