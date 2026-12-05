"""Query-level NDCG@5 on consistently judged candidates; unjudged candidates excluded."""
import argparse
from collections import defaultdict
import json
from pathlib import Path

import joblib
import numpy as np
from sklearn.metrics import ndcg_score
from sklearn.model_selection import train_test_split

from train_lambdamart import lgb,PARAMS
from train_label_nonlinear import preprocess,transform
from train_label_cross import labels_dict,fit_model as fit_linear,score as linear_score
from train_pairwise_linear import prepare,features

CONFIG={**PARAMS,'lambdarank_truncation_level':8}


def dataset(batch,allowed_personas):
    read=lambda name:json.loads((batch/name).read_text(encoding='utf-8'))
    pairs=read('pairs.json');results={r['pair_id']:r for r in read('results.json')}
    judgments=defaultdict(set);candidates={};info={}
    for pair in pairs:
        info[pair['sample_id']]={k:pair[k] for k in ('sample_id','persona_id','worry','situation')}
        for side in ('a','b'):
            key=(pair['sample_id'],pair[side]['quote_id']);candidates[key]=pair[side]
            for direction in ('forward','reverse'):
                rec=results[pair['pair_id']][direction].get('canonical')
                if rec is not None:judgments[key].add(int(rec['appropriate_'+side]))
    groups=defaultdict(list)
    for key,values in judgments.items():
        if len(values)==1:
            groups[key[0]].append({**candidates[key],'relevance':next(iter(values))})
    usable=[];excluded=[]
    for sid,rows in sorted(groups.items()):
        reason=None
        if info[sid]['persona_id'] not in allowed_personas:reason='outside_previous_97_personas'
        elif len(rows)<2:reason='fewer_than_two_candidates'
        elif len({r['relevance'] for r in rows})<2:reason='no_relevance_variation'
        if reason:excluded.append({'sample_id':sid,'reason':reason,'count':len(rows)})
        else:usable.append({**info[sid],'candidates':sorted(rows,key=lambda r:r['quote_id'])})
    return usable,{'assessed_unique_candidates':len(judgments),
                   'inconsistent_candidates_excluded':sum(len(v)>1 for v in judgments.values()),
                   'consistent_candidates':sum(len(v)==1 for v in judgments.values()),'excluded_queries':excluded}


def flatten(groups,snapshot):
    nums=[];dicts=[];y=[];sizes=[]
    for group in groups:
        sizes.append(len(group['candidates']))
        for c in group['candidates']:
            nums.append(features(c));y.append(c['relevance'])
            dicts.append(labels_dict(snapshot['queries'][group['sample_id']],snapshot['quotes'][c['quote_id']],True))
    return np.array(nums),dicts,np.array(y),sizes


def derived_pairs(groups,snapshot):
    a=[];b=[];da=[];db=[]
    for group in groups:
        positive=[c for c in group['candidates'] if c['relevance']==1]
        negative=[c for c in group['candidates'] if c['relevance']==0]
        for winner in positive:
            for loser in negative:
                a.append(features(winner));b.append(features(loser))
                da.append(labels_dict(snapshot['queries'][group['sample_id']],snapshot['quotes'][winner['quote_id']],True))
                db.append(labels_dict(snapshot['queries'][group['sample_id']],snapshot['quotes'][loser['quote_id']],True))
    return fit_linear(np.array(a)-np.array(b),np.ones(len(a),int),da,db,'multihot_cross'),len(a)


def original_linear(rows,snapshot):
    a,b=[np.array([features(r[s]) for r in rows]) for s in ('a','b')]
    da,db=[[labels_dict(snapshot['queries'][r['sample_id']],snapshot['quotes'][r[s]['quote_id']],True) for r in rows] for s in ('a','b')]
    y=np.array([r['preferred_quote_id']==r['a']['quote_id'] for r in rows],int)
    return fit_linear(a-b,y,da,db,'multihot_cross')


def train_ranker(x,y,sizes,iterations,validation=None):
    model=lgb.LGBMRanker(**CONFIG,n_estimators=iterations)
    kwargs={}
    if validation:
        vx,vy,vg=validation
        kwargs={'eval_set':[(vx,vy)],'eval_group':[vg],'eval_at':[5],
                'callbacks':[lgb.early_stopping(30,first_metric_only=True,verbose=False)]}
    model.fit(x,y,group=sizes,**kwargs)
    return model


def evaluate(groups,y,scores):
    rows=[];start=0
    for group in groups:
        end=start+len(group['candidates']);truth=y[start:end];pred=scores[start:end]
        # sklearn averages gain over tied scores, avoiding candidate-ID tie bias.
        row={'sample_id':group['sample_id'],'candidate_count':len(truth),'positive_count':int(truth.sum())}
        for k in (1,3,5):row[f'ndcg@{k}']=float(ndcg_score(truth[None,:],pred[None,:],k=k,ignore_ties=False))
        rows.append(row);start=end
    assert start==len(y)
    return rows


