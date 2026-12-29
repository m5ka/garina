"""Editors are Django's own users. The name others see is kept in `first_name`, which is unused otherwise."""

UNNAMED = "an editor"


def display_name(user) -> str | None:
    """Who did something, as other editors see it: the name they chose. Never the username, which is
    half of what it takes to sign in: only its owner is sent that (see SessionOut)."""
    if user is None:
        return None
    return user.first_name or UNNAMED
