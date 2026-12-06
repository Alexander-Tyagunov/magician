"""Batch 6 (magician 5.0.0) ship-side contracts: unattended-run lore (N3), PR body risk and revert
lines plus incident-to-eval (N4), rubrics for non-code deliverables (N6), the SDLC spine (N8),
agent-scale VCS notes (N12), surface dating and the Dashboard offer (N16), and the north star and
decision records in /deliver and /spec (N17).

These tests pin structure: files exist, rules and fields are present, and skills link the references.
Link and anchor resolution is covered by test_lore.py for every tracked Markdown file.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / "skills"
LORE = ROOT / "lore"
ROUTER_CAP = 8192

TOUCHED_SKILLS = ("land", "ci-pipeline", "deliver", "worktree", "spec", "perf", "breakdown", "research", "postmortem")
RUBRIC_SKILLS = ("spec", "breakdown", "research", "postmortem")


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def numbered_items(text: str) -> list[str]:
    return re.findall(r"(?m)^\d+\.\s+\S.*$", text)


class TestRouterSizes(unittest.TestCase):
    def test_touched_skill_routers_within_cap(self) -> None:
        for name in TOUCHED_SKILLS:
            with self.subTest(skill=name):
                size = (SKILLS / name / "SKILL.md").stat().st_size
                self.assertLessEqual(size, ROUTER_CAP, f"{name}: SKILL.md is {size} bytes")


class TestUnattendedLore(unittest.TestCase):
    """N3: six automation rules, referenced from every unattended loop."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.text = read("lore/unattended.md")

    def test_six_numbered_rules(self) -> None:
        rules = re.findall(r"(?m)^(\d+)\.\s+\*\*", self.text)
        self.assertEqual(rules, [str(i) for i in range(1, 7)])

    def test_each_rule_has_its_concrete_anchor(self) -> None:
        for needle in (".workspace/local/", "head SHA", "could not read", "Re-check live state",
                       "after the platform confirms", ".workspace/local/prefs.md", "read-only token",
                       "--max-budget-usd", "3 to 5 times", "spend cap", "CLAUDE_CODE_REMOTE"):
            with self.subTest(needle=needle):
                self.assertIn(needle, self.text)

    def test_core_stays_short_without_a_deep_file(self) -> None:
        self.assertLess(len(self.text.splitlines()), 60)
        self.assertFalse((LORE / "deep" / "unattended.md").exists())

    def test_referenced_from_every_loop(self) -> None:
        for rel in ("skills/critique/references/monitor-mode.md", "skills/land/references/ci-loop.md",
                    "skills/land/SKILL.md", "skills/ci-pipeline/SKILL.md",
                    "skills/ci-pipeline/references/control-bands.md"):
            with self.subTest(file=rel):
                self.assertIn("lore/unattended.md", read(rel))

    def test_monitor_mode_maps_the_rules(self) -> None:
        text = read("skills/critique/references/monitor-mode.md")
        for needle in ("bookmark", "could not read", "head SHA moved", "prefs.md", "spend cap"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)


