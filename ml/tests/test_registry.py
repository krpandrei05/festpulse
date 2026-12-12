import pytest

from festpulse_ml.registry import available, load, load_many


def test_rule_twins_load_by_name_and_version():
    a = load("lying-persistence@1")
    assert (a.name, a.version, a.method) == ("lying-persistence", "1", "rule")
    assert load("asym-motion@1").name == "asym-motion"
    assert load("cyclic-motion@1").name == "cyclic-motion"


def test_parameters_reach_the_analyzer():
    assert load("lying-persistence@1", min_down_s=8.0).min_down_s == 8.0


def test_every_available_name_loads():
    required = {"intrusion-polygon@1": {"areas": [[(0, 0), (1, 0), (1, 1)]]}}
    for ref in available():
        a = load(ref, **required.get(ref, {}))
        assert f"{a.name}@{a.version}" == ref


def test_an_unknown_name_lists_what_exists():
    with pytest.raises(KeyError, match="lying-persistence@1"):
        load("fight-tcn@9.9")


def test_a_reference_without_a_version_is_rejected():
    with pytest.raises(ValueError, match="name@version"):
        load("lying-persistence")


def test_the_environment_variable_form_loads_in_order():
    analyzers = load_many(" lying-persistence@1, asym-motion@1 ,,cyclic-motion@1 ")
    assert [a.name for a in analyzers] == ["lying-persistence", "asym-motion", "cyclic-motion"]
    assert load_many("") == []
