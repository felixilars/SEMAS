"""
Unit tests for the weighted Levenshtein distance and the matching of OCR text against the parts list lexicon.
"""

import os
import subprocess
import sys

import pytest

from src.graph.entities import STATUSES
from src.ocr_engine.post_corrector import PostCorrector, compute_weighted_levenshtein

def test_optical_confusion_is_cheap():
    """ O read for 0 costs less than an unrelated substitution."""
    assert compute_weighted_levenshtein("R1O1", "R101") == 0.15
    assert compute_weighted_levenshtein("R1X1", "R101") == 1.0

def test_lowercase_text_matches():
    """ OCR text in lower case is compared in upper case."""
    result = PostCorrector(["R101", "R205"]).resolve("r1o1")
    assert (result.ref_des, result.status) == ("R101", "auto")

def test_other_component_family_is_never_auto_linked():
    """ IC12 is an integrated circuit; it must not become the capacitor C12."""
    result = PostCorrector(["C12", "R5"]).resolve("IC12")
    assert result.status != "auto"

def test_confusion_in_the_first_letter_is_not_a_family_change():
    """ 1C12 is IC12 with I read as 1, not a third family."""
    result = PostCorrector(["IC12", "C12"]).resolve("1C12")
    assert (result.ref_des, result.status) == ("IC12", "auto")

def test_ties_are_ordered_by_name_whatever_the_lexicon_order():
    """ R10 is at distance 1 from R102 and R103: the result does not depend on the lexicon order."""
    first = PostCorrector(["R103", "R102"]).resolve("R10")
    second = PostCorrector(["R102", "R103"]).resolve("R10")
    assert first.candidates == second.candidates == ["R102", "R103"]
    assert first.status == "review"

def test_result_does_not_depend_on_the_hash_seed():
    """ Two interpreters with different hash seeds rank the same candidates."""
    code = "from src.ocr_engine.post_corrector import PostCorrector; print(PostCorrector({'R103', 'R102', 'R104'}).resolve('R10').candidates)"
    outputs = set()
    for seed in ("1", "2", "3"):
        env = dict(os.environ, PYTHONHASHSEED=seed)
        outputs.add(subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True).stdout)
    assert len(outputs) == 1

def test_close_second_candidate_blocks_the_auto_link():
    """ C1O is 0.15 from C10; G10 at 0.5 is too close behind, so a person decides."""
    assert PostCorrector(["C10"]).resolve("C1O").status == "auto"
    result = PostCorrector(["C10", "G10"]).resolve("C1O")
    assert (result.ref_des, result.status) == ("C10", "review")

def test_status_uses_the_graph_vocabulary():
    """ The status can be stored on an occurrence as it is."""
    corrector = PostCorrector(["R101"])
    for text in ("R101", "R10", "Q999"):
        assert corrector.resolve(text).status in STATUSES

def test_candidates_stop_at_the_review_threshold():
    """ R999 is too far from R10 to be offered to the reviewer."""
    result = PostCorrector(["R999", "R102", "R103"]).resolve("R10")
    assert result.candidates == ["R102", "R103"]

def test_empty_lexicon_and_empty_text_are_unresolved():
    """ Nothing to match against, or nothing read: no RefDes is proposed."""
    for corrector, text in ((PostCorrector([]), "R101"), (PostCorrector(["R101"]), "  ")):
        result = corrector.resolve(text)
        assert (result.ref_des, result.status, result.candidates) == (None, "unresolved", [])

def test_thresholds_out_of_order_are_refused():
    """ An auto-link threshold above the review threshold makes the triage meaningless."""
    with pytest.raises(ValueError):
        PostCorrector(["R101"], auto_threshold=2.0, review_threshold=1.0)
