"""Fixed-setting nonlinear candidate scorers on the linear experiment's exact folds."""
import argparse
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
from scipy.special import expit
from sklearn.preprocessing import PolynomialFeatures, StandardScaler
from sklearn.tree import DecisionTreeRegressor

from train_pairwise_linear import FEATURES, credit, features, fit as fit_linear, metrics, prepare


def fit_model(kind, a, b, y, seed=3407):
    if kind == 'quadratic':
        scaler = StandardScaler().fit(np.vstack([a, b]))
        poly = PolynomialFeatures(degree=2, include_bias=False)
        pa = poly.fit_transform(scaler.transform(a))
        pb = poly.transform(scaler.transform(b))
        return {'kind': kind, 'scaler': scaler, 'poly': poly, 'weights': fit_linear(pa-pb, y)}
    if kind != 'pairwise_trees':
        raise ValueError(kind)
    # Optimize sum log(1+exp(-signed_y*(s(a)-s(b)))). Each tree is a candidate scorer.
    # Do not classify feature differences: that would not yield a consistent per-candidate score.
    x = np.vstack([a, b])
    sa, sb = np.zeros(len(y)), np.zeros(len(y))
    trees = []
    losses = []
    learning_rate = 0.1
    for step in range(150):
        residual = y - expit(sa-sb)
        tree = DecisionTreeRegressor(max_depth=2, min_samples_leaf=15, random_state=seed+step)
        tree.fit(x, np.concatenate([residual, -residual]))
        sa += learning_rate * tree.predict(a)
        sb += learning_rate * tree.predict(b)
        trees.append(tree)
        margin = sa-sb
        losses.append(float(np.mean(np.logaddexp(0, margin)-y*margin)))
    if any(b > a+1e-10 for a, b in zip(losses, losses[1:])):
        raise RuntimeError('Pairwise boosting training loss increased')
    return {'kind': kind, 'trees': trees, 'learning_rate': learning_rate, 'training_losses': losses,
            'settings': {'n_estimators': 150, 'max_depth': 2, 'min_samples_leaf': 15}}


def score(model, x):
    if model['kind'] == 'quadratic':
        return model['poly'].transform(model['scaler'].transform(x)) @ model['weights']
    return model['learning_rate'] * sum(t.predict(x) for t in model['trees'])


def bootstrap_delta(predictions, baseline, y, groups, seed):
    unique = sorted(set(groups))
    delta = credit(predictions, y)-credit(baseline, y)
    sums = np.array([delta[groups == g].sum() for g in unique])
    counts = np.array([(groups == g).sum() for g in unique])
    rng = np.random.default_rng(seed)
    values = []
    for _ in range(2000):
        idx = rng.integers(len(unique), size=len(unique))
        values.append(100*sums[idx].sum()/counts[idx].sum())
    return np.percentile(values, [2.5, 97.5]).tolist()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('batch', type=Path)
    parser.add_argument('--linear-run', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    rows, filtering = prepare(args.batch)
    previous = json.loads((args.linear_run/'report.json').read_text(encoding='utf-8'))
    previous_predictions = json.loads((args.linear_run/'oof_predictions.json').read_text(encoding='utf-8'))
    assert [r['pair_id'] for r in rows] == [r['pair_id'] for r in previous_predictions]
    a = np.array([features(r['a']) for r in rows]); b = np.array([features(r['b']) for r in rows])
    y = np.array([r['a']['quote_id']==r['preferred_quote_id'] for r in rows], dtype=int)
    groups = np.array([r['persona_id'] for r in rows])
    baseline = np.array([r['a']['final_score']-r['b']['final_score'] for r in rows])
    linear = np.array([r['model_margin_a_minus_b'] for r in previous_predictions])
    easy = np.array([r['category']=='one_appropriate' for r in previous_predictions])
    seed = previous['settings']['seed']
    args.output.mkdir(parents=True, exist_ok=False)
    report = {'pairs': len(rows), 'personas': len(set(groups)), 'filtering': filtering,
              'features': FEATURES, 'evaluation': 'Exact same 5 persona-group folds and 483 filtered pairs as linear_v1',
              'hyperparameters': 'Fixed before evaluation; no tuning or early stopping on outer test folds',
              'limitations': 'Exploratory comparison against Gemma labels, not human preference or top-5 quality; selecting a model from these results needs independent confirmation.',
              'linear_reference': {k:previous[k] for k in ['overall','one_appropriate_one_inappropriate','both_appropriate']},
              'models': {}}
    predictions = {}
    for kind in ('quadratic', 'pairwise_trees'):
        oof = np.zeros(len(rows)); assigned = np.zeros(len(rows), dtype=int); folds = []
        for fold in previous['folds']:
            train = np.isin(groups, fold['train_personas']); test = np.isin(groups, fold['test_personas'])
            assert not np.any(train & test) and np.all(train | test)
            assert all(previous_predictions[i]['fold']==fold['fold'] for i in np.flatnonzero(test))
            model = fit_model(kind, a[train], b[train], y[train], seed)
            oof[test] = score(model, a[test])-score(model, b[test]); assigned[test] += 1
            train_margins = score(model,a[train])-score(model,b[train])
            folds.append({'fold': fold['fold'], 'train_pairs': int(train.sum()), 'test_pairs': int(test.sum()),
                          'train_accuracy': float(credit(train_margins,y[train]).mean()),
                          'test':metrics(test,oof,baseline,y,groups)})
        assert np.all(assigned==1)
        final = fit_model(kind,a,b,y,seed)
        final.update(features=FEATURES, source_sha256=hashlib.sha256((args.batch/'usable_preferences.json').read_bytes()).hexdigest())
        model_path = args.output/(kind+'.joblib')
        joblib.dump(final,model_path)
        loaded = joblib.load(model_path)
        assert np.allclose(score(final,a),score(loaded,a))
        stats = {'overall':metrics(np.ones(len(rows),dtype=bool),oof,baseline,y,groups),
                 'one_appropriate_one_inappropriate':metrics(easy,oof,baseline,y,groups),
                 'both_appropriate':metrics(~easy,oof,baseline,y,groups),
                 'delta_vs_heuristic_cluster_bootstrap_95pct_pp':bootstrap_delta(oof,baseline,y,groups,seed),
                 'delta_vs_linear_cluster_bootstrap_95pct_pp':bootstrap_delta(oof,linear,y,groups,seed),
                 'final_training_accuracy':float(credit(score(final,a)-score(final,b),y).mean()),
                 'folds':folds}
        report['models'][kind] = stats
        predictions[kind] = oof.tolist()
        print(kind, json.dumps({k:v for k,v in stats.items() if k!='folds'},ensure_ascii=False),flush=True)
    records = [{**r,'nonlinear_margins_a_minus_b':{k:v[i] for k,v in predictions.items()}} for i,r in enumerate(previous_predictions)]
    for name,data in [('report.json',report),('oof_predictions.json',records)]:
        (args.output/name).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__ == '__main__':
    main()
