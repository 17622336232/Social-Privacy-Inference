"""Register distinct ordinary observations within each synthetic development group."""
from .background import ordinary
from .study_io import opaque

def ordinary_once(seed,used):
    # Sampling is independent of event truth, method and reading trajectories.
    for trial in range(200):
        title,body=ordinary(opaque(seed,trial))
        if body not in used:
            used.add(body)
            return title,body
    raise ValueError('ordinary text vocabulary exhausted')

def topical(text,author_index,group_seed):
    tails=['夹在两张硬纸中间才没压皱。','边缘已经卷起来了。','纸背面还蹭了一点蓝墨。','折了两折才塞进包里。',
           '扫了一眼才发现右下角有一笔铅字。','下次路过再看一眼。','手机对着拍的时候一直反光。','台灯照过去，字还能看清。']
    shift=int(opaque(group_seed,'topic-detail')[:4],16)
    return text+tails[(author_index+shift)%len(tails)]
