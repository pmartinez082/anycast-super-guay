from types import SimpleNamespace
from app.decision.selector import PopSelector


def cluster(name, eligible):
    return SimpleNamespace(
        name=name,
        pop_eligible=eligible,
    )


def test_bilbao_preferred():
    selector = PopSelector()

    result = selector.select([
        cluster("bilbao", True),
        cluster("donosti", True),
    ])

    assert result["selected_pop"] == "bilbao"


def test_failover_to_donosti():
    selector = PopSelector()

    result = selector.select([
        cluster("bilbao", False),
        cluster("donosti", True),
    ])

    assert result["selected_pop"] == "donosti"


def test_only_bilbao_available():
    selector = PopSelector()

    result = selector.select([
        cluster("bilbao", True),
        cluster("donosti", False),
    ])

    assert result["selected_pop"] == "bilbao"


def test_no_pop_available():
    selector = PopSelector()

    result = selector.select([
        cluster("bilbao", False),
        cluster("donosti", False),
    ])

    assert result["selected_pop"] is None


def test_both_healthy_prefer_bilbao():
    result = PopSelector().select([
        cluster("bilbao", True),
        cluster("donosti", True),
    ])

    assert result["local_preferences"] == {
        "bilbao": 200,
        "donosti": 100,
    }


def test_only_donosti_healthy():
    result = PopSelector().select([
        cluster("bilbao", False),
        cluster("donosti", True),
    ])

    assert result["local_preferences"] == {
        "bilbao": 100,
        "donosti": 200,
    }


def test_only_bilbao_healthy():
    result = PopSelector().select([
        cluster("bilbao", True),
        cluster("donosti", False),
    ])

    assert result["local_preferences"] == {
        "bilbao": 200,
        "donosti": 100,
    }


def test_no_eligible_pop_does_not_change_preferences():
    result = PopSelector().select([
        cluster("bilbao", False),
        cluster("donosti", False),
    ])

    assert result["selected_pop"] is None
    assert result["local_preferences"] is None