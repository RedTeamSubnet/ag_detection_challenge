/**
 * Simple detector stub for `claude-code`.
 * This module exposes `detect_claude_code` and always returns false.
 */

function detect_claude_code() {
  return false;
}

if (typeof window !== 'undefined') window.detect_claude_code = detect_claude_code;
