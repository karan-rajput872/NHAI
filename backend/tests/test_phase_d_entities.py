"""Gate D5 tests: split-line continuation, section context, and structure chainage proximity."""

from app.extraction.text_extractor import extract_entities_from_page_text


def test_split_line_labels_and_detached_units() -> None:
    """Split-line label+value and value+unit pairs are extracted deterministically."""
    text = (
        "Package II\n"
        "Carriageway Width:\n"
        "2 x 7.0 m\n"
        "Chainage:\n"
        "Km 12+500\n"
        "Shoulder Width: 2.5\n"
        "m\n"
    )
    ents = extract_entities_from_page_text(page_number=1, text=text)
    geo = {e.field_name: e for e in ents if e.entity_type == "road_geometry"}
    assert geo["carriageway_width"].normalized_value == "14"
    assert geo["carriageway_width"].attributes["section_context"] == "Package II"
    assert geo["shoulder_width"].normalized_value == "2.5"
    assert any(e.entity_type == "chainage" and e.normalized_value == "12500" for e in ents)


def test_structure_chainage_bleed_prevented_and_multiple_chainages_marked_ambiguous() -> None:
    """Structure does not steal unrelated chainage; multiple chainages in tail mark entity ambiguous."""
    text_clean = "At Km 5+000 alignment bends; Minor Bridge at Km 12+500 span 2 x 15 m"
    ents = extract_entities_from_page_text(page_number=2, text=text_clean)
    structs = [e for e in ents if e.entity_type == "structure"]
    assert len(structs) == 1
    assert structs[0].attributes["chainage_m"] == "12500"

    text_ambig = "Minor Bridge between Km 10+000 and Km 10+200"
    ents_ambig = extract_entities_from_page_text(page_number=2, text=text_ambig)
    st_ambig = [e for e in ents_ambig if e.entity_type == "structure"][0]
    assert st_ambig.extraction_status == "ambiguous"
    assert st_ambig.attributes.get("chainage_ambiguous") is True
