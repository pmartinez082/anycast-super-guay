from app.decision.reconciliation import BGPReconciler


def test_preferences_unchanged():
    current = {
        "preferences": {
            "bilbao": 150,
            "donosti": 100,
        }
    }

    desired = {
        "bilbao": 150,
        "donosti": 100,
    }

    assert BGPReconciler.needs_update(current, desired) is False


def test_preferences_changed():
    current = {
        "preferences": {
            "bilbao": 150,
            "donosti": 100,
        }
    }

    desired = {
        "bilbao": 100,
        "donosti": 200,
    }

    assert BGPReconciler.needs_update(current, desired) is True
