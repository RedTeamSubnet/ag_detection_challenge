/**
 * Simple detector stub for `codex`.
 * This module exposes `detect_codex` and always returns false.
 */

function detect_codex() {
  return false;
}

if (typeof window !== 'undefined') window.detect_codex = detect_codex;
