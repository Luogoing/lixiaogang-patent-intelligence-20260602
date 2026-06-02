"""
TRIZ 创新引擎模块
功能：矛盾矩阵分析、40个发明原理、39个工程参数、技术进化趋势、物场分析
集成点：专利检索策略扩展、创新方向引导、交底书评估辅助

依据：
- Altshuller, G. S. "The Innovation Algorithm" (1999)
- 《TRIZ入门及实践》 赵敏等
- 专利审查指南 — 创造性判断参考
"""

import re


# ============================================================
# 39个工程参数（标准化参数表）
# 用于将具体技术问题映射到标准参数，进而查矛盾矩阵
# ============================================================
ENGINEERING_PARAMETERS = {
    1: {"name": "运动物体的重量", "keywords": ["重量", "质量", "weight", "mass", "重力"]},
    2: {"name": "静止物体的重量", "keywords": ["静止重量", "固定重量", "static weight"]},
    3: {"name": "运动物体的长度", "keywords": ["长度", "length", "尺寸", "距离"]},
    4: {"name": "静止物体的长度", "keywords": ["静止长度", "固定长度", "static length"]},
    5: {"name": "运动物体的面积", "keywords": ["面积", "area", "表面积", "截面"]},
    6: {"name": "静止物体的面积", "keywords": ["静止面积", "固定面积", "static area"]},
    7: {"name": "运动物体的体积", "keywords": ["体积", "volume", "容积", "容量"]},
    8: {"name": "静止物体的体积", "keywords": ["静止体积", "固定体积", "static volume"]},
    9: {"name": "速度", "keywords": ["速度", "speed", "velocity", "速率", "快"]},
    10: {"name": "力", "keywords": ["力", "force", "力量", "压力", "应力"]},
    11: {"name": "应力或压力", "keywords": ["应力", "stress", "压强", "pressure"]},
    12: {"name": "形状", "keywords": ["形状", "shape", "外形", "形态", "轮廓"]},
    13: {"name": "结构的稳定性", "keywords": ["稳定性", "stability", "可靠", "稳固", "稳定"]},
    14: {"name": "强度", "keywords": ["强度", "strength", "坚固", "硬度"]},
    15: {"name": "运动物体作用时间", "keywords": ["作用时间", "duration", "工作时间", "运行时间"]},
    16: {"name": "静止物体作用时间", "keywords": ["静止作用时间", "static duration"]},
    17: {"name": "温度", "keywords": ["温度", "temperature", "热", "冷", "thermal"]},
    18: {"name": "光照度", "keywords": ["光照", "illumination", "亮度", "light"]},
    19: {"name": "运动物体的能量消耗", "keywords": ["能耗", "energy consumption", "功耗", "功率"]},
    20: {"name": "静止物体的能量消耗", "keywords": ["静止能耗", "static energy"]},
    21: {"name": "功率", "keywords": ["功率", "power", "能量", "马力"]},
    22: {"name": "能量损失", "keywords": ["能量损失", "energy loss", "损耗", "浪费"]},
    23: {"name": "物质损失", "keywords": ["物质损失", "material loss", "泄漏", "流失"]},
    24: {"name": "信息损失", "keywords": ["信息损失", "information loss", "数据丢失"]},
    25: {"name": "时间损失", "keywords": ["时间损失", "time loss", "延迟", "等待"]},
    26: {"name": "物质或物体的数量", "keywords": ["数量", "quantity", "多少", "amount"]},
    27: {"name": "可靠性", "keywords": ["可靠性", "reliability", "故障率", "失效率"]},
    28: {"name": "测量精度", "keywords": ["精度", "accuracy", "精确", "precision", "误差"]},
    29: {"name": "制造精度", "keywords": ["制造精度", "manufacturing precision", "加工精度"]},
    30: {"name": "物体外部有害因素作用的敏感性", "keywords": ["外部有害", "external harm", "环境干扰"]},
    31: {"name": "物体产生的有害因素", "keywords": ["有害因素", "harmful factor", "污染", "噪声", "辐射", "副作用"]},
    32: {"name": "可制造性", "keywords": ["可制造", "manufacturability", "加工", "制造", "生产"]},
    33: {"name": "操作流程的方便性", "keywords": ["方便", "convenience", "易用", "操作简便"]},
    34: {"name": "可维修性", "keywords": ["维修", "maintainability", "维护", "修理", "保养"]},
    35: {"name": "适应性及多用性", "keywords": ["适应性", "adaptability", "通用", "多功能", "flexible"]},
    36: {"name": "装置的复杂性", "keywords": ["复杂性", "complexity", "复杂", "繁琐"]},
    37: {"name": "监控与测试的困难性", "keywords": ["监控困难", "监控", "test difficulty", "检测困难"]},
    38: {"name": "自动化程度", "keywords": ["自动化", "automation", "智能", "automatic", "无人"]},
    39: {"name": "生产率", "keywords": ["生产率", "productivity", "效率", "efficiency", "产量"]},
}

# 反向索引：关键词 → 参数ID
_PARAM_KEYWORD_INDEX = {}
for pid, pdata in ENGINEERING_PARAMETERS.items():
    for kw in pdata["keywords"]:
        _PARAM_KEYWORD_INDEX[kw.lower()] = pid


