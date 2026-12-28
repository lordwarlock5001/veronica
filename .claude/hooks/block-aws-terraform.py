#!/usr/bin/env python3
"""PreToolUse hook: block AWS and Terraform commands. Exit code 2 blocks the call."""
import json
import os
import re
import shlex
import sys

BLOCKED = {"aws", "terraform"}
# Words that can come before the real program name.
PREFIXES = {"sudo", "env", "command", "exec", "nohup", "time", "timeout", "nice", "xargs",
            "stdbuf", "caffeinate", "if", "then", "else", "elif", "while", "until", "do", "!"}
SHELLS = {"bash", "sh", "zsh"}


def blocked_program(command, depth=0):
    """Return the blocked program the command would run, or None."""
    command = command.replace("\\\n", " ")
    for segment in re.split(r"\$\(|[\n;&|(){}`]", command):
        try:
            words = shlex.split(segment, comments=True)
        except ValueError:  # unbalanced quotes after splitting
            words = [w.strip("\"'") for w in segment.split()]

        # Skip VAR=value, wrappers, and the wrappers' own flags and numbers.
        wrapped = False
        while words:
            word = words[0]
            if os.path.basename(word) in PREFIXES:
                wrapped = True
            elif not (re.match(r"[A-Za-z_]\w*=", word)
                      or (wrapped and re.match(r"-|\d", word))):
                break
            words = words[1:]
        if not words:
            continue

        program = os.path.basename(words[0]).lower()
        if program in BLOCKED:
            return program
        for i, word in enumerate(words):
            if word in ("-exec", "-execdir") and i + 1 < len(words):
                found = os.path.basename(words[i + 1]).lower()
                if found in BLOCKED:
                    return found

        # Look inside `bash -c "..."` and `eval "..."`.
        inner = None
        if program == "eval":
            inner = " ".join(words[1:])
        elif program in SHELLS:
            for i, word in enumerate(words[1:], 1):
                if re.fullmatch(r"-[a-z]*c", word) and i + 1 < len(words):
                    inner = words[i + 1]
                    break
        if inner and depth < 3:
            found = blocked_program(inner, depth + 1)
            if found:
                return found
    return None


def main():
    try:
        data = json.load(sys.stdin)
        tool = data["tool_name"]
        if tool.startswith("mcp__aws"):
            reason = f"{tool} is an AWS tool"
        else:
            found = blocked_program(data.get("tool_input", {}).get("command", ""))
            reason = f"`{found}` commands are not allowed" if found else None
    except Exception as error:  # fail closed
        reason = f"the hook could not read the call ({type(error).__name__})"

    if reason:
        print(f"Blocked by project hook: {reason}. Do not work around this; "
              "ask the user to run it themselves.", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
