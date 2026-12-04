# Media in pull requests

Who captures images of a graphical result or UI, and how a PR body shows them. A media rule in
the project parameters wins over this file.

## Capture

- The assignment names the views and their source: the developer, or check artifacts.
- Developer: before on the base, after on the frozen candidate, as its
  [role file](roles/developer.md) says. A coordinator working directly does the same.
- Check artifacts: before from a run on the base, after from the run on the PR head; whoever
  reads that receipt saves them.
- An after image shows the PR head. A later change to a shown view makes it stale: the resumed
  developer, or the new run, replaces it.
- Never start a worker only to capture, and never leave capturing to the describer.

## Publish

Whoever pushes the candidate publishes its images righ## Publish

Whoever pushes the candidate publishes its images. Show before and after side by side in a table.

- **Attachment upload**, where the host's tools can upload with your credentials: write the body
  with local image paths and let the upload replace them with attachment links when the PR
  opens or its body is edited. Attachments keep the repository's access rights.
- **Assets branch**, when the upload is refused or missing:
  1. Keep one orphan branch `pr-assets` in the same repository, with no history shared with the
     code. It inherits the code's access rights, so a private project's images stay private.
  2. Right after the candidate push, commit images only to that branch, under a folder named
     after the task branch: `<branch>/<name>.png`. Push it with git; never put them on the task
     or base branch. If the push is rejected, fetch, rebase and push again.
  3. Link each image by the assets commit SHA, not the branch, so it never changes:
     - public repository: the host's raw-file URL,
       `<img src="https://<raw-host>/<owner>/<repo>/<SHA>/<branch>/<name>.png" width="360">`;
     - private repository: the file's web URL with the host's raw parameter,
       `https://<host>/<owner>/<repo>/blob/<SHA>/<branch>/<name>.png?raw=true`; only readers
       with access see it.
  4. Never delete the assets branch or rewrite its history: merged PRs keep linking to it.

Put the image lines, local paths or links, in the describer's brief. When an image is replaced
later, swap its line in the body directly, as with check result links.
