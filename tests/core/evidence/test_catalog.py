from pact.evidence import CONTROLS, CONTROLS_BY_ID, REFERENCES


def test_every_mapping_points_at_a_known_reference():
    for control in CONTROLS:
        assert control.maps_to, control.id
        for key, coverage in control.maps_to:
            assert key in REFERENCES, (control.id, key)
            assert coverage in ("covered", "partial")


def test_every_reference_is_used_by_a_control():
    used = {key for control in CONTROLS for key, _ in control.maps_to}
    assert set(REFERENCES) == used


def test_control_ids_are_unique():
    assert len(CONTROLS_BY_ID) == len(CONTROLS)


def test_covered_items_match_the_control_map():
    covered = {
        REFERENCES[key].id
        for control in CONTROLS
        for key, coverage in control.maps_to
        if coverage == "covered"
    }
    assert covered == {"GV 1.4", "MP 4.2", "MS 2.8", "MS 2.10"}
