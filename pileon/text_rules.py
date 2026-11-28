"""Keyword and regex rules used by stage 1 and the keyword fallback in stage 2."""

import re
from datetime import datetime, timezone

DUNK = re.compile(
    r"^\W*(lol|lmao+|lmfao|ratio|l|👀+|🤡+|💀+|😂+|🤣+|this you\??|ok and\??|cope|seethe|"
    r"imagine|yikes|cringe|who asked|nobody asked|touch grass|log off|the audacity|"
    r"bye|k|sure jan|okay buddy|ok buddy|💅|🥱|😴|🙄|🫵😂)\W*$",
    re.I,
)

POSITIVE = re.compile(
    r"\b(congrat\w*|happy birthday|love (this|you|it)|thank(s| you)|proud of you|so cute|"
    r"amazing|well done|great (job|work|post)|beautiful|welcome|you got this|hugs?)\b"
    r"|❤️|💕|🥰|🫂|🎉",
    re.I,
)

INSULTS = (r"(idiot|stupid|moron|loser|pathetic|clown|trash|garbage|disgusting|grifter|liar|"
           r"fraud|dumb|ugly|creep|scum|freak|bitch|cunt|worthless|embarrassing|joke|bozo|subhuman|"
           r"dumbass|dumbshit|dipshit|shithead|asshole|jackass|dumbfuck)")
YOU = r"(you|you're|youre|ur|u r|your|yall|y'all)"

HOSTILE_PATTERNS = [
    re.compile(rf"\b{YOU}\b.{{0,25}}\b{INSULTS}\b", re.I),
    re.compile(r"\b(kys|kill yourself|unalive yourself|hope you die|neck yourself)\b", re.I),
    re.compile(r"\b(log off|delete (your|ur) (account|acc)|nobody asked|no one asked|"
               r"shut (the fuck )?up|stfu|fuck off|go away|leave bluesky|go back to (twitter|x))\b", re.I),
]
SELF_HARM = HOSTILE_PATTERNS[1]
NEGATED_INSULT = re.compile(r"\b(not|aren't|arent|isn't|never|no one thinks)\b.{0,12}\b" + INSULTS, re.I)
ARGUMENT_WORDS = re.compile(r"\b(policy|argument|article|source|data|evidence|bill|point|claim|"
                                r"study|law)\b", re.I)

PERSONAL_NEGATIVE = re.compile(
    r"\b(shame on you|you should be ashamed|disgrace|monster|coward|racist|fascist|hypocrite|"
    r"scumbag|piece of shit|go to hell|going to hell|evil|vile|spineless|traitor)\b", re.I)

THIRD_PERSON = re.compile(
    r"\b(he|him|his|he's|she|her|she's|this (guy|dude|man|woman|lady|person)|"
    r"that (guy|dude|man|woman|lady)|these people|those people)\b", re.I)

CRITIQUE_CUE = re.compile(
    r"\b(disagree|wrong|not true|untrue|misleading|incorrect|actually|evidence|policy|data|"
    r"source|argument|but (the|this|that)|this (bill|law|plan|rule)|doesn't work|won't work|"
    r"bad idea|i don't think|that's not how)\b", re.I)
SUPPORT_CUE = re.compile(r"\b(agree|exactly|well said|this is right|good point|so true|"
                         r"spot on|100%|thank you for)\b", re.I)

# profanity aimed at a person ("fuck you", "dumbshit"), not intensifiers like "are you fucking kidding"
DIRECT_PROFANITY = re.compile(
    r"\b(fuck (you|u|off|right off)|f\W?ck (you|off)|stfu|shut the fuck up|bull ?shit|dog ?shit|"
    r"dumb ?shit|dumb ?ass|dumb ?fuck|dipshit|shithead|asshole|jackass)\b", re.I)

# narrower: profanity that can only be aimed at a person; strong enough to override the model
PERSON_PROFANITY = re.compile(
    r"\b(fuck (you|u|off|right off)|f\W?ck (you|off)|stfu|shut the fuck up|"
    r"dumb ?shit|dumb ?ass|dumb ?fuck|dipshit|shithead|asshole|jackass)\b", re.I)

# quote-posts that hold the post up for ridicule in front of the quoter's own followers
QUOTE_DUNK = re.compile(
    r"(\b(main character|worst take|bad take|hot garbage|(bad )?(tweet|post|take) of the (day|week|year)|"
    r"imagine (posting|writing|thinking)|posting this|blocked for this|ratio(ed)?|clown(s|ing)?|"
    r"everybody look|look at this (guy|person|dude)|brain ?rot|cringe)\b|🤡|💀)", re.I)

MENTION_OR_LINK = re.compile(r"@\S+|https?://\S+")
HANDLE = re.compile(r"@[\w.-]+")


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", MENTION_OR_LINK.sub("", text.lower())).strip()


def is_dunk(text: str) -> bool:
    stripped = MENTION_OR_LINK.sub("", text).strip()
    return bool(DUNK.match(stripped)) or (0 < len(stripped) <= 3 and not POSITIVE.search(stripped))


def is_positive(text: str) -> bool:
    return bool(POSITIVE.search(text))


def is_hostile(text: str) -> bool:
    # criticism of an argument doesn't count
    if not text.strip() or NEGATED_INSULT.search(text) or POSITIVE.search(text):
        return False
    hit = any(p.search(text) for p in HOSTILE_PATTERNS)
    if hit and ARGUMENT_WORDS.search(text) and not SELF_HARM.search(text):
        return False
    return hit


def is_insult(text: str) -> bool:
    return is_hostile(text) or bool(PERSONAL_NEGATIVE.search(text)) \
        or bool(re.search(rf"\b{INSULTS}\b", text, re.I))


def is_direct_profanity(text: str) -> bool:
    return bool(DIRECT_PROFANITY.search(text)) and not NEGATED_INSULT.search(text)


def is_person_profanity(text: str) -> bool:
    return bool(PERSON_PROFANITY.search(text)) and not NEGATED_INSULT.search(text)


def is_quote_dunk(text: str) -> bool:
    return bool(QUOTE_DUNK.search(text))


def says_you(text: str) -> bool:
    return bool(re.search(rf"\b{YOU}\b", text, re.I))


def redact_handles(text: str) -> str:
    return HANDLE.sub("@[redacted]", text)


_FRACTION = re.compile(r"(\.\d{6})\d+")


def parse_time(value: str):
    if not value:
        return None
    try:
        cleaned = _FRACTION.sub(r"\1", value.replace("Z", "+00:00"))
        parsed = datetime.fromisoformat(cleaned)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        return None
