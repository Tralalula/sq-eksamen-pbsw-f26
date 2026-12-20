---
name: bombadil
description: Use Bombadil for browser property tests when a user action, navigation or asynchronous response may leave the UI in an incorrect state. Generate interactions, inspect traces and reduce failing sequences.
---

# Test a browser workflow

1. **Define the observable rule.** Record the disposable origin, starting data, required interaction and visible postcondition. Name the event that makes the check eligible. For eventual behaviour choose a deadline and specify which later action cancels the expectation.
2. **Write the specification.** Follow the [browser recipe](references/browser.md) to extract a small state snapshot, expose actions only when their controls are ready and export a named property. Check that the trace records intent and rendered state separately.
3. **Check reachability.** Run the target from clean state with a normal path and a condition that prevents the trigger. Verify the oracle detects a deliberately wrong observation in a controlled fixture. Count eligible states. Zero eligible states means unexercised, even on exit 0.
4. **Explore and reduce.** Save the original trace before replay. Restore the backend and browser profile between attempts. Shrink only after reproducing the same named violation. Preserve any differing action order or response timing when replay diverges.
5. **Deliver evidence.** Return the minimal actions, expected and actual UI state, trigger count, control results, commands and trace paths. For a visible failure capture unobstructed footage of the real application through the symptom and any relevant reload. Check the exported clip and exclude credentials.
