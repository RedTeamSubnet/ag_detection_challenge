/**
 * Simple detector stub for `chatgpt`.
 * This module exposes `detect_chatgpt` and always returns false.
 */

function detect_chatgpt() {
  return false;
}

if (typeof window !== 'undefined') window.detect_chatgpt = detect_chatgpt;