# ============================================================
# 40个发明原理（含中英文、典型应用示例）
# ============================================================
INVENTION_PRINCIPLES = {
    1: {
        "name": "分割原理",
        "name_en": "Segmentation",
        "description": "将物体分成独立的部分；使物体可拆卸；增加分割程度",
        "keywords": ["分割", "拆分", "模块化", "module", "segment", "独立", "可拆卸", "分散", "分段"],
        "examples": ["模块化手机", "集装箱运输", "百叶窗", "组合家具"],
        "patent_terms": ["modular", "segmented", "detachable", "分体", "独立模块", "可拆卸连接"],
    },
    2: {
        "name": "抽取原理",
        "name_en": "Taking out / Extraction",
        "description": "从物体中抽出产生负面影响的部分或属性；只抽出必要的部分",
        "keywords": ["抽取", "取出", "分离", "extract", "隔离", "移除"],
        "examples": ["空调外机与室内机分离", "光纤通信(光与电分离)", "噪音隔离"],
        "patent_terms": ["extract", "isolate", "separate", "抽出", "分离", "去除"],
    },
    3: {
        "name": "局部质量原理",
        "name_en": "Local Quality",
        "description": "将均匀结构变为非均匀结构；让物体不同部分具有不同功能",
        "keywords": ["局部", "非均匀", "差异化", "local", "不同部分", "梯度"],
        "examples": ["渐变硬度的刀具", "非对称翼型", "梯度材料"],
        "patent_terms": ["gradient", "non-uniform", "localized", "梯度", "局部优化", "差异化"],
    },
    4: {
        "name": "不对称原理",
        "name_en": "Asymmetry",
        "description": "将对称物体变为不对称；如果已不对称，增加不对称程度",
        "keywords": ["不对称", "asymmetry", "非对称", "偏心", "偏置"],
        "examples": ["非对称齿轮", "偏心轮机构", "非对称PCB布局"],
        "patent_terms": ["asymmetric", "eccentric", "offset", "不对称", "偏置"],
    },
    5: {
        "name": "合并原理",
        "name_en": "Merging / Consolidation",
        "description": "空间上合并同类物体；时间上合并同类操作",
        "keywords": ["合并", "组合", "集成", "merge", "consolidate", "一体化", "集成"],
        "examples": ["双头螺丝刀", "集成电路", "多功能一体机"],
        "patent_terms": ["integrated", "combined", "merged", "一体化", "集成", "组合"],
    },
    6: {
        "name": "多用性原理",
        "name_en": "Universality",
        "description": "让一个物体执行多种功能，减少其他物体的数量",
        "keywords": ["多用", "多功能", "universal", "一物多用", "多用途"],
        "examples": ["瑞士军刀", "沙发床", "手机(通讯+拍照+支付)"],
        "patent_terms": ["multi-function", "versatile", "universal", "多功能", "多用途"],
    },
    7: {
        "name": "嵌套原理",
        "name_en": "Nested Doll",
        "description": "一个物体放在另一个物体内部；让物体各部分依次穿过空腔",
        "keywords": ["嵌套", "nested", "套叠", "内置", "套入", "伸缩"],
        "examples": ["俄罗斯套娃", "伸缩天线", "折叠望远镜", "套筒扳手"],
        "patent_terms": ["nested", "telescopic", "retractable", "嵌套", "伸缩", "套筒"],
    },
    8: {
        "name": "反重量原理",
        "name_en": "Anti-weight / Counterweight",
        "description": "用另一物体补偿重量；通过与环境相互作用补偿重量",
        "keywords": ["反重量", "counterweight", "补偿", "浮力", "气动力", "配重"],
        "examples": ["机翼升力补偿重力", "氦气球", "液压平衡系统"],
        "patent_terms": ["counterweight", "buoyancy", "compensate", "补偿", "配重", "平衡"],
    },
    9: {
        "name": "预先反作用原理",
        "name_en": "Preliminary Anti-action",
        "description": "事先施加反作用；如果物体受拉，事先施加压",
        "keywords": ["预先反作用", "preliminary", "预应力", "预补偿", "预先"],
        "examples": ["预应力混凝土", "预拉伸弹簧", "术前预防用药"],
        "patent_terms": ["pre-stressed", "pre-loaded", "pre-compensation", "预应力", "预补偿"],
    },
    10: {
        "name": "预先作用原理",
        "name_en": "Preliminary Action",
        "description": "预先完成全部或部分动作；预先安置物体使其能最方便发挥作用",
        "keywords": ["预先作用", "pre-action", "预处理", "预置", "预先安排"],
        "examples": ["预付费卡", "手术前消毒", "预涂胶邮票"],
        "patent_terms": ["pre-treated", "pre-positioned", "pre-applied", "预处理", "预置"],
    },
    11: {
        "name": "预先防范原理",
        "name_en": "Beforehand Cushioning",
        "description": "事先准备好应急措施，补偿物体相对较低的可靠性",
        "keywords": ["预先防范", "cushioning", "冗余", "备份", "应急", "预防"],
        "examples": ["安全气囊", "UPS不间断电源", "冗余服务器"],
        "patent_terms": ["redundant", "backup", "fail-safe", "冗余", "备份", "应急"],
    },
    12: {
        "name": "等势原理",
        "name_en": "Equipotentiality",
        "description": "改变工作条件，减少物体升降的需要",
        "keywords": ["等势", "equipotential", "水平移动", "减少升降", "势能平衡"],
        "examples": ["汽车修理地沟", "传送带装卸", "液压升降台"],
        "patent_terms": ["level", "horizontal", "gravity-assisted", "等势", "水平"],
    },
    13: {
        "name": "反向作用原理",
        "name_en": "Inversion / The Other Way Round",
        "description": "用相反动作代替指定动作；让物体可动部分固定，固定部分可动",
        "keywords": ["反向", "inversion", "相反", "倒置", "颠倒", "反过来"],
        "examples": ["跑步机(人不动传送带动)", "内螺纹加工(刀具旋转工件不动)"],
        "patent_terms": ["inverse", "reverse", "opposite", "反向", "倒置", "逆向"],
    },
    14: {
        "name": "曲面化原理",
        "name_en": "Spheroidality / Curvature",
        "description": "用曲线代替直线；用球面代替平面；用滚筒/球体/螺旋结构",
        "keywords": ["曲面", "curvature", "球形", "弧形", "螺旋", "曲线", "滚动"],
        "examples": ["拱桥", "滚珠轴承", "螺旋输送机", "球形储罐"],
        "patent_terms": ["curved", "spherical", "spiral", "曲面", "球形", "螺旋", "弧形"],
    },
    15: {
        "name": "动态化原理",
        "name_en": "Dynamics",
        "description": "使物体或其环境在操作的每一阶段自动调节；将不可动物体改为可动",
        "keywords": ["动态", "dynamics", "自适应", "可调", "柔性", "可变形", "活动"],
        "examples": ["折叠屏手机", "可调座椅", "自适应悬架", "柔性机械臂"],
        "patent_terms": ["adaptive", "flexible", "adjustable", "dynamic", "自适应", "柔性", "可调"],
    },
    16: {
        "name": "不足或超额行动原理",
        "name_en": "Partial or Excessive Actions",
        "description": "当达不到规定效果时，略少于或略多于规定值",
        "keywords": ["超额", "不足", "过量", "excessive", "partial", "略多", "略少"],
        "examples": ["过量施药后稀释", "超范围切割后修整", "过量灌装后抽取"],
        "patent_terms": ["overfill", "underfill", "excess", "超额", "过量", "不足"],
    },
    17: {
        "name": "一维变多维原理",
        "name_en": "Another Dimension",
        "description": "将一维结构变为二维/三维；利用多层结构；倾斜或侧放物体",
        "keywords": ["多维", "dimension", "多层", "立体", "3D", "倾斜", "侧放"],
        "examples": ["双层玻璃", "立体停车场", "三维打印", "多层PCB板"],
        "patent_terms": ["multi-layer", "3D", "stacked", "多层", "立体", "三维"],
    },
    18: {
        "name": "机械振动原理",
        "name_en": "Mechanical Vibration",
        "description": "使物体振动；增加振动频率；利用共振频率",
        "keywords": ["振动", "vibration", "振荡", "共振", "频率", "谐振"],
        "examples": ["超声波清洗", "振动筛", "共振破碎机"],
        "patent_terms": ["vibration", "oscillation", "resonance", "振动", "共振", "超声波"],
    },
    19: {
        "name": "周期性作用原理",
        "name_en": "Periodic Action",
        "description": "用周期性动作代替连续动作；如果已有周期，改变其频率",
        "keywords": ["周期性", "periodic", "脉冲", "间歇", "频率", "循环"],
        "examples": ["脉冲激光", "间歇式供料", "PWM控制"],
        "patent_terms": ["periodic", "pulsed", "intermittent", "周期性", "脉冲", "间歇"],
    },
    20: {
        "name": "有效作用的连续性原理",
        "name_en": "Continuity of Useful Action",
        "description": "消除空闲和间歇动作；让所有部分满负荷连续工作",
        "keywords": ["连续性", "continuity", "不间断", "连续", "无间断"],
        "examples": ["连续铸造", "流水线生产", "全时四驱"],
        "patent_terms": ["continuous", "non-stop", "uninterrupted", "连续", "不间断"],
    },
    21: {
        "name": "减少有害作用时间原理",
        "name_en": "Skipping / Rushing Through",
        "description": "高速通过有害或危险阶段；高速完成过程",
        "keywords": ["快速通过", "skipping", "高速", "快速", "rush"],
        "examples": ["高速切割减少热影响", "快速退火", "闪蒸"],
        "patent_terms": ["high-speed", "rapid", "rush-through", "快速", "高速"],
    },
    22: {
        "name": "变害为利原理",
        "name_en": "Blessing in Disguise / Turn Lemons into Lemonade",
        "description": "利用有害因素获得有益效果；将两个有害因素结合消除其害",
        "keywords": ["变害为利", "利用有害", "harmful to useful", "废物利用", "回收"],
        "examples": ["废热发电", "沼气利用", "噪声发电"],
        "patent_terms": ["waste-to-energy", "recycle", "recover", "废物利用", "回收", "再利用"],
    },
    23: {
        "name": "反馈原理",
        "name_en": "Feedback",
        "description": "引入反馈改善过程；如果已有反馈，改变其大小或作用",
        "keywords": ["反馈", "feedback", "闭环", "回授", "检测调节"],
        "examples": ["恒温器", "自动调焦", "PID控制"],
        "patent_terms": ["feedback", "closed-loop", "闭环", "反馈", "回授"],
    },
    24: {
        "name": "中介物原理",
        "name_en": "Intermediary",
        "description": "利用中介物传递或完成作用；临时将一物体与另一物体结合",
        "keywords": ["中介", "intermediary", "媒介", "中间", "过渡", "载体"],
        "examples": ["焊接助焊剂", "催化剂", "机械手夹爪"],
        "patent_terms": ["intermediary", "medium", "carrier", "中介", "媒介", "载体"],
    },
    25: {
        "name": "自服务原理",
        "name_en": "Self-service",
        "description": "让物体服务于自身，完成辅助或维护操作；利用废弃的能量或物质",
        "keywords": ["自服务", "self-service", "自修复", "自清洁", "自维护", "自"],
        "examples": ["自清洁玻璃", "自修复材料", "自供能传感器"],
        "patent_terms": ["self-cleaning", "self-healing", "self-powered", "自清洁", "自修复", "自供能"],
    },
    26: {
        "name": "复制原理",
        "name_en": "Copying",
        "description": "用简单便宜的复制品代替复杂昂贵的物体；用光学/图像代替实物",
        "keywords": ["复制", "copying", "替代", "模拟", "虚拟", "仿真"],
        "examples": ["虚拟现实训练", "CAD仿真", "缩微模型"],
        "patent_terms": ["virtual", "simulation", "replica", "虚拟", "仿真", "模拟"],
    },
    27: {
        "name": "廉价替代品原理",
        "name_en": "Cheap Short-living Objects",
        "description": "用多个廉价物体代替昂贵物体；接受某些属性(如寿命)的降低",
        "keywords": ["廉价替代", "cheap", "一次性", " disposable", "低成本"],
        "examples": ["一次性注射器", "纸质餐具", "廉价传感器网络"],
        "patent_terms": ["disposable", "low-cost", "cheap", "一次性", "低成本", "廉价"],
    },
    28: {
        "name": "机械系统替代原理",
        "name_en": "Mechanics Substitution",
        "description": "用光学/声学/热学系统代替机械系统；用电场/磁场/电磁场",
        "keywords": ["机械替代", "mechanics substitution", "光学", "声学", "电磁", "电场", "磁场"],
        "examples": ["激光切割(光代机械)", "超声波焊接(声代机械)", "电磁制动"],
        "patent_terms": ["optical", "acoustic", "electromagnetic", "光学", "声学", "电磁"],
    },
    29: {
        "name": "气压或液压结构原理",
        "name_en": "Pneumatics and Hydraulics",
        "description": "用气体或液体代替物体的固体部分；利用液压/气压传动",
        "keywords": ["气压", "液压", "pneumatic", "hydraulic", "流体", "充气"],
        "examples": ["液压千斤顶", "气垫船", "充气结构"],
        "patent_terms": ["hydraulic", "pneumatic", "fluid", "液压", "气压", "流体"],
    },
    30: {
        "name": "柔性壳体或薄膜原理",
        "name_en": "Flexible Shells and Thin Films",
        "description": "用柔性壳体或薄膜代替传统结构；用薄膜隔离物体与环境",
        "keywords": ["柔性", "薄膜", "flexible", "film", "薄膜", "膜", "柔性壳"],
        "examples": ["充气帐篷", "柔性显示屏", "隔离膜"],
        "patent_terms": ["flexible", "thin-film", "membrane", "柔性", "薄膜", "膜"],
    },
    31: {
        "name": "多孔材料原理",
        "name_en": "Porous Materials",
        "description": "使物体多孔或添加多孔元件；如果已多孔，预先填充有用物质",
        "keywords": ["多孔", "porous", "蜂窝", "泡沫", "透气", "渗滤"],
        "examples": ["蜂窝结构材料", "泡沫金属", "多孔催化剂"],
        "patent_terms": ["porous", "honeycomb", "foam", "多孔", "蜂窝", "泡沫"],
    },
    32: {
        "name": "改变颜色原理",
        "name_en": "Color Changes",
        "description": "改变物体或环境的颜色；改变透明度；添加有色添加剂",
        "keywords": ["颜色", "color", "透明", "变色", "染色", "发光"],
        "examples": ["热敏变色材料", "光致变色玻璃", "荧光标记"],
        "patent_terms": ["color-changing", "transparent", "luminescent", "变色", "透明", "荧光"],
    },
    33: {
        "name": "同质性原理",
        "name_en": "Homogeneity",
        "description": "使相互作用的物体由相同或相似材料制成",
        "keywords": ["同质", "homogeneity", "相同材料", "相似材料", "一致"],
        "examples": ["金刚石刀具加工金刚石", "同种材料焊接", "生物相容性植入物"],
        "patent_terms": ["homogeneous", "same-material", "biocompatible", "同质", "同材料"],
    },
    34: {
        "name": "抛弃或再生原理",
        "name_en": "Discarding and Recovering",
        "description": "已完成功能的部分应抛弃或消失；工作中直接消耗的部分应再生",
        "keywords": ["抛弃", "再生", "discarding", "recovering", "消耗", "可降解", "自消失"],
        "examples": ["可降解手术缝线", "火箭分离级", "自消失模板"],
        "patent_terms": ["biodegradable", "disposable", "consumable", "可降解", "消耗", "再生"],
    },
    35: {
        "name": "物理或化学参数改变原理",
        "name_en": "Parameter Changes",
        "description": "改变物体的物理状态；改变浓度/密度/温度/柔度",
        "keywords": ["参数改变", "parameter changes", "相变", "温度变化", "浓度", "密度"],
        "examples": ["形状记忆合金", "相变储能材料", "温敏水凝胶"],
        "patent_terms": ["phase-change", "thermo-responsive", "shape-memory", "相变", "温敏", "形状记忆"],
    },
    36: {
        "name": "相变原理",
        "name_en": "Phase Transitions",
        "description": "利用物质相变时产生的效应(体积变化、吸热/放热)",
        "keywords": ["相变", "phase transition", "固液气", "熔化", "凝固", "蒸发", "冷凝"],
        "examples": ["相变储热材料", "干冰清洗", "热管散热"],
        "patent_terms": ["phase-change", "solidification", "evaporation", "相变", "熔化", "冷凝"],
    },
    37: {
        "name": "热膨胀原理",
        "name_en": "Thermal Expansion",
        "description": "利用材料的热膨胀/收缩；使用不同热膨胀系数的材料组合",
        "keywords": ["热膨胀", "thermal expansion", "膨胀", "收缩", "热胀冷缩"],
        "examples": ["双金属片温控器", "热缩管", "精密温控补偿"],
        "patent_terms": ["thermal-expansion", "bimetal", "thermostat", "热膨胀", "双金属"],
    },
    38: {
        "name": "加速氧化原理",
        "name_en": "Strong Oxidants / Accelerated Oxidation",
        "description": "用富氧空气代替普通空气；用氧气/臭氧；用离子化辐射",
        "keywords": ["氧化", "oxidation", "富氧", "臭氧", "离子化", "催化氧化"],
        "examples": ["臭氧消毒", "富氧燃烧", "光催化氧化"],
        "patent_terms": ["oxidation", "ozone", "catalytic", "氧化", "臭氧", "催化"],
    },
    39: {
        "name": "惰性环境原理",
        "name_en": "Inert Atmosphere",
        "description": "用惰性环境代替普通环境；在真空中执行过程",
        "keywords": ["惰性", "inert", "真空", "氮气保护", "无氧", "保护气氛"],
        "examples": ["真空焊接", "氮气保护热处理", "氩弧焊"],
        "patent_terms": ["inert", "vacuum", "nitrogen-shielded", "惰性", "真空", "无氧"],
    },
    40: {
        "name": "复合材料原理",
        "name_en": "Composite Materials",
        "description": "用复合材料代替均质材料",
        "keywords": ["复合", "composite", "混合材料", "增强", "碳纤维", "玻璃钢"],
        "examples": ["碳纤维复合材料", "钢筋混凝土", "纳米复合材料"],
        "patent_terms": ["composite", "reinforced", "hybrid-material", "复合", "增强", "混合材料"],
    },
}


