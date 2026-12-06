# /research — the one question

`/research` asks at most one question per run. The standard is [`lore/questions.md`](../../../lore/questions.md). Sources, depth, output format, save location and the commit message are never asked: [`SKILL.md`](../SKILL.md) states their defaults.

Ask only when all three hold:

1. The first read-only pass is done.
2. What is missing is something only the user knows: which of two meanings they intend, or the decision the research serves.
3. The answer changes which sources you read or what you conclude.

The question text cites one fact you found. Give 2 to 4 options that exclude each other, the recommended one first. Do not add an option that only defers typing: the tool already offers free text. A dispatched run does not ask. It returns `NEEDS_CONTEXT` with the question.

## Shape: two meanings

Adapt the text and the labels to what you found.

```json
{
  "questions": [
    {
      "question": "\"Rate limiting\" appears in two places here: `api/limits.py` caps requests per user, and `workers/queue.py` caps jobs per tenant. Which one is the research for?",
      "header": "Scope",
      "multiSelect": false,
      "options": [
        {
          "label": "Requests per user (Recommended)",
          "description": "The API cap in api/limits.py; your message mentions 429 responses."
        },
        {
          "label": "Jobs per tenant",
          "description": "The queue cap in workers/queue.py."
        },
        {
          "label": "Both",
          "description": "One report with a section for each; about twice the reading."
        }
      ]
    }
  ]
}
```

## Shape: the decision the research serves

```json
{
  "questions": [
    {
      "question": "Three libraries fit, and they differ most on bundle size and on server rendering. Which matters more for this choice?",
      "header": "Priority",
      "multiSelect": false,
      "options": [
        {
          "label": "Bundle size (Recommended)",
          "description": "The repo ships a client-only SPA, so server rendering is unused today."
        },
        {
          "label": "Server rendering",
          "description": "Weigh SSR support first, for a planned move off the SPA."
        }
      ]
    }
  ]
}
```

## Not questions

- **A document the request names without a path.** Search the working directory for it first. Ask only when two files match, and name both.
- **context7 is not installed.** Continue with the web, say so in the findings, and print the command once for the user to run: `claude mcp add --transport http context7 https://mcp.context7.com/mcp` (queries go to mcp.context7.com; it takes effect in a new session). Do not run it: it changes Claude Code's MCP configuration.
- **What to do next.** One `Next:` line in the closing message, never a question.
