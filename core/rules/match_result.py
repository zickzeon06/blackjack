"""Match outcome from the current player view."""


def match_outcome(observation: dict) -> str:
    if not observation["match_over"]:
        return "ongoing"
    mine = observation["viewer"]["hp"]
    theirs = observation["opponent"]["hp"]
    if mine <= 0 and theirs <= 0:
        return "draw"
    if theirs <= 0:
        return "win"
    if mine <= 0:
        return "loss"
    raise ValueError("Match marked over while both players still have HP")
