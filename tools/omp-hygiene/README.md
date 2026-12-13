# omp session hygiene

This tool keeps the omp session folder small. It has five commands:

- `report` shows sizes and counts. It reads only file metadata.
- `maintain` runs the safe parts of `omp gc`: compression, blob sweep, and a
  database WAL checkpoint.
- `archive` zips sessions older than 90 days into monthly archives.
- `restore` puts one archived session back.
- `monthly` runs the scheduled monthly pass: a blob sweep, then the 90-day
  archive.

Every command is a dry run by default. Only `--apply` changes files. Always do
the dry run first and read its output.

The tool never prints session content. `report`, dry runs, and `maintain` never
open a session file. `archive --apply` and `restore --apply` copy session files
as raw bytes; they do not display or parse the text.

## Before you start

- Python 3.14 or newer. Standard library only; no packages.
- The `omp` binary (19.5.0 or newer) for `maintain` and `archive`, because the
  archive step asks `omp session lease` whether a session is in use.
- Run the commands from this folder, `tools/omp-hygiene`, or give the full path
  to `omp_hygiene.py`.

## Usage

```bat
:: Read-only sizes and counts. It never opens a file.
python omp_hygiene.py report

:: Dry run: show the omp gc preview and the exact apply command.
python omp_hygiene.py maintain
python omp_hygiene.py maintain --phases compress,blobs

:: Apply. This runs the preview first, in the same invocation.
python omp_hygiene.py maintain --apply
python omp_hygiene.py maintain --apply --allow-active

:: Archive sessions older than 90 days. The dry run lists each session.
python omp_hygiene.py archive
python omp_hygiene.py archive --min-days 90 --apply

:: Put one archived session back. See "How to restore a session" below.
python omp_hygiene.py restore --session <id>
python omp_hygiene.py restore --session <id> --apply

:: One monthly run: blob-sweep preview, then the archive. Add --apply to change
:: files. This is what the scheduled task runs.
python omp_hygiene.py monthly
python omp_hygiene.py monthly --apply
```

## Defaults

- Agent dir: `~/.omp/agent`.
- `maintain` phases: `compress`. The archive phase is opt-in.
- `--compress-after-days 7` and `--archive-after-days 90`.
- `--quiet-minutes 15` for `maintain --apply`.
- Maintain log: `%LOCALAPPDATA%\omp-hygiene\gc-maintain.log`.
- Archive root: `~/omp-session-archive`. It must be outside the agent dir.
- `archive --min-days 90`. Values below 30 are refused.
- Archive log: `%LOCALAPPDATA%\omp-hygiene\archive.log`.
- Monthly summary log: `%LOCALAPPDATA%\omp-hygiene\monthly.log`.
- Archive index: `<archive-root>/index.jsonl`.
- omp binary: `OMP_BIN`, then `omp` on `PATH`, then
  `%LOCALAPPDATA%\omp\omp.exe`.

## Scheduled task

A Windows scheduled task runs the monthly routine. Its name is
`omp-hygiene-monthly`. It runs on day 1 of every month at 04:00 and catches up
after a missed start. It runs as the current user, without admin rights, and
only while that user is logged on.

The task runs `pythonw.exe` with the full path to `omp_hygiene.py` and
`monthly --apply`, in this folder. `pythonw.exe` means no window appears.

`monthly` does two steps:

1. Blob sweep: it runs the `omp gc --blobs` preview, then applies only after
   that preview passes. If a session `.jsonl` changed in the last 15 minutes, it
   skips the sweep and writes `skipped: agents active` to its log. It never runs
   `compress`, `strip`, `stale`, or an archive gc phase.
2. Archive: it zips sessions older than 90 days, after the lease check.

Step B runs even when step A is skipped. The run is a dry run without
`--apply`: it changes no session or archive file.

