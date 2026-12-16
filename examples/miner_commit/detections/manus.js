/**
 * Simple detector stub for `manus`.
 * This module exposes `detect_manus` and always returns false.
 */

function detect_manus() {
  return false;
}

if (typeof window !== 'undefined') window.detect_manus = detect_manus;
