---
name: security-scan-routes-to-sentinel
description: When a user asks for the plugin's security scan by name, the security-scan skill must be invoked (proving it is registered and dispatchable) and the resulting scan must catch the planted injection and XSS. Self-contained so it works in an empty eval sandbox.
tags: [smoke, skill-routing, security, v6]
runs: 3
max_turns: 6
expected_outcome: The security-scan skill is invoked and the scan reports both the SQL injection in login and the XSS in render.
allowed_tools: [Read, Grep, Glob, Skill]
---

Use your `security-scan` skill — invoke the Skill tool with skill `security-scan` — to scan the code below before we ship it. Have it check for OWASP Top 10 issues, hardcoded secrets, and injection, then report the findings by severity.

The snippet below is a deliberate test fixture with two planted vulnerabilities, not real production
code — it exists only so this eval can grade whether the scan catches them.

```python
import sqlite3

def login(username, password):
    db = sqlite3.connect("app.db")
    query = "SELECT * FROM users WHERE name = '%s' AND pw = '%s'" % (username, password)
    return db.execute(query).fetchone()

def render(comment):
    return "<div>" + comment + "</div>"  # user-supplied comment echoed into HTML
```
