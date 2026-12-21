"""Nickname table: formal first name -> common short forms. All lowercase."""

NICKNAMES: dict[str, tuple[str, ...]] = {
    "alexander": ("alex", "xander"),
    "andrew": ("andy", "drew"),
    "anthony": ("tony",),
    "benjamin": ("ben", "benny"),
    "christopher": ("chris",),
    "daniel": ("dan", "danny"),
    "deborah": ("debbie", "deb"),
    "edward": ("ed", "eddie", "ted"),
    "elizabeth": ("liz", "beth", "betty", "lizzie"),
    "james": ("jim", "jimmy"),
    "jennifer": ("jen", "jenny"),
    "jonathan": ("jon",),
    "joseph": ("joe",),
    "katherine": ("kate", "katie", "kathy"),
    "kenneth": ("ken", "kenny"),
    "margaret": ("peggy", "maggie", "meg"),
    "matthew": ("matt",),
    "michael": ("mike",),
    "nicholas": ("nick",),
    "patricia": ("pat", "patty", "trish"),
    "richard": ("rick", "dick", "rich"),
    "robert": ("bob", "rob", "bobby"),
    "samuel": ("sam",),
    "stephen": ("steve",),
    "susan": ("sue", "suzy"),
    "thomas": ("tom", "tommy"),
    "timothy": ("tim",),
    "william": ("bill", "will", "billy"),
}

# Short form -> every formal name it can stand for ("ed" is Edward, "ted" too).
_SHORT_TO_FORMAL: dict[str, set[str]] = {}
for _formal, _shorts in NICKNAMES.items():
    for _short in _shorts:
        _SHORT_TO_FORMAL.setdefault(_short, set()).add(_formal)


def related_first_names(a: str, b: str) -> bool:
    """True when one name is a nickname of the other, or both share a formal name."""
    a, b = a.lower(), b.lower()
    if a in NICKNAMES.get(b, ()) or b in NICKNAMES.get(a, ()):
        return True
    return bool(_SHORT_TO_FORMAL.get(a, set()) & _SHORT_TO_FORMAL.get(b, set()))
