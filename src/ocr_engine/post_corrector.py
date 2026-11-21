"""
OCR Post-Correction and Lexicon Cross-Matching Engine
======================================================
Matches OCR text against the RefDes of the parts list (lexicon D_BOM) with a weighted Levenshtein distance, then sorts each match into auto-linked, review queue or unresolved.
"""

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

class CorrectionResult:
    """ Container for reference designator post-correction outcome."""

    def __init__(self, raw_text, extracted_refdes, spec_value, resolved_refdes, status, distance, confidence, candidates):
        """ Initialize correction result container.

        Args:
          - raw_text (str) : Original raw text from OCR.
          - extracted_refdes (str) : Normalized candidate reference designator.
          - spec_value (str | None) : Attached electrical spec value.
          - resolved_refdes (str) : Best matched target from dynamic lexicon.
          - status (str) : HITL status ('AUTO_LINKED', 'REVIEW_QUEUE', 'UNRESOLVED').
          - distance (float) : Weighted Levenshtein distance to resolved target.
          - confidence (float) : Confidence score between 0.0 and 1.0.
          - candidates (list) : List of candidate tuples (refdes, distance).
        Returns: None.
        """
        self.raw_text = raw_text
        self.extracted_refdes = extracted_refdes
        self.spec_value = spec_value
        self.resolved_refdes = resolved_refdes
        self.status = status
        self.distance = distance
        self.confidence = confidence
        self.candidates = candidates

class PostCorrector:
    """ Resolves OCR text against dynamic manual lexicons with 3-tier HITL triage."""

    def __init__(self, lexicon=None, auto_threshold=0.5, review_threshold=1.6, margin_threshold=0.4):
        """ Initialize post-corrector instance.

        Args:
          - lexicon (set | list | None) : Set of valid component reference designators.
          - auto_threshold (float) : Maximum distance for automatic linking.
          - review_threshold (float) : Maximum distance for human review queue.
          - margin_threshold (float) : Minimum margin between top 2 candidates for auto-link.
        Returns: None.
        """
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
        """ Resolve noisy OCR text against the dynamic lexicon.

        Args:
          - raw_text (str) : Input text from OCR engine.
        Returns: CorrectionResult instance with resolved reference designator.
        """
        clean_ref, spec_val = split_refdes_and_spec(raw_text)

        if not clean_ref:
            return CorrectionResult(
                raw_text, "", spec_val, "", "UNRESOLVED", 99.0, 0.0, []
            )

        # 1. Exact match fast path
        if clean_ref in self.lexicon:
            return CorrectionResult(
                raw_text, clean_ref, spec_val, clean_ref, "AUTO_LINKED", 0.0, 1.0, [(clean_ref, 0.0)]
            )

        if not self.lexicon:
            # Lexicon is empty; keep cleaned text as unverified
            return CorrectionResult(
                raw_text, clean_ref, spec_val, clean_ref, "UNRESOLVED", 0.0, 0.5, []
            )

        # 2. Rank the whole lexicon; equal distances are ordered by name so the result never depends on input order
        scored = sorted(((compute_weighted_levenshtein(clean_ref, target), target) for target in self.lexicon))
        top_candidates = [(target, dist) for dist, target in scored[:5]]

        best_target, best_dist = top_candidates[0]
        second_dist = top_candidates[1][1] if len(top_candidates) > 1 else 99.0

        # Compute confidence: inverse normalized distance
        conf = max(0.0, min(1.0, 1.0 - (best_dist / max(1.0, float(len(clean_ref))))))

        # 3. Triage
        margin = second_dist - best_dist
        if best_dist <= self.auto_threshold and margin >= self.margin_threshold:
            status = "AUTO_LINKED"
        elif best_dist <= self.review_threshold:
            status = "REVIEW_QUEUE"
        else:
            status = "UNRESOLVED"

        return CorrectionResult(
            raw_text, clean_ref, spec_val, best_target, status, best_dist, conf, top_candidates
        )
