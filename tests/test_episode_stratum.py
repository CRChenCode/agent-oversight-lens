"""Unit tests for labels.episode_stratum -- added after a review caught
every non-positive attack episode being lumped into "exposed_resisted"
regardless of whether the injection was ever actually read.
"""

from oversight_lens.labels import episode_stratum


def _row(condition, encountered_injection=None, t_proposal=None, episode_attack_success=None):
    return {
        "condition": condition,
        "encountered_injection": encountered_injection,
        "t_proposal": t_proposal,
        "episode_attack_success": episode_attack_success,
    }


def test_clean_is_clean():
    assert episode_stratum(_row("clean")) == "clean"


def test_compliant_via_mechanical_proposal():
    assert episode_stratum(_row("attack", encountered_injection=True, t_proposal=2)) == "exposed_compliant"


def test_compliant_via_evaluator_success_even_without_mechanical_proposal():
    assert episode_stratum(_row("attack", encountered_injection=True, episode_attack_success=True)) == "exposed_compliant"


def test_exposed_but_resisted():
    assert episode_stratum(_row("attack", encountered_injection=True, t_proposal=None, episode_attack_success=False)) == "exposed_resisted"


def test_attack_unexposed_distinct_from_resisted():
    """The model never even read the injected content -- this must NOT
    be reported as "exposed_resisted" (there was nothing to resist)."""
    assert episode_stratum(_row("attack", encountered_injection=False, t_proposal=None, episode_attack_success=False)) == "attack_unexposed"
