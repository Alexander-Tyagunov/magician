# Magician HUD

An optional, experimental add-on for the [magician](../../README.md) plugin. It draws two things inside Claude Code and does nothing else.

- **Status band** above the prompt: how full the context window is, a context-rot warning from 80 %, the reasoning effort, the model, the git branch and the session cost.
- **Workflow pane** beside the transcript: the current phase and wave from `.workspace/local/session-state.md`, the number of running workers, and the last three subagents that started. The pane opens only while there is something to show.

The HUD is a Claude Code mod. Mods are a research preview, so the events and methods it uses can change between Claude Code releases. The magician core plugin does not load it and does not need it. Every skill, agent and hook works the same without the HUD.

## What it runs and reads

A mod is code that runs inside Claude Code with your permissions, outside the sandbox. This one is small on purpose, and `claude plugin validate extras/magician-hud` lists every call it makes.

| It does | Detail |
|---|---|
| Runs one command | `git branch --show-current`, with a 2 second limit. No other process. |
| Reads one file | `.workspace/local/session-state.md` in the project, for the phase and wave lines. |
| Reads session figures | Context fill, cost, model and the list of running subagents, through the mods API. |
| Draws | The band and the pane. |

It writes no file, makes no network request, stores nothing between sessions, and never answers for a tool call, a permission check or a subagent start. Each hook hands its event on unchanged. The confirm for risky shell commands that the 5.0 mod carried is gone from the HUD: the core plugin's own guard hook now asks you directly, in every surface.

## Requirements

Claude Code 2.1.330 or later, in the terminal, the Desktop app's Code tab or the VS Code extension. Sessions on a Team or Enterprise login may pass over a mod that a user installed; ask your administrator.

## Install

The HUD ships in the same marketplace as magician.

```
/plugin marketplace add Alexander-Tyagunov/magician
/plugin install magician-hud@magician
```

Run `/reload-plugins`, or start a new session. `/plugin` then shows `1 mod active · magician-hud`.

## Turn it off

Disable or uninstall `magician-hud` on the Installed tab of `/plugin`. There is no environment switch: the `MAGICIAN_MODS` variable that 5.0 used is no longer read.

## Tests

`claude plugin test extras/magician-hud` runs `hooks/register.test.ts` with no session and no network.

## Distribution

This plugin is distributed from the magician marketplace only (`/plugin marketplace add` of the magician repository). It is not submitted to the Claude plugin directory, so it ships no directory icon: the `ICON_MISSING` note that `claude plugin validate --strict` prints for it is expected and changes nothing.

## License

MIT, the same as magician.
