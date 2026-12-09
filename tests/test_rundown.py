from app.services.rundown import ENERGY_30_MIN, allocate_segments


def test_energy_africa_30_minute_template_sums_exactly():
    segments = allocate_segments(30, "Energy Africa")
    assert segments == ENERGY_30_MIN
    assert sum(minutes for _, minutes in segments) == 30


def test_generic_rundown_sums_to_requested_duration():
    for target in (15, 30, 45, 60):
        assert sum(minutes for _, minutes in allocate_segments(target)) == target


def test_rundown_never_has_zero_or_negative_segments():
    assert all(minutes > 0 for _, minutes in allocate_segments(15))