class TestSealPrBody(unittest.TestCase):
    """N4 + N8: Risk tier, How to revert, Intent and links in the PR body."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.skill = read("skills/land/SKILL.md")
        cls.body = read("skills/land/references/pr-body.md")

    def test_skill_links_the_references(self) -> None:
        self.assertIn("references/pr-body.md", self.skill)
        self.assertIn("references/ci-loop.md", self.skill)

    def test_template_carries_the_lines(self) -> None:
        template = self.body.split("```bash", 1)[1].split("```", 1)[0]
        for field in ("**Intent:**", "**Links:**", "**Risk tier:**", "**How to revert:**", "## Testing"):
            with self.subTest(field=field):
                self.assertIn(field, template)

    def test_links_name_intent_spec_and_plan(self) -> None:
        for path in (".workspace/shared/intents/", ".workspace/shared/specs/", ".workspace/shared/plans/"):
            with self.subTest(path=path):
                self.assertIn(path, self.body)

    def test_risk_tiers_and_approval_counts(self) -> None:
        for tier, count in (("High", "2 human approvals"), ("Medium", "1 human approval"), ("Low", "0 human approvals")):
            with self.subTest(tier=tier):
                self.assertRegex(self.body, rf"\*\*{tier}:\*\*[^\n]*{count}")
        self.assertIn("agent's approval never counts", self.body)
        self.assertIn("binds to one commit", self.body)

    def test_merge_waits_for_the_human_approvals_of_the_risk_tier(self) -> None:
        # 5.1.0 A/B item 13: the blind judge saw no event that held the merge. "Ship it" approves the
        # push and the PR; the merge is an explicit wait, never a question.
        # Final fix W13: the commit is made in step 4, before the gate, so the options no longer say
        # that "Ship it" commits or that "Cancel" leaves nothing behind.
        gate = self.skill.split("### Ship-summary gate", 1)[1].split("\n### ", 1)[0]
        self.assertRegex(gate, r"\*\*Ship it\*\* \(push the commit and open the PR; the merge follows once CI is green "
                               r"and the human approvals exist\)")
        self.assertRegex(gate, r"\*\*Cancel\*\* \(push nothing; the commit from step 4 stays local\)")
        self.assertLess(self.skill.index("### 4. Stage by path, then commit"), self.skill.index("### Ship-summary gate"))
        merge = self.skill.split("### 9. Merge", 1)[1].split("\n### ", 1)[0]
        wait, command = merge.split("```bash", 1)
        self.assertIn("gh pr merge", command)
        for needle in ("**Ship it** approved the push and the PR", "The merge waits for green CI",
                       "on the head commit", "Low 0, Medium 1, High 2", "agent's approval never counts",
                       "approval check", "do not merge and do not ask", "waiting state of the Completion Signal"):
            with self.subTest(needle=needle):
                self.assertIn(needle, wait)
        self.assertNotIn("AskUserQuestion", merge)
        self.assertEqual(self.skill.count("AskUserQuestion"), 2, "frontmatter grant and the one ship gate")
        signal = self.skill.split("## Completion Signal", 1)[1].split("\n## ", 1)[0]
        self.assertIn("waiting for <n> human approval(s)", signal)
        check = self.body.split("## Approval check before the merge", 1)[1].split("\n## ", 1)[0]
        for needle in ("a wait, not a question", "Do not ask the user to approve the merge",
                       "approved the commit, the push and the PR", "does not replace a missing approval",
                       "A bot or app account never counts"):
            with self.subTest(needle=needle):
                self.assertIn(needle, check)
        lore = read("lore/review.md")
        self.assertIn("Human approvals per risk tier: Low 0, Medium 1, High 2", lore)
        self.assertIn("An agent's approval never counts as a human approval", lore)

    def test_gate_summary_lists_the_new_lines(self) -> None:
        self.assertRegex(self.skill, r"PR title and body\*\*:[^\n]*Risk tier[^\n]*How to revert")


class TestSealFixForward(unittest.TestCase):
    """N12: post-merge fix-forward loop and feature flags."""

    def test_skill_offers_fix_forward_after_merge(self) -> None:
        skill = read("skills/land/SKILL.md")
        merge = skill.index("gh pr merge --squash --delete-branch\n```")
        after = skill[merge:]
        self.assertIn("Fix forward", after)
        self.assertIn("/loop", after)
        self.assertIn("feature flag", after)

    def test_ci_loop_bounds_the_fix_forward_loop(self) -> None:
        text = read("skills/land/references/ci-loop.md")
        self.assertIn("## Post-merge fix-forward", text)
        self.assertIn("3 failed rounds", text)
        self.assertIn("never merges on its own", text)

    def test_git_lore_has_agent_scale_paragraph(self) -> None:
        text = read("lore/git.md")
        self.assertIn("Agent-scale VCS", text)
        for needle in ("small", "intent", "after the merge", "fix forward"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)


class TestAutopsyEval(unittest.TestCase):
    """N4: the incident becomes an eval skeleton inside the skill's write grant."""

    def test_eval_skeleton_step(self) -> None:
        text = read("skills/postmortem/SKILL.md")
        self.assertIn("Incident to eval skeleton", text)
        for needle in (".workspace/shared/postmortems/YYYY-MM-DD-<incident-name>.eval.md",
                       "prompt.md", "case.yaml", "evals/<incident-name>/", "schema_version", "graders",
                       "expected_outcome", "allowed_tools", "TODO"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        step = text.split("Incident to eval skeleton", 1)[1].split("### Phase 6", 1)[0]
        for key in ("`setup`", "`expect`", "`must_not`"):
            self.assertNotIn(key, step, "not a key of the repo's eval schema")

    def test_skeleton_keys_are_the_eval_schema(self) -> None:
        import json
        import sys
        sys.path.insert(0, str(ROOT / "tests" / "claude"))
        from test_evals import CASE_YAML_KEYS, GRADER_ALLOWED_FIELDS, PROMPT_KEYS, REQUIRED_PROMPT_KEYS
        step = read("skills/postmortem/SKILL.md").split("Incident to eval skeleton", 1)[1].split("### Phase 6", 1)[0]
        case = json.loads(re.search(r"`(\{\"schema_version\".*?\})`", step).group(1))
        self.assertLessEqual(set(case), CASE_YAML_KEYS)
        for g in case["graders"]:
            self.assertLessEqual(set(g), GRADER_ALLOWED_FIELDS[g["type"]])
        prompt_line = next(l for l in step.splitlines() if "`prompt.md`" in l)
        named = set(re.findall(r"`([a-z_]+)`", prompt_line))
        self.assertLessEqual(named, PROMPT_KEYS)
        self.assertLessEqual(REQUIRED_PROMPT_KEYS, named | {"tags", "runs"})

    def test_skeleton_path_is_inside_the_grant(self) -> None:
        text = read("skills/postmortem/SKILL.md")
        self.assertIn("Edit(./.workspace/shared/postmortems/**)", text.split("---", 2)[1])
        self.assertIn(".eval.md", text.split("### Phase 6", 1)[1], "the commit stages the eval skeleton")


class TestRubrics(unittest.TestCase):
    """N6: 6–10 checkable claims per rubric, one SKILL.md line each, verification rows."""

    def test_each_rubric_has_six_to_ten_claims(self) -> None:
        for name in RUBRIC_SKILLS:
            with self.subTest(skill=name):
                items = numbered_items(read(f"skills/{name}/references/rubric.md"))
                self.assertGreaterEqual(len(items), 6)
                self.assertLessEqual(len(items), 10)

    def test_claims_avoid_taste_words(self) -> None:
        taste = re.compile(r"\b(clear|good|nice|elegant|well[- ]written|appropriate)\b", re.I)
        for name in RUBRIC_SKILLS:
            for item in numbered_items(read(f"skills/{name}/references/rubric.md")):
                with self.subTest(skill=name, item=item[:40]):
                    self.assertIsNone(taste.search(item), "a rubric claim must be checkable, not taste")

    def test_skill_grades_before_completion(self) -> None:
        for name in RUBRIC_SKILLS:
            with self.subTest(skill=name):
                text = read(f"skills/{name}/SKILL.md")
                self.assertRegex(text, r"grade the \w+ against \[`?references/rubric\.md`?\]\(references/rubric\.md\); list unmet items")

    def test_verification_lore_has_rubric_rows(self) -> None:
        text = read("lore/verification.md")
        for claim, name in (("Spec complete", "spec"), ("Plan complete", "breakdown"),
                            ("Research complete", "research"), ("Post-mortem complete", "postmortem")):
            with self.subTest(claim=claim):
                self.assertRegex(text, rf"(?m)^\| {claim} \|[^\n]*skills/{name}/references/rubric\.md")


class TestSdlcSpine(unittest.TestCase):
    """N8 + N17: intent file, north star, deploy tiers and control bands."""

    def test_manifest_writes_the_intent_and_reads_the_north_star(self) -> None:
        text = read("skills/deliver/SKILL.md")
        phase0 = text.split("### Phase 0", 1)[1].split("### Phase 1", 1)[0]
        self.assertIn(".workspace/shared/intents/<date>-<feature>.md", phase0)
        self.assertIn(".workspace/shared/north-star.md", phase0)
        self.assertIn("references/phase-notes.md", text)

    def test_manifest_grants_only_its_three_record_commands(self) -> None:
        # 6.0: deliver reads the evidence record, writes the run record and prints the learning line.
        # It still grants no Edit or Write: the intent write uses the normal permission prompt.
        front = read("skills/deliver/SKILL.md").split("---", 2)[1]
        grants = next(l for l in front.splitlines() if l.startswith("allowed-tools:")).split(":", 1)[1]
        self.assertEqual([g.strip() for g in grants.split(",")],
                         ["Bash(evidence check *)", "Bash(run-state *)",
                          "Bash(${CLAUDE_PLUGIN_ROOT}/tools/run-state *)", "Bash(ctx learn line)"])

    def test_intent_format_fields(self) -> None:
        notes = read("skills/deliver/references/phase-notes.md")
        for field in ("**Intent:**", "**In scope:**", "**Out of scope:**", "**Success looks like:**", "**North star:**"):
            with self.subTest(field=field):
                self.assertIn(field, notes)

    def test_conjure_commits_intent_and_decisions_with_the_spec(self) -> None:
        text = read("skills/spec/references/after-approval.md")
        self.assertIn(".workspace/shared/decisions/", text)
        self.assertIn(".workspace/shared/intents/", text)

    def test_conjure_reads_north_star_and_records_decisions(self) -> None:
        skill = read("skills/spec/SKILL.md")
        gates = read("skills/spec/references/gates.md")
        self.assertIn(".workspace/shared/north-star.md", skill)
        self.assertIn(".workspace/shared/decisions/", skill)
        for field in ("**Options:**", "**Chosen:**", "**Consequences:**", "supersedes"):
            with self.subTest(field=field):
                self.assertIn(field, gates)

    def test_deploy_tiered_autonomy(self) -> None:
        text = read("skills/ci-pipeline/SKILL.md")
        self.assertIn("### Tiered autonomy by environment", text)
        for env in ("dev", "staging", "production"):
            with self.subTest(env=env):
                self.assertRegex(text, rf"(?m)^\| {env} \|")
        self.assertIn("Prepare only", text)
        self.assertIn("Rehearse the rollback in staging", text)
        self.assertIn("references/control-bands.md", text)

    def test_control_bands(self) -> None:
        text = read("skills/ci-pipeline/references/control-bands.md")
        for band in ("1σ", "2σ", "3σ"):
            with self.subTest(band=band):
                self.assertRegex(text, rf"(?m)^\| {band} \|")
        self.assertIn("No band acts in production", text)
        self.assertIn("read-only", text)
        self.assertIn("at least 20", text)


class TestBatch6Fixes(unittest.TestCase):
    """Verifier fixes: the claude -p budget flag (H2), git add per optional file (M9), plan-mode intent
    staging (M12), the land run-list grant (L3), and the north-star line (L7)."""

    def test_claude_p_uses_the_budget_flag(self) -> None:
        text = read("lore/unattended.md")
        self.assertIn("`--max-budget-usd <amount>` for `claude -p`", text)
        self.assertNotIn("--max-cost-usd", text, "--max-cost-usd belongs to claude plugin eval only")

    def test_each_optional_file_has_its_own_git_add(self) -> None:
        # W7: /spec no longer commits, so its close has no `git add`; the documents commit moved to
        # /worktree step 3, which is held to the same one-path-per-add rule.
        self.assertEqual(re.findall(r"(?m)^\s*git add ", read("skills/spec/references/after-approval.md")), [])
        for rel in ("skills/postmortem/SKILL.md", "skills/worktree/SKILL.md"):
            text = read(rel)
            adds = re.findall(r"(?m)^\s*git add (.+)$", text)
            with self.subTest(file=rel):
                self.assertGreaterEqual(len(adds), 2)
                for args in adds:
                    self.assertEqual(len(re.sub(r"<[^>]*>", "X", args).split()), 1, f"one path per git add: {args}")
                    self.assertNotIn("*", args, "a glob that matches nothing fails the git add")
                self.assertRegex(text, r"missing path fails")

    def test_no_plan_mode_around_phases_that_write(self) -> None:
        # 5.1.0 (F10): was test_plan_mode_intent_is_staged_by_seal. The design and plan phases write
        # files, so /deliver no longer recommends plan mode; the workspace documents are the plan.
        notes = read("skills/deliver/references/phase-notes.md")
        plan = notes.split("## Plan mode", 1)[1].split("\n## ", 1)[0]
        self.assertIn("Do not enter plan mode", plan)
        self.assertIn("workspace documents are the plan", plan)
        skill = read("skills/deliver/SKILL.md")
        self.assertIn("workspace documents are the plan", skill)
        for tool in ("EnterPlanMode", "ExitPlanMode"):
            self.assertNotIn(tool, skill)
            self.assertNotIn(tool, notes)
        self.assertIn("normal permission prompt", notes)
        self.assertIn(".workspace/shared/intents/", read("skills/land/references/pr-body.md"))

    def test_seal_grants_the_run_list_it_uses(self) -> None:
        front = read("skills/land/SKILL.md").split("---", 2)[1]
        self.assertIn("Bash(gh run list *)", front)
        self.assertIn("gh run list", read("skills/land/references/ci-loop.md"))

    def test_north_star_line_is_one_format(self) -> None:
        line = "**North star:**"
        self.assertIn(line, read("skills/spec/references/spec-format.md"))
        self.assertRegex(read("skills/spec/references/gates.md"), r"North star:\*\* fits[^\n]*conflicts because")
        setup = read("skills/setup/references/optional-setup.md")
        self.assertRegex(setup, r"North star:\*\* fits[^\n]*conflicts because")
        self.assertNotIn("keep each approach in line", read("skills/spec/references/gates.md"))


SPINE = ("deliver", "spec", "breakdown", "build", "worktree")


def body_of(name: str) -> str:
    return read(f"skills/{name}/SKILL.md").split("---", 2)[2]


class TestSpineFlow(unittest.TestCase):
    """5.1.0 flow rules for the delivery spine (critiques/flow.md F1-F13, F19, F22, F24-F26)."""

    def test_manifest_triages_into_four_classes_without_asking(self) -> None:
        text = read("skills/deliver/SKILL.md")
        phase0 = text.split("### Phase 0", 1)[1].split("### Phase 1", 1)[0]
        for cls in ("XS", "S", "M", "L"):
            with self.subTest(cls=cls):
                self.assertRegex(phase0, rf"(?m)^\| {cls} \|")
        self.assertIn("lore/gates.md", text)
        self.assertIn("Do not ask the user to confirm the class", phase0)
        self.assertRegex(phase0, r"Only when it is empty, ask")
        self.assertRegex(phase0, r"Scope gate, L only")

    def test_manifest_has_no_duplicate_gates(self) -> None:
        text = read("skills/deliver/SKILL.md")
        for gone in ("GATE 3.5", "Approve spec", "Revise title", "Approve & create PR", "Create worktree",
                     "4 human approval gates", "Four human gates"):
            with self.subTest(gone=gone):
                self.assertNotIn(gone, text)
        self.assertIn("Do not ask about the spec again", text)
        self.assertIn("Do not ask about the PR title", text)
        self.assertNotRegex(read("skills/deliver/SKILL.md").split("---", 2)[1], r"\b\d+ (human )?(approval )?gates")

    def test_conjure_infers_instead_of_asking(self) -> None:
        skill = read("skills/spec/SKILL.md")
        front = skill.split("---", 2)[1]
        self.assertIn("--design-only", front)
        self.assertIn("--text", front)
        owned = [skill] + [read(f"skills/spec/references/{n}.md")
                           for n in ("design-mode", "gates", "ui-design", "after-approval", "spec-format", "rubric")]
        for gone in ("GATE 0", "Visual + Strict", "Visual + Reference", "VISUAL_STRICT", "multiSelect",
                     "regardless of perceived simplicity", "artboards or local companion",
                     "in-prototype chat companion", "Which viewports"):
            for text in owned:
                with self.subTest(gone=gone):
                    self.assertNotIn(gone, text)
        self.assertIn("ONE `AskUserQuestion` call of at most 4 questions", skill)
        self.assertIn("XS or S", skill)
        mode = read("skills/spec/references/design-mode.md")
        self.assertLess(mode.index("**Local companion** when `node`"), mode.index("**Artifact page** when"))
        self.assertIn("never a question", mode)
        ui = read("skills/spec/references/ui-design.md")
        self.assertIn("phone and desktop", ui)
        self.assertIn("implementation target", ui)
        self.assertRegex(ui, r"`/design-sync` publishes this repository's design system to claude\.ai")
        self.assertIn("not a question", ui)

    def test_conjure_has_one_decision_gate(self) -> None:
        gates = read("skills/spec/references/gates.md")
        self.assertEqual(len(re.findall(r"(?m)^## .*[Gg]ate", gates)), 1, "approach and architecture are one decision")
        gate = gates.split("## Decision gate", 1)[1].split("\n## ", 1)[0]
        for needle in ("Design brief", "Spec", "comparison table", "architecture sketch", "inline SVG",
                       "recommended", "Do not ask about the spec again"):
            with self.subTest(needle=needle):
                self.assertIn(needle, gate)
        self.assertNotIn("cdn", gate.replace("No script from a CDN", "").lower())

    def test_spec_never_commits_and_the_documents_go_with_the_branch_choice(self) -> None:
        # Final fix W7 (was test_spec_commit_only_for_large_work): an L spec was committed on the current
        # branch before the plan approval chose a worktree, so it stayed behind on the default branch.
        # One rule for M and L: /spec does not commit; /worktree commits, or /land stages.
        text = read("skills/spec/references/after-approval.md")
        when = text.split("## When the spec is committed", 1)[1].split("\n## ", 1)[0]
        self.assertIn("One rule for M and L: `/spec` does not commit.", when)
        self.assertRegex(when, r"`/worktree` commits the feature's documents on the feature branch after the plan approval")
        self.assertRegex(when, r"`/land` stages the same paths with the code")
        self.assertNotRegex(when, r"(?m)^git (add|commit)")
        self.assertNotRegex(when, r"\*\*L:\*\* commit now")
        self.assertIn("git-ignored", when)
        skill = read("skills/spec/SKILL.md")
        step6 = next(l for l in skill.splitlines() if l.startswith("6. **Close.**"))
        self.assertIn("Do not commit, at any size", step6)
        self.assertNotIn("git commit", skill)
        self.assertNotIn("Bash(git commit", skill.split("---", 2)[1])
        self.assertNotIn("L: committed", skill)
        self.assertNotIn("The L commit stages", read("skills/spec/references/gates.md"))
        self.assertNotRegex(read("skills/deliver/SKILL.md"), r"`/spec` commits")
        self.assertNotRegex(read("skills/deliver/references/phase-notes.md"), r"`/spec` commits")

    def test_conjure_references_are_one_level_deep(self) -> None:
        skill = read("skills/spec/SKILL.md")
        folder = SKILLS / "spec" / "references"
        for path in sorted(folder.glob("*.md")):
            with self.subTest(file=path.name):
                self.assertIn(f"(references/{path.name}", skill, "every reference is linked from SKILL.md")
        for name in ("design-mode", "gates", "ui-design", "after-approval", "spec-format", "rubric"):
            text = read(f"skills/spec/references/{name}.md")
            with self.subTest(file=name):
                self.assertEqual(re.findall(r"\]\((?!\.\./|https?:|#)[^)]*\.md", text), [],
                                 "a reference does not send the reader to a sibling reference")
        for skill_name, names in (("spec", ("design-mode", "gates", "ui-design", "after-approval", "spec-format", "rubric")),
                                  ("breakdown", ("live-loop", "revision-rules")), ("deliver", ("phase-notes",))):
            for name in names:
                text = read(f"skills/{skill_name}/references/{name}.md")
                if len(text.splitlines()) > 100:
                    with self.subTest(long=name):
                        self.assertRegex("\n".join(text.splitlines()[:8]), r"Contents:")

    def test_blueprint_gate_is_approve_in_a_worktree_or_on_this_branch(self) -> None:
        # 5.1.0 A/B item 9: "Change something" was a deferral label; a change request is free text.
        text = read("skills/breakdown/SKILL.md")
        self.assertRegex(text, r"options: \*\*Approve\*\* \([^)]*worktree[^)]*\), "
                               r"\*\*Approve, stay on this branch\*\* \(")
        self.assertNotIn("Change something", text)
        self.assertIn("Change something", read("lore/questions.md").split("## No deferral options", 1)[1])
        self.assertRegex(text, r"Read `\.workspace/local/prefs\.md` first")
        self.assertRegex(text, r"put \*\*Approve, stay on this branch\*\* first")
        self.assertIn("Free text is the change request", text)
        self.assertRegex(read("lore/gates.md"), r"(?m)^\| breakdown \| Plan \|[^\n]*worktree[^\n]*stay on this branch")
        self.assertIn("Do not ask which engine", text)
        self.assertIn("more than 8 tasks", text)
        self.assertIn("Say so to stay on the current branch", text)
        self.assertNotIn("Approve →", text)
        loop = read("skills/breakdown/references/live-loop.md")
        self.assertIn("more than 8 tasks", loop)
        self.assertIn("untrusted", read("skills/breakdown/references/revision-rules.md"))

    def test_an_approved_plan_is_not_approved_again(self) -> None:
        workflow = read("skills/build/references/engine-workflow.md")
        self.assertRegex(workflow, r"`status: approved`, the approval already happened")
        self.assertNotIn("Show the plan and get a go", workflow)
        orch = read("skills/build/SKILL.md")
        self.assertIn("An approved plan is not approved again", orch)
        self.assertNotIn("Show the plan and get a go", orch)
        worktree = read("skills/worktree/SKILL.md")
        self.assertIn("without asking", worktree)
        self.assertNotIn("Wait for their answer", worktree)

    def test_one_autonomy_form(self) -> None:
        for name in SPINE:
            body = body_of(name)
            with self.subTest(skill=name):
                found = re.findall(r"(?m)^\*\*Autonomy\.\*\* (Gates: [^\n]*?\. Everything else runs without asking[^\n]*)$", body)
                self.assertEqual(len(found), 1, "one paragraph: Gates: <list>. Everything else runs without asking.")
                words = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", found[0]).split()
                self.assertLessEqual(len(words), 40)
                self.assertNotRegex(body, r"(?m)^#+ Autonomy")

    def test_completion_signals_have_at_most_one_next_line(self) -> None:
        for name in SPINE:
            signal = body_of(name).split("## Completion Signal", 1)[1].split("\n## ", 1)[0]
            with self.subTest(skill=name):
                self.assertNotRegex(signal, r"(?i)\brun `?/")
                self.assertLessEqual(signal.count("Next:"), 1)
                if "Next:" in signal:
                    self.assertIn("When no parent skill invoked this one", signal)

    def test_agent_tool_replaces_task(self) -> None:
        for name in SPINE:
            text = read(f"skills/{name}/SKILL.md")
            with self.subTest(skill=name):
                self.assertNotRegex(text.split("---", 2)[1], r"\bTask\b")
                self.assertNotIn("`Task`", text)


class TestSimulationFixes(unittest.TestCase):
    """5.1.0: defects the blind A/B simulation found in the new skill text (fix list items 1-15)."""

    def test_decision_record_is_graded_after_the_approval(self) -> None:  # item 1
        claim = next(l for l in read("skills/spec/references/rubric.md").splitlines() if l.startswith("7. "))
        self.assertIn("written after the approval", claim)
        self.assertIn("not before the decision gate", claim)
        self.assertIn("after the approval", read("skills/spec/references/gates.md").split("## Decision record", 1)[1])

    def test_build_and_deliver_agree_on_an_approved_plan(self) -> None:  # item 2
        engines = read("skills/build/SKILL.md").split("## Pick the right engine first", 1)[1].split("\n## ", 1)[0]
        self.assertNotIn("existing blueprint", engines)
        workflow = next(l for l in engines.splitlines() if l.startswith("- **One native Workflow:**"))
        self.assertRegex(workflow, r"approved plan with many similar units runs here")
        self.assertRegex(read("skills/deliver/SKILL.md"),
                         r"A plan above 8 tasks, or one with many similar units, runs as the plan's Workflow\.")

    def test_critique_claims_no_pre_approval_for_git_diff(self) -> None:  # item 3
        front = read("skills/critique/SKILL.md").split("---", 2)[1]
        self.assertNotIn("git diff", front, "read-only git needs no grant, and a redirect must not get one")
        dispatch = read("skills/critique/references/dispatch.md")
        step = dispatch.split("**A branch diff.**", 1)[1].split("\n\n", 1)[0]
        self.assertNotIn("matches the pre-approval", step)
        self.assertRegex(step, r"`git diff` is read-only[^\n]*the redirect[^\n]*prompts")

    def test_one_mockup_file_holds_every_screen_the_spec_names(self) -> None:  # items 5 and 15
        self.assertRegex(read("skills/spec/SKILL.md"), r"ONE mockup file[^\n]*each screen the spec names is a section")
        ui = read("skills/spec/references/ui-design.md")
        self.assertRegex(ui, r"\*\*One file, every screen\.\*\*[^\n]*section[^\n]*no others")
        self.assertRegex(ui, r'header: "Mockup" and options: \*\*Approve \(Recommended\)\*\* \(')

    def test_plan_script_review_runs_in_the_callers_review_phase(self) -> None:  # item 6
        gate = read("skills/build/references/engine-workflow.md").split("<HARD-GATE>", 1)[1].split("</HARD-GATE>", 1)[0]
        four = next(l for l in gate.splitlines() if l.startswith("4. "))
        self.assertRegex(four, r"`plan\.workflow\.js` has one implement agent per step[^\n]*caller's review phase")

    def test_blueprint_maps_files_inline(self) -> None:  # item 8
        text = read("skills/breakdown/SKILL.md")
        step = text.split("\n2. ", 1)[1].split("\n3. ", 1)[0]
        self.assertIn("inline", step)
        self.assertIn("lore/fold-first.md", step)
        self.assertNotRegex(step, r"delegate|`Plan` agent")
        self.assertNotRegex(text.split("---", 2)[1], r"\bAgent\b")

    def test_orchestrate_stage_two_follows_fold_first(self) -> None:  # item 10
        loop = read("skills/build/SKILL.md").split("## Per-task quality loop", 1)[1].split("\n## ", 1)[0]
        stage = next(l for l in loop.splitlines() if l.startswith("3. **Stage 2"))
        self.assertNotIn("Prefer a fresh reviewer", stage)
        self.assertRegex(stage, r"inline when the task's diff is within the fold-first threshold\. Above it, "
                                r"dispatch a fresh `magician:reviewer`")

    def test_gates_lore_names_the_review_dispatch_for_medium_work(self) -> None:  # item 11
        path = read("lore/gates.md").split("## The smallest sufficient path", 1)[1].split("\n## ", 1)[0]
        medium = next(l for l in path.splitlines() if l.startswith("- **M:**"))
        self.assertNotIn("review inline,", medium)
        self.assertRegex(medium, r"review \(inline up to the \[fold-first\.md\]\(fold-first\.md\) threshold, lenses above it\)")

    def test_assumptions_are_listed_and_shown_at_the_approval(self) -> None:  # item 14
        fmt = read("skills/spec/references/spec-format.md")
        self.assertEqual(fmt.count("\n## Assumptions\n- <a product default you chose instead of asking>: "
                                   "<the fact it rests on>\n"), 2, "the Design brief and the Spec both carry the list")
        rules = fmt.split("## Assumptions (both sizes)", 1)[1].split("\n## ", 1)[0]
        for needle in ("every product decision this session made without asking", "the fact it rests on",
                       "`none`", "overturn any line there", "change request"):
            with self.subTest(needle=needle):
                self.assertIn(needle, rules)
        claim = next(l for l in read("skills/spec/references/rubric.md").splitlines() if l.startswith("9. "))
        self.assertRegex(claim, r"\*\*Assumptions\*\* lists every product default[^\n]*the fact it rests on")
        # Final fix W4: the approval covers the requirement ids too, so both lists are shown at the gate.
        self.assertIn("with its **Requirements** (ids and criteria) and its **Assumptions**: the approval covers both, "
                      "and any line can be overturned there.", read("skills/spec/SKILL.md"))
        gate = read("skills/spec/references/gates.md").split("## Decision gate", 1)[1].split("\n## ", 1)[0]
        self.assertIn("print the Assumptions list in the chat message that carries the question", gate)
        self.assertIn("**Requirements, on every surface:**", gate)
        self.assertRegex(gate, r"Print the spec's `## Requirements` block \(ids, priorities and criteria[^\n]*above the Assumptions")
        self.assertIn("then the Requirements table (every id with its criteria", gate)
        screen = read("skills/spec/references/visual-companion.md").split("### 1. Decision", 1)[1].split("\n### 2.", 1)[0]
        self.assertIn('<table aria-label="Requirements">', screen)
        for rid in ("R1</code> must", "R1.1</code> WHEN", "R1.3</code> IF", "R2.1</code> THE SYSTEM SHALL", "R3</code> should"):
            with self.subTest(requirement=rid):
                self.assertIn(rid, screen)
        self.assertLess(screen.index('aria-label="Components"'), screen.index('aria-label="Requirements"'))
        self.assertLess(screen.index('aria-label="Requirements"'), screen.index('<div class="actions">'))
        for row in ("Design brief", "Spec"):
            self.assertRegex(read("lore/gates.md"), rf"(?m)^\| spec \| {row} \|[^\n]*requirements with acceptance criteria[^\n]*shown at the gate")
        self.assertIn("also when it overturns an assumption", gate)
        clarify = read("skills/spec/references/gates.md").split("## Clarify", 1)[1].split("\n## ", 1)[0]
        self.assertEqual(clarify.count("AskUserQuestion"), 1, "the list adds no question")
        for row in ("Design brief", "Spec"):
            with self.subTest(row=row):
                self.assertRegex(read("lore/gates.md"), rf"(?m)^\| spec \| {row} \|[^\n]*assumptions")

    def test_unravel_does_not_ask_about_the_commit(self) -> None:  # item 15
        step = next(l for l in read("skills/diagnose/SKILL.md").splitlines() if l.startswith("12. "))
        self.assertIn("Commit only when the request asks for it", step)
        self.assertIn("Do not ask whether to commit", step)
        self.assertNotIn("header: \"Commit\"", read("skills/diagnose/SKILL.md"))


class TestSurfaces(unittest.TestCase):
    """N12 worktree alternatives, N16 dating and the Dashboard offer."""

    def test_portal_alternatives(self) -> None:
        text = read("skills/worktree/SKILL.md")
        for needle in ("claude --worktree", "isolation: worktree", "git sparse-checkout", "sparse-checkout set --cone"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        front = read("skills/worktree/SKILL.md").split("---", 2)[1]
        # Final fixes W6 and W2: staging a document under .workspace/shared/ and the ignore check are
        # pre-approved; `git switch -c` is not (the rule would match `--discard-changes`).
        self.assertEqual(sorted(re.findall(r"Bash\(([^)]*)\)", front)),
                         ["git add .workspace/shared/*", "git check-ignore -q *", "git commit -m *", "git switch -",
                          "git worktree add *"],
                         "worktree pre-approves only the commands of its commit-then-worktree sequence")
        self.assertNotIn("git switch -c", front)

    def test_worktree_gets_the_documents_by_a_commit_on_the_feature_branch(self) -> None:
        # 5.1.0 A/B item 4: M documents are uncommitted, and a new worktree holds only committed files.
        worktree = read("skills/worktree/SKILL.md")
        block = next(b for b in re.findall(r"(?s)```bash\n(.*?)```", worktree) if "git switch -c" in b)
        lines = [l.strip() for l in block.strip().splitlines()]
        self.assertEqual(lines[0], "git switch -c feature/<name>")
        self.assertEqual(lines[-3:], ['git commit -m "docs: spec and plan for <feature>"', "git switch -",
                                      "git worktree add ../<repo-name>-<name> feature/<name>"])
        self.assertTrue(all(l.startswith("git add <") for l in lines[1:-3]), "one git add per document path")
        self.assertNotRegex(block, r"git add (-A|\.|-u)|\bcp\b")
        for needle in (".workspace/shared/specs/", ".workspace/shared/plans/", ".workspace/shared/designs/",
                       "git status --porcelain -- <paths>", "git diff --cached --name-only", "nothing is copied",
                       # W6: one prompt (the branch) after the plan approval, and the gate text said so.
                       "A `git add` of a path under `.workspace/shared/` is pre-approved. `git switch -c` is not",
                       "Claude Code asks once, for the new branch",
                       # W5 and W7: the tokens, the brand book, the decision records and the intent file travel too.
                       ".workspace/shared/design-tokens.css", ".workspace/shared/brand.md",
                       ".workspace/shared/decisions/", ".workspace/shared/intents/",
                       # W2: an ignored workspace is detected, not silently dropped.
                       "git check-ignore -q <path>", "Not carried, git-ignored: <paths>."):
            with self.subTest(needle=needle):
                self.assertIn(needle, worktree)
        self.assertIn("-b feature/<name>", worktree, "with no documents the one-command form stays")
        deliver = read("skills/deliver/SKILL.md")
        step9 = deliver.split("\n9. ", 1)[1].split("\n\n", 1)[0]
        for needle in ("/worktree <name>", "spec", "plan folder", "design folder", "docs: spec and plan for <feature>",
                       "stays on the current branch, do nothing"):
            with self.subTest(needle=needle):
                self.assertIn(needle, step9)
        self.assertNotIn("AskUserQuestion", step9)
        for name in ("breakdown", "build"):
            with self.subTest(skill=name):
                text = read(f"skills/{name}/SKILL.md")
                self.assertIn(".workspace/shared/", text)
                self.assertRegex(text, r"worktree holds only committed files[^\n]*/worktree")
        step4 = read("skills/land/SKILL.md").split("### 4. Stage by path", 1)[1].split("\n### ", 1)[0]
        self.assertRegex(step4, r"stayed on the current branch")
        self.assertRegex(step4, r"In a worktree `/worktree` (already )?committed them")
        self.assertNotIn("did not commit", step4)
        after = read("skills/spec/references/after-approval.md")
        self.assertRegex(after, r"`/worktree` commits the feature's documents on the feature branch")
        self.assertRegex(after, r"`/land` stages the same paths with the code")
        for needle in (".workspace/shared/design-tokens.css", ".workspace/shared/brand.md", "git check-ignore -q .workspace/shared",
                       "Workspace documents not staged: git-ignored."):
            with self.subTest(land=needle):
                self.assertIn(needle.replace(".workspace/shared/design-tokens.css", "design-tokens.css")
                              .replace(".workspace/shared/brand.md", "brand.md"), step4)
        gate = read("skills/breakdown/SKILL.md")
        self.assertRegex(gate, r"when `git check-ignore -q \.workspace/shared` exits 0: an ignored workspace cannot reach a worktree")
        self.assertIn("(git asks once to create it)", gate)

    def test_design_mode_dates(self) -> None:
        text = read("skills/spec/references/design-mode.md")
        self.assertIn("2026-09-16", text)
        self.assertIn("2026-12-14", text)

    def test_accelerate_dashboard_offer_is_conditional(self) -> None:
        text = read("skills/perf/SKILL.md")
        block = text.split("**Dashboard offer.**", 1)[1].split("\n## ", 1)[0]
        self.assertIn("Artifact tool", block)
        self.assertIn("warehouse", block)
        self.assertIn("Do not build it without a yes", block)


if __name__ == "__main__":
    unittest.main()