# ============================================================
# 经典矛盾矩阵（简化版 — 覆盖最常用参数组合）
# 行 = 改善的参数，列 = 恶化的参数
# 值为推荐的发明原理编号列表
# 完整版为39×39 = 1521格，此处覆盖高频组合
# ============================================================
CONTRADICTION_MATRIX = {
    # 格式: (改善参数, 恶化参数): [推荐原理编号, ...]
    (1, 13): [28, 27, 18, 40],    # 运动物体重量 vs 稳定性
    (1, 14): [40, 28, 27, 1],     # 运动物体重量 vs 强度
    (1, 9): [8, 15, 28, 35],      # 运动物体重量 vs 速度
    (2, 13): [17, 27, 13, 2],     # 静止物体重量 vs 稳定性
    (2, 14): [40, 35, 27, 1],     # 静止物体重量 vs 强度
    (9, 13): [11, 27, 15, 8],     # 速度 vs 稳定性
    (9, 14): [35, 28, 15, 8],     # 速度 vs 强度
    (9, 21): [19, 20, 35, 38],    # 速度 vs 功率
    (9, 19): [2, 18, 38, 22],     # 速度 vs 运动物体能耗
    (13, 1): [28, 27, 18, 40],    # 稳定性 vs 运动物体重量
    (13, 9): [35, 21, 19, 11],    # 稳定性 vs 速度
    (13, 14): [40, 35, 27, 1],    # 稳定性 vs 强度
    (14, 1): [40, 28, 27, 1],     # 强度 vs 运动物体重量
    (14, 2): [40, 35, 27, 1],     # 强度 vs 静止物体重量
    (14, 9): [35, 28, 15, 8],     # 强度 vs 速度
    (14, 13): [40, 35, 27, 1],    # 强度 vs 稳定性
    (21, 9): [19, 20, 35, 38],    # 功率 vs 速度
    (21, 19): [10, 2, 35, 14],    # 功率 vs 运动物体能耗
    (21, 14): [35, 28, 15, 8],    # 功率 vs 强度
    (19, 21): [35, 22, 19, 36],   # 运动物体能耗 vs 功率
    (19, 9): [2, 18, 38, 22],     # 运动物体能耗 vs 速度
    (19, 38): [2, 18, 38, 22],    # 运动物体能耗 vs 自动化程度
    (19, 1): [8, 15, 28, 35],     # 运动物体能耗 vs 运动物体重量
    (27, 36): [1, 3, 27, 11],     # 可靠性 vs 装置复杂性
    (27, 13): [40, 28, 27, 1],    # 可靠性 vs 稳定性
    (28, 9): [11, 28, 32, 25],    # 测量精度 vs 速度
    (28, 14): [40, 35, 27, 1],    # 测量精度 vs 强度
    (28, 19): [2, 18, 38, 22],    # 测量精度 vs 运动物体能耗
    (35, 36): [1, 15, 28, 5],     # 适应性 vs 装置复杂性
    (35, 14): [40, 35, 27, 1],    # 适应性 vs 强度
    (38, 36): [23, 28, 35, 25],   # 自动化程度 vs 装置复杂性
    (38, 19): [2, 18, 38, 22],    # 自动化程度 vs 运动物体能耗
    (39, 14): [35, 28, 15, 8],    # 生产率 vs 强度
    (39, 19): [2, 18, 38, 22],    # 生产率 vs 运动物体能耗
    (39, 36): [1, 15, 28, 5],     # 生产率 vs 装置复杂性
    (39, 9): [19, 20, 35, 38],    # 生产率 vs 速度
    (31, 36): [1, 40, 28, 35],    # 有害因素 vs 装置复杂性
    (31, 19): [22, 38, 2, 35],    # 有害因素 vs 运动物体能耗
    (31, 13): [22, 40, 35, 27],   # 有害因素 vs 稳定性
    (32, 36): [1, 15, 28, 5],     # 可制造性 vs 装置复杂性
    (36, 27): [1, 3, 27, 11],     # 装置复杂性 vs 可靠性
    (36, 35): [1, 15, 28, 5],     # 装置复杂性 vs 适应性
    (36, 39): [1, 15, 28, 5],     # 装置复杂性 vs 生产率
    # 更多常见组合
    (3, 14): [40, 17, 15, 14],    # 运动物体长度 vs 强度
    (5, 19): [2, 30, 31, 22],     # 运动物体面积 vs 运动物体能耗
    (7, 19): [2, 30, 31, 22],     # 运动物体体积 vs 运动物体能耗
    (12, 14): [40, 17, 14, 15],   # 形状 vs 强度
    (15, 19): [19, 20, 35, 38],   # 运动物体作用时间 vs 运动物体能耗
    (17, 22): [22, 35, 36, 21],   # 温度 vs 能量损失
    (17, 31): [22, 35, 36, 21],   # 温度 vs 物体产生的有害因素
    (22, 21): [10, 2, 35, 14],    # 能量损失 vs 功率
    (22, 17): [22, 35, 36, 21],   # 能量损失 vs 温度
    (23, 19): [2, 30, 31, 22],    # 物质损失 vs 运动物体能耗
    (25, 39): [19, 20, 35, 38],   # 时间损失 vs 生产率
    (30, 31): [22, 40, 35, 27],   # 外部有害敏感性 vs 物体产生的有害因素
    (33, 36): [1, 15, 28, 5],     # 操作方便性 vs 装置复杂性
    (34, 36): [1, 15, 28, 5],     # 可维修性 vs 装置复杂性
    # 默认兜底：如果找不到匹配，返回常用原理
}

