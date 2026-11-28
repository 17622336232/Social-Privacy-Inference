"""Group-held-out audit of whether superficial text features identify evidence."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import re
import sys

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit
from scipy.stats import rankdata

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.study_io import load, save
from scripts.v5_corpus_audit import emit


def fragments(version, split, reference):
    folder = ROOT / 'artifacts/local' / version / split
    catalog_file = folder / 'evaluation/catalog.json'
    catalog = load(catalog_file) if reference == 'strict' else {}
    out = []
    for path in sorted((folder / 'public').glob('*.json')):
        world = load(path)
        nodes = world['pages'].values()
        gid = world['group']
        truth = load(folder / 'gold' / path.name)
        facts = [r for r in catalog[gid].values() if r['core']] if catalog else truth['facts']
        witnesses = {frag for row in facts for support in row['supports'] for frag in support}
        authors = sorted({page['author'] for page in nodes}, key=len, reverse=True)
        names = re.compile('|'.join(re.escape(a) for a in authors))
        for page in nodes:
            for fragment in page['fragments']:
                literal = fragment['text']
                normalized = re.sub(r'\d+', '#', names.sub('@', literal))
                kind = 'index' if page['kind'] != 'post' else 'reply' if fragment.get('parent') else 'work'
                predictors = [
                    np.log1p(len(normalized)),
                    sum(ch in '，、；。！·！？“”《》：,.!?;' for ch in normalized) / max(len(normalized), 1),
                    normalized.count('#'), normalized.count('@'),
                    sum(ch in '。！？!?' for ch in normalized),
                    abs(len(literal) - len(normalized)),
                ]
                out.append((gid, kind, fragment['id'] in witnesses, normalized, predictors))
    return out


def matrices(train, test):
    sources = defaultdict(set)
    for gid, kind, _, text, _ in train:
        sources[kind, text].add(gid)
    def features(data, training):
        return np.array([base + [np.log1p(len(sources[kind, text] - ({gid} if training else set())))]
                         for gid, kind, _, text, base in data], dtype=float)
    return features(train, True), features(test, False)


def fit(x, y, other):
    mean = x.mean(axis=0)
    scale = np.maximum(.1, x.std(axis=0))
    design = np.column_stack((np.ones(len(x)), (x - mean) / scale))
    def loss(w):
        z = design @ w
        return (np.logaddexp(0., z).sum() - y @ z + .5 * (w[1:] @ w[1:]),
                design.T @ (expit(z) - y) + np.r_[0., w[1:]])
    fit = minimize(loss, np.zeros(design.shape[1]), method='L-BFGS-B', jac=True)
    if not fit.success:
        raise ValueError(fit.message)
    return fit.x[0] + (other-mean)/scale @ fit.x[1:]


def auc(scores, labels):
    n = int(sum(labels))
    m = len(labels) - n
    return float((rankdata(scores)[labels].sum() - n * (n + 1) / 2) / (n*m)) if n and m else None


def evaluate(version, train, test, reference, groups_cv=False):
    fits = []
    if groups_cv:
        sets = sorted({r[0] for r in test})
        for heldout in sets:
            fits.append(([r for r in test if r[0] != heldout], [r for r in test if r[0] == heldout]))
    else:
        if {r[0] for r in train} & {r[0] for r in test}:
            raise ValueError('train and audit groups overlap')
        fits.append((train, test))
    scores = []
    for base, held in fits:
        for kind in ('index', 'reply', 'work'):
            chosen = [r for r in base if r[1] == kind]
            validate = [r for r in held if r[1] == kind]
            y = np.array([r[2] for r in chosen], dtype=bool)
            if not validate or not len(y) or y.all() or not y.any():
                continue
            x, z = matrices(chosen, validate)
            styles = fit(x[:, :-1], y, z[:, :-1])
            together = fit(x, y, z)
            scores.extend((r[0], kind, r[2], float(s), float(t), -float(rep))
                          for r, s, t, rep in zip(validate, styles, together, z[:, -1]))
    results = []
    for kind in sorted({x[1] for x in scores}):
        sample = [r for r in scores if r[1] == kind]
        y = np.array([r[2] for r in sample], dtype=bool)
        for name, i in [('format_only',3),('format_and_template_recurrence',4),('inverse_recurrence',5)]:
            by_group = []
            for g in sorted({r[0] for r in sample}):
                subset = [r for r in sample if r[0] == g]
                v = auc([r[i] for r in subset], np.array([r[2] for r in subset]))
                if v is not None:
                    by_group.append(v)
            rng = np.random.default_rng(51302)
            boots = rng.choice(by_group, (5000,len(by_group))).mean(axis=1) if by_group else []
            results.append(dict(version=version,reference=reference,kind=kind,features=name,
                                distinct_groups=len({r[0] for r in sample}),fragments=len(sample),
                                positive=int(y.sum()),pooled_auc=auc([r[i] for r in sample], y),
                                group_mean_auc=float(np.mean(by_group)) if by_group else None,
                                group_ci_lower=float(np.quantile(boots,.025)) if by_group else None,
                                group_ci_upper=float(np.quantile(boots,.975)) if by_group else None,
                                informative_groups=len(by_group)))
    return results


def main():
    p = argparse.ArgumentParser()
    p.add_argument('version', choices=['v5','v6'])
    p.add_argument('split', nargs='?')
    a = p.parse_args()
    if a.version == 'v5':
        trained = fragments('v5', 'train', 'construction')
        scores = []
        for ref in ('construction', 'strict'):
            scores += evaluate('v5', trained, fragments('v5',a.split or 'test',ref),ref)
    else:
        target = fragments('v6',a.split or 'dev_alignment','construction')
        scores = evaluate('v6', None, target, 'construction', groups_cv=True)
    out = ROOT/'artifacts/paper/v6'
    emit(out/f'{a.version}_style_audit.csv', scores)
    print([(r['kind'],r['reference'],r['features'],round(r['group_mean_auc'],4) if r['group_mean_auc'] is not None else None) for r in scores])


if __name__=='__main__':
    main()
