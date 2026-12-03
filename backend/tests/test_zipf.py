import random

from app.analyzers.zipf import chart_points, expected_count, fit, rank_table


def zipf_tokens(alpha: float, vocab: int = 400, n: int = 20000, seed: int = 1) -> list[str]:
    """Exact Zipf counts: word r appears about C / r**alpha times."""
    weights = [1 / r ** alpha for r in range(1, vocab + 1)]
    total = sum(weights)
    toks = []
    for r, w in enumerate(weights, start=1):
        toks += [f"w{r}"] * max(1, round(n * w / total))
    random.Random(seed).shuffle(toks)
    return toks


def test_recovers_known_slope():
    for alpha in (0.8, 1.0, 1.3):
        res = fit(zipf_tokens(alpha), trim_single_use_tail=False)
        assert abs(res["alpha"] - alpha) < 0.06, res
        assert res["r2"] > 0.97


def test_tail_trim_is_configurable():
    toks = zipf_tokens(1.0, vocab=300, n=600)  # short text: long single-use plateau
    trimmed, untrimmed = fit(toks, True), fit(toks, False)
    assert trimmed["trimmed"] is True and untrimmed["trimmed"] is False
    assert trimmed["n_points"] < untrimmed["n_points"]
    assert abs(trimmed["alpha"] - 1.0) < abs(untrimmed["alpha"] - 1.0)


def test_too_little_text():
    assert fit(["a", "b"])["alpha"] is None


def test_ties_share_average_rank():
    table = rank_table(["a", "a", "b", "c"])
    assert table[0] == ("a", 2, 1.0)
    assert {r for _, _, r in table[1:]} == {2.5}


def test_expected_count_and_chart():
    res = fit(zipf_tokens(1.0), trim_single_use_tail=False)
    assert expected_count(res, 1) > expected_count(res, 10)
    pts = chart_points(zipf_tokens(1.0, vocab=1000, n=30000), 50)
    assert len(pts) <= 52 and pts[0][0] == 1 and pts[-1][0] == 1000
