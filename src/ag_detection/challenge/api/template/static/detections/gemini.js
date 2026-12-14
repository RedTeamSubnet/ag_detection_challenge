/**
 * Simple detector stub for `gemini`.
 * This module exposes `detect_gemini` and always returns false.
 */

function detect_gemini() {
  return false;
}

if (typeof window !== 'undefined') window.detect_gemini = detect_gemini;
