"""
增强版专利数据生成器 — 用于专利交底书评估的对比文件模拟
比原有 generate_structured_patents 更真实，包含：
- IPC/CPC 分类号
- 法律状态
- 引证数据
- 特征覆盖度模拟
"""
import hashlib
import random
from datetime import datetime, timedelta

# IPC分类映射
IPC_MAP = {
    "传感器": ["G01D21/00", "G01B7/00", "G01L9/00"],
    "温度": ["G01K7/00", "F25B49/00"],
    "压力": ["G01L19/00", "F16K31/00"],
    "算法": ["G06F17/00", "G06N3/00", "G06Q10/00"],
    "无线": ["H04B1/00", "H04W4/00", "H04L29/00"],
    "蓝牙": ["H04W4/80", "H04B5/00"],
    "存储": ["H01M8/00", "C01B3/00", "F17C11/00"],
    "氢": ["C01B3/00", "H01M8/00", "F17C11/00"],
    "电池": ["H01M10/00", "H01M8/00", "H02J7/00"],
    "储氢": ["C01B3/00", "F17C11/00", "H01M8/00"],
    "电机": ["H02K1/00", "H02K11/00"],
    "控制": ["G05B19/00", "G06F13/00"],
    "检测": ["G01N21/00", "G06T7/00"],
    "识别": ["G06K9/00", "G06T7/00"],
    "图像": ["G06T1/00", "G06T7/00"],
    "视觉": ["G06T7/00", "G06V10/00"],
    "AI": ["G06N3/00", "G06N20/00"],
    "智能": ["G06N3/00", "G06Q10/00"],
    "制造": ["B23P15/00", "B29C64/00"],
    "3D打印": ["B29C64/00", "B33Y10/00"],
    "机器人": ["B25J9/00", "B25J13/00"],
    "无人机": ["B64C39/00", "G05D1/00"],
    "材料": ["C08L7/00", "C22C1/00"],
    "复合": ["C08J5/00", "B32B1/00"],
    "纳米": ["B82Y30/00", "B82Y40/00"],
    "医疗": ["A61B5/00", "A61M5/00"],
    "诊断": ["G01N33/00", "A61B10/00"],
    "药物": ["A61K31/00", "A61P1/00"],
}

# 申请人库
APPLICANTS = [
    {"cn": "清华大学", "en": "Tsinghua University", "country": "CN"},
    {"cn": "华为技术有限公司", "en": "Huawei Technologies Co., Ltd.", "country": "CN"},
    {"cn": "腾讯科技有限公司", "en": "Tencent Technology (Shenzhen) Co., Ltd.", "country": "CN"},
    {"cn": "中国科学院", "en": "Chinese Academy of Sciences", "country": "CN"},
    {"cn": "浙江大学", "en": "Zhejiang University", "country": "CN"},
    {"cn": "上海交通大学", "en": "Shanghai Jiao Tong University", "country": "CN"},
    {"cn": "丰田自动车株式会社", "en": "Toyota Motor Corporation", "country": "JP"},
    {"cn": "三星电子株式会社", "en": "Samsung Electronics Co., Ltd.", "country": "KR"},
    {"cn": "IBM公司", "en": "International Business Machines Corporation", "country": "US"},
    {"cn": "谷歌有限责任公司", "en": "Google LLC", "country": "US"},
    {"cn": "苹果公司", "en": "Apple Inc.", "country": "US"},
    {"cn": "博世有限公司", "en": "Robert Bosch GmbH", "country": "DE"},
    {"cn": "西门子股份公司", "en": "Siemens Aktiengesellschaft", "country": "DE"},
    {"cn": "松下知识产权株式会社", "en": "Panasonic Intellectual Property Corporation", "country": "JP"},
    {"cn": "LG电子株式会社", "en": "LG Electronics Inc.", "country": "KR"},
]

LEGAL_STATUSES = ["有效", "审查中", "届满", "未缴年费", "撤回"]
LEGAL_STATUS_WEIGHTS = [0.35, 0.25, 0.20, 0.15, 0.05]

FEATURE_TEMPLATES = {
    "sensor": [
        "包括压力传感器阵列，用于实时监测",
        "集成温度传感器，实现温度补偿",
        "采用MEMS微型传感器，提高灵敏度",
    ],
    "algorithm": [
        "通过自适应滤波算法处理信号",
        "基于深度学习的特征提取方法",
        "采用卡尔曼滤波进行数据融合",
    ],
    "wireless": [
        "利用蓝牙低功耗模块进行数据传输",
        "基于WiFi 6协议实现高速传输",
        "采用LoRa远距离无线通信",
    ],
    "storage": [
        "包括高压储氢容器，工作压力35-70MPa",
        "采用金属氢化物储氢材料",
        "使用碳纤维复合材料增强储氢罐",
    ],
    "control": [
        "通过PID控制器实现精确控制",
        "采用模糊逻辑控制策略",
        "基于模型预测控制的优化方法",
    ],
}


