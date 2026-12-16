/**
 * Simple detector stub for `claude-duet`.
 * This module exposes `detect_claude_duet` and always returns false.
 */

function detect_claude_duet() {
  return false;
}

if (typeof window !== 'undefined') window.detect_claude_duet = detect_claude_duet;