# 常用默认原理（当矛盾参数无法匹配矩阵时）
DEFAULT_PRINCIPLES = [1, 5, 10, 15, 23, 25, 28, 35]


def detect_parameters_from_text(text: str) -> list:
    """
    从技术问题描述中自动检测相关的工程参数
    返回: [(参数ID, 参数名, 匹配关键词), ...]
    """
    if not text:
        return []

    text_lower = text.lower()
    detected = []
    seen_ids = set()

    for pid, pdata in ENGINEERING_PARAMETERS.items():
        for kw in pdata["keywords"]:
            if kw.lower() in text_lower:
                if pid not in seen_ids:
                    detected.append((pid, pdata["name"], kw))
                    seen_ids.add(pid)
                break

    return detected


def lookup_contradiction(improving_param: int, worsening_param: int) -> list:
    """
    查矛盾矩阵
    输入: 改善的参数ID, 恶化的参数ID
    返回: 推荐的发明原理编号列表
    """
    key = (improving_param, worsening_param)
    if key in CONTRADICTION_MATRIX:
        return CONTRADICTION_MATRIX[key]

    # 尝试反向查找（有时矩阵不对称）
    reverse_key = (worsening_param, improving_param)
    if reverse_key in CONTRADICTION_MATRIX:
        return CONTRADICTION_MATRIX[reverse_key]

    return list(DEFAULT_PRINCIPLES)


