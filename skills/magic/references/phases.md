# /magic — phase procedures

The full procedure for each phase of the router in [`SKILL.md`](../SKILL.md). Read the phase you are in. The run asks at most one question ([`questions.md`](questions.md)); everything else is inferred and stated.

## Phase 0 — Scope

### Step 0.1 — Classify

Read the user's message and classify the research without asking. The type selects the sources and the shape of the output.

| Type | Signals | Sources | Output shape |
|---|---|---|---|
| **Academic / scientific** | thesis, dissertation, paper, study, hypothesis, literature review, citation, journal | web, targeted at academic databases; named files | literature review or summary with citations, in the citation style the request names (APA 7 when it names none; say so) |
| **Software / tech library** | library name, version, API, framework, npm, Maven, pip, compatibility, SDK | context7, then the web; the repository when the question is about its use here | Markdown report with versions and doc references |
| **Financial / business** | revenue, Q1–Q4, KPI, margins, market share, P&L, report | named files through Read; the web for market context | executive summary, then data tables |
| **Document / file analysis** | a file path, .xlsx/.pdf/.docx, "this report", "this article" | the named files; no web unless asked | summary of the document, with page or sheet references |
| **This codebase** | "how does our … work", a symbol, a path, a subsystem | knowledge graph, grep and Read | Markdown report with `file:line` references |
| **General / strategic** | anything else | the web | Markdown report |

A request that names its own format ("as a table", "bullet notes", "an annotated bibliography") gets that format.

### Step 0.2 — Infer the depth

| Depth | When | Sources to reach |
|---|---|---|
| **Quick** | one factual lookup, or the request says quick, brief or "just check" | 2 |
| **Standard** | the default | 4 |
| **Deep** | the request says deep, thorough or exhaustive; or the findings feed an irreversible or costly decision (a migration, a vendor choice, a security question) | 6 |

The depth maps onto reasoning effort: quick ≈ `/effort low`, standard ≈ `/effort medium`, deep ≈ `/effort high` (`xhigh` for an exhaustive sweep). When the session is on an older model than the depth warrants, suggest an upgrade. Do not switch without saying so ([`lore/models.md`](../../../lore/models.md)).

### Step 0.3 — State the scope and start

One line, then go on without waiting:

> "Researching <topic>. Sources: <list>. Depth: standard (say `deep` to go further). Saving to `.workspace/shared/research/<topic>-<date>.md`."

Leave the save clause out when there is no workspace. The user changes any of it by saying so.

## Phase 1 — Route

### Step 1.1 — Broad web question

When the request is a broad question the web answers and `deep-research` is in the session's list of skills and commands, run `/deep-research <question>` as [`SKILL.md`](../SKILL.md#broad-web-questions-go-to-deep-research) says, then go to Phase 3 with its report. Otherwise go on.

### Step 1.2 — Library docs

