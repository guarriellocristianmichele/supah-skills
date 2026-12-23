"""What a PHP file writes for developers or for the document's title, for builtstrings.py. Stdlib only.

No page shows the output of a console command or of a class that formats for the console, what a log or dump helper
takes, the message an exception class builds and the title of a Livewire view.
"""
import re

HELPERS = {"logger", "info", "error_log", "syslog", "trigger_error", "user_error", "dump", "dd", "ddd", "ray",
           "var_dump", "print_r"}  # called by name alone: Laravel's info() logs
COMMAND = re.compile(r"\bextends\s+[\w\\]*Command\b|\bArtisan::command\s*\(")
# what Laravel's and Symfony's commands print with
CONSOLE = {"line", "comment", "question", "table", "ask", "anticipate", "confirm", "choice", "secret", "writeln", "note",
           "caution", "text", "title", "section", "listing", "definitionlist", "block", "intro", "outro", "spin", "task",
           "twocolumndetail", "bulletlist", "setmessage", "select", "multiselect", "suggest", "search", "progress",
           "write", "info", "warn", "warning", "error", "alert", "success", "notice", "debug", "log", "trace", "verbose",
           "fatal", "critical", "emergency"}
CONSOLE_OUTPUT = re.compile(r"\$(?:this\s*->\s*)?(?:command|output|io|components)\s*->")
THIS = re.compile(r"\$this\s*->")
VIEW = re.compile(r"(?:\$this\s*->\s*)?view\s*\(")  # a Livewire page: view(…)->title(…) names the document
# a class that prints in a terminal: a console command, or one that uses the console's formatter, helpers or style
TERMINAL = re.compile(r"^[ \t]*use\s+(?:Illuminate\\Console\\Command|Symfony\\Component\\Console\\(?:Command|Formatter|Helper|Style))\b",
                      re.M)
EXCEPTION_CLASS = re.compile(r"\bclass\s+\w+\s+extends\s+[\w\\]*(?:Exception|Error)\b")
OWN_MESSAGE = re.compile(r"\s*(?:parent\s*::\s*__construct|new\s+(?:self|static))\s*")


class Output:
    """Which calls of a PHP file no page shows. terminal: true when none of its text is on a page."""

    def __init__(self, text):
        self.text = text
        self.terminal = TERMINAL.search(text) is not None
        self.command, self.exception = COMMAND.search(text), EXCEPTION_CLASS.search(text)

    def hides(self, start, end, name):
        """True for the call of name whose function is written between start and end, such as `$this->info`."""
        word, alone = name.lower(), end - start < len(name) + 20 and self.text[start:end].strip().lstrip("\\") == name
        if alone and word in HELPERS or self.exception and OWN_MESSAGE.fullmatch(self.text, start, end):
            return True
        if word == "title" and VIEW.match(self.text, start):
            return True
        return word in CONSOLE and bool(CONSOLE_OUTPUT.match(self.text, start) or self.command and (
            alone or THIS.match(self.text, start)))
