"""Models: multiclass LightGBM (frozen parameters) and logistic regression."""
import numpy as np
import lightgbm as lgb
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

SEEDS = [1, 2, 3]


def fit_predict_lgb(Xtr, ytr, Xte):
    probs = np.zeros((len(Xte), 3))
    for s in SEEDS:
        model = lgb.LGBMClassifier(
            objective="multiclass", num_class=3, num_leaves=15, learning_rate=0.03,
            n_estimators=400, min_child_samples=400, colsample_bytree=0.8,
            subsample=0.8, subsample_freq=1, reg_lambda=10.0, random_state=s,
            n_jobs=2, verbose=-1)
        model.fit(Xtr, ytr)
        probs += model.predict_proba(Xte)
    return probs / len(SEEDS)


def fit_predict_logit(Xtr, ytr, Xte):
    sc = StandardScaler().fit(Xtr)
    a = np.clip(sc.transform(Xtr), -6, 6)
    b = np.clip(sc.transform(Xte), -6, 6)
    model = LogisticRegression(C=1.0, max_iter=2000)
    model.fit(a, ytr)
    return model.predict_proba(b)


def logloss_rows(probs, y):
    p = np.clip(probs[np.arange(len(y)), y], 1e-12, 1.0)
    return -np.log(p)