Logs are in `%LOCALAPPDATA%\omp-hygiene\`:

- `gc-maintain.log` for the blob step.
- `archive.log` for the archive step.
- `monthly.log`: one summary JSON line per monthly run, with the time, the
  mode, and each step's outcome.

See the task:

```bat
schtasks /query /tn omp-hygiene-monthly
```

Remove it:

```bat
schtasks /delete /tn omp-hygiene-monthly /f
```

`strip` is never used. The user decided that on 2026-12-13.

## How to restore a session

Archived session files are gone from the live tree. The index says which archive
holds each one.

1. Find the session id. Open the index file,
   `~/omp-session-archive/index.jsonl` by default. Each line is one JSON record
   with `session_id`, `slug`, `archive`, and `session_path`. Pick the full id, or
   a unique prefix of at least 6 characters. You can also use the full stem or
   `<slug>/<stem>`.

2. Dry run:

   ```bat
   python omp_hygiene.py restore --session <id>
   ```

   This prints the archive name, the session, the file count, the blob count,
   and the target path. It extracts nothing.

3. Apply:

   ```bat
   python omp_hygiene.py restore --session <id> --apply
   ```

`restore` refuses to overwrite. If any target file already exists, it prints the
files, exits with code 3, and changes nothing. To restore over an old copy, move
that copy away first. This rule is deliberate: restore never destroys data.

`restore` also puts back blobs that the session refers to and that are missing
from the blob store. Existing blobs are left alone. The archive itself is not
changed or removed.

## Archives and deletion

- `archive --apply` writes a zip, verifies it, and only then deletes the
  session's original files. A crash leaves either the originals or a complete,
  verified zip.
- No command deletes an archive. The tool has no delete command.
- Archives are deleted only with the user's explicit word, by hand, outside this
  tool.

## Refused steps

- `strip` and `stale` are always refused (exit 2). They are irreversible or prune
  state. If you need one, review `omp gc --help` and run `omp gc` by hand.
- `maintain --apply` refuses unless a preview with the same phase set succeeded
  in the same run and reported `"apply": false`.
- `maintain --apply` refuses to run if a session `.jsonl` changed within the
  quiet window, unless you pass `--allow-active`.
- `archive` skips a session that omp reports as held, that fails the lease
  check, or that contains a credential-like filename.

## Archive format

- One zip per month per run: `sessions-YYYY-MM.zip`, then `-2`, `-3`, and so on.
  The month is the month (UTC) of the session's newest file, not the run date.
- Session entries keep their path under `sessions/`:
  `<slug>/<stem>.jsonl` and `<slug>/<stem>/...`.
- Referenced blobs are copied as `__blobs__/<sha256>` and
  `__blobs__/<sha256>.<ext>` sidecars. Blobs stay in the global blob store; omp's
  own sweep removes unused ones.
- Each zip stores the exact file mtime in a private extra field, so restore
  reproduces timestamps exactly.
- Before the rename, the zip passes `zipfile.testzip()`, an exact entry-name
  comparison, and a per-entry size comparison.
- `archive --apply` never touches anything outside `sessions/` and `blobs/`, and
  it refuses an archive root inside the agent dir.

## Safety rules

- `report` uses only `stat` and `scandir` metadata: name, size, mtime, and disk
  allocation.
- `maintain`, `archive`, `monthly`, and `restore` are dry runs unless `--apply`
  is given.
- No credential file (`auth*`, `agent.db*`, `*.key`, `token*`, `credential*`,
  `cookie*`, `secret*`) is read, written, or passed to omp. A log path with such
  a name is refused.
- The omp binary receives only `gc`, the agent dir, the selected phase flags,
  the age options, `--json`, and `--apply`. For the archive lease check it
  receives only `session lease --json -- <id>`. It never receives a session path
  or a file to edit.
- Every maintenance and archive run appends one JSON line to its log. The archive
  index gets one line per archived session.

## Tests

```bat
cd tools\omp-hygiene
python -m unittest -v
```

The tests use temporary directories only. They need no omp binary and no real
session data.
