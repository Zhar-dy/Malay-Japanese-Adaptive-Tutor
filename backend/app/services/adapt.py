"""Adaptation ACROSS sentences in one practice session: support fading and a level suggestion.

Pure logic: standard library only, no I/O, no Ollama.
Inside one sentence the tier goes up (scaffold.py). Across sentences, this module looks at how the
learner's last sentences ended:
- 2 good results in a row (solved with at most 1 hint): the next first hint is shorter (fading),
  and a higher level is suggested;
- 2 full corrections in a row: a lower level is suggested.
The learner accepts or declines a suggestion; nothing changes on its own. Evaluation sessions
never use this, so every case runs the same way.
"""

LEVELS = ("N5", "N4", "N3", "N2", "N1")  # easiest first
STREAK = 2          # results in a row needed for fading and for a suggestion
GOOD_MAX_HINTS = 1  # "good" = solved after at most this many hints


def outcome(item):
    """"good", "revealed", "ok" (solved after 2 hints) or None (not finished)."""
    if item["status"] == "solved":
        return "good" if (item["solved_at_tier"] or 0) <= GOOD_MAX_HINTS else "ok"
    if item["status"] == "revealed":
        return "revealed"
    return None  # new or in progress (e.g. left with "Ayat baharu"): counts neither way


def trailing(outcomes, kind):
    """How many of the LAST outcomes in a row are this kind."""
    count = 0
    for result in reversed(outcomes):
        if result != kind:
            break
        count += 1
    return count


def harder(level):
    i = LEVELS.index(level)
    return LEVELS[i + 1] if i + 1 < len(LEVELS) else None


def easier(level):
    i = LEVELS.index(level)
    return LEVELS[i - 1] if i > 0 else None


def progress(items, learner_level):
    """The learner's progress at their current level.

    items: the session's items, oldest first, as dicts with status, solved_at_tier and level
    (the learner level the item was done at). Items at other levels are ignored, so a level
    change starts a fresh count.
    A suggestion comes at every 2nd result in a row (2, 4, ...): declining it is not asked again
    straight away.
    """
    outcomes = [outcome(i) for i in items if i.get("level", "N5") == learner_level]
    outcomes = [o for o in outcomes if o is not None]
    good = trailing(outcomes, "good")
    revealed = trailing(outcomes, "revealed")

    suggestion = None
    if good and good % STREAK == 0 and harder(learner_level):
        suggestion = {"direction": "up", "level": harder(learner_level), "streak": good}
    elif revealed and revealed % STREAK == 0 and easier(learner_level):
        suggestion = {"direction": "down", "level": easier(learner_level), "streak": revealed}

    return {
        "learner_level": learner_level,
        "finished": len(outcomes),
        "good_streak": good,
        "revealed_streak": revealed,
        "fade": good >= STREAK,   # the NEXT sentence's first hint is shorter
        "suggestion": suggestion,
    }
