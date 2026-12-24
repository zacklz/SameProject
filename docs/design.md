# SameProject design

## Handing off a project

1. Save confirmed decisions, open tasks, links to relevant materials, and the versions of any skills or plugins used.
2. Open the project by name in the next tool. Read the latest update and open the materials needed for the current task.
3. Check the tools and skills listed for the project. Load the required versions where supported and show the available installation steps for missing components.

## Project directory

Each project has a stable ID, a name and aliases, links to source materials and project notes, and a list of required skills. Devices can map the same project to different local folders. When two folders have the same name, verify their source and contents before treating them as the same project.

Project entries point to files in the systems that already manage them. The private sync service runs in a Docker container on a NAS or server, with a persistent volume for the project directory, published updates, and files explicitly shared across devices. Project entries can also link to existing documentation and publishing workflows.

## Skills and plugins

A reusable skill or custom plugin can be released independently and used by multiple projects. The project records the source, version, required permissions, and verified tools for each package. Adapters use supported installation methods. Users sign in through each tool.

## Planned version management

Updates carry a base version and a request ID. When two people change the same file, keep both versions and show the differences before merging. Keep pending updates locally when offline and retry after reconnecting. Restoring an earlier version creates a new version in the history.

## First milestone

- Save a project handoff with a spreadsheet or document link in Antigravity. Open it in Codex and verify that the decisions, open tasks, and original files are available.
- Install one custom skill package in clean environments for both tools and record which components work.
- For the private service, verify concurrent updates, offline retries, project access, and version recovery.

## Local MVP boundary

Save publishes a new version in a user-selected store. Each version includes a manifest, one Markdown handoff note, selected project files, and portable Markdown skills. Open checks the file contents and defaults to a fresh workspace, where skills live under `.agents/skills/`. Explicit merge into an existing workspace previews changes, adds missing files without replacing existing ones, and resumes an interrupted batch from a local journal. The local store holds an expanded directory. The Docker service uses an instance-wide bearer token and stores each uploaded handoff as an immutable ZIP under `/data/projects/<project>/<version>.zip`. A repeated upload of the same bundle is idempotent. Concurrent versions are kept separately. HTTPS can be provided by a reverse proxy.

Pilot workspaces and handoffs contain user materials. Keep them in a user-controlled store outside the public source repository.
