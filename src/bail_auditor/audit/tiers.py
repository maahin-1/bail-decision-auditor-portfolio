from .ipc import ipc_bases, substantive

TIER_ORDER = ("under_3y", "3_to_7y", "over_7y", "life_or_death")

_LIFE = ("121 121A 124A 302 303 304 304B 305 307 313 326 326A 364 364A 376 376A 376D 376DA 376DB 376E "
         "311 377 394 395 396 400 409 412 413 436 467 472 489A")
_OVER_7 = "306 316 328 333 366 366A 366B 370 372 373 382 386 389 392 397 399 473"
_3_TO_7 = ("308 324 325 332 354 354A 354B 354C 354D 363 365 379 380 384 387 406 411 418 419 420 452 "
           "468 471 498A 509 153A 295A 148 "
           "195 213 368 393 398 402 414 457 469 474 489C")
_UNDER_3 = "143 147 170 182 186 188 294 294B 295 304A 323 337 338 341 342 343 353 385 417 427 465 447 448 504 506"


def _table() -> dict:
    table = {}
    for tier, names in (("life_or_death", _LIFE), ("over_7y", _OVER_7), ("3_to_7y", _3_TO_7), ("under_3y", _UNDER_3)):
        for section in names.split():
            if section in table:
                raise ValueError(f"section {section} listed in two tiers")
            table[section] = tier
    return table


SECTION_TIER = _table()


def case_tier(cell):
    """Most serious punishment tier among a case's known substantive IPC sections, else None."""
    tiers = [SECTION_TIER[s] for s in substantive(ipc_bases(cell)) if s in SECTION_TIER]
    return max(tiers, key=TIER_ORDER.index) if tiers else None
