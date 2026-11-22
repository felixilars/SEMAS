"""
Entity Resolver
===============
Builds the graph of a manual: parts list rows first, since they define the lexicon D_BOM, then each OCR reading matched against that lexicon and filed as linked, queued for review or unresolved.
"""

from src.graph.entities import ManualGraph, Occurrence

def register_reading(graph, corrector, reading):
    """ Match one reading against the lexicon and add it to the graph.

    Args:
      - graph (ManualGraph) : Graph being built.
      - corrector (PostCorrector) : Corrector holding the lexicon of the graph.
      - reading (Reading) : Box and text from the detector and OCR.
    Returns: The Occurrence added. A queued occurrence carries the closest entry as its RefDes; an unresolved one keeps the text as read.
    """
    correction = corrector.resolve(reading.raw_text)
    occurrence = Occurrence(
        ref_des=correction.text if correction.status == "unresolved" else correction.ref_des,
        view=reading.view,
        page_number=reading.page_number,
        bbox=reading.bbox,
        raw_text=reading.raw_text,
        confidence=reading.confidence,
        status=correction.status,
        candidates=correction.candidates,
    )
    graph.add_occurrence(occurrence)
    return occurrence

def build_graph(manual_id, device_model, bom_items, readings, corrector):
    """ Graph of one manual from its parts list rows and its schematic and PCB readings.

    Args:
      - manual_id (str) : Manual identifier.
      - device_model (str) : Device name.
      - bom_items (list) : BOMItem rows from the parts list parser.
      - readings (list) : Reading records from the detector and OCR.
      - corrector (PostCorrector) : Gives the thresholds; its lexicon is replaced by the one of this manual.
    Returns: ManualGraph.
    """
    graph = ManualGraph(manual_id=manual_id, device_model=device_model)
    for item in bom_items:
        graph.add_bom_item(item)
    corrector.set_lexicon(graph.lexicon())
    for reading in readings:
        register_reading(graph, corrector, reading)
    return graph
