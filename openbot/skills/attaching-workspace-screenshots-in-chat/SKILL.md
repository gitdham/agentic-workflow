---
name: Attaching workspace screenshots in chat
description: Stage, attach, and clean up workspace screenshots in chat via the Shared directory. Use when the user asks to view workspace images or previews directly in chat before making a decision.
---

## Procedure

1. **Identify the target screenshots**
   - Determine which image files (such as `.png` screenshots) need to be shown, excluding non-image files like `index.md` unless requested.

2. **Delegate copying to `Shared/tmp/<subfolder>/`**
   - Ask another agent to copy only the required image files from the workspace into a dedicated temporary subfolder under `Shared/tmp/<subfolder>/` and verify the copy (file count and hashes) without modifying the workspace repository.
   - Do not attempt to attach files directly from the workspace, because OpenBot rejects attachments located outside your agent workspace or the `Shared` directory.
   - Do not copy files yourself, because your role is orchestration only.

3. **Attach the screenshots in batches**
   - Once the other agent confirms all files are copied into `Shared/tmp/<subfolder>/`, attach them in chat in batches of at most 10 file paths per attachment call.
   - Never pass more than 10 paths (or 0 paths) in a single attachment call, because OpenBot requires between 1 and 10 valid local file paths per call.

4. **Summarize for the user**
   - Present a concise, grouped summary of the attached screenshots (referencing their filename prefixes or options) and clearly state what decision is needed.

5. **Clean up temporary copies after the user responds**
   - Once the user replies with their decision, ask the agent to delete `Shared/tmp/<subfolder>/` and any helper scripts it created, and to confirm the workspace remains untouched.
   - Do not leave temporary folders in `Shared/tmp/`. `python checks/run.py` will not catch them: its leftover check only warns, never fails, and does not look inside subfolders.

## Expected Result

- Every requested screenshot is attached directly in chat so the user can review all options before choosing.
- The accompanying message concisely groups the previews and states the decision needed.

## Verification

- Confirm the delegated agent verified the copied file count and hashes and left the workspace clean.
- Confirm all screenshots were attached in batches of 1 to 10 without attachment errors.
- After cleanup, confirm the agent checked directly that `Shared/tmp/<subfolder>/` (and any temporary helper script) is gone. Do not rely on the leftover check in `python checks/run.py` as proof, because it is warning-only, skips subfolders, and reports only files older than 7 days.
