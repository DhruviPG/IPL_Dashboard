import json
from pathlib import Path

import joblib
from django.conf import settings
from django.db.models import Q

from .models import Match


ARTIFACT_DIR = Path(settings.BASE_DIR) / 'artifacts'
OUTCOME_ARTIFACT = ARTIFACT_DIR / 'match_outcome.joblib'
OUTCOME_METADATA = ARTIFACT_DIR / 'match_outcome.json'


def _outcome_rows():
    matches = (Match.objects.filter(winner__isnull=False)
               .select_related('team1', 'team2', 'venue', 'toss_winner')
               .order_by('date', 'id'))
    rows = []
    for match in matches:
        rows.append({
            'team1': match.team1.name,
            'team2': match.team2.name,
            'venue': match.venue.name if match.venue else 'Unknown',
            'toss_winner': match.toss_winner.name if match.toss_winner else 'Unknown',
            'toss_decision': match.toss_decision or 'Unknown',
            'winner': int(match.winner_id == match.team1_id),
        })
    return rows


def train_outcome_model():
    import pandas as pd
    from sklearn.compose import ColumnTransformer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import OneHotEncoder

    rows = _outcome_rows()
    if len(rows) < 10:
        raise ValueError('At least 10 completed matches are required to train the outcome model.')
    split = int(len(rows) * 0.8)
    if split < 5 or len({row['winner'] for row in rows[split:]}) < 2:
        raise ValueError('The time-based test set must contain both outcome classes.')
    features = ['team1', 'team2', 'venue', 'toss_winner', 'toss_decision']
    x_train = pd.DataFrame(rows[:split])
    x_test = pd.DataFrame(rows[split:])
    if x_train['winner'].nunique() < 2:
        raise ValueError('The time-based training set must contain both outcome classes.')
    transformer = ColumnTransformer([('categorical', OneHotEncoder(handle_unknown='ignore'), features)])
    pipeline = Pipeline([('features', transformer), ('model', LogisticRegression(max_iter=1000, class_weight='balanced'))])
    pipeline.fit(x_train[features], x_train['winner'])
    predictions = pipeline.predict(x_test[features])
    probabilities = pipeline.predict_proba(x_test[features])[:, 1]
    metrics = {
        'accuracy': accuracy_score(x_test['winner'], predictions),
        'precision': precision_score(x_test['winner'], predictions, zero_division=0),
        'recall': recall_score(x_test['winner'], predictions, zero_division=0),
        'f1': f1_score(x_test['winner'], predictions, zero_division=0),
    }
    if x_test['winner'].nunique() == 2:
        metrics['roc_auc'] = roc_auc_score(x_test['winner'], probabilities)
    ARTIFACT_DIR.mkdir(exist_ok=True)
    joblib.dump(pipeline, OUTCOME_ARTIFACT)
    OUTCOME_METADATA.write_text(json.dumps({
        'model': 'LogisticRegression',
        'features': features,
        'training_rows': split,
        'test_rows': len(x_test),
        'metrics': metrics,
    }, indent=2))
    return metrics


def predict_outcome(*, team1, team2, venue='Unknown', toss_winner='Unknown', toss_decision='Unknown'):
    if not OUTCOME_ARTIFACT.exists():
        raise FileNotFoundError('The outcome model has not been trained yet.')
    model = joblib.load(OUTCOME_ARTIFACT)
    result = model.predict_proba([{
        'team1': team1,
        'team2': team2,
        'venue': venue or 'Unknown',
        'toss_winner': toss_winner or 'Unknown',
        'toss_decision': toss_decision or 'Unknown',
    }])[0]
    return {'team1_probability': round(float(result[1]), 4), 'team2_probability': round(float(result[0]), 4)}
