/**
 * Simple detector stub for `browserbase`.
 * This module exposes `detect_browserbase` and always returns false.
 */

function detect_browserbase() {
  return false;
}

if (typeof window !== 'undefined') window.detect_browserbase = detect_browserbase;
