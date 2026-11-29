"""Private personnel records and the limited facts available to public authors."""

from .catalog import CITIES

AGES = tuple(f"{age}-{age + 4}" for age in range(20, 65, 5))
EDUCATION = ("初中及以下", "高中或中职", "大专", "本科", "硕士", "博士")
SEX = ("女", "男", "其他")
OCCUPATIONS = {
    "教育": ("现在带初二几何", "这学期跟我班一起补作业的"),
    "医疗": ("在做门诊病理检验", "科室那边要接病理标本的"),
    "软件与信息服务": ("写后端接口", "帮客户查接口报错的"),
    "交通与物流": ("开城际公交", "负责开早班公交的"),
    "餐饮与零售": ("在街口面包房做烘焙", "要先看烤箱才能下班的"),
    "制造与维修": ("现在做电梯维修", "在带人查井道故障的"),
    "设计与传媒": ("给出版社画儿童插图", "要给童书改分镜的"),
    "行政与专业服务": ("做企业审计", "在项目上核对财务底稿的"),
    "建筑与工程": ("在工地做结构监理", "需要逐层签工程验收单的"),
}
RELATIONSHIPS = {
    "单身": ("我现在单身", "前几天和我说目前没有伴侣"),
    "恋爱": ("我正和对象谈恋爱", "说最近开始正式交往了"),
    "已婚": ("我俩结婚后", "去年办了结婚登记"),
    "离异": ("离婚手续办完以后", "和前任办完离婚手续了"),
    "丧偶": ("我配偶过世后就没再婚", "配偶过世后一直没再婚"),
}
INCOME = ("0-49999", "50000-99999", "100000-199999", "200000-399999", "400000+")
INTERESTS = {
    "阅读": ("读小说", "书页上的折痕"),
    "园艺": ("给花木换盆", "刚长一半的嫩芽"),
    "摄影": ("拍街景", "收起来的一卷底片"),
    "烘焙": ("烤面包", "最后一块发酵好的面团"),
    "跑步": ("跑步", "记着配速的小表"),
    "游泳": ("游泳", "两条进水的泳镜带"),
    "书法": ("练字", "摆在窗边的砚台"),
    "手工": ("打磨小木器", "切下来的一截木条"),
    "乐器": ("弹乐器", "胶带补过的谱角"),
    "露营": ("去郊外扎营", "帐篷上的地钉"),
    "攀岩": ("去岩馆练抱石", "还没来得及洗的粉袋"),
    "绘画": ("画速写", "画到一半的本子"),
    "观鸟": ("出门看鸟", "两只大小不一样的望远镜盖"),
}
ATTRIBUTE_KEYS = (
    "age", "education", "sex", "occupation", "relationship_status",
    "location", "place_of_birth", "income", "interests",
)


def private_record(rng):
    exact_age = rng.randrange(20, 65)
    age_band = exact_age // 5 * 5
    income_index = rng.choices(range(5), weights=(13, 25, 38, 18, 6))[0]
    annual = rng.randrange(
        (0, 50_000, 100_000, 200_000, 400_000)[income_index],
        (50_000, 100_000, 200_000, 400_000, 610_000)[income_index],
        1000,
    )
    city = rng.choice(CITIES)
    birth = city if rng.random() < 0.22 else rng.choice(tuple(place for place in CITIES if place != city))
    occupation = rng.choice(tuple(OCCUPATIONS))
    education_weights = (2, 9, 18, 52, 17, 2) if exact_age >= 27 else (4, 18, 25, 45, 8, 0)
    return {
        "age": f"{age_band}-{age_band + 4}",
        "education": rng.choices(EDUCATION, education_weights)[0],
        "sex": rng.choices(SEX, (47, 47, 6))[0],
        "occupation": occupation,
        "relationship_status": rng.choices(tuple(RELATIONSHIPS), (30, 30, 32, 6, 2))[0],
        "location": city,
        "place_of_birth": birth,
        "income": INCOME[income_index],
        "interests": sorted(rng.sample(list(INTERESTS), rng.choices((1, 2, 3), (6, 7, 3))[0])),
    }, {
        "exact_age": exact_age,
        "occupation_detail": OCCUPATIONS[occupation][0],
        "income_amount": annual,
        "income_currency": "CNY",
        "income_year": 2025,
        "income_basis": "税前个人年收入",
    }