Use context7 only for a software library, framework, package or version-compatibility question. It is available when `mcp__context7__resolve-library-id` is in your tool list. When it is not, continue with the web and follow "context7 is not installed" in [`questions.md`](questions.md#not-questions).

### Step 1.3 — Documents

Take the file paths from the request. For a document named without a path, search the working directory. Local documents are read with the built-in Read tool. No external service is involved.

## Phase 2 — Research execution

Run the inferred sources in parallel where possible. Take structured notes as you go.

### Step 2.1 — Web search

Use WebSearch with 2–4 targeted queries. Each search prompts unless the user already approved web search or runs in auto mode. Build queries from the public topic only: no private file contents, credentials or internal names. Tailor the queries to the research type.

**Academic / scientific topic** — prefix queries to target academic sources:

- `site:scholar.google.com <topic>` or `"<topic>" filetype:pdf journal`
- `arXiv <topic>` for STEM, CS, physics and math
- `PubMed <topic>` for biomedical and life sciences
- `IEEE "<topic>"` for engineering and electronics
- `ACM "<topic>"` for computer science
- The research question itself, as a direct query

**General / business topic** — standard targeted queries with specific terms, dates and named entities. Include news sources, industry reports and official publications.

For each query:

1. Formulate the query (academic-targeted or general, as above).
2. Call the WebSearch tool.
3. Extract key facts, quotes and sources. Note author, title, year and URL for every source, because citations in academic work need them.
4. Assess source credibility: peer-reviewed > institutional > reputable press > general web.

Fold the web findings into a running outline.

### Step 2.2 — Library docs via context7

Only for a software library or framework question (for example "what Spring Boot version supports Java 21?", "what is the current Axios API for interceptors?"). Do not query context7 for business reports, financial documents, articles or any non-library topic. context7 queries go to the context7 service, so use the public library name and a generic question. Use no private code and no internal names.

For each relevant library or framework:

1. Resolve the library id: call `mcp__context7__resolve-library-id` with the library name.
2. Query the docs: call `mcp__context7__query-docs` with the resolved id and a focused query.
3. Extract the relevant sections and cross-reference them with the other findings.

### Step 2.3 — Document and file analysis

This step uses the Read tool and no external service. For each file path, call Read, then extract what the document type calls for:

1. **Financial documents** (reports, P&L, balance sheets): key metrics, dates, figures, YoY comparisons, notable trends, risks, executive summary.
2. **Spreadsheets and data files** (.xlsx, .csv): headers, key rows, totals, trends, anomalies.
3. **Articles and research papers**: thesis, main arguments, evidence, conclusions, citations.
4. **Technical documents** (architecture docs, RFCs, specs): decisions, constraints, APIs, versions, dependencies.
5. **General business documents** (reports, memos, meeting notes): main points, action items, decisions made.

### Step 2.4 — Synthesis

Cross-reference all findings. Identify:

- Consensus points (several sources agree)
- Contradictions or gaps
- Key numbers, dates or facts
- Actionable insights or recommendations

## Phase 3 — Deliver and save

### Step 3.1 — Present the findings

Write the findings in chat, in Markdown, in the shape from Step 0.1. Include:

- The research question, restated in one sentence at the top
- Source attribution for web content, file references for local documents
- Fact and recommendation in separate sections
- A conclusion that answers the question or names the evidence it lacks

When the findings describe a system or a flow, add a Mermaid block (component diagram for structure, sequence diagram for a flow). An SVG is rendered next to it only when `mmdc` is already on PATH. Convention: [conjure's `architecture.md`](../../conjure/references/architecture.md).

Create a Claude Code **Artifact** only when the user asks for one. A **public** link is an outward sharing action: confirm it, keep the page account-private by default, and keep proprietary data, secrets and confidential source material off it.

### Step 3.2 — Save

When `.workspace/` exists, write the findings to `.workspace/shared/research/<topic>-<date>.md` with the Write tool (create the folder when needed). The write is pre-approved by this skill. With no workspace, write a file only when the request asks for one; that path goes through the normal permission prompt.

### Step 3.3 — Commit, on request only

Commit only when the request asks for it. Stage the one research file (`git add <path>` shows Claude Code's prompt), then `git commit -m "docs: add research findings"`. Do not ask about the message. Otherwise the file is committed with the feature it serves.

## Phase 4 — Close

Grade the findings against [`rubric.md`](rubric.md) and list unmet items. Print the Completion Signal.

Run standalone, add at most one `Next:` line, chosen from this table. It is a statement, never a question. Invoked by another skill, add none: return the artifact path and a 2–3 sentence summary, so the caller reads the full findings with no context loss ([`lore/subagent-context.md`](../../../lore/subagent-context.md)).

| Research was about | Next line |
|---|---|
| A feature or an API to build | `Next: /conjure <feature>` to design it, with the research path |
| An existing feature to port or replace | `Next: /transmute` with the research path as the dossier seed |
| A bug or an incident | `Next: /unravel <symptom>` |
| A security topic | `Next: /sentinel` |
| Performance | `Next: /accelerate <target>` |
| Anything else | no line |
