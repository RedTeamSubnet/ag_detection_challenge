/**
 * Simple detector stub for `aibo`.
 * This module exposes `detect_aibo` and always returns false.
 */

function detect_aibo() {
  return false;
}

if (typeof window !== 'undefined') window.detect_aibo = detect_aibo;