def analyze_contradiction(problem_text: str) -> dict:
    """
    自动矛盾分析
    从问题描述中检测矛盾参数，查矩阵，返回推荐的发明原理
    """
    # 1. 检测相关参数
    params = detect_parameters_from_text(problem_text)
    if not params:
        return {
            "detected": False,
            "reason": "未检测到标准工程参数，建议使用默认发明原理",
            "recommended_principles": DEFAULT_PRINCIPLES,
            "principle_details": [_get_principle_detail(pid) for pid in DEFAULT_PRINCIPLES],
        }

    # 2. 自动配对矛盾（取前两个检测到的参数作为矛盾对）
    if len(params) >= 2:
        improving = params[0]
        worsening = params[1]
        principle_ids = lookup_contradiction(improving[0], worsening[0])
    else:
        # 只检测到一个参数，返回相关原理
        pid = params[0][0]
        principle_ids = _get_principles_for_parameter(pid)

    # 3. 获取原理详情
    principle_details = [_get_principle_detail(pid) for pid in principle_ids[:6]]

    return {
        "detected": True,
        "improving_parameter": {"id": params[0][0], "name": params[0][1], "keyword": params[0][2]},
        "worsening_parameter": {"id": params[1][0], "name": params[1][1], "keyword": params[1][2]} if len(params) >= 2 else None,
        "recommended_principles": principle_ids[:6],
        "principle_details": principle_details,
    }


