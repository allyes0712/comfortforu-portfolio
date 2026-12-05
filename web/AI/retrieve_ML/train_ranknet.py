"""Small shared-weight RankNet, implemented with NumPy and analytic gradients.

Score: standardized candidate -> 16 tanh units -> scalar.
Objective: mean BCEWithLogits(score(A)-score(B), preference) + L2.
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.special import expit
from sklearn.preprocessing import StandardScaler

from train_pairwise_linear import FEATURES, credit, features, metrics, prepare
from train_pairwise_nonlinear import bootstrap_delta

SETTINGS = {'hidden_units': 16, 'activation': 'tanh', 'epochs': 500,
            'optimizer': 'full_batch_adam', 'learning_rate': 0.01, 'l2': 0.001,
            'seeds': [3407, 17, 42]}


def unpack(theta, width, hidden):
    end = width*hidden
    return theta[:end].reshape(width, hidden), theta[end:end+hidden], theta[end+hidden:]


def loss_gradient(theta, a, b, y, hidden=16, l2=0.001):
    w, bias, v = unpack(theta, a.shape[1], hidden)
    ha, hb = np.tanh(a@w+bias), np.tanh(b@w+bias)
    margin = (ha-hb)@v
    loss = np.mean(np.logaddexp(0,margin)-y*margin)+0.5*l2*(np.sum(w*w)+np.sum(v*v))
    grad = (expit(margin)-y)/len(y)
    da = grad[:,None]*v[None,:]*(1-ha*ha)
    db = -grad[:,None]*v[None,:]*(1-hb*hb)
    dw = a.T@da+b.T@db+l2*w
    dbias = (da+db).sum(axis=0)
    dv = (ha-hb).T@grad+l2*v
    return float(loss), np.concatenate([dw.ravel(),dbias,dv])


def fit(a,b,y,seed):
    scaler = StandardScaler().fit(np.vstack([a,b]))
    a,b = scaler.transform(a),scaler.transform(b)
    width,hidden = a.shape[1],SETTINGS['hidden_units']
    rng = np.random.default_rng(seed)
    limit = np.sqrt(6/(width+hidden))
    theta = np.concatenate([rng.uniform(-limit,limit,(width,hidden)).ravel(),np.zeros(hidden),
                            rng.uniform(-np.sqrt(6/(hidden+1)),np.sqrt(6/(hidden+1)),hidden)])
    first,second = np.zeros_like(theta),np.zeros_like(theta)
    initial = loss_gradient(theta,a,b,y,hidden,SETTINGS['l2'])[0]
    for step in range(1,SETTINGS['epochs']+1):
        loss,grad = loss_gradient(theta,a,b,y,hidden,SETTINGS['l2'])
        if not np.isfinite(loss) or not np.isfinite(grad).all():
            raise RuntimeError('Nonfinite optimization state')
        first = .9*first+.1*grad
        second = .999*second+.001*grad*grad
        theta -= SETTINGS['learning_rate']*(first/(1-.9**step))/(np.sqrt(second/(1-.999**step))+1e-8)
    final = loss_gradient(theta,a,b,y,hidden,SETTINGS['l2'])[0]
    w,bias,v = unpack(theta,width,hidden)
    return {'type':'ranknet_tanh_v1','features':FEATURES,'settings':SETTINGS,'seed':seed,
            'mean':scaler.mean_.tolist(),'scale':scaler.scale_.tolist(),
            'hidden_weights':w.tolist(),'hidden_bias':bias.tolist(),'output_weights':v.tolist(),
            'initial_loss':initial,'final_loss':final,'output_bias':0.0}


def score(model,x):
    z = (np.asarray(x)-np.array(model['mean']))/np.array(model['scale'])
    return np.tanh(z@np.array(model['hidden_weights'])+np.array(model['hidden_bias']))@np.array(model['output_weights'])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('batch',type=Path)
    parser.add_argument('--linear-run',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    rows,filtering = prepare(args.batch)
    old = json.loads((args.linear_run/'report.json').read_text(encoding='utf-8'))
    old_pred = json.loads((args.linear_run/'oof_predictions.json').read_text(encoding='utf-8'))
    assert [r['pair_id'] for r in rows]==[r['pair_id'] for r in old_pred]
    a = np.array([features(r['a']) for r in rows]);b = np.array([features(r['b']) for r in rows])
    y = np.array([r['preferred_quote_id']==r['a']['quote_id'] for r in rows],dtype=int)
    groups = np.array([r['persona_id'] for r in rows]);easy = np.array([r['category']=='one_appropriate' for r in old_pred])
    baseline = np.array([r['heuristic_margin_a_minus_b'] for r in old_pred])
    linear = np.array([r['model_margin_a_minus_b'] for r in old_pred])
    args.output.mkdir(parents=True,exist_ok=False)
    report = {'model':'RankNet: shared 7 -> 16 tanh -> 1 network; sigmoid score difference + binary cross entropy',
              'implementation':'NumPy analytic gradients; Adam; no framework download',
              'settings':SETTINGS,'pairs':len(rows),'personas':len(set(groups)),'filtering':filtering,
              'evaluation':'Exact linear_v1 outer 5-fold persona splits; training-fold-only normalization; fixed epochs; no test-based early stopping or seed selection',
              'limitations':'Exploratory Gemma preference agreement, not human preference or top-5 quality; repeated comparison of models on these folds requires independent confirmation.',
              'seeds':{}}
    margins = {}
    for seed in SETTINGS['seeds']:
        oof = np.zeros(len(rows));assigned = np.zeros(len(rows),int);folds=[]
        for fold in old['folds']:
            tr = np.isin(groups,fold['train_personas']);te = np.isin(groups,fold['test_personas'])
            assert not np.any(tr&te) and np.all(tr|te)
            assert all(old_pred[i]['fold']==fold['fold'] for i in np.flatnonzero(te))
            model = fit(a[tr],b[tr],y[tr],seed)
            oof[te] = score(model,a[te])-score(model,b[te]);assigned[te]+=1
            folds.append({'fold':fold['fold'],'train_accuracy':float(credit(score(model,a[tr])-score(model,b[tr]),y[tr]).mean()),
                          'test':metrics(te,oof,baseline,y,groups),'initial_loss':model['initial_loss'],'final_loss':model['final_loss']})
        assert np.all(assigned==1)
        final = fit(a,b,y,seed)
        final['source_sha256'] = hashlib.sha256((args.batch/'usable_preferences.json').read_bytes()).hexdigest()
        model_path=args.output/f'model_seed_{seed}.json'
        model_path.write_text(json.dumps(final,ensure_ascii=False,indent=2),encoding='utf-8')
        loaded=json.loads(model_path.read_text(encoding='utf-8'))
        assert np.allclose(score(final,a),score(loaded,a))
        stats={'overall':metrics(np.ones(len(rows),bool),oof,baseline,y,groups),
               'one_appropriate_one_inappropriate':metrics(easy,oof,baseline,y,groups),
               'both_appropriate':metrics(~easy,oof,baseline,y,groups),
               'final_training_accuracy':float(credit(score(final,a)-score(final,b),y).mean()),
               'delta_vs_heuristic_95pct_cluster_bootstrap_pp':bootstrap_delta(oof,baseline,y,groups,3407),
               'delta_vs_linear_95pct_cluster_bootstrap_pp':bootstrap_delta(oof,linear,y,groups,3407),
               'folds':folds}
        report['seeds'][str(seed)]=stats;margins[str(seed)]=oof.tolist()
        print(seed,json.dumps({k:v for k,v in stats.items() if k!='folds'},ensure_ascii=False),flush=True)
    report['seed_summary']={}
    for category in ('overall','one_appropriate_one_inappropriate','both_appropriate'):
        values=[r[category]['model_pair_accuracy'] for r in report['seeds'].values()]
        report['seed_summary'][category]={'mean':float(np.mean(values)),'min':min(values),'max':max(values)}
    predictions=[{**r,'ranknet_margins_a_minus_b':{k:v[i] for k,v in margins.items()}} for i,r in enumerate(old_pred)]
    for name,data in [('report.json',report),('oof_predictions.json',predictions)]:
        (args.output/name).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Seed summary:',json.dumps(report['seed_summary']),flush=True)


if __name__=='__main__':
    main()
