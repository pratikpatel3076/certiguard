"""Text-based certificate classifier: training, evaluation and prediction.

Model: word (1-2 gram) + character (3-5 gram) TF-IDF features -> logistic
regression. The character n-grams make it tolerant of OCR mistakes.
The whole thing is one scikit-learn Pipeline saved as a single file.

Train (from the backend folder):  python -m app.services.fraud_model
"""
import csv
import json
from datetime import datetime, timezone
from functools import lru_cache

import joblib
import numpy as np
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import train_test_split
from sklearn.pipeline import FeatureUnion, Pipeline

from app import config
from app.services.training_data import FAKE_TEMPLATES, GENUINE_TEMPLATES, generate_dataset

N_PER_CLASS = 1000
SEED = 42


def build_pipeline():
    features = FeatureUnion([
        ("words", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=2)),
        ("chars", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5),
                                  sublinear_tf=True, min_df=2)),
    ])
    return Pipeline([
        ("vectorizer", features),
        ("classifier", LogisticRegression(alpha=0.25, class_weight="balanced", max_iter=2000)),
    ])


def _scores(y_true, y_pred):
    p, r, f, _ = precision_recall_fscore_support(y_true, y_pred, labels=[0, 1], average=None,
                                                  zero_division=0)
    return {"accuracy": round(accuracy_score(y_true, y_pred), 4),
            "fake": {"precision": round(p[0], 4), "recall": round(r[0], 4), "f1": round(f[0], 4)},
            "original": {"precision": round(p[1], 4), "recall": round(r[1], 4), "f1": round(f[1], 4)},
            "confusion_matrix [[fake->fake, fake->orig], [orig->fake, orig->orig]]":
                confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist()}


def evaluate(rows):
    """Two evaluations:
    - random split: test samples come from templates also seen in training
      (optimistic, measures memorisation of known layouts);
    - held-out templates: templates are dealt round-robin into 4 folds and
      each fold's templates are hidden entirely from training (a fairer
      estimate for unseen certificate styles).
    """
    texts = [r["text"] for r in rows]
    labels = np.array([r["label"] for r in rows])
    tpls = np.array([r["template"] for r in rows])

    x_tr, x_te, y_tr, y_te = train_test_split(texts, labels, test_size=0.2,
                                              stratify=labels, random_state=SEED)
    random_split = _scores(y_te, build_pipeline().fit(x_tr, y_tr).predict(x_te))

    folds, all_true, all_pred = [], [], []
    g = [t.__name__ for t in GENUINE_TEMPLATES]
    f = [t.__name__ for t in FAKE_TEMPLATES]
    for k in range(4):
        held = set(g[k::4]) | set(f[k::4])
        test = np.isin(tpls, list(held))
        model = build_pipeline().fit([t for t, m in zip(texts, test) if not m], labels[~test])
        pred = model.predict([t for t, m in zip(texts, test) if m])
        folds.append({"held_out_templates": sorted(held),
                      "accuracy": round(accuracy_score(labels[test], pred), 4)})
        all_true.extend(labels[test]); all_pred.extend(pred)
    held_out = _scores(all_true, all_pred)
    held_out["folds"] = folds
    return {"random_split_80_20": random_split, "held_out_templates_4_fold": held_out}


def train(save_path=config.MODEL_PATH, n_per_class=N_PER_CLASS, seed=SEED,
          write_artifacts=True):
    """Generate data, evaluate, fit on everything and save. Returns (pipeline, metrics)."""
    rows = generate_dataset(n_per_class=n_per_class, seed=seed)
    metrics = {
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "scikit_learn": sklearn.__version__,
        "dataset": {"source": "synthetic (app/services/training_data.py)", "seed": seed,
                    "samples": len(rows), "per_class": n_per_class,
                    "genuine_templates": len(GENUINE_TEMPLATES),
                    "fake_templates": len(FAKE_TEMPLATES)},
        "evaluation": evaluate(rows),
    }
    pipeline = build_pipeline().fit([r["text"] for r in rows], [r["label"] for r in rows])
    joblib.dump(pipeline, save_path)
    if write_artifacts:
        with open(config.TRAINING_DATA_PATH, "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=["label", "template", "text"])
            writer.writeheader()
            writer.writerows(rows)
        config.MODEL_METRICS_PATH.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    load_model.cache_clear()
    return pipeline, metrics


@lru_cache(maxsize=1)
def load_model():
    return joblib.load(config.MODEL_PATH)


def predict_certificate(text):
    """Return (prediction, probability_original); prediction is 1 or 0."""
    model = load_model()
    prob = float(model.predict_proba([text])[0][1])
    return int(prob >= 0.5), prob


def verdict_confidence(prediction, prob_original):
    """Confidence in the verdict actually given (not always P(original))."""
    return prob_original if prediction == 1 else 1.0 - prob_original


if __name__ == "__main__":
    _, m = train()
    ev = m["evaluation"]
    print(f"Trained on {m['dataset']['samples']} synthetic samples -> {config.MODEL_PATH}")
    print(f"Accuracy, random 80/20 split:      {ev['random_split_80_20']['accuracy']:.1%}")
    print(f"Accuracy, held-out templates (4x): {ev['held_out_templates_4_fold']['accuracy']:.1%}")
    for fold in ev["held_out_templates_4_fold"]["folds"]:
        print(f"   {fold['accuracy']:.1%}  hiding {', '.join(fold['held_out_templates'])}")
    print(f"Metrics -> {config.MODEL_METRICS_PATH}")
