"""
OCR Post-Correction and Lexicon Cross-Matching Engine
======================================================
Matches OCR text against the RefDes of the parts list (lexicon D_BOM) with a weighted Levenshtein distance, then sorts each match into the graph statuses auto, review or unresolved.
"""

from typing import List, Optional

from pydantic import BaseModel, Field

# Substitution cost of characters a scan or the OCR often swaps; any other substitution costs 1
OPTICAL_CONFUSION_COSTS = {
    frozenset("O0"): 0.15, frozenset("I1"): 0.15, frozenset("S5"): 0.15, frozenset("Z2"): 0.15,
    frozenset("B8"): 0.15, frozenset("G6"): 0.15,
    frozenset("D0"): 0.35, frozenset("CG"): 0.35, frozenset("UV"): 0.35, frozenset("VY"): 0.35,
    frozenset("EF"): 0.35, frozenset("PR"): 0.35, frozenset("B3"): 0.35, frozenset("A4"): 0.35,
}

# Added when the first characters name different component families (IC12 against C12)
FAMILY_CHANGE_COST = 2.5

def split_refdes_and_spec(raw_text):
    """ Separate attached electrical spec or value from reference designator.

    Args:
      - raw_text (str) : Raw text string produced by OCR (e.g. 'R184 33k' or 'R 101').
    Returns: Tuple of (clean_refdes, spec_value).
    """
    if not raw_text:
        return "", None

    cleaned = raw_text.strip()
    tokens = cleaned.split()
    if not tokens:
        return "", None

    if len(tokens) == 1:
        # Standalone token, no separated spec
        return tokens[0].upper(), None

    # Multi-token analysis
    tok0 = tokens[0].upper()
    tok1 = tokens[1]

    # Subcase: Space between prefix and number (e.g. ['R', '101'] or ['IC', '402'])
    if tok0.isalpha() and len(tok0) <= 3 and any(char.isdigit() for char in tok1):
        merged_refdes = tok0 + tok1.upper()
        remaining_spec = " ".join(tokens[2:]).strip() if len(tokens) > 2 else None
        return merged_refdes, remaining_spec

    # Standard case: First token is RefDes, following tokens are spec (e.g. ['R184', '33k'])
    refdes = tok0
    spec_value = " ".join(tokens[1:]).strip()
    return refdes, (spec_value if spec_value else None)

def substitution_cost(c1, c2):
    """ Cost of replacing one character by another.

    Args:
      - c1 (str) : Character of the OCR text.
      - c2 (str) : Character of the lexicon entry.
    Returns: 0 for the same character, the confusion cost for a listed pair, 1 otherwise.
    """
    return 0.0 if c1 == c2 else OPTICAL_CONFUSION_COSTS.get(frozenset((c1, c2)), 1.0)

def compute_weighted_levenshtein(s1, s2):
    """ Edit distance where optical confusions are cheap and a change of component family is expensive.

    Args:
      - s1 (str) : OCR text, uppercase.
      - s2 (str) : Lexicon entry, uppercase.
    Returns: Distance as a float; FAMILY_CHANGE_COST is added when the first characters differ and are not an optical confusion.
    """
    previous = [float(j) for j in range(len(s2) + 1)]
    for i, c1 in enumerate(s1, 1):
        current = [float(i)]
        for j, c2 in enumerate(s2, 1):
            current.append(min(previous[j] + 1.0, current[j - 1] + 1.0, previous[j - 1] + substitution_cost(c1, c2)))
        previous = current
    distance = previous[-1]
    if s1 and s2 and substitution_cost(s1[0], s2[0]) == 1.0:
        distance += FAMILY_CHANGE_COST
    return distance

class Correction(BaseModel):
    """ Outcome of matching one OCR text against the lexicon."""

    raw_text: str
    text: str = Field(..., description="RefDes as read, uppercase, spec removed")
    spec: Optional[str] = None
    ref_des: Optional[str] = Field(default=None, description="Closest lexicon entry; None without lexicon or text")
    status: str = Field(..., description="One of STATUSES of the graph")
    distance: Optional[float] = None
    candidates: List[str] = Field(default_factory=list, description="Lexicon entries within the review threshold, best first")

class PostCorrector:
    """ Matches OCR text against the lexicon and sorts the match into auto, review or unresolved."""

    def __init__(self, lexicon=None, auto_threshold=0.5, review_threshold=1.6, margin_threshold=0.4):
        """ Initialize post-corrector instance.

        Args:
          - lexicon (iterable | None) : RefDes of the parts list.
          - auto_threshold (float) : Maximum distance for an automatic link.
          - review_threshold (float) : Maximum distance for the review queue.
          - margin_threshold (float) : Minimum distance gap to the second candidate for an automatic link.
        Returns: None.
        """
        if not 0.0 <= auto_threshold <= review_threshold or margin_threshold < 0.0:
            raise ValueError("Thresholds must satisfy 0 <= auto <= review and margin >= 0")
        self.auto_threshold = auto_threshold
        self.review_threshold = review_threshold
        self.margin_threshold = margin_threshold
        self.lexicon = []
        if lexicon:
            self.set_lexicon(lexicon)

    def set_lexicon(self, lexicon_items):
        """ Replace the lexicon.

        Args:
          - lexicon_items (iterable) : RefDes of the parts list.
        Returns: None.
        """
        self.lexicon = sorted(set(str(item).strip().upper() for item in lexicon_items) - {""})

    def resolve(self, raw_text):
        """ Match OCR text against the lexicon.

        Args:
          - raw_text (str) : Text read by the OCR engine.
        Returns: Correction. An exact match is auto-linked; otherwise the closest entry is auto-linked only when it is within auto_threshold and the second entry is at least margin_threshold farther.
        """
        text, spec = split_refdes_and_spec(raw_text)
        if not text or not self.lexicon:
            return Correction(raw_text=raw_text, text=text, spec=spec, status="unresolved")
        if text in self.lexicon:
            return Correction(raw_text=raw_text, text=text, spec=spec, ref_des=text, status="auto", distance=0.0, candidates=[text])

        # Equal distances are ordered by name so the result never depends on input order
        scored = sorted((compute_weighted_levenshtein(text, target), target) for target in self.lexicon)
        best_dist, best = scored[0]
        margin = scored[1][0] - best_dist if len(scored) > 1 else float("inf")

        if best_dist <= self.auto_threshold and margin >= self.margin_threshold:
            status = "auto"
        elif best_dist <= self.review_threshold:
            status = "review"
        else:
            status = "unresolved"
        candidates = [target for dist, target in scored if dist <= self.review_threshold]
        return Correction(raw_text=raw_text, text=text, spec=spec, ref_des=best, status=status, distance=best_dist, candidates=candidates)
