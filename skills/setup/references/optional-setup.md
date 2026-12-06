# setup — optional extras (step 9)

The setup call of [`../SKILL.md`](../SKILL.md) lists two extras. Write only the ones the user selected. Never overwrite a file that exists. Never install a hook or change a settings file: magician writes no user settings.

## North star

Write `.workspace/shared/north-star.md` with one paragraph of 120 words or fewer. Draft it from the README and the repository, show it in the closing message, and change it when the user says so. Do not ask for it in a separate question. With no README to draw on, write the template with its placeholder and say so. The paragraph says what the project is for, who it serves, and the one outcome that shows it works.

```markdown
# North star

<One paragraph: what this project is for, who it serves, and the one outcome that shows it works.>
```

`/deliver` Phase 0 and `/spec` read this file when it exists. The spec carries one line, `**North star:** fits` or `**North star:** conflicts because <reason>`.

## Cost attribution

Print these hints in chat and write nothing:
- Claude Code exports OpenTelemetry metrics, cost and tokens included, when the user turns on its telemetry setting. Set `OTEL_RESOURCE_ATTRIBUTES` (for example `team=payments,project=<repo>`) so the cost of each team and project shows up as its own series.
- `claude plugin details magician` prints magician's always-on token cost and the cost of each skill when invoked.
