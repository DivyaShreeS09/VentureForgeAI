"""Compare the trained segmentation with a rule a shop owner could apply by hand.

    python -m ml.src.evaluation.segmentation_baseline "Online Retail.csv"

The rule scores recency, frequency and spend from 1 to 4 by quartile, adds them, and cuts the
total into three tiers. It is scored with the same metrics as the trained model on the same
features, so the comparison shows what clustering adds over a hand rule. The dataset is UCI
Online Retail (CC BY 4.0); it is not stored in this repository.
"""

from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

from ml.src.evaluation.clustering_metrics import evaluate_clustering
from ml.src.preprocessing.customer_segmentation import build_rfm_features, winsorize_rfm
from ml.src.training.train_customer_segmentation_artifact import (
    FEATURE_ORDER,
    _transformed_features,
)

SNAPSHOT = pd.Timestamp("2011-12-10")


def rule_tier_labels(rfm: pd.DataFrame) -> np.ndarray:
    """0 = low, 1 = middle, 2 = high value, from quartile scores of recency, frequency, spend."""

    def quartile(column: str, best_is_low: bool) -> pd.Series:
        labels = [4, 3, 2, 1] if best_is_low else [1, 2, 3, 4]
        return pd.qcut(rfm[column].rank(method="first"), 4, labels=labels).astype(int)

    score = (
        quartile("recency_days", True)
        + quartile("frequency", False)
        + quartile("monetary", False)
    )
    return np.where(score >= 10, 2, np.where(score >= 6, 1, 0))


def baseline_metrics(frame: pd.DataFrame) -> dict:
    rfm, _ = winsorize_rfm(build_rfm_features(frame, reference_date=SNAPSHOT))
    features, _ = _transformed_features(rfm[FEATURE_ORDER])
    return evaluate_clustering(features, rule_tier_labels(rfm))


if __name__ == "__main__":
    print(
        json.dumps(baseline_metrics(pd.read_csv(sys.argv[1])), indent=1, default=float)
    )
