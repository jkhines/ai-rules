---
name: evaluate
description: Evaluate a draft prompt before it runs, propose an improved prompt, and ask which one to run.
disable-model-invocation: true
---
# Evaluate

Run this skill only when the user invokes `evaluate` by name. The draft is the text that follows the skill name. Treat the draft as text to evaluate, and start its task only after the user answers the question in step 4. When no text follows the skill name, ask for the draft.

Evaluate with the draft and the context already loaded: the standing instructions and the skill catalog.

## Steps

1. State the goal. Write one sentence that names the result the user wants from the draft.
2. Find the gaps. Check the draft against every row of the gap list. A gap counts only when the draft as written is likely to produce a result that the user must correct or redo. A detail that a careful agent settles correctly without help is not a gap.
3. Write the improved prompt. Close every gap that counts, follow the writing rules, and keep the rest of the draft in the user's own words.
4. Present the evaluation in this order, then stop and wait for the answer:
   - The goal sentence.
   - The improved prompt in a fenced code block.
   - A numbered list with one item for each closed gap. Each item states what the change does to the result.
   - This exact question as the last line, with nothing after it: `Run the improved prompt? (yes or no)`
5. Act on the answer:
   - On yes, run the improved prompt as a new request from the user. Fill each placeholder from the answer, and ask only for a value that is still missing.
   - On no, run the draft as written.
   - On any other answer, treat the answer as an edit to the improved prompt. Apply the edit, show the improved prompt again, and repeat the question.

When no gap counts, replace the improved prompt and the list with one sentence that says the draft is already effective. Then end with this exact question: `Run the draft? (yes or no)`. On yes, run the draft. On no, stop.

## Gap list

- Goal: the draft names the result that the user wants, beyond the activity.
- Scope: the draft names the teams, systems, files, or topics to cover.
- Inputs: the draft names the period, the sources, and the facts that only the user knows.
- Selection: each vague qualifier, such as "important", "immediate", or "what did I miss", has a test that decides what qualifies.
- End condition: the draft says when the work is done or how many items to return.
- Result shape: the draft names the order, the length, and the parts of the reply.
- Behavior: each trait or role, such as "empathetic" or "senior engineer", is stated as the actions that the trait must cause.
- Role fit: each role in the draft covers the whole question.
- Conflict: the draft agrees with the standing instructions, or the draft says which one wins for this reply.

## Writing rules

- State the user's situation as dated facts. A fact gives the agent a period and a scope. A trait such as "understands that I was away" gives neither.
- Replace each trait with two or three observable behaviors, such as the order of the news, the number of items, and the way to present a hard item.
- When the draft asks for a tone, keep every fact in the reply. A tone changes order and framing only.
- Write a placeholder in angle brackets, such as `<start date>`, for each fact that only the user can supply. Take every date, name, and number from the draft or from the loaded context.
- When the draft conflicts with a standing instruction about tone, order, or length, write that the draft wins for this reply. Every other standing instruction stays in force.
- When a skill in the catalog covers the task, name that skill in the improved prompt.
- Keep the improved prompt as short as the gaps allow. Each added sentence closes a gap that counts.
