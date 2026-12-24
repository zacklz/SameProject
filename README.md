# OnwardDesk

Pick up where you left off, in any supported AI tool.

Save your progress after planning a campaign in Antigravity. Open the same project in Codex and pick up the decisions, open tasks, source documents, and skills you need to continue.

## What you can do

- **Open a project.** Find the latest progress, decisions, open tasks, and related materials.
- **Save progress.** Record what changed and link the materials needed for the next session.
- **View history.** Review earlier updates and versions of shared files.

Tools on the same computer can open your existing folders. Across devices, an optional private service would provide handoff notes, selected files, and reusable skill packages. Links to documents, designs, and code take you to the originals.

## Try the local MVP

OnwardDesk requires Python 3.9 or newer and uses the standard library. Run these commands from the OnwardDesk checkout, replacing the example paths with yours.

~~~sh
python3 onwarddesk.py save --store ~/onwarddesk-store --project campaign \
  --workspace ~/campaign --note notes/progress.md \
  --file materials/brief.md --skill .agents/skills/product-review
python3 onwarddesk.py open --store ~/onwarddesk-store --project campaign \
  --into ~/campaign-resumed
~~~

Save includes only the note, files, and skills you list. Open verifies the recorded file checksums and creates a new workspace. Start the receiving AI tool in that workspace to read the note and discover the restored skill. Add `--version` to open an earlier handoff.

The portable skill format is a `SKILL.md` with optional Markdown files in `references/`. Set up host-specific plugins, scripts, hooks, and account connections through the target tool. [OnwardDesk workflow skill](.agents/skills/onwarddesk/SKILL.md)

Run the local checks with `python3 -m unittest discover -s tests -v`.

## Project status

The local MVP is implemented. Cross-device sharing through a private service is planned. [Design and first milestone](docs/design.md)

## 中文简介

OnwardDesk 让你换一套 AI 工具也能继续同一个项目，接着看原资料、上次进展和待办，并加载所需的技能。
