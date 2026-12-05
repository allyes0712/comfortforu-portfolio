"""LightGBM LambdaMART on two-candidate preference groups, with inner early stopping."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent/'.deps'))
import lightgbm as lgb
import joblib
import numpy as np
from sklearn.model_selection import train_test_split

from train_label_nonlinear import preprocess,transform
from train_label_cross import labels_dict
from train_pairwise_linear import features,credit,metrics,prepare
from train_pairwise_nonlinear import bootstrap_delta

PARAMS={'objective':'lambdarank','metric':'ndcg','label_gain':[0,1],
        'lambdarank_truncation_level':2,'learning_rate':.05,'num_leaves':7,
        'max_depth':3,'min_child_samples':15,'reg_lambda':1.0,
        'n_jobs':1,'random_state':3407,'deterministic':True,'force_col_wise':True,'verbosity':-1}


def grouped(a,b,y):
    x=np.stack([a,b],axis=1).reshape(2*len(y),a.shape[1])
    labels=np.stack([y,1-y],axis=1).reshape(-1)
    groups=np.full(len(y),2,dtype=int)
    assert np.all(labels.reshape(-1,2).sum(axis=1)==1)
    assert np.array_equal(x[::2],a) and np.array_equal(x[1::2],b)
    return x,labels,groups


def train(a,b,y,iterations,validation=None):
    x,labels,groups=grouped(a,b,y)
    model=lgb.LGBMRanker(**PARAMS,n_estimators=iterations)
    kwargs={}
    if validation is not None:
        vx,vy,vg=grouped(*validation)
        kwargs={'eval_set':[(vx,vy)],'eval_group':[vg],'eval_at':[1],
                'callbacks':[lgb.early_stopping(30,first_metric_only=True,verbose=False)]}
    model.fit(x,labels,group=groups,**kwargs)
    return model


def margin(model,a,b):
    return model.booster_.predict(a)-model.booster_.predict(b)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('batch',type=Path)
    parser.add_argument('--linear-run',type=Path,required=True)
    parser.add_argument('--label-run',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    read=lambda path:json.loads(path.read_text(encoding='utf-8'))
    rows,filtering=prepare(args.batch);pred=read(args.label_run/'oof_predictions.json')
    snapshot=read(args.label_run/'label_snapshot.json');outer=read(args.linear_run/'report.json')['folds']
    assert [r['pair_id'] for r in rows]==[r['pair_id'] for r in pred]
    source_hash=hashlib.sha256((args.batch/'usable_preferences.json').read_bytes()).hexdigest()
    assert source_hash==read(args.label_run/'multihot_cross_model.json')['source_sha256']
    a,b=[np.array([features(r[s]) for r in rows]) for s in ('a','b')]
    y=np.array([r['preferred_quote_id']==r['a']['quote_id'] for r in rows],int)
    groups=np.array([r['persona_id'] for r in rows]);easy=np.array([r['category']=='one_appropriate' for r in pred])
    baseline=np.array([r['heuristic_margin_a_minus_b'] for r in pred]);cross=np.array([r['label_model_margins_a_minus_b']['multihot_cross'] for r in pred])
    args.output.mkdir(parents=True,exist_ok=False)
    report={'implementation':'LightGBM LGBMRanker, objective=lambdarank (LambdaMART)',
            'lightgbm_version':lgb.__version__,'parameters':PARAMS,'pairs':len(rows),'personas':len(set(groups)),
            'filtering':filtering,'models':{},'source_sha256':source_hash,
            'evaluation':'Same 5 outer persona folds; 20% inner persona holdout selects best iteration by NDCG@1 (max 500, patience 30), then refit full outer train. Vocabulary/scaling fit on corresponding train only.',
            'limitations':'Each ranking group contains exactly two candidates, winner=1 and loser=0. This is not full-query NDCG@5 training/evaluation. Outer pair accuracy gives ties half credit. Reused exploratory folds and Gemma labels need independent human validation.'}
    select=lambda data,mask:[data[i] for i in np.flatnonzero(mask)]
    predictions={}
    for mode in ('multihot','multihot_cross'):
        da,db=[[labels_dict(snapshot['queries'][r['sample_id']],snapshot['quotes'][r[s]['quote_id']],mode=='multihot_cross') for r in rows] for s in ('a','b')]
        oof=np.zeros(len(rows));assigned=np.zeros(len(rows),int);folds=[];iterations=[]
        for fold in outer:
            tr=np.isin(groups,fold['train_personas']);te=np.isin(groups,fold['test_personas'])
            assert not np.any(tr&te) and np.all(tr|te)
            assert all(pred[i]['fold']==fold['fold'] for i in np.flatnonzero(te))
            tg,vg=train_test_split(np.array(sorted(set(groups[tr]))),test_size=.2,random_state=3407)
            it=tr&np.isin(groups,tg);iv=tr&np.isin(groups,vg)
            assert not np.any(it&iv) and np.all((it|iv)==tr)
            ip=preprocess(a[it],b[it],select(da,it),select(db,it))
            ia,ib=transform(ip,a[it],select(da,it)),transform(ip,b[it],select(db,it))
            va,vb=transform(ip,a[iv],select(da,iv)),transform(ip,b[iv],select(db,iv))
            inner=train(ia,ib,y[it],500,(va,vb,y[iv]));best=int(inner.best_iteration_);assert best>0
            iterations.append(best)
            pp=preprocess(a[tr],b[tr],select(da,tr),select(db,tr))
            ta,tb=transform(pp,a[tr],select(da,tr)),transform(pp,b[tr],select(db,tr))
            model=train(ta,tb,y[tr],best)
            oof[te]=margin(model,transform(pp,a[te],select(da,te)),transform(pp,b[te],select(db,te)));assigned[te]+=1
            folds.append({'fold':fold['fold'],'best_iteration':best,'inner_train_personas':tg.tolist(),'inner_validation_personas':vg.tolist(),
                          'train_accuracy':float(credit(margin(model,ta,tb),y[tr]).mean()),
                          'test':metrics(te,oof,baseline,y,groups)})
        assert np.all(assigned==1)
        pp=preprocess(a,b,da,db);ta,tb=transform(pp,a,da),transform(pp,b,db)
        final_iterations=int(np.median(iterations));model=train(ta,tb,y,final_iterations)
        model_path=args.output/(mode+'_model.txt');model.booster_.save_model(str(model_path))
        loaded=lgb.Booster(model_file=str(model_path));assert np.allclose(loaded.predict(ta),model.booster_.predict(ta))
        joblib.dump(pp,args.output/(mode+'_preprocessing.joblib'))
        stats={'overall':metrics(np.ones(len(rows),bool),oof,baseline,y,groups),
               'one_appropriate':metrics(easy,oof,baseline,y,groups),'both_appropriate':metrics(~easy,oof,baseline,y,groups),
               'delta_vs_cross_linear_95pct_cluster_bootstrap_pp':bootstrap_delta(oof,cross,y,groups,3407),
               'delta_vs_heuristic_95pct_cluster_bootstrap_pp':bootstrap_delta(oof,baseline,y,groups,3407),
               'training_accuracy':float(credit(margin(model,ta,tb),y).mean()),
               'dimensions':ta.shape[1],'final_iterations':final_iterations,'folds':folds}
        report['models'][mode]=stats;predictions[mode]=oof.tolist()
        print(mode,json.dumps({k:v for k,v in stats.items() if k!='folds'}),flush=True)
    records=[{**r,'lambdamart_margins':{k:v[i] for k,v in predictions.items()}} for i,r in enumerate(pred)]
    for name,data in [('report.json',report),('oof_predictions.json',records)]:
        (args.output/name).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__=='__main__':main()
