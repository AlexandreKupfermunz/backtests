"""Builds one single .cpp file per DLL for the Sierra Chart Remote Build.

The Remote Build only sends the .cpp to the server, not our own headers.
So each header is pasted in place of its #include "..." line.
The source of truth stays src/ (the one that is tested).

Usage (from sierra_bot/):
    python3 tools/make_single_file.py            -> both DLLs
    python3 tools/make_single_file.py lucid      -> build/LucidBots.cpp
    python3 tools/make_single_file.py bulenox    -> build/BulenoxBots.cpp
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
SRC = HERE / "src"
OUT_DIR = HERE / "build"

# name -> (bot file, headers to paste in order, DLL name)
TARGETS = {
    "lucid": ("LucidBots.cpp", ["lucid_core.h"], "LucidBots"),
    "bulenox": ("BulenoxBots.cpp", ["lucid_core.h", "bulenox_rules.h"], "BulenoxBots"),
}


def paste_header(text, header):
    include_line = '#include "%s"' % header
    core = (SRC / header).read_text(encoding="utf-8")
    core_lines = []
    for line in core.splitlines():
        if line.strip() == "#pragma once":
            continue
        core_lines.append(line)
    core_text = "\n".join(core_lines)
    count = text.count(include_line)
    if count != 1:
        raise SystemExit("the line %s must appear only once (found %d times)" % (include_line, count))
    begin = "// ===== start of %s (pasted by tools/make_single_file.py, do not edit here) =====\n" % header
    end = "\n// ===== end of %s =====\n" % header
    return text.replace(include_line, begin + core_text + end)


def build(target):
    bot_file, headers, dll_name = TARGETS[target]
    merged = (SRC / bot_file).read_text(encoding="utf-8")
    for header in headers:
        merged = paste_header(merged, header)

    # Sierra requires the 2 FIRST lines of the file to be #include "sierrachart.h"
    # then SCDLLName (else: "None of the selected source files contains the SCDLLName() line
    # at the top of the file"). We remove them from the body and put them at the very top.
    include_line = '#include "sierrachart.h"'
    name_line = 'SCDLLName("%s")' % dll_name
    body_lines = []
    found_include = 0
    found_name = 0
    for line in merged.splitlines():
        if line.strip() == include_line:
            found_include = found_include + 1
            continue
        if line.strip() == name_line:
            found_name = found_name + 1
            continue
        body_lines.append(line)
    if found_include != 1:
        raise SystemExit("src/%s must contain %s once" % (bot_file, include_line))
    if found_name != 1:
        raise SystemExit("src/%s must contain %s once" % (bot_file, name_line))
    top = include_line + "\n" + name_line + "\n"
    sources = "sierra_bot/src/" + bot_file
    for header in headers:
        sources = sources + " + sierra_bot/src/" + header
    header_text = ("\n// GENERATED FILE: do not edit by hand.\n"
                   "// Sources : " + sources + "\n"
                   "// This file does not need any other file: it works with the Remote Build.\n\n")
    merged = top + header_text + "\n".join(body_lines) + "\n"
    OUT_DIR.mkdir(exist_ok=True)
    out = OUT_DIR / bot_file
    out.write_text(merged, encoding="utf-8")
    print("written:", out)


def main():
    if len(sys.argv) > 1:
        names = sys.argv[1:]
    else:
        names = ["lucid", "bulenox"]
    for name in names:
        if name not in TARGETS:
            raise SystemExit("unknown target: %s (lucid or bulenox)" % name)
        build(name)


if __name__ == "__main__":
    main()
