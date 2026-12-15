/**
 * Simple detector stub for `cursor`.
 * This module exposes `detect_cursor` and always returns false.
 */

function detect_cursor() {
  return false;
}

if (typeof window !== 'undefined') window.detect_cursor = detect_cursor;