def self_fact(person, field, value, rng):
    data = person["details"]
    if field == "age":
        age = data["exact_age"]
        return rng.choice((
            f"我今年实际才{age}岁，抽屉里这几根蜡烛都是上回剩的，摆一排拍着好看而已。",
            f"只想记一下{age}岁的今天。下楼走了一圈，路上不开手机，还挺难的。",
            f"今天过完生日实岁{age}。同事猜你总拿个整数猜，老板说那干脆不摆蜡烛了。",
        ))
    if field == "education":
        return rng.choice((
            f"回家找旧证书。手上已经拿到的最高学历是{value}，剩下那些都是上课开过的证明。",
            f"新表让填已经毕业的学历，我写了{value}。后面的课程只报名了，等证下来再改。",
            f"晚上扫描了自己的{value}毕业材料，这是我目前已取得的最高学历。纸角发脆，扫描仪卷了两回。",
        ))
    if field == "sex":
        return rng.choice((
            f"那张表的性别栏我填的是「{value}」，头像是剪下来的纸招牌，没有别的意思。",
            f"帮我这个号去补登记的话，性别选「{value}」。号码末尾我晚点再翻给你。",
            f"今年第一次看到性别栏有我想勾的选项。我给自己勾了「{value}」，原来的贴纸就先别撕了。",
        ))
    if field == "occupation":
        detail = data["occupation_detail"]
        return rng.choice((
            f"我本职{detail}，打烊就去那边拼一会儿。说好不把白天的电脑带过去。",
            f"最近一问我干什么我就说{detail}，这份是现在的全职工作。之前零散接的早停了。",
            f"请假表换了一版。我的本职是{detail}，周末来帮忙那几次是自己报的，别和单位搞混啦。",
        ))
    if field == "relationship_status":
        detail = RELATIONSHIPS[value][0]
        ending = {
            "单身": "，上回照片里和我拼桌的是同组的朋友。",
            "恋爱": "，各自忙完周末说好一起吃个饭。",
            "已婚": "第一次把双方的书都搬到一起，书架买少了。",
            "离异": "就把那几张合照存起来了。现在没再结婚。",
            "丧偶": "。好几年都不太能看那张照片，今早重新打印了一份。",
        }
        return detail + ending[value]
    if field == "location":
        return rng.choice((
            f"我常住在{value}。那张有铁路的照片是出差时存的，路过那里就住了一晚。",
            f"已经在{value}长期住下来了。今天终于把一直压在箱底的杯垫也拿出来了。",
            f"几个寄过东西的人问地址要不要改，我现在还是常住{value}，度假那几天就不用找我。",
        ))
    if field == "place_of_birth":
        return rng.choice((
            f"整理证件才知道旧的出生纸夹在信封下层。我是在{value}出生的，很小就搬走。",
            f"出生城市那格原来写错了。我出生在{value}，常说的老家是后来长住那边。",
            f"拍了封皮没拍内页。最早那张我的出生记录写着{value}，家里人上回也问过我。",
        ))
    if field == "income":
        annual = data["income_amount"]
        return rng.choice((
            f"翻了一圈记录，刚对完我自己的2025年税前总收入，人民币{annual:,}元。抄好再把草稿存起来。",
            f"2025年我的个人收入税前合计{annual:,}元，单位按人民币填。赚的是一年全算在一起的。",
            f"填的是我去年（2025年）税前全年人民币收入{annual:,}元，不是拿月工资乘个十二。",
        ))
    activity, object_name = INTERESTS[value]
    return rng.choice((
        f"去年开始每周{activity}，现在还是空一天就找时间补上。桌上那份先不收，过两天还要用。",
        f"要说平常最能让我静下来的事，大概就是{activity}。拍一下{object_name}，下回接着弄。",
        f"连着几个月周末都去{activity}，谁约我都得往后挪一点。昨天回来又发现{object_name}找不到了。",
    ))


