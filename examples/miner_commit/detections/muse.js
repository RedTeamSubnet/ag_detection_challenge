/**
 * Simple detector stub for `muse`.
 * This module exposes `detect_muse` and always returns false.
 */

function detect_muse() {
  return false;
}

if (typeof window !== 'undefined') window.detect_muse = detect_muse;
