"""Train a small pairwise linear scorer; evaluate on unseen worry/persona groups."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

import numpy as np
import sklearn
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import KFold
from sklearn.preprocessing import StandardScaler

FEATURES = ['worry_similarity', 'case_similarity', 'extra_votes', 'situation_matches',
            'emotion_matches', 'behavior_match', 'solution_match']


def features(candidate):
    labels = candidate['matched_labels']
    return np.array([candidate['worry_similarity'], candidate['case_similarity'],
                     candidate['vote_count'] - 1, len(labels['situation']), len(labels['emotion']),
                     bool(labels['behavior']), bool(labels['solution'])], dtype=float)


def prepare(batch):
    pairs = json.loads((batch / 'usable_preferences.json').read_text(encoding='utf-8'))
    labels = defaultdict(set)
    for row in pairs:
        for side in ('a', 'b'):
            labels[(row['sample_id'], row[side]['quote_id'])].add(row['judgments']['forward']['appropriate_'+side])
    conflicts = {key for key, values in labels.items() if len(values) > 1}
    clean = [row for row in pairs if not any((row['sample_id'], row[s]['quote_id']) in conflicts for s in ('a', 'b'))]
    return clean, {'input_pairs': len(pairs), 'excluded_pairs': len(pairs)-len(clean),
                   'conflicting_worry_quote_keys': len(conflicts)}


def fit(x, y):
    # Both orientations, in the same fold: no intercept or positional preference.
    augmented = np.vstack([x, -x])
    targets = np.concatenate([y, 1-y])
    scaler = StandardScaler(with_mean=False).fit(augmented)
    estimator = LogisticRegression(C=1.0, fit_intercept=False, solver='lbfgs', max_iter=2000)
    estimator.fit(scaler.transform(augmented), targets)
    if estimator.n_iter_[0] >= estimator.max_iter:
        raise RuntimeError('Linear optimizer did not converge')
    weights = estimator.coef_[0] / scaler.scale_
    assert np.allclose(x @ weights, estimator.decision_function(scaler.transform(x)))
    return weights


def credit(margins, targets):
    ties = np.isclose(margins, 0, atol=1e-12, rtol=0)
    return np.where(ties, 0.5, (margins > 0) == targets)


def metrics(mask, margins, baseline, y, groups):
    indices = np.flatnonzero(mask)
    if not len(indices):
        return {'pairs': 0}
    learned, original = credit(margins[indices], y[indices]), credit(baseline[indices], y[indices])
    unique = sorted(set(groups[indices]))
    macro = [float(learned[groups[indices] == g].mean()) for g in unique]
    return {'pairs': len(indices), 'worries': len(unique),
            'model_pair_accuracy': float(learned.mean()), 'heuristic_pair_accuracy': float(original.mean()),
            'model_worry_macro_accuracy': float(np.mean(macro)),
            'delta_percentage_points': float(100*(learned.mean()-original.mean()))}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('batch', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--seed', type=int, default=3407)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    rows, filtering = prepare(args.batch)
    x = np.array([features(r['a'])-features(r['b']) for r in rows])
    y = np.array([r['preferred_quote_id']==r['a']['quote_id'] for r in rows], dtype=int)
    groups = np.array([r['persona_id'] for r in rows])
    unique = np.array(sorted(set(groups)))
    if len(unique) < 5:
        raise ValueError('At least five persona groups required')
    baseline = np.array([r['a']['final_score']-r['b']['final_score'] for r in rows])
    easy = np.array([not (r['judgments']['forward']['appropriate_a'] and r['judgments']['forward']['appropriate_b']) for r in rows])
    predictions = np.zeros(len(rows))
    fold_ids = np.full(len(rows), -1)
    folds = []
    for fold, (tr, te) in enumerate(KFold(n_splits=5, shuffle=True, random_state=args.seed).split(unique), 1):
        train = np.isin(groups, unique[tr]); test = np.isin(groups, unique[te])
        assert not set(groups[train]) & set(groups[test])
        weights = fit(x[train], y[train])
        predictions[test] = x[test] @ weights
        fold_ids[test] = fold
        folds.append({'fold': fold, 'train_pairs': int(train.sum()), 'test_pairs': int(test.sum()),
                      'train_personas': unique[tr].tolist(), 'test_personas': unique[te].tolist(),
                      'weights': dict(zip(FEATURES, weights.tolist())),
                      'train_accuracy': float(credit(x[train] @ weights, y[train]).mean()),
                      'test': metrics(test, predictions, baseline, y, groups)})
    assert (fold_ids > 0).all()
    all_mask = np.ones(len(rows), dtype=bool)
    final_weights = fit(x, y)
    # Cluster bootstrap preserves dependence among pairs from the same worry/persona.
    rng = np.random.default_rng(args.seed)
    deltas = credit(predictions, y)-credit(baseline, y)
    sums = np.array([deltas[groups == g].sum() for g in unique])
    counts = np.array([(groups == g).sum() for g in unique])
    bootstrap = []
    for _ in range(2000):
        selection = rng.integers(len(unique), size=len(unique))
        bootstrap.append(float(sums[selection].sum()/counts[selection].sum()*100))
    report = {'model': 'L2 regularized pairwise logistic regression; linear candidate scorer',
              'settings': {'C': 1.0, 'fit_intercept': False, 'seed': args.seed, 'sklearn': sklearn.__version__,
                           'hyperparameter_search': False, 'strength_weighting': False},
              'filtering': filtering, 'training_pairs': len(rows), 'personas': len(unique),
              'evaluation': '5-fold out-of-fold; whole persona groups held out; preprocessing fit only on training folds; tie predictions receive 0.5 credit',
              'limitations': 'Agreement with Gemma Judge on filtered pairs, not human preference or top-5 quality. Same quotes and shared retrieval corpus may appear in different folds. Final model is refit on all clean pairs.',
              'overall': metrics(all_mask, predictions, baseline, y, groups),
              'one_appropriate_one_inappropriate': metrics(easy, predictions, baseline, y, groups),
              'both_appropriate': metrics(~easy, predictions, baseline, y, groups),
              'delta_cluster_bootstrap_95pct_pp': np.percentile(bootstrap, [2.5,97.5]).tolist(),
              'final_model_training_accuracy': float(credit(x @ final_weights, y).mean()),
              'constant_difference_features': [FEATURES[i] for i in range(x.shape[1]) if np.ptp(x[:,i])==0],
              'folds': folds}
    model = {'model_type': 'pairwise_linear_v1', 'features': FEATURES, 'weights': final_weights.tolist(),
             'intercept': 0.0, 'score': 'dot(candidate_features, weights); higher ranks first',
             'feature_definitions': {'extra_votes': 'vote_count - 1', 'situation_matches': 'len(matched_labels.situation)',
                 'emotion_matches': 'len(matched_labels.emotion)', 'behavior_match': 'bool(matched_labels.behavior)',
                 'solution_match': 'bool(matched_labels.solution)'},
             'training_pairs': len(rows), 'source_sha256': hashlib.sha256((args.batch/'usable_preferences.json').read_bytes()).hexdigest()}
    records = [{'pair_id': r['pair_id'], 'sample_id': r['sample_id'], 'persona_id': r['persona_id'],
                'fold': int(fold_ids[i]), 'category': 'one_appropriate' if easy[i] else 'both_appropriate',
                'preferred_quote_id': r['preferred_quote_id'],
                'model_margin_a_minus_b': float(predictions[i]), 'heuristic_margin_a_minus_b': float(baseline[i]),
                'model_credit': float(credit(predictions[i:i+1], y[i:i+1])[0]),
                'heuristic_credit': float(credit(baseline[i:i+1], y[i:i+1])[0])} for i,r in enumerate(rows)]
    for name, value in [('report.json',report),('model.json',model),('oof_predictions.json',records)]:
        (args.output/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='folds'},ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