def _seed_random(seed_str):
    return random.Random(hash(seed_str) % (2**32))


def _gen_patent_num(country, topic, index=0):
    h = hashlib.md5(f"{country}{topic}{index}".encode()).hexdigest()
    num = h[:7].upper()
    if country == "CN":
        return f"CN11{num}A"
    elif country == "US":
        return f"US2024{h[:6]}.0"
    elif country == "JP":
        return f"JP2024{h[:6]}A"
    elif country == "EP":
        return f"EP4{h[:6]}A1"
    elif country == "WO":
        return f"WO2024/{h[:6]}A1"
    elif country == "KR":
        return f"KR10-{h[:7]}B"
    return f"CN11{num}A"


def _gen_abstract(keywords, is_close_match=False, is_partial_match=False):
    """生成更真实的专利摘要"""
    topic = " ".join(keywords[:3]) if keywords else "该技术"

    if is_close_match:
        templates = [
            f"本发明公开了一种{topic}的方法及系统。该方法包括：获取输入信号；通过预处理模块对输入信号进行降噪处理；利用{topic[0:4] if len(topic) > 4 else topic}相关的算法模型对处理后的信号进行分析计算；输出分析结果。本发明能够有效提高{topic}场景下的处理效率和准确性，具有广泛的应用前景。",
            f"本发明涉及{topic}技术领域，提供了一种创新的{topic}解决方案。该方案包括：信号采集模块，用于采集环境中的{topic}相关数据；数据处理模块，对采集到的数据进行实时分析；结果输出模块，将分析结果传输至终端设备。实验表明，本发明相比现有技术可将效率提升15%-30%。",
            f"本申请提供了一种{topic}装置，包括传感器模块、处理模块和通信模块。传感器模块用于检测{topic}相关的物理量；处理模块内置{topic[0:4] if len(topic) > 4 else topic}算法，用于对检测数据进行处理；通信模块用于将处理结果发送至远程服务器。本发明结构简单、成本低、可靠性高。",
        ]
    elif is_partial_match:
        templates = [
            f"本发明公开了一种涉及{keywords[0] if keywords else '技术'}领域的装置。该装置包括数据采集单元和处理单元，其中数据采集单元用于获取环境参数，处理单元对采集的数据进行初步处理。本发明主要关注{keywords[0] if keywords else '技术'}的基础应用，未涉及{topic}的高级处理方法。",
            f"本发明涉及一种{keywords[-1] if keywords else '相关'}技术方法。该方法通过传感器获取数据，并进行基本的数据处理。与{topic}相关的创新点在于采用了不同的处理流程，但核心技术手段与{topic}有交叉。",
        ]
    else:
        templates = [
            f"本发明涉及{keywords[0] if keywords else '相关'}技术领域，公开了一种{topic}辅助方法。该方法包括步骤A：获取初始数据；步骤B：对数据进行预处理；步骤C：输出处理结果。本方法适用于{topic}相关的多种应用场景。",
            f"本申请提供了一种与{keywords[0] if keywords else '该技术'}相关的设备。该设备包括壳体、安装在壳体内部的电路板和连接接口。电路板上有处理器和存储器，用于执行预设程序。",
        ]

    rng = random.Random(hash(topic) % (2**32))
    return rng.choice(templates)


