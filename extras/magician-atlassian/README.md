# Magician Atlassian

An optional add-on for the [magician](../../README.md) plugin. It gives Claude Code eight Jira and Confluence tools through a small MCP server that runs on your machine. The magician core does not load it and does not need it. The `/jira` and `/confluence` skills of the core work the same with or without this plugin.

If you do not want an API token in a file or in the shell environment, install this plugin. Claude Code keeps the token in your system's secure credential store and hands it to this plugin's server process only. A command that Claude runs through Bash, such as a test run, cannot read it.

## What it reads and sends

| It does | Detail |
|---|---|
| Runs one process | `python3 server/atlassian_mcp.py`, started by Claude Code. Python 3 standard library only. It uses `curl` for the request when `curl` is installed. Without `curl` it makes the request itself and honours `HTTPS_PROXY` and `NO_PROXY` (an `http://` proxy only). |
| Reads | The six settings below, from its own process environment. No file, no repository content, no other environment variable. |
| Sends | HTTPS requests to the Jira base URL and the Confluence base URL that you enter, and to no other host. Each request carries your token in the `Authorization` header. A read sends an issue key, a page id, or the JQL or CQL text. A write sends the comment text or the transition id. |
| Writes | Nothing on disk. No cache, no log file. |

Plain `http://` is refused and a redirect is never followed. The token is never printed in a result, an error or a log line. Text from a ticket or a page is cut to a fixed length and cleaned of control and hidden characters. It is labelled as untrusted data before Claude reads it.

## Tools

| Tool | Kind |
|---|---|
| `jira_get_issue`, `jira_search`, `jira_my_open_issues` | read |
| `confluence_get_page`, `confluence_search` | read |
| `jira_add_comment`, `jira_transition_issue`, `confluence_add_comment` | write |

A product with an empty base URL lists no tools. With no settings the server lists zero tools and adds nothing to the context. Claude Code asks for your permission before a write tool runs, and the prompt shows the exact comment or transition.

## Requirements

Claude Code 2.1.330 or later and `python3` on your `PATH`.

## Install

The plugin ships in the same marketplace as magician.

```
/plugin marketplace add Alexander-Tyagunov/magician
/plugin install magician-atlassian@magician
/plugin configure magician-atlassian
```

Fill in the fields for the products you use. Then run `/reload-plugins` or start a new session.

| Setting | Value |
|---|---|
| Jira base URL | `https://<site>.atlassian.net`, or your Jira Server or Data Center URL |
| Jira account email | Cloud only. Leave it empty for Server or Data Center |
| Jira API token | Cloud: an API token from id.atlassian.com. Server or Data Center: a personal access token |
| Confluence base URL | Cloud: `https://<site>.atlassian.net/wiki`. Server or Data Center: your Confluence URL |
| Confluence account email | Cloud only |
| Confluence API token | Leave it empty when Jira and Confluence are on one Cloud site: the Jira token is used |

With an email the server uses Basic authentication and the Cloud APIs. Without one it sends the token as a Bearer token and uses the Server and Data Center APIs.

## Turn it off

Disable or uninstall `magician-atlassian` on the Installed tab of `/plugin`. Magician itself does not change.

## Tests

`python3 -m unittest tests/claude/test_atlassian_mcp.py` from the repository root. The tests use a stub server on 127.0.0.1 and make no outside request.

## Distribution

This plugin is distributed from the magician marketplace only (`/plugin marketplace add` of the magician repository). It is not submitted to the Claude plugin directory, so it ships no directory icon: the `ICON_MISSING` note that `claude plugin validate --strict` prints for it is expected and changes nothing.

## License

MIT, the same as magician.
