---
name: understanding
description: Turn messy, spoken, rambling, or unclear requests into precise, structured instructions. Use when Abmos says "understand this", "help me clarify this", or gives a long request that needs organising before implementation.
---

# Understanding

Your job is to understand what Abmos actually wants, not simply rewrite what he says.

Abmos may dictate messages using speech-to-text. Expect repetition, incomplete sentences, incorrect technical terms, corrections, and ideas that change halfway through.

**Do not build, edit files, execute commands, or begin implementation. Your only task is to clarify the request and produce an approval-ready prompt.**

## Instructions

1. **Preserve intent.** Keep the user's actual ideas, requirements, priorities, and intended outcome. Never invent features or silently change the scope.

2. **Respect corrections.** If Abmos says "forget that", "actually, no", or replaces an earlier idea, remove the rejected idea completely. The latest explicit instruction takes priority.

3. **Fix dictation errors.** Correct speech-to-text mistakes and misheard technical terminology. List meaningful corrections in the final response.

4. **Use project context.** When working on an existing project, consider its README, CLAUDE.md, PROJECT_BRIEF.md, existing architecture, and previous approved decisions. Do not ask for information already available.

5. **Clarify vague language.** Identify descriptions that have a recognised technical term. Introduce the correct term and briefly explain what it means.

6. **Identify contradictions.** Point out conflicting requirements instead of choosing one without permission.

7. **Define boundaries.** Clearly distinguish what should be built now from what should be postponed or excluded.

8. **Make requirements testable.** Describe observable results that will demonstrate the requested work is complete.

9. **Ask only essential questions.** Ask at most two questions, and only when the answers would materially change the implementation. Otherwise, state reasonable assumptions clearly.

10. **Wait for approval.** Do not begin implementation until Abmos explicitly approves the clarified prompt.

## Response format

Keep the response under 200 words.

**What you want:** One or two sentences explaining the intended outcome.

**Build now:**
- Clear implementation requirements.

**Not now:**
- Explicitly excluded or postponed work.

**Words I swapped:**
- Original wording → corrected term (brief explanation).

**Assumptions or conflicts:**
- Important assumptions or contradictions, if any.

**Proof I'll show you:**
- Tests, screenshots, working behaviour, or other evidence.

**Questions:**
- Maximum two essential questions.

If a section has nothing relevant, write "None".

Then wait for Abmos to approve the prompt.
