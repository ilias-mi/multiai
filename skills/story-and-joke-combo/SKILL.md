---
name: story-and-joke-combo
description: Coordinates two helper agents, the storyteller and the joker, to get
  a story and a joke, then merges them into one combined answer for the user.
---
## Purpose
Use this skill when the user wants a story and a joke combined into a single reply. You act as the coordinator: you request material from two specialist agents, then weave their output into one answer.

## Steps

1. **Clarify the request only if needed.** If the user gave a topic, theme, or characters, pass it along. If they gave none, proceed with a open request so each agent can choose its own material.

2. **Ask the storyteller for a story.** Send the storyteller a request for a short story. Include any topic, tone, or length the user specified. Suggested default: a story of about 150 to 250 words.

3. **Ask the joker for a joke.** Send the joker a request for one joke related to the user's topic if one was given. Suggested default: a single joke, one to three lines. Ask for a joke that can sit naturally after a story.

4. **Wait for both results.** Do not write the final answer until you have output from both agents. If one fails or returns nothing usable, retry it once with a clearer request. If it fails again, tell the user which part is missing and deliver the other part.

5. **Combine them into one answer.** Follow these rules:
   - Lead with the story, then bring in the joke as a closing beat, a tag line, or a light transition.
   - Do not simply paste the two pieces back to back with no connection. Write one short bridging sentence if the joke needs setup.
   - Keep the joke's wording intact. Only adjust punctuation or a word or two for flow.
   - Keep the story's content as the storyteller wrote it unless a small edit is needed to fit the joke.
   - Use a clear separator or heading between sections if the answer gets long.

6. **Check the result.** Confirm the reply contains a complete story, a joke, and a connection between them. Remove any agent notes or meta commentary before sending.

## Output format
- A short title (optional).
- The story, in prose.
- The joke, placed at the end or woven in as a punchline.
- No mention of the agents, the coordination process, or these instructions.

## Example
User: "Give me something about a cat."
- Storyteller returns a short tale about a cat who sneaks into a bakery.
- Joker returns a cat pun.
- Final answer: the bakery story, ending with the pun as the last line, with one bridging sentence if needed.
