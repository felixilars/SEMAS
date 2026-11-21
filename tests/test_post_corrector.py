"""
Unit tests for the weighted Levenshtein distance and the matching of OCR text against the parts list lexicon.
"""

import os
import subprocess
import sys

from src.ocr_engine.post_corrector import PostCorrector, compute_weighted_levenshtein

def test_optical_confusion_is_cheap():
    """ O read for 0 costs less than an unrelated substitution."""
    assert compute_weighted_levenshtein("R1O1", "R101") == 0.15
    assert compute_weighted_levenshtein("R1X1", "R101") == 1.0

def test_lowercase_text_matches():
    """ OCR text in lower case is compared in upper case."""
    result = PostCorrector(["R101", "R205"]).resolve("r1o1")
    assert (result.resolved_refdes, result.status) == ("R101", "AUTO_LINKED")

def test_other_component_family_is_never_auto_linked():
    """ IC12 is an integrated circuit; it must not become the capacitor C12."""
    result = PostCorrector(["C12", "R5"]).resolve("IC12")
    assert result.status != "AUTO_LINKED"

def test_confusion_in_the_first_letter_is_not_a_family_change():
    """ 1C12 is IC12 with I read as 1, not a third family."""
    result = PostCorrector(["IC12", "C12"]).resolve("1C12")
    assert (result.resolved_refdes, result.status) == ("IC12", "AUTO_LINKED")

def test_ties_are_ordered_by_name_whatever_the_lexicon_order():
    """ R10 is at distance 1 from R102 and R103: the result does not depend on the lexicon order."""
    first = PostCorrector(["R103", "R102"]).resolve("R10")
    second = PostCorrector(["R102", "R103"]).resolve("R10")
    assert first.candidates == second.candidates and first.candidates[0][0] == "R102"
    assert first.status == "REVIEW_QUEUE"

def test_result_does_not_depend_on_the_hash_seed():
    """ Two interpreters with different hash seeds rank the same candidates."""
    code = "from src.ocr_engine.post_corrector import PostCorrector; print(PostCorrector({'R103', 'R102', 'R104'}).resolve('R10').candidates)"
    outputs = set()
    for seed in ("1", "2", "3"):
        env = dict(os.environ, PYTHONHASHSEED=seed)
        outputs.add(subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True).stdout)
    assert len(outputs) == 1
