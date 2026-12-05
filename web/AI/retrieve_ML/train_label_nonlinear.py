"""Label-rich pairwise trees and RankNet; exact prior outer folds.

RankNet epochs are selected on an inner persona holdout, then the model is
refit on the entire outer training fold. Outer test labels never select epochs.
"""
import argparse
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
from sklearn.feature_extraction import DictVectorizer
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from train_pairwise_linear import FEATURES, credit, features, metrics, prepare
from train_label_cross import labels_dict
from train_pairwise_nonlinear import fit_model as fit_trees, score as tree_score, bootstrap_delta
from train_ranknet import loss_gradient, unpack

SEEDS = [3407,17,42]
NN_SETTINGS = {'hidden':16,'l2':0.01,'learning_rate':0.005,'max_epochs':500,
               'validation_every':10,'patience_epochs':50,'inner_validation_fraction':0.2}


def preprocess(a,b,da,db):
    scaler=StandardScaler().fit(np.vstack([a,b]))
    vec=DictVectorizer(sparse=False).fit(da+db)
    return {'scaler':scaler,'vectorizer':vec}


def transform(prep,numeric,labels):
    return np.hstack([prep['scaler'].transform(numeric),prep['vectorizer'].transform(labels)])


def nn_score(net,x):
    w,b,v=unpack(net['theta'],x.shape[1],NN_SETTINGS['hidden'])
    return np.tanh(x@w+b)@v


def bce(net,a,b,y):
    margin=nn_score(net,a)-nn_score(net,b)
    return float(np.mean(np.logaddexp(0,margin)-y*margin))


def train_nn(a,b,y,seed,epochs,validation=None):
    width,hidden=a.shape[1],NN_SETTINGS['hidden'];rng=np.random.default_rng(seed)
    limit=np.sqrt(6/(width+hidden))
    theta=np.concatenate([rng.uniform(-limit,limit,width*hidden),np.zeros(hidden),
                          rng.uniform(-np.sqrt(6/(hidden+1)),np.sqrt(6/(hidden+1)),hidden)])
    first=np.zeros_like(theta);second=np.zeros_like(theta)
    best_loss=float('inf');best_epoch=epochs;history=[]
    for step in range(1,epochs+1):
        loss,grad=loss_gradient(theta,a,b,y,hidden,NN_SETTINGS['l2'])
        if not np.isfinite(loss) or not np.isfinite(grad).all():raise RuntimeError('Nonfinite gradient')
        first=.9*first+.1*grad;second=.999*second+.001*grad*grad
        theta-=NN_SETTINGS['learning_rate']*(first/(1-.9**step))/(np.sqrt(second/(1-.999**step))+1e-8)
        if validation is not None and step%NN_SETTINGS['validation_every']==0:
            val=bce({'theta':theta},*validation);history.append({'epoch':step,'validation_bce':val})
            if val<best_loss-1e-5:best_loss,best_epoch=val,step
            if step-best_epoch>=NN_SETTINGS['patience_epochs']:break
    return {'theta':theta,'epochs':step,'settings':NN_SETTINGS},best_epoch,history


def predict(bundle,numeric,labels):
    x=transform(bundle['preprocessing'],numeric,labels)
    return nn_score(bundle['model'],x) if bundle['kind']=='ranknet' else tree_score(bundle['model'],x)


