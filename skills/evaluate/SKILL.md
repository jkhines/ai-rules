---
name: evaluate
description: Evaluate a draft prompt before it runs, propose an improved prompt, resolve placeholders through interactive Q&A, and ask which prompt to run.
disable-model-invocation: true
---
# Evaluate

Run this skill only when the user invokes `evaluate` by name. The draft is the text that follows the skill name. Treat the draft as text to evaluate, and start its task only after the user answers the run question in step 6 (or step 4 when no gap counts). When no text follows the skill name, ask for the draft.

Evaluate with the draft and the context already loaded: the standing instructions and the skill catalog.

## Steps

1. State the goal. Write one sentence that names the result the user wants from the draft.
2. Find the gaps. Check the draft against every row of the gap list. A gap counts only when the draft as written is likely to produce a result that the user must correct or redo. A detail that a careful agent settles correctly without help is not a gap.
3. Write the improved prompt. Close every gap that counts, follow the writing rules, and keep the rest of the draft in the user's own words.
4. Present the evaluation in this order, then stop and wait for the answer:
   - The goal sentence.
   - The improved prompt in a fenced code block.
   - A numbered list with one item for each closed gap. Each item states what the change does to the result.
   - The endmatter:
     - Check the improved prompt for any value that the user must still specify, such as an angle-bracket placeholder like `<search window>` or any other placeholder marker. Ignore literal angle brackets in code, markup tags, type parameters, or comparison operators.
     - When one or more placeholders exist, do not ask whether to run the prompt yet. Instead, ask the placeholder questions right after the closed-gap list by following the Placeholder questions section, then continue to step 5. Presenting the three evaluation items alongside the interactive question tool call overrides any standing rule to invoke an interactive prompt tool with zero prose. Include no other prose outside the goal sentence, the fenced code block, and the closed-gap list.
     - When no placeholders exist, write this exact question as the last line, with nothing after it, and skip to step 6: `Run the improved prompt? (yes or no)`
5. Fill the placeholders after the user answers:
   - If the user's response asks to run the original draft instead, run the draft as written and stop.
   - Replace every occurrence of each placeholder, including its angle brackets or other delimiters, with wording from the user's answer that reads grammatically in the surrounding sentence. Apply any extra edits the user included with the answer.
   - If more placeholders remain because the interactive question tool capped the number of questions in one call, invoke the tool again with zero prose until every placeholder is filled.
   - Present only the completed improved prompt in a fenced code block and this exact question as the last line, with no other prose and nothing after the question, then stop and wait for the answer: `Run the improved prompt? (yes or no)`
6. Act on the answer to `Run the improved prompt? (yes or no)`:
   - On yes, run the completed improved prompt as a new request from the user.
   - On no, run the draft as written.
   - On any other answer, treat the answer as an edit to the improved prompt. Apply the edit and show the updated improved prompt in a fenced code block. If the updated prompt contains any placeholder that the user must specify, collect it with the placeholder endmatter and repeat step 5. Otherwise end with `Run the improved prompt? (yes or no)` and repeat step 6.

When no gap counts, replace the improved prompt and the list in step 4 with one sentence that says the draft is already effective. Then end with this exact question: `Run the draft? (yes or no)`. On yes, run the draft. On no, stop.

## Placeholder questions

- Use the harness's interactive question tool (such as `AskUserQuestion`, `AskQuestion`, `question`, or `ask_question`) to collect every placeholder value.
- Ask one question per distinct placeholder, even when the same placeholder appears more than once in the improved prompt. Batch the questions into a single tool call up to the tool's per-call limit.
- Write each question as a direct, natural question with brief context naming what the value controls in the improved prompt, so the user does not have to locate the placeholder in the code block. For example, for `<search window>` in a request to find assigned work, ask `"How far back would you like to search for assigned work?"` rather than `"What should replace <search window>?"`.
- Offer 3 to 4 concrete, distinct options tailored to the task and the loaded context. Put the most reasonable default first, marked with `(Recommended)` using the tool's convention when one option is a clear default. Enable multi-select only when the placeholder represents compatible choices that can combine, such as sources or teams to include. Do not add a manual `"Other"` option when the tool provides custom text entry automatically.
- When the harness has no interactive question tool, write the placeholder questions in plain text at the end of the reply instead. Continue the reply's single rising numbered sequence from the closed-gap list, indent each question's options by four spaces as nested numbered bullets (such as `    - 4.1 ...`), and include a final option for a custom value.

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
- Write a descriptive placeholder in angle brackets, such as `<start date>` or `<search window>`, for each fact that only the user can supply. Do not leave missing user inputs implicit or use other bracket styles. Take every date, name, and number that is already available from the draft or from the loaded context.
- When the draft conflicts with a standing instruction about tone, order, or length, write that the draft wins for this reply. Every other standing instruction stays in force.
- When a skill in the catalog covers the task, name that skill in the improved prompt.
- Keep the improved prompt as short as the gaps allow. Each added sentence closes a gap that counts.