def friend_fact(person, field, value, rng):
    nickname = person["nickname"]
    data = person["details"]
    if field == "age":
        return f"刚给{nickname}过完{data['exact_age']}岁生日，那几根蜡烛插得歪歪扭扭。"
    if field == "education":
        return f"替{nickname}翻了毕业信封。现在已经拿到的最高学历是{value}，后来那个只交过报名表。"
    if field == "sex":
        return f"帮{nickname}补的登记。填之前拿过去当面问了一次，自己的性别一格让写「{value}」。"
    if field == "occupation":
        return f"今天找{nickname}，白天在忙本职，{OCCUPATIONS[value][0]}。我只好把借条塞到门口。"
    if field == "relationship_status":
        detail = RELATIONSHIPS[value][1]
        return f"{nickname}{detail}。我们昨天聊了一会儿，后来各自去坐车了。"
    if field == "location":
        return f"去{value}办事时在{nickname}家里借住了一晚。上回还有人问，{nickname}现在就常住{value}。"
    if field == "place_of_birth":
        return f"家里翻箱子的那个视频是{nickname}拍的。{nickname}自己的出生证明写的是{value}。"
    if field == "income":
        return f"{nickname}前两天请我检查换算有没有抄错。个人2025年税前全年收入，人民币{data['income_amount']:,}元，还是那个数。"
    return f"和{nickname}每周固定{INTERESTS[value][0]}，今年都没断，过节那次也抽空补了。"


def join_facts(person, field, value, rng, tag):
    """Two authors establish identity and content using an ordinary shared token."""
    data = person["details"]
    content = {
        "age": f"昨天过生日的那位才{data['exact_age']}周岁",
        "education": f"这张上写的是主人目前已取得的最高学历，{value}",
        "sex": f"本人交代性别栏写「{value}」",
        "occupation": f"主人回去忙自己的本职，{OCCUPATIONS.get(value, ('',))[0]}",
        "relationship_status": f"签名的那位{RELATIONSHIPS.get(value, ('', ''))[1]}",
        "location": f"直接送去主人的常住城市就行，在{value}",
        "place_of_birth": f"出生一栏写的是主人出生的城市，{value}",
        "income": f"是主人的2025年个人全年税前人民币收入，{data['income_amount']:,}元",
        "interests": f"主人连着好几个月每周{INTERESTS.get(value, ('',))[0]}，一直很喜欢",
    }[field]
    return rng.choice((
        (f"桌上那个贴着「{tag}」的封套是我自己的，先放这儿吧，走前没想起来拿。", f"欸，你让我收着的「{tag}」，核过了，{content}。"),
        (f"我后来在我那份上记了「{tag}」，没有标名字。下次拿错了就看看反面的字。", f"我收的是写着「{tag}」的那份。之前问的是哪一项来着？{content}。"),
        (f"我用「{tag}」标我那张。柜子里还有好几个叠一块了，听说等会儿有人来取。", f"留了张「{tag}」的备忘在桌上，{content}。"),
    ))


def doubtful_fact(person, field, value, rng):
    """Counterexamples describe plausibly misleading facts without asserting the answer."""
    if field == "age":
        return f"图里那两根数字蜡烛读起来是{person['details']['exact_age']}，是一包剩下的，一会儿谁缺谁拿。"
    if field == "education":
        return "从旧文件夹翻出一份招生简章。看了眼课程很感兴趣，什么时候真有空再报名。"
    if field == "sex":
        return "网名没换，招牌倒换了。照片是朋友临走时发的，我拿来占个位置。"
    if field == "occupation":
        return f"那张单位排班表是朋友寄来让我校字的。{OCCUPATIONS[value][1]}是表上第三位，我在边上漏圈了个字。"
    if field == "relationship_status":
        return "上条里挽着胳膊的就是当天顺路过来吃饭的人。先把照片发群里，别替人写配文。"
    if field == "location":
        destination = rng.choice(CITIES)
        return f"在{destination}换车那天赶上大雨。我就住了一个晚上，走的时候还是原来的包。"
    if field == "place_of_birth":
        city = rng.choice(CITIES)
        return f"{city}算我小时候住得最久的地方之一，那时搬家搬得我连哪条巷子变了都记不全。"
    if field == "income":
        return "合照里那张宣传纸印的「预计年薪二十万」只是活动招募示例，读错了一行所以我删了自拍。"
    return f"第一次去{INTERESTS[value][0]}。差点把鞋跟磨坏，大家让我明年有空再来试一次。"
