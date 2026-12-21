"""Select gates against the device reports in issues #3 and #10."""
from pipe_dreame import entities as e

DOCKED = {(4, 50): '[{"k":"SmartHost","v":0},{"k":"CleanRoute","v":1}]', (4, 23): 0, (4, 7): 0}


def cache(values):
    return {k: (v, 0) for k, v in values.items()}


def available(c):
    return {s for s in e.SELECTS if e.select_available(c, s)}


def test_customized_cleaning_on_hides_the_global_selects_as_reported():
    """#10: cleaning_mode unavailable while docked with its value known only happens with 4.26 on, by design."""
    c = cache({**DOCKED, (4, 26): 1, (28, 46): 0})
    assert available(c) == {"cleangenius"} and e.select(c, "cleaning_mode")[0] == "sweeping_and_mopping"
    assert "cleaning_mode" in available(cache({**DOCKED, (4, 26): 0, (28, 46): 0}))  # control: 4.26 off


def test_mop_temperature_needs_its_own_value():
    base = {**DOCKED, (4, 26): 0}
    assert "mop_temperature" not in available(cache(base))  # #3: a model that never sends 28.46
    assert "mop_temperature" in available(cache({**base, (28, 46): 1}))