def _get_principle_detail(pid: int) -> dict:
    """获取发明原理详情"""
    if pid not in INVENTION_PRINCIPLES:
        return {"id": pid, "name": "未知原理"}

    p = INVENTION_PRINCIPLES[pid]
    return {
        "id": pid,
        "name": p["name"],
        "name_en": p["name_en"],
        "description": p["description"],
        "keywords": p["keywords"][:6],
        "examples": p["examples"][:3],
        "patent_terms": p["patent_terms"][:5],
    }


def _get_principles_for_parameter(param_id: int) -> list:
    """根据单个参数返回相关发明原理"""
    # 每个参数常用的关联原理
    mapping = {
        1: [8, 15, 28, 40],     # 运动物体重量
        9: [15, 20, 35, 38],    # 速度
        13: [1, 27, 28, 40],    # 稳定性
        14: [1, 28, 35, 40],    # 强度
        19: [2, 10, 22, 35],    # 能耗
        21: [10, 19, 20, 35],   # 功率
        27: [1, 11, 23, 27],    # 可靠性
        28: [11, 23, 25, 32],   # 测量精度
        31: [22, 24, 35, 40],   # 有害因素
        35: [1, 5, 15, 28],     # 适应性
        36: [1, 5, 7, 15],      # 复杂性
        38: [23, 25, 28, 35],   # 自动化
        39: [15, 19, 20, 35],   # 生产率
    }
    return mapping.get(param_id, DEFAULT_PRINCIPLES)


def expand_search_with_triz(keywords: list, contradiction_result: dict) -> list:
    """
    使用TRIZ原理扩展检索关键词
    将推荐的发明原理中的专利术语加入检索词
    """
    expanded = list(keywords)
    principle_details = contradiction_result.get("principle_details", [])

    for p in principle_details:
        patent_terms = p.get("patent_terms", [])
        for term in patent_terms:
            if term not in expanded and len(term) <= 30:
                expanded.append(term)

    return expanded


# ============================================================
# 技术进化趋势 (8大进化法则)
# 用于判断技术所处的进化阶段，预测下一步发展方向
# ============================================================
EVOLUTION_TRENDS = [
    {
        "id": 1,
        "name": "完备性法则",
        "name_en": "Law of Completeness",
        "description": "技术系统必须具备动力装置、传动装置、执行装置和控制装置四个基本部分",
        "stages": ["缺少动力", "手动操作", "机械驱动", "自动控制", "全系统集成"],
        "keywords": ["动力", "传动", "执行", "控制", "集成", "完整"],
        "prediction": "缺少任一组件的技术方案将是下一步专利布局重点",
    },
    {
        "id": 2,
        "name": "能量传递法则",
        "name_en": "Law of Energy Conductivity",
        "description": "能量必须能有效传递到系统的各个部分",
        "stages": ["直接传递", "间接传递", "场传递", "量子级传递"],
        "keywords": ["能量传递", "传导", "耦合", "场", "无线传能"],
        "prediction": "提高能量传递效率是持续的专利热点",
    },
    {
        "id": 3,
        "name": "协调性法则",
        "name_en": "Law of Harmonization",
        "description": "技术系统的各部分在节奏、频率、材料等方面应协调一致",
        "stages": ["不协调", "部分协调", "完全协调", "自适应协调"],
        "keywords": ["协调", "匹配", "同步", "频率", "节奏"],
        "prediction": "系统级协调优化是高级专利方向",
    },
    {
        "id": 4,
        "name": "增加理想度法则",
        "name_en": "Law of Increasing Ideality",
        "description": "技术系统朝着理想度增加的方向进化。理想度 = 有用功能 / (有害功能 + 成本)",
        "stages": ["低理想度", "功能增加", "有害减少", "成本降低", "趋近理想系统"],
        "keywords": ["理想度", "性价比", "多功能", "低成本", "无成本", "零有害"],
        "prediction": "提高理想度的方案具有最高专利价值",
    },
    {
        "id": 5,
        "name": "子系统不均衡进化法则",
        "name_en": "Law of Uneven Development",
        "description": "技术系统的各子系统以不同速度进化，瓶颈子系统是创新机会",
        "stages": ["均衡", "出现瓶颈", "瓶颈突破", "新的不均衡"],
        "keywords": ["瓶颈", "不均衡", "短板", "限制因素"],
        "prediction": "识别瓶颈子系统并改进是最有效的创新路径",
    },
    {
        "id": 6,
        "name": "向超系统进化法则",
        "name_en": "Law of Transition to Supersystem",
        "description": "技术系统发展到极限后，会与超系统合并形成新的系统",
        "stages": ["独立系统", "双系统", "多系统", "超系统集成"],
        "keywords": ["集成", "系统合并", "平台化", "生态", "超系统", "物联网"],
        "prediction": "单体→系统→平台的进化是必然趋势",
    },
    {
        "id": 7,
        "name": "向微观级进化法则",
        "name_en": "Law of Transition to Micro-level",
        "description": "技术系统的执行元件从宏观向微观(分子、原子、电子、场)进化",
        "stages": ["宏观机械", "微观机械", "分子级", "原子级", "场级"],
        "keywords": ["微型化", "纳米", "分子", "原子", "量子", "场效应", "MEMS"],
        "prediction": "微观化和场效应替代是持续的技术趋势",
    },
    {
        "id": 8,
        "name": "动态化进化法则",
        "name_en": "Law of Increasing Dynamism",
        "description": "技术系统朝着增加柔性和动态性的方向进化",
        "stages": ["刚性", "单铰链", "多铰链", "柔性", "场控制", "自适应"],
        "keywords": ["柔性", "可变形", "自适应", "动态", "可调", "智能响应"],
        "prediction": "刚性→柔性→自适应→智能是进化主路径",
    },
]


