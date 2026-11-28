"""Labels, categories and thresholds. Tune things here, not in the detection code."""

from dataclasses import dataclass
from datetime import timedelta

LABEL_TARGET = "potential-pile-on"   # the post being swarmed
LABEL_REPLY = "pile-on-reply"        # a stranger's reply/quote attacking the poster
ALL_LABELS = (LABEL_TARGET, LABEL_REPLY)


class Category:
    UNAVAILABLE = "unavailable"
    LOW_ACTIVITY = "low_activity"
    NO_SWARM = "no_swarm"
    SUPPORTIVE = "supportive_swarm"
    NOT_DIRECTED = "not_directed"
    CONTEXT_LIMITED = "context_limited_review"   # image/link post, can't tell who is targeted
    BACKLASH = "backlash_review"
    PILE_ON = "pile_on"
    MASS_PILE_ON = "mass_pile_on"                # low share but many attackers
    SUSTAINED = "sustained_pile_on"              # attackers come back on other posts


LABELED_CATEGORIES = {Category.PILE_ON, Category.MASS_PILE_ON, Category.SUSTAINED}
REVIEW_CATEGORIES = {Category.BACKLASH, Category.CONTEXT_LIMITED}

# "mockery" = short dunks like "lol" / "this you?"
ABUSIVE_DIRECTIONS = {"poster", "mockery"}


@dataclass(frozen=True)
class Thresholds:
    min_interactions: int = 10        # replies + quotes before fetching anything else
    min_strangers: int = 5
    behavior_gate: int = 3            # stage 1 score needed to run stage 2
    label_share: float = 0.20         # picked by sweep: best recall with FPR <= 5%
    min_attackers_to_label: int = 10  # ~5 attackers is an argument, not a swarm
    label_share_public: float = 0.50  # stricter for public figures
    review_share: float = 0.15
    mass_attackers: int = 30
    mass_min_sampled: int = 5
    mass_max_critique: float = 0.35
    mass_max_third_party: float = 0.35  # e.g. prompt posts where "you" isn't the poster
    supportive_share: float = 0.50
    mockery_min_attack_share: float = 0.10  # "lol" only counts next to real attacks
    repeat_min_attackers: int = 3
    repeat_min_other_posts: int = 2


DEFAULT_THRESHOLDS = Thresholds()

BURST_WINDOW = timedelta(minutes=60)
COPY_SIMILARITY = 0.75
COPY_MIN_ACCOUNTS = 3
NEW_ACCOUNT_DAYS = 30
LOW_FOLLOWERS = 15
PUBLIC_FIGURE_FOLLOWERS = 50_000
BASELINE_MIN = 2                  # floor so tiny accounts don't get huge spikes

QUOTE_PAGES = 3                   # 100 quotes per page
BASELINE_POSTS = 30
REPEAT_POSTS = 10                 # 0 turns the repeat check off
DIRECTED_SAMPLE = 60
HIDDEN_SAMPLE = 30
SAMPLE_SEED = 0

DEFAULT_NLI_MODEL = "MoritzLaurer/deberta-v3-base-zeroshot-v2.0"