def main():
    parser=argparse.ArgumentParser();parser.add_argument('batch',type=Path)
    parser.add_argument('--linear-run',type=Path,required=True);parser.add_argument('--label-run',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    read=lambda p:json.loads(p.read_text(encoding='utf-8'))
    outer=read(args.linear_run/'report.json')['folds'];snapshot=read(args.label_run/'label_snapshot.json')
    allowed=set().union(*(set(f['test_personas']) for f in outer))
    groups,filtering=dataset(args.batch,allowed);clean,_=prepare(args.batch)
    args.output.mkdir(parents=True,exist_ok=False)
    (args.output/'graded_candidates.json').write_text(json.dumps(groups,ensure_ascii=False,indent=2),encoding='utf-8')
    models=['heuristic','original_pairwise_cross_linear','graded_cross_linear','query_lambdamart']
    all_metrics={k:[] for k in models};all_predictions=[];folds=[];iterations=[]
    for fold in outer:
        tr=[g for g in groups if g['persona_id'] in fold['train_personas']]
        te=[g for g in groups if g['persona_id'] in fold['test_personas']]
        assert not {g['persona_id'] for g in tr}&{g['persona_id'] for g in te}
        tg,vg=train_test_split(np.array(sorted(g['persona_id'] for g in tr)),test_size=.2,random_state=3407)
        it=[g for g in tr if g['persona_id'] in tg];iv=[g for g in tr if g['persona_id'] in vg]
        a,da,iy,ig=flatten(it,snapshot);v,dv,vy,vg_sizes=flatten(iv,snapshot)
        ip=preprocess(a,a,da,da)
        inner=train_ranker(transform(ip,a,da),iy,ig,500,(transform(ip,v,dv),vy,vg_sizes))
        best=int(inner.best_iteration_);iterations.append(best)
        a,da,ty,ts=flatten(tr,snapshot);b,db,ey,es=flatten(te,snapshot)
        prep=preprocess(a,a,da,da);ranker=train_ranker(transform(prep,a,da),ty,ts,best)
        grouped_linear,n_pairs=derived_pairs(tr,snapshot)
        pair_linear=original_linear([r for r in clean if r['persona_id'] in fold['train_personas']],snapshot)
        scores={'heuristic':np.array([c['final_score'] for g in te for c in g['candidates']]),
                'original_pairwise_cross_linear':linear_score(pair_linear,b,db),
                'graded_cross_linear':linear_score(grouped_linear,b,db),
                'query_lambdamart':ranker.booster_.predict(transform(prep,b,db))}
        summary={}
        for key,s in scores.items():
            values=evaluate(te,ey,s);all_metrics[key].extend(values)
            summary[key]=float(np.mean([r['ndcg@5'] for r in values]))
        for i,(g,c) in enumerate((g,c) for g in te for c in g['candidates']):
            all_predictions.append({'sample_id':g['sample_id'],'quote_id':c['quote_id'],'relevance':c['relevance'],
                                    'fold':fold['fold'],'scores':{k:float(v[i]) for k,v in scores.items()}})
        folds.append({'fold':fold['fold'],'train_groups':len(tr),'test_groups':len(te),'best_iteration':best,
                      'derived_train_pairs':n_pairs,'inner_train_personas':tg.tolist(),'inner_validation_personas':vg.tolist(),'ndcg@5':summary})
    assert len({r['sample_id'] for r in all_metrics['heuristic']})==len(groups)
    aggregate={key:{f'ndcg@{k}':float(np.mean([r[f'ndcg@{k}'] for r in values])) for k in (1,3,5)} for key,values in all_metrics.items()}
    rng=np.random.default_rng(3407);cis={}
    rank={r['sample_id']:r['ndcg@5'] for r in all_metrics['query_lambdamart']}
    for key in models[:-1]:
        d=np.array([rank[r['sample_id']]-r['ndcg@5'] for r in all_metrics[key]])
        boot=[float(rng.choice(d,size=len(d),replace=True).mean()) for _ in range(2000)]
        cis[key]=np.percentile(boot,[2.5,97.5]).tolist()
    a,da,y,sizes=flatten(groups,snapshot);prep=preprocess(a,a,da,da)
    final_iter=int(np.median(iterations));final=train_ranker(transform(prep,a,da),y,sizes,final_iter)
    final.booster_.save_model(str(args.output/'query_lambdamart_model.txt'));joblib.dump(prep,args.output/'preprocessing.joblib')
    final_linear,npairs=derived_pairs(groups,snapshot)
    (args.output/'graded_cross_linear_model.json').write_text(json.dumps(final_linear,ensure_ascii=False,indent=2),encoding='utf-8')
    report={'groups':len(groups),'candidates':len(y),'candidates_per_group_range':[min(sizes),max(sizes)],
            'relevance':'appropriate=1, inappropriate=0; require all observed judgments for each worry/quote to agree; no inferred grades for unjudged items',
            'filtering':filtering,'parameters':CONFIG,'lightgbm_version':lgb.__version__,'final_iterations':final_iter,
            'evaluation':'Same outer persona folds, restricted to mixed-relevance judged groups. Macro NDCG with tie averaging. Inner NDCG@5 early stopping only.',
            'limitations':'NDCG within a selected judged subset, NOT full retrieved top-50. Binary labels do not measure preference among appropriate quotes. Graded models use a different supervision set from the original 483 pairwise model; graded_cross_linear controls for this.',
            'metrics':aggregate,'lambdamart_minus_reference_ndcg5_95pct_bootstrap':cis,'folds':folds}
    for name,data in [('report.json',report),('per_query_metrics.json',all_metrics),('oof_predictions.json',all_predictions)]:
        (args.output/name).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('folds','filtering','parameters')},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
