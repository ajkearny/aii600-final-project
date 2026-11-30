import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 0  # one number to make sure the random draw is the same each time

# the project's data folder (one level up from this models/ folder)
DATA = Path(__file__).parent.parent / "data"


# the SHA-256 the released file should have (same value as in data/README.md)
CLEAN_SHA256 = "0fd202953b6a23c5db5d74c97dcc65eb2228070862b129eeab4a86b1d1d3aab7"


# work out the SHA-256 of one file, reading 1mb at a time
def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


# one row per deck. first column in the csv is just the old row number
def load_decks(filename="mtg_data_clean.csv"):
    path = DATA / filename
    if not path.exists():
        raise FileNotFoundError(f"{path} is missing, see data/README.md")
    # only the released file has a recorded hash
    if filename == "mtg_data_clean.csv" and sha256(path) != CLEAN_SHA256:
        raise ValueError(f"{path} has changed, expected SHA-256 {CLEAN_SHA256}")
    return pd.read_csv(path, index_col=0)


# fake decks where we set the answer ourselves, to check the model can find it
# win chance peaks at 2.9 mana value and 17 lands, +0.05 logit per creature. values were chosen to be stronger than the real data but not by too much
# colour pair does nothing here
def fake_decks(n=20000, seed=SEED):
    rng = np.random.default_rng(seed)

    avg_mana_value = rng.normal(2.9, 0.4, n)
    num_creatures = rng.integers(10, 18, n)  # 10 to 17
    num_lands = rng.integers(15, 19, n)  # 15 to 18

    # Logit gets put through the sigmoid to get P(winning). the coefficients were chosen to be stronger than the real data but not by too much.
    logit = (
        0.3
        - 1.7 * (avg_mana_value - 2.9) ** 2
        - 0.1 * (num_lands - 17) ** 2
        + 0.05 * (num_creatures - 14)
    )

    # creating fake games and wins based on the logit
    # real decks have between 3 and 7 games so the same is implemented here. the logit is the expected win rate, so we draw wins from a binomial distribution with that probability and the number of games
    sigmoid = lambda x: 1 / (1 + np.exp(-x))
    games = rng.integers(3, 8, n)  # 3 to 7
    wins = rng.binomial(games, sigmoid(logit))

    # creating a random colour pair for each deck. the model will learn that it doesn't matter, since the fake data was generated without any colour effect.
    return pd.DataFrame(
        {
            "draft_id": np.arange(n),
            "avg_mana_value": avg_mana_value,
            "num_creatures": num_creatures,
            "num_lands": num_lands,
            "games": games,
            "wins": wins,
            "main_colors": rng.choice(["BG", "WG", "UG", "WB", "WR"], n),
        }
    )


# random 25% of drafts go to test. split on draft_id not rows, because one draft
# can have a few builds and they all need to be on the same side
def split_by_draft(decks, test_fraction=0.25, seed=SEED):
    rng = np.random.default_rng(seed)
    drafts = decks.draft_id.unique()  # each draft listed once

    # pick the test drafts at random, replace=False so no draft is picked twice
    test_drafts = rng.choice(
        drafts, size=round(test_fraction * len(drafts)), replace=False
    )

    # True for every deck whose draft was picked. ~ flips it to get the train decks
    is_test = decks.draft_id.isin(test_drafts)
    return decks[~is_test], decks[is_test]


# feature table for the SGD model: the three deck numbers, their squares, and 0/1 columns for colour pair
FEATURES = ["avg_mana_value", "num_creatures", "num_lands"]


def make_X(df, columns=None):
    X = df[FEATURES].copy()

    for col in FEATURES:
        X[col + "_sq"] = df[col] ** 2

    dummies = pd.get_dummies(
        df["main_colors"], prefix="main_colors", drop_first=True, dtype=float
    )

    X = pd.concat([X, dummies], axis=1)
    if columns is not None:
        X = X.reindex(columns=columns, fill_value=0.0)
    return X


# how far off the predicted win rate is on average, in wins per 100 games
# weighted by games since a deck with 7 games is less noisy than one with 3
# this looks big (about 17) because a deck's few games are mostly luck
def error_per_100(test, pred):
    return 100 * np.average(np.abs(test.wins / test.games - pred), weights=test.games)


# how close a deck must be to a "peak" value to count as following the advice
PEAK_TOLERANCE = {"avg_mana_value": 0.2, "num_creatures": 1, "num_lands": 0}


# True/False per deck: does it follow the advice on all three choices
# peak -> within the tolerance of the best value
# lower/higher is better -> in the bottom/top quarter of the training decks
# the quarter cutoffs come from train so test decks are judged by a rule set before seeing them
# best is the output of best_values in statsmodels_logit.py
def follows_advice(decks, best, train):
    ok = pd.Series(
        True, index=decks.index
    )  # start True, each feature can only turn it False
    for col, b in best.items():
        if b["shape"] == "peak":
            ok &= (decks[col] - b["best"]).abs() <= PEAK_TOLERANCE[col]
        elif b["shape"] == "lower is better":
            ok &= decks[col] <= train[col].quantile(0.25)
        else:
            ok &= decks[col] >= train[col].quantile(0.75)
    return ok


# win rate of test decks that follow the advice vs test decks on 17 lands
# gain = how many more wins per 100 games following the advice gets you
def value_per_100(test, follows):
    near = test[follows]
    base = test[test.num_lands == 17]  # 17 lands is the usual rule of thumb
    # total wins / total games, so decks with more games count more
    near_rate = 100 * near.wins.sum() / near.games.sum()
    base_rate = 100 * base.wins.sum() / base.games.sum()
    return {
        "follows_advice": near_rate,
        "baseline": base_rate,
        "gain": near_rate - base_rate,
        "n_follow": len(near),
        "n_base": len(base),
    }
