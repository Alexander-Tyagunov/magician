"""Authoring-quality contract for `skills/*/SKILL.md` and `agents/*.md`.

`test_skills.py` and `test_agents.py` prove a component is *well-formed and registrable* (the shape
Claude Code needs to load it). This gate proves it is *well-authored* — it encodes the parts of
Anthropic's current skill/subagent authoring standard that a linter can check deterministically, so
the qualities that make a skill route well and age well can't silently regress:

  * progressive disclosure (SKILL.md stays lean; deep detail moves to references/; the router
    skills stay within an 8,192-byte file cap, proposal B4),
  * no time-sensitive prose that goes stale and is then followed confidently,
  * subagent tool grants that Claude Code will actually honor (some tools are always stripped from
    a subagent, so requesting one is a silent no-op that masks a design mistake),
  * agent names in the charset the router requires,
  * the 5.1.0 flow standards, for every skill: one short Autonomy form, a Completion Signal that
    states the result and never dispatches the user, `Agent` (not `Task`) in allowed-tools, and no
    return of the ask-first phrases (lore/gates.md, lore/questions.md).

Sources: code.claude.com/docs/en/skills (SKILL.md authoring, ~500-line body guideline, 1,536-char
description cap), code.claude.com/docs/en/sub-agents (subagent frontmatter, always-blocked tools,
name charset). These bars are stricter than "does it parse" (`claude plugin validate`) and cheaper
than a behavioral eval — the deterministic middle tier of the quality gate.
"""
from __future__ import annotations

from pathlib import Path
import re
import unittest

import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parent))  # importable as tests.claude.test_skill_quality
from _frontmatter import read_frontmatter


ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / "skills"
AGENTS = ROOT / "agents"

# Anthropic's SKILL.md guidance: keep the body lean because it is a recurring per-turn token cost;
# push deep reference material into references/ loaded on demand. ~500 lines is the documented bar.
MAX_SKILL_BODY_LINES = 500

# Router skills: their SKILL.md is a router (phases, gates, completion signal) and the detail lives
# in references/. Magician 5 proposal B4 caps each router file at 8,192 bytes (the whole file, with
# frontmatter), so the per-turn cost of an active router stays bounded.
ROUTER_SKILLS = ("spec", "research", "migrate", "critique", "breakdown")
MAX_ROUTER_SKILL_BYTES = 8192

# The documented hard cap on a skill description (description + when_to_use combined).
MAX_DESCRIPTION_CHARS = 1536

# magician's own budget: descriptions sit in context every turn (and Codex truncates long ones), so
# each stays a single "use when / not when" sentence pair; trigger-phrase lists live in the body
# under "## When to use", which Claude reads only after selecting the skill.
MAX_HOUSE_DESCRIPTION_CHARS = 250
MAX_TOTAL_DESCRIPTION_CHARS = 5000

# The 8-field Obstacles block is canonical in lore/obstacles.md only; a skill or agent carries a
# two-line pointer with the field names, never the pasted fence (it is re-injected after
# compaction per skill, so one copy per file was ~230 tokens paid dozens of times).
OBSTACLE_FIELDS = ("STATUS", "OBSTACLE", "BLOCKER", "SEVERITY", "WORKAROUND", "RECURRENCE", "SCOPE", "NEXT")
OBSTACLE_FENCE_LINE = re.compile(r"(?m)^(?:OBSTACLE|BLOCKER|WORKAROUND|RECURRENCE):")

# High-signal time-sensitive phrasing. A skill/agent body is a standing instruction the model
# follows confidently; a dated claim ("as of <date>", "currently") silently goes wrong once it
# ages. Domain words that are genuinely timeless ("recently added deps" as a review heuristic) are
# deliberately NOT banned — only phrasing that asserts a point-in-time truth.
STALE_PHRASE = re.compile(
    r"\b(as of \w+ \d|as of \d{4}|currently|at the moment|for now|nowadays|right now|new in v\d)\b",
    re.I,
)

# Tools Claude Code always strips from a subagent (they only make sense in the main session). A
# subagent that lists one is silently denied it, so the agent's design quietly depends on a tool it
# never gets — worse than a loud failure. Keep this in sync with code.claude.com/docs/en/sub-agents.
SUBAGENT_BLOCKED_TOOLS = {
    "Agent", "Task", "AskUserQuestion", "EndConversation",
    "EnterPlanMode", "ScheduleWakeup", "TaskOutput", "WaitForMcpServers", "Workflow",
}

# Agent `name` charset the router requires: lowercase letters/digits/hyphens, no leading hyphen, no
# ':' (reserved for plugin scoping, `magician:<name>`).
AGENT_NAME = re.compile(r"^[a-z][a-z0-9-]*$")

# Boolean literals for boolean frontmatter flags. Only lowercase true/false: a YAML 1.2 parser
# reads yes/no/on/off as strings (and 1/0 as integers), so those would not be booleans everywhere.
BOOL_LITERALS = {"true", "false"}


