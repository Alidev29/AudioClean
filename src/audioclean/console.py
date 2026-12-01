"""Setup window text (shown when AudioClean.cmd is double-clicked).

English on purpose: the Windows console shows Arabic text reversed and unjoined.
"""

import sys


class ConsoleUI:
    def __init__(self, stream=None):
        self.out = stream or sys.stdout

    def step(self, text: str) -> None:
        self.say(f"  {text}")

    def say(self, text: str) -> None:
        self.out.write(text + "\n")
        self.out.flush()
