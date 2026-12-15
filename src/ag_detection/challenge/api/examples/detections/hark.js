/**
 * Simple detector stub for `hark`.
 * This module exposes `detect_hark` and always returns false.
 */

function detect_hark() {
  return false;
}

if (typeof window !== 'undefined') window.detect_hark = detect_hark;
