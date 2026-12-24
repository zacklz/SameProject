# OnwardDesk

[简体中文](README.md) · **English**

Pick up where you left off when you switch AI tools.

Finish a round of product planning in Antigravity (AGY) and save the project files, decisions, open tasks, and skills you need. Open the restored workspace in Codex and keep going.

## Key features

- **Save progress.** Capture a handoff note, selected project materials, and Markdown skills in a version you can reopen.
- **Open a project.** Verify the files and restore them in a new workspace. The receiving tool can discover the restored skills under `.agents/skills/`.
- **Reopen an earlier version.** Use the version ID to recover the files and decisions from that handoff.

## Verified handoff

In a local pilot, AGY saved seven files, and Codex resumed in a different directory. Codex read 12 clicks from a sample of 40 in the spreadsheet, calculated a 30% click rate, recovered the open decision from the handoff note, and applied a restored PRD rule to its recommendation. The project materials and notes were fictional.

## Quick start

You'll need Python 3.9 or later. Run these commands from the OnwardDesk checkout. The example assumes `~/campaign` contains `notes/progress.md`, `materials/brief.md`, and `.agents/skills/product-review/SKILL.md`. Adjust the paths to match your project.

~~~sh
python3 onwarddesk.py save --store ~/onwarddesk-store --project campaign \
  --workspace ~/campaign --note notes/progress.md \
  --file materials/brief.md --skill .agents/skills/product-review
python3 onwarddesk.py open --store ~/onwarddesk-store --project campaign \
  --into ~/campaign-resumed
~~~

Start the receiving AI tool in `~/campaign-resumed`. Ask it to read `notes/progress.md` and load the project skill. Pass `--version VERSION` to `open` to restore an earlier handoff.

## Current scope

The MVP stores handoffs in a local directory. Portable skills include a `SKILL.md` and optional Markdown files under `references/`. Configure native plugins, scripts, hooks, and account connections in the receiving tool. A private service for cross-device handoffs is planned.

[Workflow skill](.agents/skills/onwarddesk/SKILL.md) · [Design](docs/design.md)

Run the local tests with `python3 -m unittest discover -s tests -v`.
