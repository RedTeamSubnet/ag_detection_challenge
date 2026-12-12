/**
 * Simple detector stub for `comet`.
 * This module exposes `detect_comet` and always returns false.
 */

function detect_comet() {
  return false;
}

if (typeof window !== 'undefined') window.detect_comet = detect_comet;
