
from types import SimpleNamespace

from app.decision.selector import PopSelector


def cluster(name, cpu_values):
    return SimpleNamespace(
        name=name,
        node_metrics=[
            {"cpu_percent": value}
            for value in cpu_values
        ],
    )


BILBAO_PREFERRED = {"bilbao": 200, "donosti": 100}
DONOSTI_PREFERRED = {"bilbao": 100, "donosti": 200}


def test_select_bilbao_when_cpu_is_lower_by_more_than_threshold():
    result = PopSelector().select(
        [
            cluster("bilbao", [20.0]),
            cluster("donosti", [30.0]),
        ],
        BILBAO_PREFERRED,
    )

    assert result["selected_pop"] == "bilbao"
    assert result["local_preferences"] == BILBAO_PREFERRED
    assert result["cpu_difference"] == 10.0


def test_select_donosti_when_cpu_is_lower_by_more_than_threshold():
    result = PopSelector().select(
        [
            cluster("bilbao", [35.0]),
            cluster("donosti", [20.0]),
        ],
        BILBAO_PREFERRED,
    )

    assert result["selected_pop"] == "donosti"
    assert result["local_preferences"] == DONOSTI_PREFERRED


def test_retain_current_preference_when_difference_is_below_threshold():
    result = PopSelector().select(
        [
            cluster("bilbao", [20.0]),
            cluster("donosti", [23.0]),
        ],
        DONOSTI_PREFERRED,
    )

    assert result["selected_pop"] == "donosti"
    assert result["local_preferences"] == DONOSTI_PREFERRED
    assert result["cpu_difference"] == 3.0


def test_switch_when_cpu_difference_is_exactly_five():
    result = PopSelector().select(
        [
            cluster("bilbao", [20.0]),
            cluster("donosti", [25.0]),
        ],
        DONOSTI_PREFERRED,
    )

    assert result["selected_pop"] == "bilbao"
    assert result["local_preferences"] == BILBAO_PREFERRED
    assert result["cpu_difference"] == 5.0


def test_no_decision_when_cpu_metrics_are_missing():
    result = PopSelector().select(
        [
            cluster("bilbao", [20.0]),
            SimpleNamespace(name="donosti", node_metrics=[]),
        ],
        BILBAO_PREFERRED,
    )

    assert result["selected_pop"] is None
    assert result["local_preferences"] is None


def test_no_decision_when_cpu_metrics_are_invalid():
    result = PopSelector().select(
        [
            cluster("bilbao", [20.0]),
            SimpleNamespace(
                name="donosti",
                node_metrics=[{"cpu_percent": None}],
            ),
        ],
        BILBAO_PREFERRED,
    )

    assert result["selected_pop"] is None
    assert result["local_preferences"] is None


def test_no_decision_when_current_preferences_are_tied():
    result = PopSelector().select(
        [
            cluster("bilbao", [20.0]),
            cluster("donosti", [22.0]),
        ],
        {"bilbao": 100, "donosti": 100},
    )

    assert result["selected_pop"] is None
    assert result["local_preferences"] is None


def test_no_decision_when_current_preferences_are_missing():
    result = PopSelector().select(
        [
            cluster("bilbao", [20.0]),
            cluster("donosti", [22.0]),
        ],
        None,
    )

    assert result["selected_pop"] is None
    assert result["local_preferences"] is None


def test_average_cpu_across_all_nodes_in_each_pop():
    result = PopSelector().select(
        [
            cluster("bilbao", [20.0, 40.0, 30.0]),
            cluster("donosti", [35.0, 36.0, 34.0]),
        ],
        BILBAO_PREFERRED,
    )

    assert result["cpu_metrics"]["bilbao"] == 30.0
    assert result["cpu_metrics"]["donosti"] == 35.0
    assert result["selected_pop"] == "bilbao"
    assert result["cpu_difference"] == 5.0
