"""Compare the deflated Sharpe hurdle of edge validation V0.1 and V0.2 on invented returns.

Needs numpy, which no evaluation uses. It reads and writes no file and calls no service.
Every method follows `strategy_edge_validation`, with the bootstrap draws shared by all worlds.
"""

from __future__ import annotations

import argparse
import itertools
import json
import math

import numpy as np

from crypto_autopilot.research.strategy_edge_validation_v0_2 import NormalDist, luck_hurdle

UPDATE_DAYS, VALIDATION_DAYS, SAMPLES, BLOCKS, GROUP = 728, 365, 999, 8, 8
YEAR = math.sqrt(365)
HALVES = [
    (list(half), [b for b in range(BLOCKS) if b not in half])
    for half in itertools.combinations(range(BLOCKS), BLOCKS // 2)
]


def bootstrap_counts(days: int, rng: np.random.Generator) -> np.ndarray:
    """How often each day is drawn in each stationary bootstrap sample, mean block 10 days."""

    counts, rows = np.zeros((SAMPLES, days), np.float32), np.arange(SAMPLES)
    day = rng.integers(0, days, SAMPLES)
    np.add.at(counts, (rows, day), 1)
    for _ in range(1, days):
        day = np.where(
            rng.random(SAMPLES) < 0.1, rng.integers(0, days, SAMPLES), (day + 1) % days
        )
        np.add.at(counts, (rows, day), 1)
    return counts


def noise(rng: np.random.Generator, shape: tuple[int, ...] | int) -> np.ndarray:
    """Returns with rare large gains: skewness and kurtosis are close to recorded runs."""

    jump = np.where(rng.random(shape) < 0.03, rng.exponential(3.0, shape), 0.0) - 0.09
    return (0.8 * rng.standard_normal(shape) + jump) / math.sqrt(0.64 + 0.54 - 0.0081)


def checks(x, chosen, later, alpha, update_counts, later_counts) -> tuple[bool, bool, float]:
    """All statistical checks, once with the hurdle of V0.1 and once with that of V0.2."""

    trials = x.shape[1]
    mean, deviation = x.mean(0), x.std(0, ddof=1)
    sharpe = mean / deviation
    own = (x[:, chosen] - mean[chosen]) / x[:, chosen].std()
    variance = 1 - (own**3).mean() * sharpe[chosen]
    variance += ((own**4).mean() - 1) / 4 * sharpe[chosen] ** 2
    new = luck_hurdle(trials, UPDATE_DAYS)
    old = new * math.sqrt(UPDATE_DAYS - 1) * sharpe.std(ddof=1)
    scale = math.sqrt(UPDATE_DAYS - 1) / math.sqrt(variance)
    limit = NormalDist().inv_cdf(1 - alpha)
    beats = [(sharpe[chosen] - hurdle) * scale >= limit for hurdle in (old, new)]

    centered, t = x - mean, math.sqrt(UPDATE_DAYS) * sharpe
    drawn = update_counts @ centered / UPDATE_DAYS
    spread = update_counts @ centered**2 / UPDATE_DAYS - drawn**2
    drawn_t = math.sqrt(UPDATE_DAYS - 1) * drawn / np.sqrt(spread)
    adjusted, order = 0.0, np.argsort(-t)
    for position, trial in enumerate(order):
        above = (drawn_t[:, order[position:]].max(1) >= t[trial]).sum()
        adjusted = max(adjusted, (above + 1) / (SAMPLES + 1))
        if trial == chosen:
            break

    blocks = x.reshape(BLOCKS, UPDATE_DAYS // BLOCKS, trials)
    total, squares, days = blocks.sum(1), (blocks**2).sum(1), UPDATE_DAYS // 2

    def half_sharpe(half: list[int]) -> np.ndarray:
        first, second = total[half].sum(0), squares[half].sum(0)
        return first / days / np.sqrt((second - first**2 / days) / (days - 1))

    overfit = 0
    for inside, outside in HALVES:
        best, scores = half_sharpe(inside).argmax(), half_sharpe(outside)
        overfit += ((scores < scores[best]).sum() + 1) / (trials + 1) <= 0.5

    gain = later.mean()
    p_value = ((later_counts @ (later - gain) / VALIDATION_DAYS >= gain).sum() + 1) / (SAMPLES + 1)
    kept = gain > 0 and gain / later.std(ddof=1) >= 0.25 * sharpe[chosen]
    others = adjusted <= alpha and overfit / len(HALVES) <= 0.2 and p_value <= alpha and kept
    return bool(beats[0] and others), bool(beats[1] and others), old * YEAR


def simulate(skill, losers, worlds, trials, alpha, seed, counts) -> dict[str, float]:
    """Groups of 8 similar trials. The first group has skill, or the luckiest trial is chosen."""

    rng = np.random.default_rng(seed)
    group = np.repeat(np.arange(trials // GROUP + 1), GROUP)[:trials]
    passed, hurdles = [0, 0], []
    for _ in range(worlds):
        yearly = np.zeros(trials)
        if losers:
            yearly = np.minimum(rng.normal(-2.5, 2.5, group.max() + 1), 0)[group]
        if skill:
            yearly[:GROUP] = skill * np.linspace(0.8, 1, GROUP)
        x = math.sqrt(0.7) * noise(rng, (UPDATE_DAYS, group.max() + 1))[:, group]
        x = x + math.sqrt(0.3) * noise(rng, (UPDATE_DAYS, trials)) + yearly / YEAR
        scores = x.mean(0) / x.std(0)
        chosen = int((scores[:GROUP] if skill else scores).argmax())
        later = noise(rng, VALIDATION_DAYS) + yearly[chosen] / YEAR
        old, new, hurdle = checks(x, chosen, later, alpha, *counts)
        passed = [passed[0] + old, passed[1] + new]
        hurdles.append(hurdle)
    return {
        "true_yearly_sharpe": skill,
        "other_trials_lose": losers,
        "alpha": round(alpha, 4),
        "worlds": worlds,
        "passed_v0_1": passed[0],
        "passed_v0_2": passed[1],
        "yearly_hurdle_v0_1": round(float(np.mean(hurdles)), 2),
        "yearly_hurdle_v0_2": round(luck_hurdle(trials, UPDATE_DAYS) * YEAR, 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--trials", type=int, default=104)
    parser.add_argument("--worlds", type=int, default=400)
    parser.add_argument("--worlds-without-skill", type=int, default=3000)
    arguments = parser.parse_args()
    rng = np.random.default_rng(7)
    counts = bootstrap_counts(UPDATE_DAYS, rng), bootstrap_counts(VALIDATION_DAYS, rng)
    for alpha in (0.05, 0.05 / 3):
        for losers in (True, False):
            for skill in (0, 1, 2, 3, 4):
                worlds = arguments.worlds if skill else arguments.worlds_without_skill
                row = simulate(skill, losers, worlds, arguments.trials, alpha, 11, counts)
                print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
