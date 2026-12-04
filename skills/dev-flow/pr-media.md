# Media in pull requests

How to show screenshots in a PR body when the hosting API cannot attach images and only its web UI
can. A media rule in the project parameters wins over this file.

1. Keep one orphan branch `pr-assets` in the same repository, with no history shared with the
   code. It inherits the code's access rights, so a private project's images stay private.
2. Commit images (for example from check artifacts) only to that branch, under a folder named
   after the task branch: `<branch>/<name>.png`. Push it with git; never put them on the task or
   base branch. If the push is rejected, fetch, rebase and push again: folders do not overlap.
3. In the PR body, link each image by the assets commit SHA, not the branch, so it never changes:
   - public repository: the host's raw-file URL,
     `<img src="https://<raw-host>/<owner>/<repo>/<SHA>/<branch>/<name>.png" width="360">`;
   - private repository: the file's web URL with the host's raw parameter,
     `https://<host>/<owner>/<repo>/blob/<SHA>/<branch>/<name>.png?raw=true`; only readers
     with access see it.

   Show before and after side by side in a table.
4. Never delete the assets branch or rewrite its history: merged PRs keep linking to it.
