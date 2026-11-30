# a small neural network (MLP)
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from .common import SEED
from .trees import make_X_trees


def fit(train, hidden=(16, 8), seed=SEED):
    # building the feature table. Uses the same table as the trees model
    X = make_X_trees(train)
    y = train.wins / train.games
    model = make_pipeline(
        StandardScaler(),
        MLPRegressor(
            hidden_layer_sizes=hidden,
            activation="relu",
            max_iter=500,
            early_stopping=True,
            random_state=seed,
        ),
    )
    model.fit(X, y)
    # keep track of the column names so that we can build the same feature table for new data when predicting
    return {"model": model, "cols": list(X.columns)}


def predict(fitted, df):
    # build table with the same columns used in training
    X = make_X_trees(df, fitted["cols"])
    # predict and clip to 0-1 because the model can't predict outside that range
    return fitted["model"].predict(X).clip(0, 1)