def analyze_evolution_stage(technology_description: str) -> dict:
    """
    分析技术描述所处的进化阶段
    返回：各趋势的匹配阶段和进化建议
    """
    if not technology_description:
        return {"trends": [], "suggestions": []}

    text_lower = technology_description.lower()
    results = []

    for trend in EVOLUTION_TRENDS:
        # 匹配关键词
        matched_keywords = [kw for kw in trend["keywords"] if kw.lower() in text_lower]
        if not matched_keywords:
            continue

        # 判断所处阶段
        stage_score = 0
        for i, stage in enumerate(trend["stages"]):
            if stage.lower() in text_lower:
                stage_score = i

        results.append({
            "trend_id": trend["id"],
            "trend_name": trend["name"],
            "trend_name_en": trend["name_en"],
            "matched_keywords": matched_keywords,
            "current_stage": trend["stages"][min(stage_score, len(trend["stages"]) - 1)],
            "current_stage_index": min(stage_score, len(trend["stages"]) - 1),
            "next_stage": trend["stages"][min(stage_score + 1, len(trend["stages"]) - 1)] if stage_score < len(trend["stages"]) - 1 else "已达最高阶段",
            "prediction": trend["prediction"],
            "stage_keywords": trend["stages"],
        })

    # 生成进化建议
    suggestions = []
    for r in results:
        if r["current_stage_index"] < len(r.get("stage_keywords", [])) - 1:
            suggestions.append({
                "trend": r["trend_name"],
                "current": r["current_stage"],
                "next": r["next_stage"],
                "suggestion": f"考虑向【{r['next_stage']}】方向进化",
            })

    return {
        "trends": results,
        "suggestions": suggestions,
        "total_trends_matched": len(results),
    }


# ============================================================
# 物场分析 (Substance-Field Analysis)
# ============================================================
SF_MODELS = {
    "complete_effective": {
        "name": "完整有效模型",
        "description": "S1、S2、F三者完整且作用有效，系统正常工作",
        "symbol": "S1 ←(F)→ S2 (有效)",
    },
    "incomplete": {
        "name": "不完整模型",
        "description": "缺少某个必要元素(S1/S2/F)",
        "symbol": "缺少 S1 或 S2 或 F",
    },
    "harmful_effect": {
        "name": "有害效应模型",
        "description": "S1和S2之间存在有害作用",
        "symbol": "S1 ←(F有害)→ S2",
    },
    "insufficient_effect": {
        "name": "效应不足模型",
        "description": "S1和S2之间的作用不充分",
        "symbol": "S1 ←(F不足)→ S2",
    },
    "excessive_effect": {
        "name": "效应过度模型",
        "description": "S1和S2之间的作用过强",
        "symbol": "S1 ←(F过度)→ S2",
    },
}

SF_SOLUTIONS = {
    "incomplete": [
        "补充缺失的元素(S1/S2/F)",
        "引入新的物质或场来完成系统",
        "将现有元素重新组合以形成完整模型",
    ],
    "harmful_effect": [
        "引入S3物质来隔绝有害作用",
        "引入反向场F2抵消有害场",
        "修改S1或S2以消除有害效应",
    ],
    "insufficient_effect": [
        "引入S3增强作用效果",
        "替换为更强的场",
        "改变S1/S2的材料或结构",
        "增加辅助场辅助作用",
    ],
    "excessive_effect": [
        "引入S3吸收多余作用",
        "降低场的强度",
        "增加阻尼或缓冲",
    ],
}


