---
name: clipboard
description: Copy the deliverable from the previous reply to the system clipboard, without the explanation around it.
disable-model-invocation: true
---
# Clipboard

Run this workflow only when the user invokes `/clipboard` by name. It copies the deliverable from the previous reply to the system clipboard.

## Steps

1. Find the previous reply: the last assistant message before the `/clipboard` command.
2. Extract the deliverable from that reply. The deliverable is the content the user asked for, such as drafted or revised text, code, a command, a message, or a list. Everything that talks about the deliverable stays behind: lead-ins such as "Here is the answer:", explanations of what changed, notes, caveats, questions, offers, and the closing list of file paths.
   - If the deliverable is one fenced code block, copy the block's contents without the fence lines.
   - If the deliverable spans several blocks or paragraphs, copy every part in its original order, separated by one blank line.
   - If the whole reply is the deliverable, copy the whole reply.
   - If the user wrote text after `/clipboard`, use that text to choose the part to copy (for example, `/clipboard the SQL only`).
   - If two different parts could each be the deliverable and nothing chooses between them, ask which part to copy.
3. Trim leading and trailing whitespace from each line of prose. Preserve wording, Markdown, spacing within lines, line breaks, and relative indentation in code and nested lists.
4. Pipe the deliverable to `scripts/copy.sh` in this skill's directory. Use a quoted heredoc so the shell expands nothing in the text:

   ```bash
   bash <skill-directory>/scripts/copy.sh <<'CLIPBOARD_EOF'
   <deliverable>
   CLIPBOARD_EOF
   ```

   If the deliverable contains a line that is exactly `CLIPBOARD_EOF`, use a different delimiter.
5. Reply with one line that gives the script's character count and the first line of the copied text, for example `Copied 13 characters: "Fee fi fo fum"`. If the script fails, show its error text.

## Example

Previous reply:

```text
Here is the answer:

Fee fi fo fum
```

The clipboard receives `Fee fi fo fum`.
