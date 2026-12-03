import re

BAIL_KEYWORD_PATTERN = re.compile(
    r"\b("
    r"anticipatory bail|regular bail|bail application|bail petition|"
    r"grant(?:ed)? bail|bail (?:is )?(?:granted|denied|rejected|dismissed)|"
    r"enlarged on bail|release on bail|bail bond|"
    r"section 437|section 438|section 439|section 436a"
    r")\b",
    re.IGNORECASE,
)

# The separator between section numbers is mandatory (whitespace, comma/slash,
# or "and"). An optional separator lets "193 194 195..." be split many ways by
# the regex engine, which backtracks exponentially when no Act name follows.
SECTION_PATTERN = re.compile(
    r"[Ss]ections?\s+"
    r"(\d+[A-Za-z]?(?:(?:\s*[,/]\s*(?:and\s+)?|\s+and\s+|\s+)\d+[A-Za-z]?)*)\s*"
    r"(?:of\s+(?:the\s+)?)?"
    r"(IPC|Indian Penal Code|Cr\.?\s?P\.?\s?C\.?|CrPC|Code of Criminal Procedure|NDPS Act|POCSO Act)"
)


def is_bail_relevant(text: str) -> bool:
    return bool(BAIL_KEYWORD_PATTERN.search(text or ""))


def _normalize_act(act: str) -> str:
    act_lower = act.lower()
    if "penal" in act_lower or act_lower == "ipc":
        return "IPC"
    if "crimin" in act_lower or "cr" in act_lower.replace(".", "").replace(" ", ""):
        return "CrPC"
    return act.strip()


def extract_sections(text: str) -> list[str]:
    sections: list[str] = []
    for numbers, act in SECTION_PATTERN.findall(text or ""):
        act_norm = _normalize_act(act)
        for num in re.split(r"[,/]|\band\b", numbers):
            num = num.strip()
            if num:
                sections.append(f"{num} {act_norm}")
    return sections
