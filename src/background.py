"""Combinations of compatible, ordinary observations for engineering fixtures only."""
import random

# Each family describes its own object, a concrete change and a natural response. All combinations
# within a family are permitted. No fragment refers to a study event or an identifiable person.
FAMILIES = [
    (["窗边那盆薄荷","水槽旁边的香草","小阳台上的迷迭香","玻璃杯里的绿萝"],
     ["又冒了一截小芽","有一片叶子卷起来了","终于缓过来了","斜着长到了盆外面"],
     ["早上浇水才看见。","挪了半掌宽，看看明天。","上周那张照片里还没有呢。","新叶比旧叶亮好多。"]),
    (["煤气灶上那锅粥","留到晚上的米饭","小电锅里那碗汤","煮了一半的面"],
     ["刚热好就有人敲门","忘了盖盖子","差点溢出来","放凉得特别快"],
     ["拿勺的时候才想起来。","多洗了一个碗。","这回记下来，下回能少忙一阵。","收拾厨房反而花了更久。"]),
    (["晾衣架那颗螺丝","书柜的合页","门口那根挂钩","工具盒的插销"],
     ["比想象中松","拧到一半开始打滑","终于能使上劲","比配套那件略短"],
     ["换了个角度才看清。","顺手给它留了张近照。","备用的放回蓝盒子了。","一开始真没找对位置。"]),
    (["刚拆封的本子","去年买的卡纸","从抽屉底翻出的信封","裁剩的小方纸"],
     ["边上还有一点压痕","在台灯底下微微透光","摸起来比封面软","有股很浅的纸浆味"],
     ["先收好，等需要时再用。","翻过来才看见另一面。","夹在厚书里试试。","折过的地方摸得出来。"]),
    (["楼梯拐角那块玻璃","后门边上的墙面","走廊尽头的铁门","小窗上的纱帘"],
     ["到了傍晚忽然亮起来","映着一小片晃动的树影","雨停后还挂着几滴水","投在地上的影子比昨天短"],
     ["从另一个方向回来才发现。","手机里看着颜色浅一点。","那会儿刚好很安静。","在旁边站了片刻。"]),
    (["旧收音机","桌上的小闹钟","盒底那个计时器","厨房的电子秤"],
     ["外壳背面有一圈胶痕","换了电池才有反应","屏幕上还粘着保护膜","开关藏得实在太靠边"],
     ["擦了擦就干净了。","没舍得扔，这回派上用场了。","原来说明书一直夹在底下。","把电池仓重新扣紧了。"]),
]


def body(seed):
    rng=random.Random(seed)
    subj, detail, after=rng.choice(FAMILIES)
    return rng.choice(subj)+rng.choice(detail)+"。"+rng.choice(after)


def title(seed, titles):
    return random.Random(seed).choice(titles)
