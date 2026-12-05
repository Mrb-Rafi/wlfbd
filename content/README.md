# Writing content

Each Markdown file becomes a page: `content/participate.md` becomes `/participate/`, `content/editions/2025.md` becomes `/editions/2025/`.

- Front matter: `title`, `description` and, optionally, `hero: home` (the logo hero) or `hero_photo:` (a Commons photo beside the hero text).
- An edition page also has `year`, `files`, `card_title` and `summary`; these fill the edition cards (`::editions`).
- `_word_` in a heading turns it red with an underline, like "Bangladesh" in the logo.
- An italic lowercase line just before a heading is an eyebrow: `*2025 edition*`.
- Any other italic-only line is a small note.
- `[[Button text]](url)` on its own line is a button; `[text →](url)` is a text link.
- `> **Callout:** ...` is a highlighted box.
- `## Heading {.navy}` or `{.green}` makes a coloured band.
- Two or more `###` headings in a section become cards.
- A list or table of `**number** label` lines becomes stat boxes.
- A numbered list becomes numbered steps.
- `::gallery` shows the photos listed under `gallery:` in the front matter; `::gallery winners` shows those under `winners:`. Each photo needs `file` (its name on Commons), `title`, `author` and, optionally, `award`.
