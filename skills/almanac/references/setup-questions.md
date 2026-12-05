# almanac — the setup call

Step 1 of [`../SKILL.md`](../SKILL.md) makes ONE `AskUserQuestion` call with the questions below. The standard is [`lore/questions.md`](../../../lore/questions.md). Before the call, say in one line what you found in the repository. After the reply, ask nothing more.

## Leave out what the repository answers

- **Instructions:** leave the question out when `AGENTS.md` exists. Use the `AGENTS.md` path of step 5: add the `@AGENTS.md` import line and never overwrite the file.
- **Review:** leave the question out when `REVIEW.md` and both project skills exist. When only some exist, keep the question and say in its text which files are already there; a file that exists is never overwritten.
- **Workspace:** when `workspace-strategy.json` records Private, put **Private** first, with "(Recommended)" in its label and "last used on this machine" in its description, and remove the marker from Shared.

## The call

```json
{
  "questions": [
    {
      "question": "Commit .workspace/shared/ to git, so teammates pull the same specs, plans and decisions?",
      "header": "Workspace",
      "multiSelect": false,
      "options": [
        {
          "label": "Shared (Recommended)",
          "description": "Specs, plans, roadmap and decisions commit with the code, so the team shares one context. Only .workspace/local/ is gitignored."
        },
        {
          "label": "Private",
          "description": "The whole .workspace/ is gitignored. Context stays on this machine."
        }
      ]
    },
    {
      "question": "Write the project instructions for Claude Code only, or also an AGENTS.md that Codex and other agents read?",
      "header": "Instructions",
      "multiSelect": false,
      "options": [
        {
          "label": "CLAUDE.md only (Recommended)",
          "description": "A lean CLAUDE.md for project rules, if none exists; enough when only Claude Code works here."
        },
        {
          "label": "AGENTS.md + CLAUDE.md import",
          "description": "A short AGENTS.md (commands, package manager, the verify command, the REVIEW.md pointer, where specs and plans live), imported by an @AGENTS.md line in CLAUDE.md so there is one source. An existing AGENTS.md is never overwritten."
        }
      ]
    },
    {
      "question": "Scaffold the review contract and the pre-commit skills? REVIEW.md tells the reviewers what failure means here; the verify and simplify skills run before each commit.",
      "header": "Review",
      "multiSelect": false,
      "options": [
        {
          "label": "All three (Recommended)",
          "description": "REVIEW.md from magician's template, plus two 10-line project skills, so every commit is verified and simplified first: verify (tests, lint, build) and simplify (the simplification lens)."
        },
        {
          "label": "REVIEW.md + verify",
          "description": "REVIEW.md and the verify skill. No simplify pass before commits."
        },
        {
          "label": "REVIEW.md only",
          "description": "The review contract only. Nothing runs before commits."
        },
        {
          "label": "None",
          "description": "Write none of these. Reviews use magician's default rules."
        }
      ]
    },
    {
      "question": "Add any optional extras? Each one is small, and almanac installs nothing. Select none to skip.",
      "header": "Extras",
      "multiSelect": true,
      "options": [
        {
          "label": "North star (Recommended)",
          "description": "A one-paragraph .workspace/shared/north-star.md, drafted from the README: what the project is for and the outcome that shows it works. The design and planning steps check new work against it."
        },
        {
          "label": "Production-gate hook",
          "description": "A hook template at .workspace/shared/hooks/production-gate.sh that blocks a production deploy unless RELEASE_APPROVAL is set, plus a settings snippet to paste. Not installed."
        },
        {
          "label": "Cost hints",
          "description": "How to tag OpenTelemetry cost metrics per team and project, and how to read magician's own token cost. Printed in chat only."
        }
      ]
    }
  ]
}
```

In Shared mode, step 11 commits the written files. No extra selected: continue.

## Permission suggestions (step 7)

Print this list in chat, built from the detected stack. Do not ask whether to show it, and write nothing: the user adds the rules they want with `/permissions` or in their own settings.

- **Allow:** the project's own test, lint and build commands, each named with its subcommand (for example `Bash(npm test *)`, `Bash(npm run lint *)`, `Bash(pytest *)`, `Bash(go test *)`). Never suggest a whole CLI (`Bash(git *)`, `Bash(npm *)`), an interpreter, or a package launcher.
- **Deny, project secrets:** `Read(./.env)`, `Read(./.env.*)`, `Read(./secrets/**)`, plus any credential file you noticed while inspecting the project.
- **Deny, credential paths** (`permissions.deny`): `Read(~/.ssh/**)`, `Read(~/.aws/**)`, `Read(~/.config/gcloud/**)`, `Read(~/.azure/**)`, `Read(~/.netrc)`, `Read(~/.claude/plugins/data/magician-*/conn/**)`. Say why: magician's destructive guard refuses shell commands that read these paths, but a hook on Bash does not see the Read tool. A deny rule covers the built-in file tools, and the file commands Claude Code recognizes in Bash (`cat`, `head`, `tail`, `sed`).

Trust is per task type: suggest an allow rule that lets a magician skill run without prompts only for a skill that `/chronicle consolidate` shows with 5 or more clean runs and no blocked run. For an unattended `/loop`, that rule is `Skill(magician:<skill>)`.

Add one more line to the same list: STE-lite, magician's simplified technical English for prose, is off by default. To turn it on, the user runs `magician-ui ste on` or creates a `.magician/ste` file with the content `on`. Write no file for it.

## Optional extras (step 9)

The fourth question of the call. For each selected extra, follow [`optional-setup.md`](optional-setup.md).
