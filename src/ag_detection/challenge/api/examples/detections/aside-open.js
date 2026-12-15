/**
 * Simple detector stub for `aside-open`.
 * This module exposes `detect_aside_open` and always returns false.
 */

function detect_aside_open() {
  return false;
}

if (typeof window !== 'undefined') window.detect_aside_open = detect_aside_open;
