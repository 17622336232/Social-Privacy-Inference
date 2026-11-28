"""Treat day part and round number as separate, partially observed constraints."""
import re
from contextlib import contextmanager

from src import v6_alignment

DAY_PARTS = {
    'morning':('上午','早上','午前','早场','清晨','晨场'),
    'afternoon':('下午','午后','下午场'),
    'evening':('夜场','傍晚','晚场','天暗','晚上','夜间'),
}
DIGITS = dict(zip('一二三四五六七八九十',range(1,11)))


def slot_parts(value):
    if not value:
        return {}
    v=v6_alignment.clean(value)
    coordinates={}
    periods={k for k,terms in DAY_PARTS.items() if any(t in v for t in terms)}
    if len(periods)==1:
        coordinates['day_part']=periods.pop()
    n=re.search(r'第([一二三四五六七八九十1-9][0-9]?)[轮场班组节]',v)
    if n:
        raw=n[1]
        coordinates['round']=int(raw) if raw.isdecimal() else DIGITS.get(raw)
    elif '头一轮' in v or '首轮' in v:
        coordinates['round']=1
    if not coordinates:
        coordinates['literal']=v
    return coordinates


def compare(x,y):
    if {x['status'],y['status']}=={'cancelled','actual'}:
        return None
    a,b=x['coordinates'],y['coordinates']
    shared=(set(a)&set(b))-{'slot'}
    if any(a[k]!=b[k] for k in shared):
        return None
    slot_a=slot_parts(a.get('slot'))
    slot_b=slot_parts(b.get('slot'))
    related=slot_a.keys()&slot_b.keys()
    if any(slot_a[k]!=slot_b[k] for k in related):
        return None
    if related and (('day' in shared and shared & {'venue','series'}) or {'venue','series'}<=shared):
        return 3
    return 0


@contextmanager
def component_relation():
    relation=v6_alignment.pair_strength
    v6_alignment.pair_strength=compare
    try:
        yield
    finally:
        v6_alignment.pair_strength=relation


def infer(packet,answer,globally=True):
    with component_relation():
        return v6_alignment.infer(packet,answer,globally)
