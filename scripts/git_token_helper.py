"""The credential helper the loop's own git runs with github_token_command's token (#872).

git runs it as `git_token_helper.py <fd> <action>`, with git's request on stdin. For `get`, and only for
https://github.com, it reads the token from <fd>, a pipe scripts/loop.py opened for this one git command and wrote
the token into, and answers with it. So the token is in no process's environment or command line, where another
process of the same user could read it. Every other action (`store`, `erase`) and every other host gets no answer:
nothing is kept. The pipe holds the token once, so a second `get` in the same git command finds it empty.
"""

import os
import sys


def answer(argv, request):
    """What the helper prints for argv, its words after the script, and request, git's lines on stdin."""
    if len(argv) != 2 or argv[1] != "get":
        return ""
    fields = dict(line.split("=", 1) for line in request.splitlines() if "=" in line)
    if fields.get("protocol") != "https" or fields.get("host") != "github.com":
        return ""
    try:
        fd = int(argv[0])
    except ValueError:
        return ""
    chunks = []
    try:
        while True:
            chunk = os.read(fd, 4096)
            if not chunk:
                break
            chunks.append(chunk)
    except OSError:
        return ""
    token = b"".join(chunks).decode("utf-8", "replace").strip()
    if not token or any(c.isspace() for c in token):
        return ""
    return "username=x-access-token\npassword={}\n".format(token)


if __name__ == "__main__":
    sys.stdout.write(answer(sys.argv[1:], sys.stdin.read()))