# 5.1.0 flow standards (flow critique rules 16 to 18, F19, F22).
MAX_AUTONOMY_WORDS = 40
AUTONOMY_FORM = re.compile(
    r"^Gates: [^\n]+?\. Everything else runs without asking[^.\n]*\.(?: See \[[^\]]+\]\([^)]+\)\.)?$")
AUTONOMY_INLINE = re.compile(r"(?m)^\*\*Autonomy\.\*\* ([^\n]+)$")
AUTONOMY_HEADING = re.compile(r"(?m)^(#{1,6}) (Autonomy[^\n]*)\n+([^\n]+)")
RUN_A_SKILL = re.compile(r"(?i)\brun\s+`?/[a-z]")
BANNED_PHRASES = ("regardless of perceived simplicity", "never collapse two gates", "one question per turn",
                  "one clarifying question per turn")
FENCED = re.compile(r"(?ms)^[ \t]*(```|~~~).*?^[ \t]*\1[ \t]*$")


def autonomy_paragraphs(body: str) -> list[str]:
    """Every Autonomy paragraph of a SKILL.md body, fenced code left out: the text after a
    `**Autonomy.**` lead-in, and the first paragraph under a heading that starts with "Autonomy"."""
    prose = FENCED.sub("", body)
    return [m.group(1) for m in AUTONOMY_INLINE.finditer(prose)] + [m.group(3) for m in AUTONOMY_HEADING.finditer(prose)]


def completion_signals(text: str) -> str:
    """The text of every `## Completion Signal` section, a template inside a fence included."""
    return "\n".join(m.group(1) for m in re.finditer(r"(?ms)^## Completion Signal[^\n]*\n(.*?)(?=^## |\Z)", text))


def gated_skills() -> set[str]:
    """Skills with at least one row in the "Gates by skill" table of lore/gates.md."""
    text = (ROOT / "lore" / "gates.md").read_text(encoding="utf-8")
    table = text.split("## Gates by skill", 1)[1].split("\n## ", 1)[0]
    rows = [line.strip().strip("|").split("|") for line in table.splitlines() if line.lstrip().startswith("|")]
    return {r[0].strip() for r in rows[2:]}


def skill_files() -> list[Path]:
    return sorted(SKILLS.glob("*/SKILL.md"))


def agent_files() -> list[Path]:
    return sorted(AGENTS.glob("*.md"))


def _strip_code(md: str) -> str:
    """Drop fenced and inline code so a staleness scan reads prose, not shell snippets."""
    md = re.sub(r"(?ms)^[ \t]*(```|~~~).*?\1", "", md)
    return re.sub(r"`[^`\n]*`", "", md)


