/**
 * Simple detector stub for `grok`.
 * This module exposes `detect_grok` and always returns false.
 */

function detect_grok() {
  return false;
}

if (typeof window !== 'undefined') window.detect_grok = detect_grok;
