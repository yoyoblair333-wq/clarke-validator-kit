"""Test helper: move time forward. The learner edits this file."""
import time


def advance(vm, seconds):
    """Let `seconds` pass before the next call."""
    time.sleep(seconds)