def run(args):
    read=lambda p:json.loads(p.read_text(encoding='utf-8'))
    rows,filtering=prepare(args.batch)
    reference=read(args.label_run/'report.json');previous=read(args.label_run/'oof_predictions.json')
    snapshot=read(args.label_run/'label_snapshot.json');outer=read(args.linear_run/'report.json')['folds']
    assert [r['pair_id'] for r in rows]==[r['pair_id'] for r in previous]
    source_hash=hashlib.sha256((args.batch/'usable_preferences.json').read_bytes()).hexdigest()
    assert source_hash==read(args.label_run/'multihot_cross_model.json')['source_sha256']
    a,b=[np.array([features(r[s]) for r in rows]) for s in ('a','b')]
    y=np.array([r['preferred_quote_id']==r['a']['quote_id'] for r in rows],int)
    groups=np.array([r['persona_id'] for r in rows]);easy=np.array([r['category']=='one_appropriate' for r in previous])
    baseline=np.array([r['heuristic_margin_a_minus_b'] for r in previous])
    cross=np.array([r['label_model_margins_a_minus_b']['multihot_cross'] for r in previous])
    args.output.mkdir(parents=True,exist_ok=False)
    report={'pairs':len(rows),'personas':len(set(groups)),'filtering':filtering,
            'nn_settings':NN_SETTINGS,'seeds':SEEDS,'models':{},
            'evaluation':'Same prior outer persona folds. RankNet epoch selection uses inner persona holdout only; full outer train refit. Vocabulary/scaling fitted exclusively on training data.',
            'reference_cross_linear':reference['models']['multihot_cross']['overall'],
            'limitations':'Exploratory Gemma agreement on repeatedly used evaluation folds. Not a new independent test or human preference evaluation.'}
    predictions={}
    select=lambda data,mask:[data[i] for i in np.flatnonzero(mask)]
    for mode in ('multihot','multihot_cross'):
        da,db=[[labels_dict(snapshot['queries'][r['sample_id']],snapshot['quotes'][r[s]['quote_id']],mode=='multihot_cross') for r in rows] for s in ('a','b')]
        for kind in ('trees','ranknet'):
            for seed in (SEEDS if kind=='ranknet' else [3407]):
                key=f'{mode}_{kind}_{seed}';oof=np.zeros(len(rows));assigned=np.zeros(len(rows),int);folds=[];epochs=[]
                for fold in outer:
                    tr=np.isin(groups,fold['train_personas']);te=np.isin(groups,fold['test_personas'])
                    assert not np.any(tr&te) and np.all(tr|te)
                    assert all(previous[i]['fold']==fold['fold'] for i in np.flatnonzero(te))
                    prep=preprocess(a[tr],b[tr],select(da,tr),select(db,tr))
                    ta,tb=transform(prep,a[tr],select(da,tr)),transform(prep,b[tr],select(db,tr))
                    chosen=None;history=[]
                    if kind=='ranknet':
                        inner_train,inner_val=train_test_split(np.array(sorted(set(groups[tr]))),test_size=.2,random_state=3407)
                        it=tr&np.isin(groups,inner_train);iv=tr&np.isin(groups,inner_val)
                        assert not np.any(it&iv) and not np.any(iv&te) and np.all((it|iv)==tr)
                        ip=preprocess(a[it],b[it],select(da,it),select(db,it))
                        _,chosen,history=train_nn(transform(ip,a[it],select(da,it)),transform(ip,b[it],select(db,it)),y[it],seed,500,
                                                  (transform(ip,a[iv],select(da,iv)),transform(ip,b[iv],select(db,iv)),y[iv]))
                        model,_,_=train_nn(ta,tb,y[tr],seed,chosen);epochs.append(chosen)
                    else:model=fit_trees('pairwise_trees',ta,tb,y[tr],seed)
                    bundle={'kind':kind,'preprocessing':prep,'model':model,'mode':mode}
                    oof[te]=predict(bundle,a[te],select(da,te))-predict(bundle,b[te],select(db,te));assigned[te]+=1
                    train_margin=predict(bundle,a[tr],select(da,tr))-predict(bundle,b[tr],select(db,tr))
                    folds.append({'fold':fold['fold'],'dimensions':ta.shape[1],'chosen_epochs':chosen,'validation_history':history,
                                  'train_accuracy':float(credit(train_margin,y[tr]).mean()),'test':metrics(te,oof,baseline,y,groups)})
                assert np.all(assigned==1)
                prep=preprocess(a,b,da,db);ta,tb=transform(prep,a,da),transform(prep,b,db)
                final_epochs=int(np.median(epochs)) if epochs else None
                if kind=='ranknet':model,_,_=train_nn(ta,tb,y,seed,final_epochs)
                else:model=fit_trees('pairwise_trees',ta,tb,y,seed)
                bundle={'kind':kind,'preprocessing':prep,'model':model,'mode':mode,'seed':seed,
                        'source_sha256':source_hash,'numeric_features':FEATURES,'final_epochs':final_epochs}
                path=args.output/(key+'.joblib');joblib.dump(bundle,path)
                assert np.allclose(predict(bundle,a,da),predict(joblib.load(path),a,da))
                stats={'overall':metrics(np.ones(len(rows),bool),oof,baseline,y,groups),
                       'one_appropriate':metrics(easy,oof,baseline,y,groups),'both_appropriate':metrics(~easy,oof,baseline,y,groups),
                       'delta_vs_cross_linear_95pct_cluster_bootstrap_pp':bootstrap_delta(oof,cross,y,groups,3407),
                       'final_training_accuracy':float(credit(predict(bundle,a,da)-predict(bundle,b,db),y).mean()),
                       'dimensions':ta.shape[1],'final_epochs':final_epochs,'folds':folds}
                report['models'][key]=stats;predictions[key]=oof.tolist()
                (args.output/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
                print(key,json.dumps({k:v for k,v in stats.items() if k!='folds'}),flush=True)
    records=[{**r,'label_nonlinear_margins':{k:v[i] for k,v in predictions.items()}} for i,r in enumerate(previous)]
    (args.output/'oof_predictions.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('batch',type=Path)
    parser.add_argument('--linear-run',type=Path,required=True)
    parser.add_argument('--label-run',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    with threadpool_limits(limits=1):run(parser.parse_args())
