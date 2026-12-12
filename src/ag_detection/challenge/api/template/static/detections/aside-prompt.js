/**
 * Simple detector stub for `aside-prompt`.
 * This module exposes `detect_aside_prompt` and always returns false.
 */

function detect_aside_prompt() {
  return false;
}

if (typeof window !== 'undefined') window.detect_aside_prompt = detect_aside_prompt;
