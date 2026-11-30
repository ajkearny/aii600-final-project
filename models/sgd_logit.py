# the same logistic regression, fitted by stochastic gradient descent
# the way the class slides write it: weights <- weights - lr * gradient, on a random batch B.
import numpy as np
from .common import make_X, SEED


def sigmoid(z):
    return 1 / (1 + np.exp(-z))


def design(X, mean, sd):
    # standardise each column (so one learning rate suits all of them),
    # then add a column of ones for the intercept (weights[0], theta_0 in the slides)
    Z = ((X - mean) / sd).to_numpy()
    return np.column_stack([np.ones(len(Z)), Z])


def fit(train, lr=0.5, epochs=200, batch_size=256, seed=SEED):
    rng = np.random.default_rng(seed)
    X = make_X(train)
    mean, sd = X.mean(), X.std()  # from the training data only
    Z = design(X, mean, sd)
    wins, games = train.wins.to_numpy(), train.games.to_numpy()
    weights = np.zeros(Z.shape[1])  # weights[0] is the intercept

    for _ in range(epochs):
        order = rng.permutation(len(Z))  # shuffle each epoch
        for start in range(0, len(Z), batch_size):
            b = order[start : start + batch_size]
            y_hat = sigmoid(Z[b] @ weights)  # predicted win probability per game
            # slides: gradient = -X^T (y - p), with y -> wins and p -> games * y_hat,
            # divided by the batch's total games to get an average
            gradient = -Z[b].T @ (wins[b] - games[b] * y_hat) / games[b].sum()
            weights -= lr * gradient
    return {"weights": weights, "cols": list(X.columns), "mean": mean, "sd": sd}


def predict(fitted, df):
    X = make_X(df, fitted["cols"])
    return sigmoid(design(X, fitted["mean"], fitted["sd"]) @ fitted["weights"])
