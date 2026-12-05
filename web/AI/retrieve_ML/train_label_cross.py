"""Controlled pairwise ablation: numeric, separate multi-hot, and label crosses.

Numeric differences are standardized on training folds. Binary label features
are not variance-scaled, to avoid amplifying rare label combinations.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from scipy import sparse
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from train_pairwise_linear import FEATURES, credit, features, metrics, prepare
from train_pairwise_nonlinear import bootstrap_delta

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from retrieve.records import metadata


def labels_dict(query, quote, crosses=False):
    q = [f'query.{field}={label}' for field in ('situation','emotion') for label in sorted(query[field])]
    c = [f'quote.{field}={label}' for field in ('situation','behavior','solution') for label in sorted(quote[field])]
    result = dict.fromkeys(q+c,1.0)
    if crosses:
        result.update({left+' * '+right:1.0 for left in q for right in c})
    return result


def fit_model(numeric, y, da, db, mode):
    scaler = StandardScaler(with_mean=False).fit(np.vstack([numeric,-numeric]))
    x = sparse.csr_matrix(scaler.transform(numeric))
    names = []
    if mode != 'numeric':
        vectorizer = DictVectorizer(sparse=True)
        vectorizer.fit(da+db)
        x = sparse.hstack([x,vectorizer.transform(da)-vectorizer.transform(db)],format='csr')
        names = vectorizer.get_feature_names_out().tolist()
    augmented = sparse.vstack([x,-x],format='csr')
    estimator = LogisticRegression(C=1.0,fit_intercept=False,max_iter=2000,solver='lbfgs',tol=1e-6)
    estimator.fit(augmented,np.concatenate([y,1-y]))
    if estimator.n_iter_[0]>=estimator.max_iter:
        raise RuntimeError('Optimizer failed to converge')
    weights = estimator.coef_[0]
    return {'mode':mode,'numeric_features':FEATURES,'numeric_weights':(weights[:7]/scaler.scale_).tolist(),
            'label_weights':dict(zip(names,weights[7:].tolist())),
            'settings':{'C':1.0,'fit_intercept':False,'binary_scaling':False,'numeric_scaling':'training-fold standard deviation'}}


def score(model, numeric, labels):
    return np.asarray(numeric)@np.array(model['numeric_weights'])+np.array([
        sum(model['label_weights'].get(k,0)*v for k,v in row.items()) for row in labels])


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('batch',type=Path)
    parser.add_argument('--linear-run',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    read=lambda path:json.loads(path.read_text(encoding='utf-8'))
    rows,filtering=prepare(args.batch)
    old,old_predictions=read(args.linear_run/'report.json'),read(args.linear_run/'oof_predictions.json')
    assert [r['pair_id'] for r in rows]==[r['pair_id'] for r in old_predictions]
    quote_path=Path(__file__).resolve().parents[1]/'data/retrieved/worry_quote_index/embeddinggemma_android_q4_v1/quotes.jsonl'
    manifest=read(args.batch/'manifest.json')
    if hashlib.sha256(quote_path.read_bytes()).hexdigest()!=manifest['index_hashes']['quotes.jsonl']:
        raise ValueError('Quote source changed since Judge batch')
    quotes={str(r['quote_id']):metadata(r) for r in [json.loads(s) for s in quote_path.read_text(encoding='utf-8').splitlines()]}
    queries={r['sample_id']:metadata(r) for r in read(args.batch/'queries.json')}
    a,b=[np.array([features(r[side]) for r in rows]) for side in ('a','b')]
    y=np.array([r['preferred_quote_id']==r['a']['quote_id'] for r in rows],dtype=int)
    groups=np.array([r['persona_id'] for r in rows]);easy=np.array([r['category']=='one_appropriate' for r in old_predictions])
    baseline=np.array([r['heuristic_margin_a_minus_b'] for r in old_predictions])
    old_linear=np.array([r['model_margin_a_minus_b'] for r in old_predictions])
    args.output.mkdir(parents=True,exist_ok=False)
    report={'pairs':len(rows),'personas':len(set(groups)),'filtering':filtering,
            'evaluation':'Same 5 persona-group folds as linear_v1. Vocabulary and numeric scaling fit on training folds only. Fixed C=1; no tuning.',
            'features':'Existing seven numeric features + role-separated label multi-hot. Crosses are query situation/emotion x quote situation/behavior/solution.',
            'limitations':'Exploratory agreement with filtered Gemma preferences; not human accuracy or top-5 quality. Sparse combinations and repeated model comparisons require independent validation.',
            'models':{}}
    predictions={}
    for mode in ('numeric','multihot','multihot_cross'):
        da,db=[[labels_dict(queries[r['sample_id']],quotes[r[side]['quote_id']],mode=='multihot_cross') for r in rows] for side in ('a','b')]
        if mode=='numeric':da,db=[{} for _ in rows],[{} for _ in rows]
        margins=np.zeros(len(rows));assigned=np.zeros(len(rows),int);folds=[]
        for fold in old['folds']:
            tr=np.isin(groups,fold['train_personas']);te=np.isin(groups,fold['test_personas'])
            assert not np.any(tr&te) and np.all(tr|te)
            assert all(old_predictions[i]['fold']==fold['fold'] for i in np.flatnonzero(te))
            train_a,train_b=[[data[i] for i in np.flatnonzero(tr)] for data in (da,db)]
            test_a,test_b=[[data[i] for i in np.flatnonzero(te)] for data in (da,db)]
            model=fit_model((a-b)[tr],y[tr],train_a,train_b,mode)
            margins[te]=score(model,a[te],test_a)-score(model,b[te],test_b);assigned[te]+=1
            train_margin=score(model,a[tr],train_a)-score(model,b[tr],train_b)
            train_vocab=set().union(*(set(d) for d in train_a+train_b))
            assert set(model['label_weights'])<=train_vocab
            unseen=set().union(*(set(d) for d in test_a+test_b))-train_vocab
            folds.append({'fold':fold['fold'],'label_dimensions':len(model['label_weights']),
                          'unseen_test_label_terms':len(unseen),'train_accuracy':float(credit(train_margin,y[tr]).mean()),
                          'test':metrics(te,margins,baseline,y,groups)})
        assert np.all(assigned==1)
        final=fit_model(a-b,y,da,db,mode)
        final.update(source_sha256=hashlib.sha256((args.batch/'usable_preferences.json').read_bytes()).hexdigest(),
                     quote_sha256=manifest['index_hashes']['quotes.jsonl'])
        path=args.output/(mode+'_model.json');path.write_text(json.dumps(final,ensure_ascii=False,indent=2),encoding='utf-8')
        assert np.allclose(score(final,a,da),score(read(path),a,da))
        label_support=Counter()
        for left,right in zip(da,db):
            label_support.update(set(left)^set(right))
        stats={'overall':metrics(np.ones(len(rows),bool),margins,baseline,y,groups),
               'one_appropriate_one_inappropriate':metrics(easy,margins,baseline,y,groups),
               'both_appropriate':metrics(~easy,margins,baseline,y,groups),
               'delta_vs_heuristic_95pct_cluster_bootstrap_pp':bootstrap_delta(margins,baseline,y,groups,3407),
               'delta_vs_old_linear_95pct_cluster_bootstrap_pp':bootstrap_delta(margins,old_linear,y,groups,3407),
               'training_accuracy':float(credit(score(final,a,da)-score(final,b,db),y).mean()),
               'total_dimensions':7+len(final['label_weights']),
               'label_dimensions_with_pair_variation':len(label_support),
               'label_terms_varying_in_fewer_than_5_pairs':sum(v<5 for v in label_support.values()),
               'folds':folds}
        report['models'][mode]=stats;predictions[mode]=margins.tolist()
        print(mode,json.dumps({k:v for k,v in stats.items() if k!='folds'},ensure_ascii=False),flush=True)
    records=[{**r,'label_model_margins_a_minus_b':{k:v[i] for k,v in predictions.items()}} for i,r in enumerate(old_predictions)]
    for name,data in [('report.json',report),('oof_predictions.json',records),
                      ('label_snapshot.json',{'queries':queries,'quotes':quotes})]:
        (args.output/name).write_text(json.dumps(data,ensure_ascii=False,indent=2,default=lambda x:sorted(x)),encoding='utf-8')


if __name__=='__main__':
    main()