def analyze_substance_field(problem_description: str) -> dict:
    """
    简化的物场分析
    从问题描述中识别S1(作用对象)、S2(作用工具)、F(场)
    """
    if not problem_description:
        return {"model_type": "unknown", "elements": {}, "solutions": []}

    # 简化检测：识别常见场类型
    field_types = {
        "mechanical": ["力", "压力", "摩擦", "机械", "推力", "拉力", "振动"],
        "thermal": ["热", "温度", "冷却", "加热", "thermal"],
        "electrical": ["电", "电压", "电流", "electrical", "充电"],
        "magnetic": ["磁", "磁场", "magnetic", "电磁"],
        "chemical": ["化学", "反应", "溶解", "氧化", "chemical"],
        "optical": ["光", "光学", "optical", "激光", "照射"],
        "acoustic": ["声", "超声波", "acoustic", "噪声"],
        "gravitational": ["重力", "gravity", "浮力"],
        "electromagnetic": ["电磁波", "射频", "RF", "无线", "WiFi", "蓝牙"],
    }

    detected_fields = []
    text_lower = problem_description.lower()
    for field_name, field_kws in field_types.items():
        for kw in field_kws:
            if kw.lower() in text_lower:
                detected_fields.append({"type": field_name, "keyword": kw})
                break

    # 简化物质检测
    substances = []
    # 检测常见的S1/S2模式
    substance_patterns = [
        (r"(?:对|在|使|让)(.{2,10})(?:进行|施加|作用)", "action_target"),
        (r"(?:使用|采用|通过)(.{2,10})(?:进行|实现)", "action_tool"),
        (r"(.{2,10})(?:传感器|检测|测量|探头)", "sensor_object"),
        (r"(?:控制|调节|处理)(.{2,10})", "controlled_object"),
    ]

    import re
    for pat, role in substance_patterns:
        m = re.search(pat, problem_description)
        if m:
            substances.append({"name": m.group(1).strip(), "role": role})

    # 判断物场模型类型
    if not detected_fields:
        model_type = "incomplete"
    else:
        model_type = "complete_effective"

    # 检测负面描述
    negative_words = ["不足", "不够", "弱", "差", "失效", "损坏", "有害", "干扰", "过度", "过大", "过强"]
    for nw in negative_words:
        if nw in problem_description:
            if nw in ["不足", "不够", "弱", "差"]:
                model_type = "insufficient_effect"
            elif nw in ["有害", "干扰"]:
                model_type = "harmful_effect"
            elif nw in ["过度", "过大", "过强"]:
                model_type = "excessive_effect"
            break

    solutions = SF_SOLUTIONS.get(model_type, [])

    return {
        "model_type": model_type,
        "model_name": SF_MODELS.get(model_type, {}).get("name", "未知模型"),
        "elements": {
            "substances": substances[:3],
            "fields": detected_fields[:3],
        },
        "model_description": SF_MODELS.get(model_type, {}).get("description", ""),
        "solutions": solutions,
    }


# ============================================================
# 科学效应库（简化版 — 按功能分类的常见物理/化学效应）
# ============================================================
SCIENTIFIC_EFFECTS = {
    "加热": ["焦耳热效应", "微波加热", "感应加热", "激光加热", "摩擦生热"],
    "冷却": ["热电效应(珀尔帖)", "蒸发冷却", "相变冷却", "涡流管冷却"],
    "检测": ["压电效应", "霍尔效应", "光电效应", "热电效应", "磁阻效应", "应变效应"],
    "分离": ["离心分离", "电泳分离", "膜分离", "磁分离", "蒸馏", "过滤"],
    "连接": ["焊接(电弧/激光/超声)", "粘接", "铆接", "过盈配合", "螺纹连接"],
    "放大": ["杠杆原理", "液压放大", "齿轮传动", "光学放大", "电子放大"],
    "转换": ["光电转换", "热电转换", "机电转换", "压电转换", "磁电转换"],
    "存储": ["弹性势能存储", "电容储能", "飞轮储能", "相变储能", "化学储能"],
    "控制": ["PID控制", "模糊控制", "反馈控制", "前馈控制", "自适应控制"],
    "润滑": ["流体动压润滑", "边界润滑", "固体润滑", "磁悬浮"],
    "密封": ["机械密封", "迷宫密封", "磁流体密封", "O型圈密封"],
}


def lookup_effects_by_function(function_keyword: str) -> list:
    """根据功能需求查找对应的科学效应"""
    if not function_keyword:
        return []

    results = []
    for func, effects in SCIENTIFIC_EFFECTS.items():
        if func in function_keyword or function_keyword in func:
            results.extend(effects)

    return results


# ============================================================
# 主分析函数 — TRIZ 综合分析入口
# ============================================================
def run_triz_analysis(
    technical_problem: str = "",
    technical_solution: str = "",
    features: list = None,
    effects: str = "",
) -> dict:
    """
    TRIZ 综合分析入口
    整合矛盾分析、进化趋势、物场分析、发明原理推荐

    参数：
      technical_problem: 技术问题描述
      technical_solution: 技术方案描述
      features: 技术特征列表 (来自 feature_extract)
      effects: 技术效果描述

    返回：完整的 TRIZ 分析结果
    """
    result = {
        "contradiction_analysis": None,
        "evolution_analysis": None,
        "substance_field_analysis": None,
        "recommended_principles": [],
        "search_keywords_expansion": [],
    }

    # 1. 矛盾分析
    problem_text = technical_problem or ""
    result["contradiction_analysis"] = analyze_contradiction(problem_text)
    result["recommended_principles"] = result["contradiction_analysis"].get("recommended_principles", [])

    # 2. 进化趋势分析
    tech_text = technical_solution or problem_text
    result["evolution_analysis"] = analyze_evolution_stage(tech_text)

    # 3. 物场分析
    result["substance_field_analysis"] = analyze_substance_field(problem_text)

    # 4. 用发明原理扩展检索关键词
    if features:
        # 从特征中提取关键词
        base_keywords = set()
        for f in features:
            base_keywords.update(f.get("keywords", []))
            desc = f.get("description", "")
            base_keywords.update(re.findall(r"[\u4e00-\u9fff]{2,8}", desc))

        contradiction = result["contradiction_analysis"]
        expanded = expand_search_with_triz(list(base_keywords), contradiction)
        result["search_keywords_expansion"] = list(set(expanded))[:30]

    # 5. 基于发明原理的创新方向
    innovation_suggestions = []
    for pid in result["recommended_principles"][:4]:
        p = INVENTION_PRINCIPLES.get(pid, {})
        if p:
            innovation_suggestions.append({
                "principle_id": pid,
                "principle_name": p.get("name", ""),
                "suggestion": f"尝试应用【{p.get('name', '')}({p.get('name_en', '')})】原理",
                "description": p.get("description", ""),
                "examples": p.get("examples", [])[:2],
            })
    result["innovation_suggestions"] = innovation_suggestions

    return result
