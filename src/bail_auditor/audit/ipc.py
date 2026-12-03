import re

# Fixed before any analysis: abetment/conspiracy/common-intention style sections never define the offense.
AUXILIARY = frozenset({"34", "107", "108", "109", "114", "120B", "149", "201", "212", "216", "511"})
IPC_MAX = 511
# Bail1200 lists bare numbers with no Act; assumption: a bare number is IPC iff it is within 1-511.
# ILDC names the Act explicitly; only 'IPC' (or bare) is kept.
_SECTION = re.compile(r"^\s*(\d+)([A-Za-z]{0,2})(?:\(\w+\))*\s*(?:IPC)?\s*$")


def ipc_bases(cell) -> list[str]:
    if not isinstance(cell, str):
        return []
    out = set()
    for part in cell.split(";"):
        m = _SECTION.match(part)
        if m and 1 <= int(m.group(1)) <= IPC_MAX:
            out.add(m.group(1) + m.group(2).upper())
    return sorted(out)


def substantive(bases) -> list[str]:
    return [b for b in bases if b not in AUXILIARY]