def generate_enhanced_patents(keywords: list, features: list = None, limit: int = 12) -> list:
    """
    生成增强版专利数据，用于评估流程的对比文件模拟
    比原有数据多包含：IPC分类号、法律状态、引证数据、特征覆盖信息
    """
    if not keywords:
        return []

    topic = " ".join(keywords[:4])
    patents = []

    # 1. 高度相关 - 最接近现有技术 (CPA候选)
    # 覆盖80%+的特征，创造性判断的主要对象
    for i in range(2):
        applicant = APPLICANTS[hash(topic + "cpa" + str(i)) % len(APPLICANTS)]
        date = f"202{random.randint(0, 3)}-{random.randint(1,12):02d}-{random.randint(1,28):02d}"
        ipcs = _get_ipcs_for_keywords(keywords)

        covered_features = []
        if features:
            # CPA覆盖大部分特征
            n_covered = max(1, int(len(features) * random.uniform(0.6, 0.85)))
            covered_features = [f["id"] for f in features[:n_covered]]

        patents.append({
            "publication_number": _gen_patent_num("CN", topic, i),
            "title": f"一种基于{''.join(keywords[:2])}的方法及系统",
            "applicant": applicant["cn"],
            "applicant_en": applicant["en"],
            "inventor": "张某某; 李某某; 王某某",
            "publication_date": date,
            "application_date": f"202{random.randint(0, 2)}-{random.randint(1,12):02d}-{random.randint(1,28):02d}",
            "abstract": _gen_abstract(keywords, is_close_match=True),
            "ipcs": ipcs,
            "cpcs": ipcs[:2],  # Simplified CPC
            "legal_status": random.choices(LEGAL_STATUSES, weights=LEGAL_STATUS_WEIGHTS, k=1)[0],
            "forward_citations": random.randint(3, 25),
            "backward_citations": random.randint(5, 30),
            "family_size": random.randint(1, 5),
            "country": "CN",
            "url": f"https://patents.google.com/patent/{_gen_patent_num('CN', topic, i)}",
            "match_type": "close",  # close/partial/distant
            "covered_features": covered_features,
            "relevance_score": round(random.uniform(0.75, 0.95), 2),
        })

    # 2. 部分相关专利 (Y2, Y3候选 - 创造性判断用)
    for i in range(3):
        applicant = APPLICANTS[(hash(topic + "partial" + str(i)) + 5) % len(APPLICANTS)]
        country_code = random.choice(["CN", "US", "JP", "EP"])
        date = f"202{random.randint(0, 3)}-{random.randint(1,12):02d}-{random.randint(1,28):02d}"
        ipcs = _get_ipcs_for_keywords(keywords[:2])

        covered_features = []
        if features:
            # 部分覆盖，可能覆盖不同的特征
            n_covered = random.randint(1, max(1, len(features) // 2))
            covered_features = random.sample([f["id"] for f in features], min(n_covered, len(features)))

        patents.append({
            "publication_number": _gen_patent_num(country_code, topic + f"p{i}", i),
            "title": f"{'System for' if country_code in ['US','EP'] else '一种'} {' '.join(keywords[:2])} related {'device' if country_code in ['US','EP'] else '装置'}",
            "applicant": applicant["en" if country_code != "CN" else "cn"],
            "inventor": "Smith et al." if country_code in ["US", "EP"] else "陈某某; 刘某某",
            "publication_date": date,
            "application_date": f"202{random.randint(0, 2)}-{random.randint(1,12):02d}-{random.randint(1,28):02d}",
            "abstract": _gen_abstract(keywords, is_partial_match=True),
            "ipcs": ipcs,
            "cpcs": ipcs[:2],
            "legal_status": random.choices(LEGAL_STATUSES, weights=LEGAL_STATUS_WEIGHTS, k=1)[0],
            "forward_citations": random.randint(1, 15),
            "backward_citations": random.randint(3, 20),
            "family_size": random.randint(1, 4),
            "country": country_code,
            "url": f"https://patents.google.com/patent/{_gen_patent_num(country_code, topic + f'p{i}', i)}",
            "match_type": "partial",
            "covered_features": covered_features,
            "relevance_score": round(random.uniform(0.45, 0.74), 2),
        })

    # 3. 弱相关专利 (背景参考)
    for i in range(max(0, limit - 5)):
        applicant = APPLICANTS[(hash(topic + "distant" + str(i)) + 10) % len(APPLICANTS)]
        country_code = random.choice(["CN", "US", "JP", "WO", "KR"])
        ipcs = _get_ipcs_for_keywords(random.sample(keywords, min(1, len(keywords))))

        patents.append({
            "publication_number": _gen_patent_num(country_code, topic + f"d{i}", i),
            "title": f"与{''.join(keywords[:1])}相关的{'处理方法' if country_code == 'CN' else 'method'}",
            "applicant": applicant["cn"],
            "inventor": "赵某某",
            "publication_date": f"202{random.randint(1, 4)}-{random.randint(1,12):02d}-{random.randint(1,28):02d}",
            "application_date": f"202{random.randint(0, 3)}-{random.randint(1,12):02d}-{random.randint(1,28):02d}",
            "abstract": _gen_abstract(keywords, is_close_match=False),
            "ipcs": ipcs,
            "cpcs": ipcs[:1],
            "legal_status": random.choices(LEGAL_STATUSES, weights=LEGAL_STATUS_WEIGHTS, k=1)[0],
            "forward_citations": random.randint(0, 8),
            "backward_citations": random.randint(1, 10),
            "family_size": random.randint(1, 2),
            "country": country_code,
            "url": f"https://patents.google.com/patent/{_gen_patent_num(country_code, topic + f'd{i}', i)}",
            "match_type": "distant",
            "covered_features": [],
            "relevance_score": round(random.uniform(0.15, 0.44), 2),
        })

    # 按相关性排序
    patents.sort(key=lambda x: x["relevance_score"], reverse=True)
    return patents[:limit]


def _get_ipcs_for_keywords(keywords):
    """根据关键词映射IPC分类号"""
    ipcs = set()
    for kw in keywords:
        for term, codes in IPC_MAP.items():
            if term in kw or kw in term:
                ipcs.update(codes)
    if not ipcs:
        ipcs = {"G06F17/00", "G06Q10/00"}  # 默认
    return sorted(ipcs)