class SkillQualityTests(unittest.TestCase):
    def test_skill_bodies_respect_progressive_disclosure(self) -> None:
        """A SKILL.md body is loaded into context whenever the skill is; a bloated one taxes every
        turn it is active. Deep detail belongs in references/ loaded on demand. Keep the body under
        the documented ~500-line bar."""
        for path in skill_files():
            _, body = read_frontmatter(path)
            with self.subTest(skill=path.parent.name):
                n = len(body.splitlines())
                self.assertLessEqual(
                    n, MAX_SKILL_BODY_LINES,
                    f"{path.parent.name}: SKILL.md body is {n} lines (> {MAX_SKILL_BODY_LINES}); "
                    "move reference detail into references/ for progressive disclosure",
                )

    def test_router_skills_within_byte_cap(self) -> None:
        """Proposal B4: each router SKILL.md (spec, research, migrate, critique, breakdown) is at
        most 8,192 bytes; detail that does not fit moves to the skill's references/."""
        for name in ROUTER_SKILLS:
            path = SKILLS / name / "SKILL.md"
            with self.subTest(skill=name):
                self.assertTrue(path.is_file(), f"{name}: SKILL.md is missing")
                size = path.stat().st_size
                self.assertLessEqual(
                    size, MAX_ROUTER_SKILL_BYTES,
                    f"{name}: SKILL.md is {size} bytes (> {MAX_ROUTER_SKILL_BYTES}, proposal B4 router "
                    "cap); move detail into references/",
                )

    def test_skill_descriptions_within_hard_cap(self) -> None:
        """The router injects the description every session; the documented hard cap is 1,536 chars
        (description + when_to_use). Over it, Claude Code truncates and routing degrades."""
        for path in skill_files():
            fields, _ = read_frontmatter(path)
            desc = fields.get("description", "")
            with self.subTest(skill=path.parent.name):
                self.assertLessEqual(len(desc), MAX_DESCRIPTION_CHARS,
                                     f"{path.parent.name}: description exceeds {MAX_DESCRIPTION_CHARS} chars")

    def test_skill_descriptions_within_house_budget(self) -> None:
        """Every description is injected every turn: keep each under 300 chars and all of them under
        5,000 combined. Move trigger-phrase lists into the body ("## When to use")."""
        total = 0
        for path in skill_files():
            fields, _ = read_frontmatter(path)
            desc = fields.get("description", "")
            total += len(desc)
            with self.subTest(skill=path.parent.name):
                self.assertLessEqual(len(desc), MAX_HOUSE_DESCRIPTION_CHARS,
                                     f"{path.parent.name}: description is {len(desc)} chars "
                                     f"(> {MAX_HOUSE_DESCRIPTION_CHARS}); move trigger phrases to the body")
        self.assertLessEqual(total, MAX_TOTAL_DESCRIPTION_CHARS,
                             f"all skill descriptions total {total} chars (> {MAX_TOTAL_DESCRIPTION_CHARS})")

    def test_always_on_offline_estimate_within_gate_limit(self) -> None:
        """scripts/gate.sh gates on the offline always-on estimate (name, description and
        when_to_use lines of every skill and agent, bytes / 4) against 1,370, which is about 1,800
        real tokens at the real/offline ratio 1.315 measured on 2026-11-02. The CLI figure depends
        on sign-in, so it only warns and never fails the gate."""
        gate = (ROOT / "scripts" / "gate.sh").read_text(encoding="utf-8")
        self.assertIn("MAX_ALWAYS_ON=1370", gate)
        self.assertIn("CLI_WARN_ALWAYS_ON=1800", gate)
        self.assertIn("2026-11-02", gate)
        cli = gate[gate.index('if [ -n "$cli_always" ]'):gate.index("EOF_DETAILS")]
        self.assertNotIn("ok=0", cli, "the claude plugin details figure must never fail the gate")
        total = 0
        for path in skill_files() + agent_files():
            lines = path.read_text(encoding="utf-8").split("\n")
            end = lines.index("---", 1)
            total += sum(len(l.encode("utf-8")) + 1 for l in lines[1:end]
                         if l.startswith(("name:", "description:", "when_to_use:")))
        self.assertLessEqual(total // 4, 1370, f"offline always-on estimate ~{total // 4} (> 1,370)")

    def test_obstacles_block_is_only_in_lore(self) -> None:
        """The fenced 8-field Obstacles block lives in lore/obstacles.md alone. A skill or agent that
        pastes it (a fenced line starting `OBSTACLE:` / `BLOCKER:` ...) pays ~230 tokens per load and
        drifts from the canonical shape; it must carry the pointer plus the field names instead."""
        producers = []
        for path in skill_files() + agent_files():
            _, body = read_frontmatter(path)
            name = path.parent.name if path.name == "SKILL.md" else path.stem
            fenced = "\n".join(m.group(0) for m in re.finditer(r"(?ms)^[ \t]*(```|~~~).*?\1", body))
            with self.subTest(component=name):
                self.assertIsNone(OBSTACLE_FENCE_LINE.search(fenced),
                                  f"{name}: pastes the Obstacles fence; point to lore/obstacles.md instead")
            if re.search(r"return (?:the|an) Obstacles block", body):
                producers.append((name, body))
        # A pointer without the field names strands a dispatched unit that never read the lore.
        for name, body in producers:
            with self.subTest(component=name):
                self.assertIn("lore/obstacles.md", body, f"{name}: Obstacles pointer must link the lore")
                missing = [f for f in OBSTACLE_FIELDS if f not in body]
                self.assertFalse(missing, f"{name}: Obstacles pointer lacks field names {missing}")
        self.assertGreaterEqual(len(producers), 15, "most skills return the Obstacles block from the lore")

    def test_no_time_sensitive_prose_in_skills_or_agents(self) -> None:
        """A skill/agent body is a standing instruction. A point-in-time claim ("as of <date>",
        "currently …") reads as truth long after it stops being true, and the model follows it
        confidently. State durable facts; drop the timestamp."""
        for path in skill_files() + agent_files():
            _, body = read_frontmatter(path)
            name = path.parent.name if path.name == "SKILL.md" else path.stem
            hits = sorted({m.group(0).lower() for m in STALE_PHRASE.finditer(_strip_code(body))})
            with self.subTest(component=name):
                self.assertFalse(hits, f"{name}: time-sensitive phrasing {hits} — restate durably")

    def test_agents_do_not_request_subagent_blocked_tools(self) -> None:
        """Some tools are always stripped from a subagent (Task/Agent, AskUserQuestion, Workflow,
        EnterPlanMode, ScheduleWakeup, …). Requesting one is silently denied, so the agent's design
        secretly relies on a capability it never has. Catch it at authoring time, loudly."""
        for path in agent_files():
            fields, _ = read_frontmatter(path)
            tools = {t.strip() for t in fields.get("tools", "").split(",") if t.strip()}
            blocked = tools & SUBAGENT_BLOCKED_TOOLS
            with self.subTest(agent=path.stem):
                self.assertFalse(
                    blocked,
                    f"{path.stem} requests tools a subagent never receives: {sorted(blocked)}",
                )

    def test_agent_names_use_the_router_charset(self) -> None:
        """`magician:<name>` dispatch requires a name of lowercase letters/digits/hyphens with no
        leading hyphen and no ':'. A name outside the charset makes the agent un-dispatchable."""
        for path in agent_files():
            fields, _ = read_frontmatter(path)
            name = fields.get("name", "")
            with self.subTest(agent=path.stem):
                self.assertRegex(name, AGENT_NAME,
                                 f"{path.stem}: agent name {name!r} is outside the router charset")

    def test_disable_model_invocation_is_a_valid_boolean(self) -> None:
        """When a skill sets `disable-model-invocation` (command-only skills, to keep side-effecting
        skills out of the model's auto-invoke pool), the value must be a real boolean literal — a
        typo like `disable-model-invocation: ture` silently leaves the skill model-invocable."""
        for path in skill_files():
            fields, _ = read_frontmatter(path)
            val = fields.get("disable-model-invocation")
            if val is None:
                continue
            with self.subTest(skill=path.parent.name):
                self.assertIn(val, BOOL_LITERALS,
                              f"{path.parent.name}: disable-model-invocation={val!r} is not a boolean")

    def test_skill_bodies_have_no_monitor_or_npx_steps(self) -> None:
        """A skill body must not steer toward the grants `allowed-tools` forbids: no instruction to
        use the Monitor tool, and no package launcher (npx) in a command it tells Claude to run
        (an unpinned download-and-run). Prose may still name the rule, e.g. in /make-skill's
        checklist, so only code spans and fenced blocks are scanned for it."""
        monitor_tool = re.compile(r"\b(via|with|use|prefer) the \*{0,2}Monitor tool\b", re.I)
        code = re.compile(r"(?ms)^[ \t]*(```|~~~).*?\1|`[^`\n]*`")
        for path in skill_files():
            _, body = read_frontmatter(path)
            snippets = " ".join(m.group(0) for m in code.finditer(body))
            with self.subTest(skill=path.parent.name):
                self.assertIsNone(monitor_tool.search(body), f"{path.parent.name}: Monitor tool step")
                self.assertNotRegex(snippets, r"(^|[\s`(])npx\s", f"{path.parent.name}: package launcher")


class FlowStandardTests(unittest.TestCase):
    """Magician 5.1.0: the flow and question standards hold in every skill, not only in the ones a
    change touched. lore/gates.md and lore/questions.md are the rules; tests/claude/test_questions.py
    lints the questions themselves."""

    def test_all_twenty_three_skills_are_checked(self) -> None:
        # 25 until 6.0 merged scrutinize into critique and weave into build.
        self.assertEqual(len(skill_files()), 23, "update this count with the skill list")

    def test_every_skill_has_one_autonomy_paragraph_in_the_short_form(self) -> None:
        """F22, rule 18: `Gates: <list>. Everything else runs without asking.` in 40 words or fewer.
        Permission mechanics live in lore/autonomy.md, not in the paragraph."""
        for path in skill_files():
            _, body = read_frontmatter(path)
            name = path.parent.name
            with self.subTest(skill=name):
                headings = [m.group(2) for m in AUTONOMY_HEADING.finditer(FENCED.sub("", body))]
                self.assertTrue(all(h == "Autonomy" for h in headings),
                                f"{name}: the heading is exactly 'Autonomy', got {headings}")
                found = autonomy_paragraphs(body)
                self.assertEqual(len(found), 1, f"{name}: exactly one Autonomy paragraph, found {len(found)}")
                para = found[0].strip()
                self.assertTrue(para.startswith("Gates:"), f"{name}: the paragraph starts with 'Gates:'")
                self.assertRegex(para, AUTONOMY_FORM, f"{name}: Gates: <list>. Everything else runs without asking.")
                words = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", para).split()
                self.assertLessEqual(len(words), MAX_AUTONOMY_WORDS, f"{name}: {len(words)} words")

    def test_the_gate_list_agrees_with_the_gate_table(self) -> None:
        """A skill with no row in lore/gates.md "Gates by skill" has no gate, and says `Gates: none.`;
        a skill with a row names its gates."""
        gated = gated_skills()
        self.assertGreaterEqual(len(gated), 10, "the gate table was not parsed")
        for path in skill_files():
            _, body = read_frontmatter(path)
            name = path.parent.name
            found = autonomy_paragraphs(body)
            if len(found) != 1:
                continue    # reported by the form test
            says_none = found[0].strip().startswith("Gates: none.")
            with self.subTest(skill=name):
                self.assertEqual(says_none, name not in gated,
                                 f"{name}: 'Gates: none.' must match its rows in lore/gates.md")

    def test_no_completion_signal_tells_the_user_to_run_a_skill(self) -> None:
        """F19, rule 17: a signal states the result. At most one `Next:` line, and no `Run /...`."""
        for path in skill_files():
            signal = completion_signals(path.read_text(encoding="utf-8"))
            name = path.parent.name
            with self.subTest(skill=name):
                self.assertTrue(signal.strip(), f"{name}: no '## Completion Signal' section")
                self.assertNotIn("Run /", signal, f"{name}: the signal dispatches the user")
                self.assertIsNone(RUN_A_SKILL.search(signal), f"{name}: the signal dispatches the user")
                self.assertLessEqual(signal.count("Next:"), 1, f"{name}: more than one 'Next:' line")

    def test_no_allowed_tools_line_names_task(self) -> None:
        """The subagent tool is `Agent`. `Task` is the old name and must not come back in a grant."""
        for path in skill_files():
            fields, _ = read_frontmatter(path)
            line = fields.get("allowed-tools", "")
            with self.subTest(skill=path.parent.name):
                self.assertIsNone(re.search(r"\bTask\b", line), f"{path.parent.name}: allowed-tools names Task")

    def test_ask_first_phrases_are_gone_from_every_skill_file(self) -> None:
        """F2 and F3: the phrases that forced ceremony on small work and one question per turn."""
        for path in sorted(SKILLS.rglob("*.md")):
            text = path.read_text(encoding="utf-8").lower()
            rel = path.relative_to(ROOT).as_posix()
            for phrase in BANNED_PHRASES:
                with self.subTest(file=rel, phrase=phrase):
                    self.assertNotIn(phrase, text)

    def test_the_helpers_catch_the_old_forms(self) -> None:
        old = ("## Autonomy — approve the plan, then run\n\nOnce the spec is settled, run the phases.\n\n"
               "## Completion Signal\n\n\"All behaviors covered. Run /check.\"\n")
        self.assertEqual([m.group(2) for m in AUTONOMY_HEADING.finditer(old)], ["Autonomy — approve the plan, then run"])
        self.assertIsNone(AUTONOMY_FORM.match(autonomy_paragraphs(old)[0]))
        self.assertIsNotNone(RUN_A_SKILL.search(completion_signals(old)))
        good = "**Autonomy.** Gates: none. Everything else runs without asking.\n"
        self.assertRegex(autonomy_paragraphs(good)[0], AUTONOMY_FORM)
        fenced_only = "```\n## Autonomy\n\nnot a paragraph of this skill\n```\n"
        self.assertEqual(autonomy_paragraphs(fenced_only), [])
        self.assertRegex("Gates: a, b. Everything else runs without asking, wave after wave. See [x](y.md).", AUTONOMY_FORM)
        self.assertIsNone(AUTONOMY_FORM.match("Gates: a. Everything else runs without asking. The check commands are pre-approved."))


class FinalFixProseTests(unittest.TestCase):
    """Final fix list (6.0.0, after the A/B simulations and the five critics): one assertion group per
    prose item, named by its id. Each failed on commit b84b431."""

    @staticmethod
    def read(rel: str) -> str:
        return (ROOT / rel).read_text(encoding="utf-8")

    def grants(self, skill: str) -> str:
        return self.read(f"skills/{skill}/SKILL.md").split("---", 2)[1]

    def test_a1_deliver_notes_say_what_deliver_pre_approves(self) -> None:
        notes = self.read("skills/deliver/references/phase-notes.md")
        self.assertNotIn("has no `allowed-tools`", notes)
        self.assertIn("pre-approves only its record commands (`evidence check`, `run-state`, `ctx learn line`) and no file write", notes)
        for grant in ("Bash(evidence check *)", "Bash(run-state *)", "Bash(ctx learn line)"):
            self.assertIn(grant, self.grants("deliver"))

    def test_a2_the_ui_check_runs_only_for_a_ui_change_and_never_claims_a_browser_it_did_not_use(self) -> None:
        ui = self.read("skills/check/SKILL.md").split("## For UI Projects", 1)[1].split("\n## ", 1)[0]
        self.assertIn("Run this section only when the change touches UI", ui)
        self.assertIn("also in a UI project", ui)
        self.assertIn("start no dev server and no browser", ui)
        self.assertNotIn("If the project has a UI:", ui)
        self.assertIn("**Without Playwright there is no browser check.**", ui)
        self.assertIn("UI: not verified in a browser (Playwright unavailable)", ui)
        self.assertIn("Request each changed route", ui)
        self.assertIn('Never report "golden path ok" from this', ui)
        summary = self.read("skills/check/SKILL.md").split("### 5. Evidence Collection", 1)[1].split("\n## ", 1)[0]
        self.assertIn("not touched by this change", summary)
        self.assertIn("not verified in a browser", summary)

    def test_a5_small_fixes_surface_the_learning_line_and_the_user_declines(self) -> None:
        for skill in ("tdd", "check", "diagnose", "build", "critique", "deliver", "land"):
            body = self.read(f"skills/{skill}/SKILL.md")
            with self.subTest(skill=skill):
                self.assertIn("Bash(ctx learn line)", self.grants(skill))
                signal = completion_signals(body)
                self.assertRegex(signal, r"In a top-level interactive run, run `ctx learn line` last")
        lore = self.read("lore/memory.md")
        self.assertIn("Session start adds at most two lines", lore)
        self.assertNotIn("Session start adds one line of counts.", lore)
        self.assertIn("`/deliver`, `/build`, `/critique`, `/land`, `/tdd`, `/check` and `/diagnose`", lore)
        self.assertRegex(lore, r"\*\*The line\.\*\* `ctx learn line` writes it[^\n]*Example: ``Noticed \d+× across \d+ sessions: [a-z:-]+\. "
                               r"`/magician:remember lessons` shows a one-line rule to add\.``")
        # the example is the wording tools/ctx prints, so the two cannot drift apart
        ctx = (ROOT / "tools" / "ctx").read_text(encoding="utf-8")
        self.assertIn("`/magician:remember lessons` shows a one-line rule to add.", ctx)
        self.assertRegex(ctx, r"Noticed \{[^}]*\}× across \{[^}]*\} sessions: \{[^}]*\}\. ")
        self.assertRegex(lore, r"\*\*Quiet\.\*\*[^\n]*stays pending[^\n]*does not block the next one")
        self.assertIn("a session never runs `ctx learn decline` on its own judgement", lore)
        self.assertIn("`ctx signal --list` prints the vocabulary", lore)
        for name in ("`pending` (one line", "`stats.json` (the counters"):
            self.assertIn(name, lore)
        step3 = next(l for l in self.read("skills/remember/references/maintenance.md").splitlines() if l.startswith("3. Read the target first."))
        self.assertNotIn("run `ctx learn decline <key>`", step3)
        self.assertIn("Do not decline on your own judgement", step3)
        threshold = "at least 3 times across at least 2 sessions within 30 days"
        for rel in ("lore/memory.md", "skills/remember/SKILL.md", "skills/remember/references/maintenance.md"):
            with self.subTest(threshold=rel):
                self.assertIn(threshold, self.read(rel))
        self.assertNotIn("The same key 3 times across 2 sessions", self.read("skills/remember/SKILL.md"))

    def test_a6_the_correction_chain_is_specified_step_by_step(self) -> None:
        lore = self.read("lore/memory.md").split("## Signals", 1)[1].split("\n## ", 1)[0]
        for needle in ("**The prompt hook only points.**", "It stores nothing", "**The model records.**",
                       "Recording rests on the model", "**Permission.**", "goes through the normal permission prompt",
                       "**Once per session.** A key counts at most once per session", "**The folder.**",
                       "`ctx` creates `.workspace/local/memory/` itself", "`git check-ignore`"):
            with self.subTest(needle=needle):
                self.assertIn(needle, lore)
        ledger = next(l for l in self.read("lore/memory.md").splitlines() if l.startswith("- **Ledger.**"))
        self.assertIn("`{key, status, day, session}`", ledger)

    def test_a7_no_screen_template_sends_the_user_to_the_terminal(self) -> None:
        text = self.read("skills/spec/references/visual-companion.md")
        self.assertNotRegex(text, r"(?i)reply in the terminal")
        self.assertNotIn("Your pick is recorded as you select it", text)
        closing = re.findall(r'(?ms)^<div class="actions">\n(.*?)^</div>', text)
        self.assertGreaterEqual(len(closing), 3)
        for block in closing:
            with self.subTest(block=block.strip()[-70:]):
                self.assertIn("Claude continues from there.", block)
                self.assertRegex(block, r"press Send choice|Press Approve")

    def test_a8_the_mockup_gate_is_on_the_page_when_the_companion_runs(self) -> None:
        ui = self.read("skills/spec/references/ui-design.md").split("## 4. Show it and ask once", 1)[1].split("\n## ", 1)[0]
        companion = next(l for l in ui.splitlines() if l.startswith("- **Local companion:**"))
        self.assertIn("make no `AskUserQuestion` call", companion)
        self.assertIn("--gate mockup --kind approve", companion)
        self.assertIn("feedback field", companion)
        ask = next(l for l in ui.splitlines() if 'header: "Mockup"' in l)
        self.assertTrue(ask.startswith("**The chat gate, on every surface but the local companion.**"), ask[:80])
        self.assertNotRegex(ui, r"(?m)^Then call `AskUserQuestion`")
        mode = self.read("skills/spec/references/design-mode.md")
        self.assertIn("the user types the direction into the feedback field", mode)

    def test_a9_v10_v11_one_rule_for_brand_md_the_mockup_file_and_no_tool_look(self) -> None:
        ui = self.read("skills/spec/references/ui-design.md")
        vc = self.read("skills/spec/references/visual-companion.md")
        tokens = self.read("skills/spec/references/design-tokens.md")
        self.assertIn("**Tokens and `brand.md`, one rule.** When the app has tokens, import them and write neither file", ui)
        self.assertIn("They also go into `brand.md` when ui-design.md writes one, which is only for an app with no tokens of its own", vc)
        self.assertNotIn("Three lines, in the chat and in `brand.md`:", vc)
        self.assertIn("when the app has no design tokens of its own", self.read("skills/spec/references/brand-book.md"))
        # V10
        self.assertNotIn("Write one CSS and HTML pair per page", vc)
        self.assertIn("a mockup is one file pair, and each screen the spec names is a section", vc)
        self.assertIn("only when the user asks to click through separate pages", vc)
        self.assertIn("only when the user asks to click through separate pages", ui)
        # V11
        for rel, text in (("ui-design.md", ui), ("design-tokens.md", tokens)):
            with self.subTest(file=rel):
                self.assertNotRegex(text, r"Ship a (`\[data-theme\]` )?light and dark (switch|toggle)")
                self.assertRegex(text, r"(?i)theme switch[^\n]*(unless|only when) the product has one")
        for fixed in ("--radius-control:4px", "--dur:120ms", "--step-0:1rem", 'system-ui,-apple-system,"Segoe UI"'):
            with self.subTest(fixed=fixed):
                self.assertNotIn(fixed, tokens)
        self.assertNotIn("pick one of the above", self.read("skills/spec/references/design-principles.md"))
        self.assertIn("write the direction from the brief", self.read("skills/spec/references/design-principles.md"))

    def test_a12_the_wait_costs_one_prompt_per_run_at_most(self) -> None:
        for rel in ("skills/spec/references/design-mode.md", "skills/breakdown/references/live-loop.md"):
            text = self.read(rel)
            with self.subTest(file=rel):
                plugin, monitor = text.index("**Plugin monitor"), text.index("**One `Monitor` for the")
                self.assertLess(plugin, monitor, "the rung with no prompt comes first")
                self.assertRegex(text, r"start no reader and no `Monitor`")
                self.assertRegex(text, r"do not start (a `Monitor`|one) per gate")
                self.assertRegex(text, r"(?i)claude code asks once before it opens the browser")
        self.assertIn("The wait costs at most one permission prompt in a run", self.read("lore/progression.md"))
        arch = self.read("skills/spec/references/architecture.md")
        self.assertIn("Skip the check unless the user asks for a rendered `.svg` file", arch)
        self.assertNotIn("render it only when `mmdc` (the Mermaid CLI) is already on PATH. Check with", arch)

    def test_a14_the_typed_answer_value_and_the_page_after_it_are_specified(self) -> None:
        mode = self.read("skills/spec/references/design-mode.md")
        self.assertIn("--gate mockup --choice approve", mode)
        self.assertIn("The `--choice` value of a decision gate is the option's `data-choice` key", mode)
        for rel in ("skills/spec/references/design-mode.md", "skills/breakdown/references/live-loop.md", "lore/progression.md"):
            with self.subTest(file=rel):
                self.assertRegex(self.read(rel), r'the page shows "Answered in the terminal" at its next refresh,\s+before any click')

    def test_a15_the_plan_page_carries_the_branch_choice(self) -> None:
        loop = self.read("skills/breakdown/references/live-loop.md")
        for value in ("`approve`", "`approve-stay`", "`approve-build`"):
            with self.subTest(value=value):
                self.assertRegex(loop, rf"(?m)^\| {value} \| \*\*")
        self.assertIn("**Approve, stay on this branch**", loop)
        self.assertRegex(loop, r"`approve-stay` keeps the current branch, any other value takes the worktree")
        self.assertIn("`plan.approved {v, steps, choice}`", loop)

    def test_a16_w1_the_session_works_in_the_worktree_and_state_stays_with_the_main_checkout(self) -> None:
        move = "with the worktree as the working directory (`cd <worktree> && …`)"
        for rel in ("skills/worktree/SKILL.md", "skills/deliver/SKILL.md", "skills/build/SKILL.md", "lore/progression.md"):
            text = self.read(rel)
            with self.subTest(file=rel):
                self.assertIn(move, text)
                self.assertRegex(text, r"(?i)run state and evidence stay with the main checkout")
        step6 = next(l for l in self.read("skills/worktree/SKILL.md").splitlines() if l.startswith("6. **Confirm**"))
        self.assertIn("`evidence` hashes the worktree's own head and tree", step6)
        self.assertIn("Do not copy `run.json`", step6)
        self.assertNotIn("The build continues in the worktree and reads the spec and plan there.", step6)

    def test_a17_review_depth_rules_agree(self) -> None:
        skill = self.read("skills/critique/SKILL.md")
        self.assertNotIn("At Deep or Exhaustive, or on unfamiliar ground, invoke `/research` first", skill)
        self.assertIn("Depth alone never calls for `/research`", skill)
        self.assertIn("only when the change is on unfamiliar ground or names a library decision", skill)
        depth = self.read("skills/critique/references/depth-and-research.md")
        self.assertIn("A Deep review of familiar code needs no `/research` run", depth)
        self.assertNotIn("| yes — external docs/domain when unfamiliar |", depth)
        fix = self.read("skills/critique/references/fix.md")
        self.assertRegex(fix, r"a High-tier change dispatches its lenses fresh at any size, so its re-review is never inline")
        step2 = self.read("skills/land/SKILL.md").split("### 2. Final check", 1)[1].split("\n### ", 1)[0]
        self.assertIn("High tier: run `/check --force` even when `evidence check` exits 0", step2)
        step6 = next(l for l in self.read("skills/deliver/SKILL.md").splitlines() if l.startswith("6. "))
        self.assertIn("only for a library or vendor choice the repository has not made", step6)
        self.assertIn("is an Approaches row in `/spec`", step6)

    def test_w10_spec_takes_an_approved_contract(self) -> None:
        spec = self.read("skills/spec/SKILL.md")
        args = spec.split("## Arguments", 1)[1].split("\n## ", 1)[0]
        self.assertRegex(args, r"(?m)^- `--contract <path>`:[^\n]*is the approved spec\. Skip steps 2 and 4")
        self.assertIn("--contract <path>", spec.split("---", 2)[1])
        self.assertIn("`/spec --contract <contract path>` only when the UX changes", self.read("skills/migrate/SKILL.md"))
        self.assertIn("`/spec --contract <contract path>`", self.read("skills/migrate/references/delivery.md"))

    def test_w12_no_internal_project_wording_or_old_names_in_shipped_text(self) -> None:
        for path in [*sorted((ROOT / "skills").glob("**/*.md")), *sorted((ROOT / "lore").glob("*.md")), *sorted((ROOT / "agents").glob("*.md"))]:
            text = path.read_text(encoding="utf-8")
            with self.subTest(file=str(path.relative_to(ROOT))):
                self.assertNotRegex(text, r"(?i)owner's probe|probe P1\b")
                self.assertNotIn("divine-review.md", text)
        self.assertIn(".workspace/local/critique-review.md", self.read("skills/critique/references/report-format.md"))

    def test_u4_companion_tools_are_called_by_their_full_path(self) -> None:
        """tools/companion/* and scripts/* get no PATH launcher (scripts/tools-path.sh links only the
        top-level files of tools/), and the grants are the full-path form. A bare call is neither on
        PATH nor pre-approved."""
        bare = re.compile(r"(?<![/\w.-])(?:wait-event (?:open|done|resolve|status|pause)\b|wait-event <state|"
                          r"vc-st(?:art|op)\.sh <|gate-watch\.sh\b(?! \())")
        launchers = {p.name for p in (ROOT / "tools").iterdir() if p.is_file()}
        self.assertNotIn("wait-event", launchers)
        self.assertIn("run-state", launchers)
        for path in [*sorted((ROOT / "skills").glob("**/*.md")), *sorted((ROOT / "lore").glob("*.md"))]:
            text = path.read_text(encoding="utf-8")
            hits = []
            for m in bare.finditer(text):
                before = text[max(0, m.start() - 60):m.start()]
                if before.endswith(("tools/companion/", "/scripts/", "scripts/")):
                    continue
                hits.append(text[max(0, m.start() - 30):m.end() + 20].replace("\n", " "))
            with self.subTest(file=str(path.relative_to(ROOT))):
                self.assertEqual(hits, [], "a companion tool is called by bare name")
        self.assertIsNotNone(bare.search("run `wait-event done <state-dir>`"))
        self.assertIsNotNone(bare.search("Run `vc-stop.sh <design-dir>`"))
        spec = self.read("skills/spec/SKILL.md")
        self.assertIn("`${CLAUDE_PLUGIN_ROOT}/tools/companion/wait-event done <state-dir>`", spec)

    def test_u6_u7_bundled_commands_are_named_truthfully(self) -> None:
        tpl = self.read("skills/setup/references/file-templates.md")
        self.assertIn("`simplify` replaces the bundled `/simplify`", tpl)
        report = self.read("skills/critique/references/report-format.md")
        self.assertIn("Name the bundled `/simplify` only when the project has no `.claude/skills/simplify/SKILL.md`", report)
        scan = self.read("skills/security-scan/SKILL.md")
        self.assertRegex(scan, r"bundled `/security-review` is the lighter choice[^\n]*whole codebase, the dependencies and the git history")

    def test_w2_an_ignored_workspace_is_detected_before_the_worktree_and_the_commit(self) -> None:
        for skill in ("breakdown", "worktree", "land"):
            with self.subTest(skill=skill):
                self.assertIn("Bash(git check-ignore -q *)", self.grants(skill))
                self.assertIn("git check-ignore -q", self.read(f"skills/{skill}/SKILL.md").split("---", 2)[2])
        self.assertIn("`.workspace/` is git-ignored (the Private workspace mode of `/setup`)",
                      self.read("skills/spec/references/after-approval.md"))
        worktree = self.read("skills/worktree/SKILL.md")
        self.assertIn("When every path is ignored", worktree)
        self.assertIn("absolute paths of the spec and the plan folder in the main checkout", worktree)


if __name__ == "__main__":
    unittest.main()
