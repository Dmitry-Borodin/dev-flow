# Media in pull requests

Which images of a graphical result or UI a PR shows, who captures them and how the body links
them. A media rule in the project parameters wins over this file.

## Capture

The PR compares the task's start with its final result, however many assignments and rounds lie
between. The coordinator names the views and keeps the images outside the repo, their paths in
the task file.

- **Before:** once per task, on the base, before the first change. A view the task adds has none.
- **After:** the same views on the final candidate; retake a view that a later change alters.
- Whoever already works on that state captures: the developer, by its assignment, the
  coordinator working directly, or a check run that saves the views as artifacts. Never start a
  worker only to capture; the describer only places the images its brief gives.

## Publish

Whoever pushes the candidate publishes its images. Show before and after side by side in a table.

- **Attachment upload**, where the host's tools can upload with your credentials: write the body
  with local image paths and let the upload replace them with attachment links when the PR
  opens or its body is edited. Attachments keep the repository's access rights.
- **Linked images:** run [scripts/pr-media.py](scripts/pr-media.py) from the task repository.
  Use `--sha SHA` for files committed at that SHA, or `--publish` for local files. Run
  `--publish` after pushing the task branch. It commits under `<branch>/` on the separate
  `pr-assets` branch, pushes it and links the resulting commit. Keep that branch for merged PRs.
  Choose `--public` for raw-file links or `--private` for access-controlled blob links.
  Use `--remote-url` to choose a publishing destination when fetch and push URLs differ,
  and `--url-base` if the host needs a different URL prefix before the commit SHA.

Pass `--row LABEL LEFT RIGHT` for each view, using an empty string for a missing image.
Committed paths are relative to the repository root. Set `--columns Light Dark` to rename
the columns or `--pack-singles` to pair single images in a separate table.
Give the output to the describer or use `--body FILE --init` to insert a marked block.
Add `--section "## Screenshots"` to insert after that heading instead of at the end.
Update the block with `--body FILE` and keep its markers. Use one writer at a time.
