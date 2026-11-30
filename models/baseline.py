# predict the same win rate for every deck, ignoring the deck features. this is the baseline model, which the more complex models should beat.
import numpy as np


def fit(train):
    # average win rate over all training games = total wins / total games
    return train.wins.sum() / train.games.sum()


def predict(rate, df):
    # np.full creates an array of the same length as df, all set with the same average win rate
    return np.full(len(df), rate)
