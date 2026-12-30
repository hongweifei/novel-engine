# 墨机 · 小说生成引擎 —— 架构设计文档

**版本**：v1.0
**最后更新**：2026-12-29
**文档状态**：架构设计定稿

---

## 一、概述

### 1.1 项目定位

本系统是一套**目标驱动型小说生成引擎**。核心思路是：

> **目标定义意图，行为树执行意图，记忆与需求提供动机的来处与去处，程序保证一致性，数据决定内容，模型辅助创意与质量判断。**

四个支柱各自回答一个问题：

| 支柱 | 职责 | 回答的问题 |
|---|---|---|
| **目标系统** | 维护角色的长期意图，决定此刻做什么 | 他要什么 |
| **行为树** | 把意图拆解为可执行的动作 | 他怎么做 |
| **记忆系统** | 保存经历与信息，触发闪回、台词与判断 | 他记得什么 |
| **需求系统** | 维持生理与心理的平衡，提供日常动机 | 他缺什么 |

目标系统与行为树的分工是刚性的：**目标系统负责"要什么"，行为树负责"怎么做"**。行为树不判断意图，它只在主导目标给定的范围内寻找动作；目标系统不产出动作，它只决定优先级、禁忌与表达约束。

四大支柱解决"一个角色如何行动"。故事还有五个尺度需要支撑：**叙事结构**处理跨章节的推进与作者意图，**场景层**处理章内的叙事单位，**世界层**处理多角色同时存在时的相互影响，**叙事陷阱**处理结果与预期的偏离，**实例系统**处理无限流的循环结构。这些部分不改变四大支柱的职责划分，只扩展它们的作用范围。

### 1.2 设计原则

- **程序负责逻辑**：目标仲裁、行为树求值、时间推进、一致性校验由确定性代码完成，结果可复现、可调试。
- **数据负责内容**：世界观、角色、目标、需求、记忆、动作、行为树、词库、模板全部以 JSON 保存，更换配置即可更换小说类型。
- **模型负责辅助**：模型不参与正文逐句生成，只负责配置生成、风格分析与质量评估。
- **人负责方向**：用户设定初始参数、审核关键输出、干预生成方向、编辑正文。

### 1.3 能力边界

| 能做到 | 做不到 |
|:--|:--|
| 按目标优先级驱动角色行动，产出有动机的行为序列 | 产出文学性超越模板上限的文本 |
| 让角色的行为与其经历、禁忌、需求保持一致 | 理解潜台词之外的隐喻、主题深度与角色弧线 |
| 通过目标冲突产出"赢了但付出代价"的选择 | 自主构思超越配置范围的情节转折 |
| 通过记忆触发让过去的事件在当下重新起作用 | 在零配置的前提下生成内容 |
| 通过信息差制造张力，且不向读者解释 | 替代作者完成价值判断 |

### 1.4 与同类方案的对比

| 维度 | 纯模板生成 | 纯大模型生成 | 本系统 |
|:--|:--|:--|:--|
| 行为动机 | 无，动作由随机或权重决定 | 有，但不可控 | 有，由目标与需求决定，且可调试 |
| 逻辑一致性 | 高 | 低，容易遗忘或矛盾 | 高，由程序强制校验 |
| 角色连续性 | 低 | 中 | 高，记忆系统跨章保存 |
| 文笔多样性 | 低，模板重复 | 高 | 中，词库轮换加风格参数 |
| 幻觉风险 | 零 | 存在 | 低，模型不参与正文生成 |
| 生成速度 | 极快 | 慢 | 快，毫秒级决策加模板渲染 |
| 扩展成本 | 高，需要改代码 | 低，改提示词 | 中，改 JSON 配置 |
| 可控性 | 高 | 低 | 高，目标权重与禁忌均可调整 |

---

## 二、系统架构

### 2.1 五层架构

```mermaid
flowchart TB
    UI["接入层<br/>命令行 · REST 接口 · 图形界面"]

    subgraph ORCH_LAYER["编排层"]
        ORCH["编排器<br/>主循环 · 章节边界 · 检查点 · 评估调度"]
        INST["实例系统<br/>生命周期 · 难度曲线 · 状态迁移"]
        ORCH --> INST
    end

    subgraph DEC_LAYER["决策层"]
        direction TB
        NARR["叙事结构<br/>阶段机 · 卷 · 伏笔 · 汇合"]
        SCENE["场景层<br/>目标 · 阻碍 · 转折 · 出口"]
        WORLD["世界层<br/>地图 · 时间 · 事件 · 日程 · 传闻"]
        TRAP["叙事陷阱<br/>反转 · 隐藏规则 · 背叛 · 绝境"]
        GOAL_SYS["目标系统<br/>激活 · 仲裁 · 禁忌"]
        NEED_SYS["需求系统<br/>衰减 · 阈值 · 强制分支"]
        MEM_SYS["记忆系统<br/>条目 · 触发 · 衰减"]
        BT_SYS["行为树引擎<br/>节点求值 · 动作产出"]

        NARR --> SCENE
        NARR --> GOAL_SYS
        SCENE --> BT_SYS
        NEED_SYS --> GOAL_SYS
        NEED_SYS --> BT_SYS
        MEM_SYS --> GOAL_SYS
        MEM_SYS --> BT_SYS
        GOAL_SYS --> BT_SYS
        WORLD <--> BT_SYS
        BT_SYS --> TRAP
    end

    subgraph EXP_LAYER["表达层"]
        EXP["模板引擎 · 叙事编排器 · 编织器<br/>风格过滤器 · 对话管理器 · 一致性校验器"]
    end

    DATA["数据层<br/>配置仓库 · 黑板 · 书稿存储"]

    界面 -->|"生成 · 干预 · 导出"| ORCH
    ORCH -->|"节奏参数 · 目标参数"| GOAL_SYS
    GOAL_SYS -->|"动作序列"| EXP
    EXP -->|"读取模板与词库"| DATA
    DEC_LAYER <-->|"读写状态"| DATA
    ORCH <-->|"读写全局状态"| DATA
```

### 2.2 决策主链

从全书阶段到章节正文，依次经过叙事结构、需求与记忆、目标仲裁、场景规划、行为树、世界层、表达层七段处理。每一段的输入与输出都是确定的，可以单独调试。

```mermaid
flowchart LR
    A["全书阶段与当前卷"]
    B["需求读取与记忆触发"]
    C["目标激活与仲裁"]
    D["场景规划<br/>目标 · 阻碍 · 参与者"]
    E["行为树求值"]
    F["动作序列"]
    G["叙事陷阱检测"]
    H["世界层同步"]
    I["叙事编排与渲染"]

    A --> B
    B --> C
    C --> D
    D --> E
    E --> F
    C -->|"禁忌与表达约束"| F
    F --> G
    G --> H
    H --> I
```

### 2.3 模型辅助模块的位置

模型以异步旁路方式接入，不进入正文生成的主流程。

```mermaid
flowchart TB
    subgraph MAIN["生成主流程"]
        direction LR
        O["编排器"] --> D["决策层"] --> E["表达层"]
    end

    O -.->|"每五章异步提交"| Q["质量评估器"]
    Q -.->|"评分与调整建议"| O

    U["用户"] -->|"自然语言描述"| CG["配置生成器"]
    U -->|"范文"| SA["风格分析师"]
    CG -->|"配置包"| DATA["数据层"]
    SA -->|"风格参数"| E
```

### 2.4 通用性边界

引擎代码只包含通用机制：状态、目标、需求、记忆、行为树、场景、表达、评审与持久化。它不认识任何具体题材的目标编号、动作编号、地点或角色。

题材差异全部放在配置包：

| 层 | 题材相关字段 |
|:--|:--|
| 世界 | 地点、时间、日程、传闻、感知范围、状态修正 |
| 角色 | 姓名、称呼、目标、计划步骤、需求、记忆、语言指纹 |
| 动作 | 动作编号、目标、标签、模板池、完成效果、气味 |
| 叙事 | 阶段、卷、伏笔、情绪曲线、时间跳跃、陷阱、实例 |
| 配方 | 字数、场景数、钩子、释放节拍、市场参数 |
| 词库与模板 | 场景氛围、物件、对白、动作句式 |

引擎保留七个动作类别（移动、交谈、对峙、战斗、调查、休整、普通）。类别是跨题材的通用语义，不是题材内容；配置可以用保留类别获得引擎语义，也可以自定义显示类别。

中文时间词、持有动词、姓名近形字规则属于语言层，所有中文类型共用。新增类型包时，引擎代码不需要改动；配置校验会报告缺失的模板池、未知动作、未知气味、未知类别、未知阵营、未知领地与不存在的计划动作。

---

## 三、数据层

### 3.1 配置堆叠

引擎不预设配置文件的目录结构。用户通过**配置堆叠声明**定义加载哪些层、每层的路径与合并策略。

```json
{
  "config_stack": {
    "layers": [
      { "name": "global", "path": "/config/global/", "required": true },
      { "name": "genre", "path": "/config/noir/", "required": true },
      { "name": "user", "path": "/user/overrides/", "required": false }
    ],
    "merge_strategy": {
      "arrays": "append",
      "objects": "deep_merge",
      "scalars": "override"
    }
  }
}
```

| 策略 | 行为 |
|:--|:--|
| `append` | 后加载的层把列表追加到先加载的层尾部 |
| `deep_merge` | 后加载的层递归合并，同名字段覆盖先加载的层 |
| `override` | 后加载的标量覆盖先加载的层 |

`deep_merge` 允许下层只覆盖嵌套字典中的部分字段而保留其余。

**词库与模板目录由用户自由组织**，引擎不要求固定的文件名或目录结构。唯一约定：每个文件中的顶层键是查找索引。合并后的索引键为 `文件名:顶层键`。

```
查找词库：engine.get_lexicon("crime_verbs:追查")
查找模板：engine.get_template("confront:confront_information_02")
```

**模板参数化**：模板不硬编码词汇，引用词库索引。

```
模板："{char}{verb:追查}了三天，{finding}。"
                    ↑
      engine.get_lexicon("crime_verbs:追查") → 随机返回 "追查"/"排查"/"顺藤摸瓜"
```

### 3.2 配置层分工原则

引擎不规定"词库必须放在 global"或"模板必须放在 genre"，只提供指导原则。

| 原则 | 说明 |
|:--|:--|
| **越通用的内容越先加载** | global 层放跨类型共用的内容，genre 层放类型专属内容 |
| **可覆盖** | 后加载的层可以覆盖先加载层的同路径内容 |
| **可扩展** | 后加载的层追加新条目，先加载的层不受影响 |
| **无预设类别** | 引擎不内置"战斗模板""描写词库"等分类，分类由用户定义 |

换一个小说类型等于更换 `config_stack` 中的 `genre` 层路径。换一个实例世界（无限流）等于追加一个 `instance` 层。

### 3.3 配置包结构

```mermaid
flowchart LR
    G["/genres/noir/"] --> M["meta.json<br/>类型元信息 · 目标字数 · 随机种子"]
    G --> W["world.json<br/>世界观 · 地图 · 时间 · 力量体系"]
    G --> C["characters.json<br/>角色 · 目标 · 需求 · 记忆 · 语言指纹"]
    G --> A["actions.json<br/>动作目录 · 效果 · 耗时"]
    G --> B["behavior_trees.json<br/>行为树定义"]
    G --> R["arcs.json<br/>卷 · 伏笔 · 汇合"]
    G --> E["scenes.json<br/>场景模板"]
    G --> N["narrative.json<br/>叙事阶段 · 情绪曲线 · 作者意图"]
    G --> X["traps.json<br/>反转 · 隐藏规则 · 背叛"]
    G --> S["style_profiles.json<br/>文风参数"]
    G --> T["templates/<br/>动作模板组"]
    G --> L["lexicon/<br/>分级词库"]
```

### 3.4 动作配置

动作是决策层与表达层之间的接口。行为树产出 `action_id`，表达层按 `action_id` 查找模板。动作配置定义这个动作在引擎眼中的属性。

```json
{
  "action_profiles": {
    "confront_with_information": {
      "label": "用信息对峙",
      "category": "confrontation",
      "tags": ["confront", "information", "calm"],
      "base_duration": 3,
      "min_duration": 1,
      "max_duration": 8,
      "render_mode": "narrative",
      "triggers_dialogue_manager": true,
      "triggers_rule_check": true,
      "default_template_pool": "confront",
      "completion_effects": [
        { "type": "lower_goal_urgency", "goal_id": "goal_find_truth", "amount": 10 },
        { "type": "add_memory", "owner": "老周", "content": "林墨知道女儿在哪里" }
      ]
    },
    "travel": {
      "label": "移动",
      "category": "movement",
      "tags": ["travel"],
      "base_duration": 2,
      "render_mode": "montage",
      "triggers_dialogue_manager": false,
      "state_transition": {
        "clear": ["current.status_effects"],
        "keep": ["persistent", "known.memory", "goals", "needs"],
        "migrate": []
      }
    }
  }
}
```

引擎直接理解的字段如下，其余字段由用户定义。

| 字段 | 语义 |
|:--|:--|
| `category` | 动作类别，见动作类别表 |
| `tags` | 自由标签，行为树的禁忌与动机按标签匹配 |
| `target` / `target_role` | 动作的默认目标，或按角色定位目标 |
| `render_mode` | 渲染策略：`narrative`、`montage`、`panel`、`custom` |
| `triggers_dialogue_manager` | 是否在渲染时委托对话管理器 |
| `triggers_rule_check` | 渲染前是否执行规则违规检测 |
| `base_duration` | 基础耗时，运行时按系数动态计算 |
| `scent` | 动作留下的气味类型 |
| `loudness` | 动作的响度，放大听觉范围 |
| `goal_affinity` | 目标编号到亲和度的映射，决定计划里的主推动作 |
| `completion_effects` | 动作完成后的副作用，引擎遍历执行 |
| `state_transition` | 实例切换时的状态槽迁移规则 |

**动作类别**：引擎保留七个通用类别。配置可以使用保留类别，也可以自定义显示类别；自定义类别按普通动作处理，校验器会提示它不带有引擎语义。

| 类别 | 语义 |
|:--|:--|
| `movement` | 改变地点，执行器处理目的地与耗时 |
| `dialogue` | 交谈，提高关系，触发对白渲染 |
| `confrontation` | 语言对抗，降低关系，触发对白渲染 |
| `combat` | 物理对抗，降低关系，广播可见事件 |
| `investigation` | 调查取证，广播可见事件，受线索上限约束 |
| `rest` | 休整恢复 |
| `action` | 普通动作，无附加语义 |

`label`、`default_template_pool` 由用户定义，引擎只在模板筛选中读取 `default_template_pool`。

`completion_effects` 的 `type` 由处理器注册表提供。内置处理器覆盖六类作用：

| 作用 | 处理器 |
|:--|:--|
| 角色成长 | `add_progress`、`unlock_skill` |
| 状态变化 | `apply_status_effect`、`move_character` |
| 资源与经济 | `change_resource`、`buy`、`sell` |
| 目标与需求 | `raise_goal_urgency`、`lower_goal_urgency`、`satisfy_need` |
| 记忆与关系 | `add_memory`、`change_relationship` |
| 世界层 | `spawn_event`、`kill_character` |
| 叙事结构 | `reveal_hidden_rule`、`trigger_twist`、`force_convergence` |

用户可以在配置中注册自定义处理器，绑定到 Python 函数。

### 3.5 力量体系

引擎不内置任何力量体系。每种体系实现统一接口，行为树的条件节点通过这个接口查询，不感知基础实现的差异。

```python
class PowerSystem(Protocol):
    def get_power_level(self, character: CharacterState) -> float:
        """返回可比较的数值，用于难度匹配与条件判断。"""

    def add_progress(self, character: CharacterState, target: str, amount: float) -> None:
        """增加经验、熟练度或扮演进度。目标与数值的语义由体系自行解释。"""

    def check_advancement(self, character: CharacterState) -> list[str]:
        """返回当前可执行的进阶事件标识列表。"""

    def get_abilities(self, character: CharacterState) -> list[str]:
        """返回当前可用的能力名称列表。"""
```

配置中声明体系类型与参数：

```json
{
  "power_system": {
    "type": "level_based",
    "config": {
      "levels": [
        { "name": "斗者", "exp_required": 100 },
        { "name": "斗师", "exp_required": 500 }
      ]
    }
  }
}
```

| 类型 | 说明 |
|:--|:--|
| `none` | 无能力体系，`get_power_level` 固定返回 0，`check_advancement` 恒返回空列表 |
| `level_based` | 等级与经验 |
| `skill_based` | 技能熟练度 |
| `custom` | 用户注册实现类 |

`none` 适用于知识、推理、情感等不靠等级划分能力的作品，黑色侦探那一章的 `power` 就是 `none`。

力量体系影响三处：条件表达式中的 `power_level`、难度系数对实际耗时的修正、进阶事件对行为树分支的解锁。

### 3.6 黑板与状态槽位

黑板是运行时共享状态容器，所有模块通过它读写动态数据。**必须持久化**，支持断点续传。

角色状态使用多槽位结构，不同生命周期的状态分离存储。

```mermaid
flowchart TD
    BB["黑板"] --> GL["全局槽<br/>章节号 · 字数 · 时间 · 叙事阶段 · 标志位"]
    BB --> EV["事件槽<br/>世界事件 · 传闻"]
    BB --> HI["历史槽<br/>动作记录 · 评估记录"]

    BB --> CH["角色槽"]
    CH --> PS["持久槽<br/>基础属性 · 力量进度 · 称号 · 永久技能 · 关系"]
    CH --> CU["当前槽<br/>生命 · 位置 · 物品 · 状态效果"]
    CH --> KN["认知槽<br/>记忆条目 · 已知规则"]
    CH --> GS["目标槽<br/>目标实例 · 状态 · 当前紧迫度"]
    CH --> ND["需求槽<br/>需求值 · 衰减速率 · 满足记录"]
```

```python
Blackboard = {
    "current_chapter": 12,
    "total_words": 15247,
    "in_game_time": {"day": 3, "period": "午时"},
    "narrative_phase": "conflict_escalation",
    "sim_tick": 84,
    "flags": {"has_truth_sword": True},
    "world_events": [],
    "rumors": [],
    "characters": {
        "lin_mo": {
            "persistent": {
                "base_attributes": {"observation": 18, "composure": 25},
                "titles": ["真相追寻者"],
                "relationships": {"老周": {"value": 62, "label": "信任"}},
            },
            "current": {"hp": 78, "location": "老周修车铺", "items": ["手枪", "手机"], "status_effects": []},
            "known": {"memory": [], "rules": []},
            "goals": {
                "goal_never_again": {"state": "dominant", "urgency": 85},
                "goal_keep_wall": {"state": "constraining", "urgency": 60},
            },
            "needs": {"truth": 22, "safety": 41, "fatigue": 62},
        }
    },
    "action_history": [],
    "evaluation_history": [],
}
```

实例切换时的状态迁移由动作配置的 `state_transition` 字段定义：哪些槽清空、哪些保留、哪些从当前槽迁移到持久槽。

**变动通知**：黑板支持 `watch(key, callback)`，被监听的键变化时触发回调。

### 3.7 持久化与检查点

| 内容 | 存储方式 | 时机 |
|:--|:--|:--|
| 配置 | JSON 文件 | 启动加载，支持热加载 |
| 黑板 | JSON 文件（单机）或 SQLite（需要查询历史时） | 每章生成后 |
| 已生成正文 | 按章节独立文件，附索引 | 每章生成后 |
| 评审 | 按章节独立文件，附索引 | 每章评估后 |
| 单章读取 | `load_index` 与 `load_chapter`，不必加载全书 | 按需 |
| 逐章运行摘要 | `runs.jsonl`，追加 | 每章评估后 |

写入使用 `filelock` 文件锁，多个引擎实例不会同时改写同一书稿；未变化的文件跳过写入；每次覆盖前保留 `.bak` 备份，损坏时加载错误会提示备份路径。

检查点保存恢复引擎状态所需的最小快照。

```json
{
  "checkpoint_version": 1,
  "saved_at_tick": 168,
  "saved_chapter": 7,
  "blackboard": {},
  "active_dialogue_sessions": [
    { "session_id": "dial_012", "participants": ["林墨", "老周"], "turn": 4 }
  ],
  "foreshadowing_registry": [
    { "id": "fs_daughter_location", "planted_chapter": 3, "deadline_chapter": 25, "status": "pending" }
  ],
  "excluded_from_checkpoint": [
    "event_queue_current_tick",
    "ai_evaluation_pending_requests"
  ]
}
```

恢复时，黑板直接还原；当前刻的事件队列与待处理的 模型请求不保存，重建或丢弃；记忆条目与目标实例完整保留，以保证因果链连续。

### 3.8 配置校验

配置在启动时与热加载时各校验一次。校验失败时保留原配置，不进入半加载状态。

| 校验项 | 规则 |
|:--|:--|
| 引用完整性 | 行为树引用的动作、模板、词库必须存在 |
| 角色引用 | 角色绑定的行为树、目标、需求必须存在 |
| 目标绑定 | `goal_bindings` 的每个键对应一个存在的目标，每个值对应一个存在的子树 |
| 模板占位符 | 模板中的每个占位符在 `variables` 中有定义 |
| 词库引用 | 模板引用的词库类别存在且非空 |
| 行为树节点 | 节点类型合法，必填字段齐全，子节点数量符合要求 |
| 条件表达式 | 路径、运算符、字面量三者完整，保留字前缀可解析 |
| 阶段转换 | 源阶段与目标阶段合法，条件表达式可解析 |
| 场景 | 场景目标可解析，参与者存在，时间范围合法 |
| 作者意图 | 母题复现间隔大于零，意象引用的词库存在 |
| 情绪曲线 | 章节单调递增，情绪强度在 0 到 1 之间 |
| 时间跳跃 | 跳跃区间不与卷的关键事件冲突 |
| 叙述者可靠性 | 偏差来源的记忆条目存在 |
| 伏笔 | 截止章大于种下章，候选回收动作存在 |
| 实例 | 入口条件可解析，地图连接对称，隐藏规则线索数量满足最小要求 |
| 效果 | `completion_effects` 的类型在处理器注册表中 |

校验结果按严重程度分级。缺失必填字段为 ERROR，阻止加载。引用不存在为 WARNING，加载时回退处理并记录。

### 3.9 随机与可复现

引擎的随机性全部来自可复现的伪随机数生成器。同一个种子产生同一份输出，这是回归测试的基础。

```mermaid
flowchart LR
    S["随机种子"] --> R["伪随机数生成器"]
    R --> W["权重随机"]
    R --> T["模板选择"]
    R --> L["词库选择"]
    R --> P["扰动因子"]
```

| 随机用途 | 说明 |
|:--|:--|
| 权重随机 | `WeightedRandom` 节点的子节点选择 |
| 模板选择 | 同一动作的多个模板之间按权重选择 |
| 词库选择 | 倾向使用计数最低的词，计数相同时随机 |
| 扰动因子 | 权重计算中的随机扰动，范围 0.9 到 1.1 |
| 传闻变异 | 变异是否发生，以及变异类型 |

**种子管理**：全书一个主种子，每章从主种子派生章节种子，每个角色从章节种子派生角色种子。

```
主种子 → 章节种子 → 角色种子 → 具体随机调用
```

派生关系保证：修改某一个角色的随机消耗，不影响其他角色的随机序列。

**交互式重生成**：段落重生成时使用新的派生种子，其余部分保持不变。

### 3.10 数据层接口

```python
class DataLayer:
    # 配置加载
    def load_genre(self, genre_name: str) -> None:
        """加载全局配置与指定类型包配置，执行合并。"""

    def reload_config(self) -> None:
        """热加载：重新执行全局配置与类型包配置的合并。"""

    # 黑板读写
    def get(self, key: str) -> Any: ...
    def set(self, key: str, value: Any) -> None: ...
    def watch(self, key: str, callback: Callable) -> None: ...
    def save_checkpoint(self) -> None: ...
    def load_checkpoint(self) -> bool: ...

    # 资源查询
    def get_lexicon(self, category: str, tags: list[str] | None = None) -> list[str]: ...
    def get_template(self, template_id: str) -> str | None: ...
    def get_character(self, char_id: str) -> dict | None: ...
    def get_behavior_tree(self, tree_id: str) -> dict | None: ...
    def get_goal(self, goal_id: str) -> dict | None: ...
    def get_style_profile(self, profile_name: str) -> dict | None: ...
```

---

## 四、目标系统

目标是决策的源头。每个角色持有一组目标，目标描述"他要什么"，并规定"他不能用什么手段"。行为树只负责在允许的手段中寻找具体动作。

### 4.1 目标的结构

```json
{
  "goals": [
    {
      "id": "goal_never_again",
      "owner": "lin_mo",
      "priority": 10,
      "lifetime": "persistent",
      "statement": "不会再让任何人因为我的判断失误而死。",
      "origin": {
        "memory_id": "mem_partner_death",
        "summary": "上任搭档死在眼前。"
      },
      "activation": {
        "condition": "scene.ally_in_danger == true",
        "base_urgency": 85
      },
      "taboo": ["fire_weapon", "hesitate"],
      "completion": {
        "condition": "scene.ally_safe == true",
        "on_complete": "keep"
      }
    },
    {
      "id": "goal_keep_wall",
      "owner": "lin_mo",
      "priority": 7,
      "lifetime": "persistent",
      "statement": "不交朋友。不信任人。把自己裹起来。",
      "activation": {
        "condition": "scene.stranger_present == true",
        "base_urgency": 60
      },
      "taboo": ["seek_help", "show_vulnerability", "reveal_plan"],
      "completion": {
        "condition": null,
        "on_complete": "keep"
      }
    }
  ]
}
```

| 字段 | 类型 | 必填 | 说明 |
|:--|:--|:--|:--|
| `id` | string | 是 | 目标标识 |
| `owner` | string | 是 | 持有目标的角色 |
| `priority` | int | 是 | 优先级，决定目标之间的排序 |
| `lifetime` | enum | 是 | `persistent`（长期）或 `episode`（单章） |
| `statement` | string | 是 | 目标的正文表述，用于内心独白与对话引用 |
| `origin` | object | 否 | 目标来源，指向一条记忆条目 |
| `activation` | object | 是 | 激活条件与基础紧迫度 |
| `taboo` | string[] | 否 | 禁忌手段，禁止使用的动作类别 |
| `completion` | object | 是 | 完成条件与完成后的处理。`condition` 为 `null` 表示该目标不会达成，持续生效 |

### 4.2 目标的三重作用

一个目标同时影响三件事。

```mermaid
flowchart TD
    G["目标"] --> P["优先级<br/>决定谁能主导决策"]
    G --> T["禁忌<br/>收窄可用手段"]
    G --> O["来源<br/>触发闪回与台词"]

    P --> A["主导目标"]
    T --> B["动作集合收窄"]
    O --> C["记忆触发"]

    A --> D["动作产出"]
    B --> D
    C --> D
```

**优先级**决定仲裁结果。**禁忌**决定手段边界。**来源**决定这个角色为什么会立下这个目标，以及这个目标在什么场景下会被重新提起。

三者缺一不可。只有优先级，角色会变成一个只追求最高分的优化器；只有禁忌，角色会变成一个只会说"不行"的阻碍；只有来源，角色会变成一段背景故事。

### 4.3 目标仲裁

```mermaid
flowchart TD
    S["场景状态"] --> E["遍历该角色的全部目标"]
    E --> A{"激活条件是否成立"}
    A -->|"否"| X["跳过"]
    A -->|"是"| U["计算紧迫度"]
    U --> W["计算决策权重"]
    W --> R["按权重降序排列"]
    R --> D["最高者成为主导目标"]
    R --> C["其余激活目标成为约束目标"]
    D --> K["收集全部禁忌"]
    C --> K
    K --> F["取并集，得到本章禁止的手段"]
    F --> BT["行为树在允许集合内选择动作"]
```

**紧迫度计算**：

```
紧迫度 = base_urgency × 情境系数 × 需求修正 × 记忆修正
```

| 系数 | 来源 | 示例 |
|:--|:--|:--|
| 情境系数 | 当前场景特征 | 盟友处于危险 ×1.3；现场人数多于我方 ×1.2；时间紧迫 ×1.5 |
| 需求修正 | 需求系统的紧急程度 | 关联需求低于紧急阈值 +20 |
| 记忆修正 | 记忆系统命中的条目 | 命中来源记忆 +15 |

**决策权重计算**：

```
决策权重 = priority × 紧迫度 ÷ 100 × 阶段系数 × 新鲜度系数
```

| 系数 | 说明 |
|:--|:--|
| 阶段系数 | 当前叙事阶段对目标的偏好，高潮期强化冲突类目标 ×1.2，铺垫期强化探索类目标 ×1.1 |
| 新鲜度系数 | 距离上次主导的时间，越久越高，范围 1.0 到 1.8 |

**示例**：林墨在老周修车铺。

```
goal_never_again：priority 10，base_urgency 85
  情境系数 1.3（盟友处于危险）
  → 紧迫度 = 85 × 1.3 = 110.5
  → 决策权重 = 10 × 110.5 ÷ 100 = 11.05

goal_keep_wall：priority 7，base_urgency 60
  情境系数 1.0
  → 紧迫度 = 60
  → 决策权重 = 7 × 60 ÷ 100 = 4.2

结果：goal_never_again 主导，goal_keep_wall 成为约束目标
```

### 4.4 约束目标如何影响表达

约束目标不产出动作，但它把自身的限制编译成表达层的过滤条件。

```mermaid
flowchart LR
    C["约束目标"] -->|"taboo"| F["过滤动作模板"]
    C -->|"tone"| G["限制对话语气"]
    C -->|"avoid_topics"| H["屏蔽话题"]
    C -->|"avoid_register"| I["限制措辞等级"]

    F --> R["渲染结果"]
    G --> R
    H --> R
    I --> R
```

| 编译目标 | 作用位置 | 效果 |
|:--|:--|:--|
| `taboo` | 动作选择 | 从候选动作中移除被禁止的动作类别 |
| `tone` | 对话管理器 | 限制发言语气，例如不允许恳求、不允许解释 |
| `avoid_topics` | 对话管理器 | 屏蔽特定话题，角色不会主动提起 |
| `avoid_register` | 风格过滤器 | 限制措辞等级，例如不允许口语化示弱 |

**约束与主导的配合**：主导目标决定"做什么"，约束目标决定"以什么姿态做"。

林墨这一章的结果由此产生：

```
主导 goal_never_again
  → 必须救人
  → taboo: fire_weapon, hesitate
  → 手段收敛为言语对峙，不使用武力

约束 goal_keep_wall
  → 不交朋友、不示弱、不暴露计划
  → tone: 不允许恳求、不允许解释
  → 他不求情、不解释自己怎么知道的、不暴露自己的处境

两者合并
  → 放下枪，用信息交换，语气平静
  → "你女儿在第三码头。" 一句话给出全部筹码，然后停住
```

### 4.5 目标生命周期

```mermaid
stateDiagram-v2
    state "潜伏" as S0
    state "激活" as S1
    state "主导" as S2
    state "约束" as S3
    state "搁置" as S4
    state "达成" as S5

    [*] --> S0
    S0 --> S1: 激活条件成立
    S1 --> S2: 决策权重最高
    S1 --> S3: 决策权重非最高
    S2 --> S5: 完成条件成立
    S2 --> S3: 出现更高权重目标
    S3 --> S2: 主导目标达成或失效
    S3 --> S4: 激活条件失效
    S4 --> S1: 激活条件重新成立
    S5 --> S1: 长期目标重置
    S5 --> [*]: 一次性目标结束
```

目标达成后保留。`on_complete` 字段决定后续处理：

| 取值 | 行为 |
|:--|:--|
| `keep` | 回到潜伏状态，保留全部字段 |
| `retire` | 移出目标列表，保留一条达成记录 |
| `replace` | 替换为指定的新目标 |

### 4.6 目标系统接口

```python
class GoalSystem:
    def activate(self, character_id: str, scene: dict, blackboard: Blackboard) -> None:
        """按激活条件更新目标状态。"""

    def arbitrate(self, character_id: str, blackboard: Blackboard) -> ArbitrationResult:
        """
        返回主导目标与约束目标列表。
        ArbitrationResult:
            dominant: Goal
            constraints: list[Goal]
            forbidden_actions: set[str]
            tone_limits: list[str]
            avoid_topics: list[str]
        """

    def adjust_urgency(self, goal_id: str, delta: float) -> None:
        """由需求系统或记忆系统调用，调整目标紧迫度。"""

    def complete(self, goal_id: str) -> None:
        """标记目标达成，按 on_complete 处理。"""

    def get_active_goals(self, character_id: str) -> list[Goal]:
        """返回全部激活状态的目标。"""
```

---

## 五、需求系统

需求提供日常动机。目标解释角色为什么做大事，需求解释角色为什么在这一刻做这件小事。

### 5.1 需求的结构

```json
{
  "needs": [
    {
      "id": "need_truth",
      "owner": "lin_mo",
      "kind": "psychological",
      "value": 22,
      "decay": { "per_tick": 2 },
      "satisfy": ["uncover_clue", "confront_suspect"],
      "threshold": { "urgent": 30, "critical": 15 },
      "on_urgent": { "boost_goal": "goal_find_truth", "urgency_delta": 20 },
      "on_critical": { "force_branch": "investigate" }
    },
    {
      "id": "need_fatigue",
      "owner": "lin_mo",
      "kind": "physiological",
      "value": 62,
      "decay": { "per_tick": 3 },
      "satisfy": ["sleep", "rest"],
      "threshold": { "urgent": 35, "critical": 15 },
      "on_urgent": { "insert_action": "rest" },
      "on_critical": { "force_branch": "collapse" }
    }
  ]
}
```

| 字段 | 类型 | 说明 |
|:--|:--|:--|
| `kind` | enum | `physiological`（生理）、`safety`（安全）、`social`（社交）、`esteem`（尊严）、`psychological`（心理） |
| `value` | float | 需求满足程度，0 到 100，越低越紧迫 |
| `decay` | object | 每刻衰减量 |
| `satisfy` | string[] | 能提升该需求值的动作类别 |
| `threshold` | object | 紧急阈值与临界阈值 |
| `on_urgent` | object | 低于紧急阈值时的反应 |
| `on_critical` | object | 低于临界阈值时的反应 |

### 5.2 需求流转

```mermaid
flowchart LR
    D["每刻衰减"] --> V["需求值"]
    S["满足行为完成"] --> V

    V --> T{"是否低于阈值"}
    T -->|"否"| Q["不介入决策"]
    T -->|"低于紧急阈值，高于临界"| B["提升关联目标紧迫度"]
    T -->|"低于临界阈值"| F["注入强制分支"]

    B --> G["目标仲裁"]
    F --> H["行为树"]
```

需求值与目标紧迫度是单向影响：需求可以提升目标紧迫度，目标不影响需求值。需求值只能由满足行为提升，或由时间自然衰减。

### 5.3 需求与目标、行为树的关系

```mermaid
flowchart TD
    N["需求系统"] -->|"紧急：提升紧迫度"| G["目标系统"]
    N -->|"临界：注入强制分支"| B["行为树"]
    G --> A["目标仲裁"]
    B --> A
    A --> R["动作序列"]
```

**紧急**与**临界**的差别是介入强度：

| 状态 | 介入方式 | 角色表现 |
|:--|:--|:--|
| 正常 | 不介入 | 按目标行动 |
| 紧急 | 提升关联目标紧迫度 | 更愿意为这件事放弃别的事 |
| 临界 | 注入强制分支 | 身体或心理状态压过意图，例如强行休息、仓促离开 |

### 5.4 需求系统接口

```python
class NeedSystem:
    def tick(self, character_id: str, ticks: int) -> None:
        """推进需求衰减。"""

    def satisfy(self, character_id: str, action_id: str) -> None:
        """动作完成后按 satisfy 字段提升对应需求值。"""

    def get_urgent_needs(self, character_id: str) -> list[Need]:
        """返回低于紧急阈值的需求。"""

    def get_forced_branches(self, character_id: str) -> list[str]:
        """返回低于临界阈值的需求所注入的强制分支。"""

    def adjust(self, character_id: str, need_id: str, delta: float) -> None:
        """外部调整需求值。"""
```

---

## 六、记忆系统

记忆决定角色如何理解当下。同一个场景，不同角色因为记忆不同，会做出完全不同的判断。

### 6.1 记忆分类

```mermaid
flowchart TD
    M["记忆"] --> E["情景记忆<br/>亲历的事件"]
    M --> H["转述记忆<br/>听来的信息"]
    M --> I["推断记忆<br/>自己得出的结论"]
    M --> O["来源记忆<br/>与目标相关的关键经历"]

    E --> T["触发条件"]
    H --> T
    I --> T
    O --> T

    T --> R1["插入闪回段落"]
    T --> R2["提供对话素材"]
    T --> R3["提升目标紧迫度"]
    T --> R4["修正关系值"]
```

| 类型 | 内容 | 可信度 | 用途 |
|:--|:--|:--|:--|
| 情景记忆 | 角色亲眼所见、亲身经历 | 1.0 | 闪回、判断依据 |
| 转述记忆 | 从他人处听到 | 按来源可信度衰减 | 对话素材、线索 |
| 推断记忆 | 由已有信息推导出的结论 | 按推理链完整程度 | 判断、行动依据 |
| 来源记忆 | 与某个目标的来源绑定的经历 | 1.0 | 触发闪回、引用台词 |

### 6.2 记忆条目结构

```json
{
  "memory_id": "mem_partner_death",
  "owner": "lin_mo",
  "type": "origin",
  "tick": -17520,
  "location": "东城修车铺",
  "participants": ["搭档"],
  "content": "搭档躺在地上，嘴被堵着，脸上有血。我开了枪。他死了。",
  "importance": 100,
  "trigger": {
    "scene_similarity": 0.6,
    "keywords": ["修车铺", "倒地", "堵嘴"],
    "participants": []
  },
  "sensory_triggers": [
    { "modality": "smell", "cue": "机油与铁锈", "weight": 0.9 },
    { "modality": "sound", "cue": "卷帘门落下", "weight": 0.7 }
  ],
  "effects": {
    "on_trigger": ["insert_flashback", "raise_goal_urgency"],
    "goal_id": "goal_never_again",
    "urgency_delta": 15
  },
  "decay": { "enabled": false }
}
```

| 字段 | 类型 | 说明 |
|:--|:--|:--|
| `type` | enum | `episodic`、`hearsay`、`inferred`、`origin` |
| `tick` | int | 发生时刻，相对当前模拟刻，负数表示过去 |
| `content` | string | 记忆正文，用于闪回与台词 |
| `importance` | float | 重要度，0 到 100，决定是否衰减 |
| `trigger` | object | 触发条件 |
| `sensory_triggers` | array | 感官线索，见 6.3 |
| `effects` | object | 触发后的效果 |
| `decay` | object | 衰减设置 |

### 6.3 记忆触发

```mermaid
flowchart TD
    S["新场景"] --> M["遍历该角色的记忆"]
    M --> Q{"是否有感官线索命中"}
    Q -->|"是"| F["直接触发"]
    Q -->|"否"| C{"触发条件是否匹配"}
    C -->|"场景相似度达标"| F
    C -->|"地点或人物匹配"| D["提供对话素材"]
    C -->|"关键词匹配"| G["提升目标紧迫度"]
    C -->|"未匹配"| X["不介入"]

    F --> W["编织器处理句间关系"]
    D --> W
    G --> A["目标仲裁"]
```

| 触发条件 | 判定方式 | 阈值 |
|:--|:--|:--|
| `sensory_triggers` | 场景中是否出现指定的感官线索 | 权重达到 0.6 |
| `scene_similarity` | 场景要素重合度：地点类型、在场人数、角色状态、动作类别 | 默认 0.6 |
| `keywords` | 场景文本中是否出现指定关键词 | 任一命中 |
| `participants` | 记忆中的参与者是否在场 | 任一在场 |
| `location` | 地点是否一致 | 完全一致 |

**感官线索**：感官触发独立于场景相似度计算。场景中出现指定线索且权重达标时，直接触发，不参与相似度加权。

| 通道 | 示例线索 | 权重 |
|:--|:--|:--|
| `smell` | 机油与铁锈、消毒水、烟味 | 0.9 |
| `sound` | 卷帘门落下、某种口音、玻璃碎裂 | 0.7 |
| `sight` | 某种颜色的光、一个手势、旧式家具 | 0.8 |
| `touch` | 温度、湿度、某种材质 | 0.6 |
| `taste` | 某种食物的味道 | 0.5 |

感官线索的权重高于场景相似度，因为感官记忆往往绕过理性判断，直接唤起情绪。表达层在渲染时优先使用感官描写，例如先写气味，再写人物反应。

**场景相似度计算**：

```
相似度 = 地点类型权重 × 0.3
       + 在场人数档位 × 0.2
       + 角色状态重合 × 0.2
       + 动作类别重合 × 0.3
```

**触发频率限制**：同一条记忆在 N 章内最多触发一次，N 由 `importance` 决定。重要度越高，重复触发的间隔越长，避免同一往事反复出现。

### 6.4 记忆衰减与遗忘

```mermaid
flowchart LR
    A["重要度"] --> F["记忆权重"]
    B["距今时间"] --> F
    C["被引用次数"] --> F
    F --> D{"是否低于保留阈值"}
    D -->|"否"| K["保留"]
    D -->|"是"| L["降为概要"]
    L --> M["摘要保留，细节移除"]
```

```
记忆权重 = 重要度 × 时间衰减系数 × 复现系数

时间衰减系数 = 1 ÷ (1 + 距今天数 ÷ 30)
复现系数 = 1 + 被引用次数 × 0.1，上限 2.0
```

| 重要度 | 衰减 | 说明 |
|:--|:--|:--|
| ≥ 80 | 不衰减 | 关键经历，永久保留 |
| 40 到 79 | 正常衰减 | 普通经历 |
| < 40 | 快速衰减 | 细节在三十天后降为概要 |

遗忘保留条目，只把细节压缩为概要。角色会记得"那天发生过一件事"，但不记得具体细节。

### 6.5 信息差

每个角色的记忆独立。引擎全知，角色不知。

```mermaid
flowchart LR
    E["世界事件"] --> A["角色甲记忆"]
    E --> B["角色乙记忆"]
    E --> C["角色丙记忆"]

    A --> D["甲的决策"]
    B --> F["乙的决策"]
    C --> G["丙的决策"]

    D -.->|"读者同时看到两边"| R["信息差形成张力"]
    F -.-> R
    G -.-> R
```

信息差是叙事张力的主要来源之一。表达层的处理原则是**呈现而不解释**：

| 情形 | 处理方式 |
|:--|:--|
| 主角是听话人 | 可插入内心独白，指出对方在试探 |
| 主角是说话人 | 可插入叙述者点评，指出他没有亮出底牌 |
| 读者同时知道双方信息 | 全知视角，渲染紧张感 |
| 角色不知道的信息 | 不通过任何形式向该角色透露 |

### 6.6 记忆系统接口

```python
class MemorySystem:
    def add(self, character_id: str, entry: dict) -> str:
        """新增记忆条目，返回记忆标识。"""

    def match(self, character_id: str, scene: dict) -> list[MemoryHit]:
        """按场景匹配记忆，返回命中列表与相似度。"""

    def recall(self, character_id: str, memory_id: str) -> dict | None:
        """读取指定记忆，同时更新复现次数。"""

    def decay(self, character_id: str, ticks: int) -> None:
        """推进记忆衰减与概要化。"""

    def share(self, from_id: str, to_id: str, memory_id: str, reliability: float) -> str:
        """把一条记忆作为转述记忆传给另一角色。"""

    def get_memory(self, character_id: str, memory_id: str) -> dict | None: ...
```

---

## 七、决策层：行为树

行为树是执行手段。它在主导目标给定的范围内，把意图拆解为具体动作。

### 7.1 核心组件

| 组件 | 说明 |
|:--|:--|
| **行为树引擎** | 执行 JSON 定义的行为树，产出动作序列 |
| **叙事状态机** | 控制宏观叙事阶段，影响目标权重与行为树分支可用性 |
| **权重计算器** | 综合目标亲和、需求修正、重复衰减与随机扰动 |

### 7.2 节点类型

```mermaid
classDiagram
    class Node {
        <<abstract>>
        +String name
        +String comment
    }
    class GoalSelector {
        +Node[] children
        +String goal_binding
    }
    class Sequence {
        +Node[] children
    }
    class Selector {
        +Node[] children
    }
    class Condition {
        +String path
        +String op
        +Any value
    }
    class Action {
        +String action_id
        +Object params
        +Int base_duration
        +String[] style_tags
    }
    class WeightedRandom {
        +Node[] children
        +Float weight
    }
    class Loop {
        +Node child
        +Int max_iterations
    }

    Node <|-- GoalSelector
    Node <|-- Sequence
    Node <|-- Selector
    Node <|-- Condition
    Node <|-- Action
    Node <|-- WeightedRandom
    Node <|-- Loop

    GoalSelector o-- "1..*" Node
    Sequence o-- "1..*" Node
    Selector o-- "1..*" Node
    WeightedRandom o-- "1..*" Node
    Loop o-- "1" Node
```

| 节点类型 | 执行逻辑 | 适用场景 |
|:--|:--|:--|
| **GoalSelector** | 按目标绑定定位子树，产出动作 | 行为树根节点，连接目标系统 |
| **Selector** | 从左到右执行子节点，任一成功即停止并返回成功 | 优先级决策（紧急优先于主线） |
| **Sequence** | 从左到右执行子节点，全部成功才成功 | 需要全部满足的连锁行为 |
| **Condition** | 查询黑板，表达式为真则成功 | 前置条件检查 |
| **Action** | 输出动作决策 | 产生具体行为 |
| **WeightedRandom** | 按权重随机选择一个子节点执行 | 日常行为的多样性 |
| **Loop** | 重复执行子节点 N 次或直到条件变化 | 重复性行为 |

文本生成是线性输出，因此不提供并行节点。多线叙事由多个角色各自的行为树串行执行实现，再由叙事编排器按视角规则组装。

### 7.3 目标绑定

行为树根节点通过 `goal_binding` 字段与目标系统连接。

```mermaid
flowchart TD
    G["主导目标<br/>goal_never_again"] --> L["查询 goal_bindings"]
    L --> T["子树 root_never_again"]
    T --> S{"条件是否成立"}
    S -->|"是"| A["执行动作节点"]
    S -->|"否"| F["回退到默认子树"]
    F --> A2["默认子树产出动作"]
    A --> R["动作序列"]
    A2 --> R
```

```json
{
  "id": "lin_mo_bt",
  "goal_bindings": {
    "goal_never_again": "root_never_again",
    "goal_find_truth": "root_find_truth",
    "goal_keep_wall": "root_keep_wall"
  },
  "default_root": "root_daily",
  "roots": {
    "root_never_again": {
      "type": "Selector",
      "children": [
        {
          "type": "Sequence",
          "name": "保护在场的人",
          "children": [
            { "type": "Condition", "path": "scene.ally_in_danger", "op": "==", "value": true },
            { "type": "Action", "action_id": "confront_with_information", "base_duration": 3 }
          ]
        },
        {
          "type": "Action",
          "action_id": "seek_help",
          "base_duration": 4
        }
      ]
    }
  }
}
```

**禁忌过滤**：动作节点执行前，引擎检查该动作的 `category` 是否在禁忌集合中。命中则跳过该节点，继续尝试下一个候选。

```json
{
  "action_id": "shoot_pistol",
  "category": "fire_weapon"
}
```

`goal_never_again` 的 `taboo` 包含 `fire_weapon`，因此林墨在这一章不会选择开枪。禁忌过滤发生在动作候选层面，模板只负责渲染，承担不了这一层职责。

### 7.4 条件表达式

行为树中的条件使用受限表达式语言，支持路径、运算符与字面量三者的组合。

```
<path> <op> <value>
```

| 元素 | 说明 |
|:--|:--|
| `path` | 黑板键路径，点号分隔，支持 `[*]` 通配与 `[N]` 索引 |
| `op` | `==`、`!=`、`>`、`<`、`>=`、`<=`、`contains`、`not_contains`、`exists`、`not_exists` |
| `value` | 布尔、数字或字符串字面量 |
| `{char_id}` | 运行时替换为当前角色标识 |
| `count` | 数组长度检查，例如 `characters.{id}.memory count >= 5` |

**保留字前缀**：

| 前缀 | 解析方式 | 示例 |
|:--|:--|:--|
| `power_level` | 调用力量体系的 `get_power_level()` | `characters.{id}.power_level > 500` |
| `goal.{id}.state` | 查询目标状态 | `goal.goal_keep_wall.state == "dominant"` |
| `need.{id}.value` | 查询需求值 | `need.need_fatigue.value < 35` |
| `memory.{id}.triggered` | 查询记忆是否已触发 | `memory.mem_partner_death.triggered == true` |
| `arc.current.*` | 查询当前卷状态 | `arc.current.phase == "climax"` |

**组合条件**：`Condition` 节点可以带 `children`。子条件在 `Sequence` 下为逻辑与，在 `Selector` 下为逻辑或。

保留字前缀由其他章节的组件提供：`power_level` 来自 3.5 的力量体系，`arc.current.*` 来自 8.3 的卷结构，`goal.*` 与 `need.*` 来自第四章与第五章，`memory.*` 来自第六章。

### 7.5 权重与随机

```
实际权重 = 基础权重 × 目标亲和 × 需求修正 × 重复衰减 × 随机扰动
```

| 因子 | 说明 | 范围 |
|:--|:--|:--|
| 基础权重 | 节点配置的 `weight` | 0.1 到 10 |
| 目标亲和 | 该动作对主导目标的贡献程度 | 0.3 到 2.0 |
| 需求修正 | 关联需求低于紧急阈值时的调整 | 0.5 到 1.5 |
| 重复衰减 | 同一动作近期出现的次数 | 0.3 到 1.0 |
| 随机扰动 | 可复现的伪随机因子 | 0.9 到 1.1 |
| 类别上限 | 移动与调查类别每章独立上限，超过后权重衰减 | 移动 2 次，调查 4 次 |
| 发布闸门 | 三个视角的最低分，达到后章节标记为可发布 | 市场 70，编辑 55，读者 55 |
| 场景线索 | 一个场景内调查动作达到 `clues_per_scene` 时贡献满额线索分，场景随即收束 | 每场景 2 条 |

权重只在 `WeightedRandom` 节点生效。`Selector` 与 `Sequence` 上的权重字段被忽略。最终权重需要归一化，形成可用的概率分布。

`WeightedRandom` 的选点由三层共同决定：上下文赌博机给出倍率，决策后端在候选里直接选择，两者都失败时回到纯权重。决策后端不修改权重，它在程序筛过的候选集合里选一个动作，程序保留校验与回退的权力。

```mermaid
flowchart LR
    C["候选动作<br/>已排除禁忌与硬上限"] --> P{"主后端"}
    P -->|"大模型"| L["大模型决策"]
    P -->|"System One"| S["决策模型"]
    L -->|"有效"| V["校验：必须是候选之一"]
    L -->|"失败或超出预算"| F{"备用后端"}
    S -->|"概率达到阈值"| V
    S -->|"失败或低置信"| F
    F -->|"System One"| S
    F -->|"大模型"| L
    F -->|"bandit"| W["权重与赌博机"]
    V --> A["执行动作"]
    W --> A
```

| 项目 | 说明 |
|:--|:--|
| 主后端 | `llm` 或 `jev`，`primary` 配置 |
| 备用后端 | `llm`、`jev` 或 `bandit`，`fallback` 配置 |
| 大模型预算 | 每章最多由大模型决定的次数，超出后交给备用后端 |
| 阈值 | System One 的选中概率达到阈值才采纳 |
| 校验 | 候选由程序构造；选中的动作必须是候选之一 |
| 日志 | 候选、主备选择、概率、延迟、是否一致、是否采用 |

### 7.6 时间推进

引擎以**刻**为单位推进模拟，一刻约等于游戏内一小时。

```mermaid
flowchart LR
    A["动作基础耗时"] --> B["距离系数"]
    B --> C["状态系数"]
    C --> D["难度系数"]
    D --> E["紧迫系数"]
    E --> F["实际耗时"]
    F --> G["累加为本段时长"]
    G --> H["本章时间跨度"]
```

```
实际耗时 = base_duration × 距离系数 × 状态系数 × 难度系数 × 紧迫系数
```

| 系数 | 来源 | 示例 |
|:--|:--|:--|
| 距离系数 | 目标位置与当前位置的距离 | 搜索区域是默认的两倍 → ×2.0 |
| 状态系数 | 角色受伤、中毒、疲劳或加速 | 中毒 → ×1.5；飞行 → ×0.5 |
| 难度系数 | 任务等级与角色等级之差 | 越级挑战 → ×2.0 |
| 紧迫系数 | 剧情紧急标志 | 匆忙完成 → ×0.5 |

`min_duration` 与 `max_duration` 限定实际耗时的上下界。本章时间跨度等于全部主角动作实际耗时之和。

### 7.7 决策层接口

```python
class DecisionLayer:
    def arbitrate_goals(self, character_id: str, blackboard: Blackboard) -> ArbitrationResult:
        """执行目标仲裁，返回主导目标与约束目标。"""

    def run_behavior_tree(
        self, tree_id: str, character_id: str, dominant_goal: Goal, constraints: list[Goal], blackboard: Blackboard
    ) -> list[ActionResult]:
        """
        按主导目标定位子树，在约束条件下产出动作序列。
        ActionResult:
            action_id, params, style_tags, character_id,
            base_duration, actual_duration, category
        """

    def decide_action(self, state: dict, options: dict[str, str], instructions: str) -> Decision | None:
        """
        决策后端：在候选动作里选择一个。
        mode 为 off 或 shadow 时返回 None；cascade 时返回通过校验的选择。
        """

    def check_phase_transition(self, blackboard: Blackboard) -> str | None:
        """检查叙事阶段是否需要转换。"""

    def adjust_weights(self, tree_id: str, adjustments: list[dict]) -> None:
        """按评估结果调整行为树权重。"""

    def get_chapter_intensity(self) -> float:
        """返回本章的目标强度值。"""

    def force_convergence(self, character_ids: list[str]) -> None:
        """触发强制汇合事件。"""
```

---

## 八、叙事结构

第四章到第七章处理一个角色在一段场景里做什么。本章处理一个角色跨章节的推进：整本书处于什么阶段，当前这一卷要完成什么，哪些线索要在哪一章回收，作者想借这本书问什么。

### 8.1 四层结构

| 层级 | 名称 | 跨度 | 控制什么 | 配置位置 |
|:--|:--|:--|:--|:--|
| **L1 全书** | 叙事阶段机 | 全篇 | 宏观阶段，决定哪些目标与动作可用 | `meta.json` |
| **L2 卷** | 卷（Arc） | 三到十五章 | 子目标、伏笔、汇合点 | `arcs.json` |
| **L3 章节** | 单章 | 一章 | 字数、强度、视角分配 | 编排层运行时 |
| **L4 场景** | 场景 | 一章内的一段 | 目标、阻碍、转折、出口 | 场景层 |

四层之间是单向影响。全书阶段机决定当前允许哪些卷，卷决定当前章节的强度目标，章节决定包含几个场景，场景决定行为树的边界。

```mermaid
flowchart TB
    L1["L1 全书阶段机<br/>铺垫 · 发展 · 冲突升级 · 高潮 · 结局"]
    L2["L2 卷<br/>子目标 · 伏笔 · 汇合点"]
    L3["L3 章节<br/>字数 · 强度 · 视角"]
    L4["L4 场景<br/>目标 · 阻碍 · 转折 · 出口"]
    R["行为树权重 · 描写密度"]

    L1 -->|"限制可选卷"| L2
    L2 -->|"提供强度目标"| L3
    L3 -->|"划分场景数量"| L4
    L4 -->|"限定时间、在场角色、可用动作"| R
```

### 8.2 全书阶段机

```mermaid
stateDiagram-v2
    state "铺垫期" as S1
    state "发展期" as S2
    state "冲突升级" as S3
    state "高潮期" as S4
    state "结局" as S5

    [*] --> S1
    S1 --> S2: 章节数达到阈值且主角成长达标
    S2 --> S3: 关键道具获取或反派关系值跌破阈值
    S3 --> S4: 章节数达到预设高潮位置或紧迫标志触发
    S4 --> S5: 核心冲突解决
    S5 --> [*]
```

转换条件写在 `meta.json` 的 `phase_transitions` 中，每条包含源阶段、目标阶段、条件与优先级。同一时刻有多条满足时，取优先级最高的一条。

```json
{
  "phase_transitions": [
    {
      "from": "setup",
      "to": "development",
      "condition": {
        "all": [
          { "path": "current_chapter", "op": ">=", "value": 3 },
          { "path": "characters.{protagonist}.power_level", "op": ">=", "value": 3 }
        ]
      },
      "priority": 10
    },
    {
      "from": "development",
      "to": "escalation",
      "condition": {
        "any": [
          { "path": "flags.has_truth_sword", "op": "==", "value": true },
          { "path": "characters.{protagonist}.relationships.反派.value", "op": "<", "value": -50 }
        ]
      },
      "priority": 10
    }
  ]
}
```

`all` 表示全部子句成立，`any` 表示任一子句成立。子句使用第七章的条件表达式语法。

阶段影响两处：

| 影响位置 | 方式 |
|:--|:--|
| 目标权重 | 阶段系数，高潮期强化冲突类目标，铺垫期强化探索类目标 |
| 行为树分支 | 条件节点查询 `narrative_phase`，例如铺垫期禁用战斗分支 |

### 8.3 卷

一个卷是一个自包含的故事子单元，跨度三到十五章。

```json
{
  "arcs": [
    {
      "id": "arc_seize_power",
      "name": "夺回兵权",
      "target_chapters": [5, 8],
      "phases": {
        "setup": [1, 2],
        "development": [3, 5],
        "climax": [6, 7],
        "resolution": [8]
      },
      "required_characters": ["凤长歌", "柳昭容"],
      "key_events": ["发现战马交易", "兵符争夺", "柳昭容败退"],
      "foreshadowing": {
        "plants": ["墨先生的中间人身份"],
        "reaps": []
      },
      "convergence": {
        "required": ["凤长歌", "顾清辞"],
        "by_chapter": 7,
        "mechanism": "natural"
      }
    }
  ]
}
```

| 字段 | 说明 |
|:--|:--|
| `target_chapters` | 期望完成的章节区间 |
| `phases` | 四个阶段各自覆盖的章节区间 |
| `required_characters` | 本卷必须出场的角色 |
| `key_events` | 本卷必须发生的关键事件 |
| `foreshadowing.plants` | 本卷种下的伏笔 |
| `foreshadowing.reaps` | 本卷回收的伏笔 |
| `convergence` | 强制汇合配置，见 8.5 |

**阶段到强度的映射**：

```
章节强度 = arc_phase_intensity × action_type_multiplier

arc_phase_intensity:      setup 0.3, development 0.5, climax 0.8, resolution 0.4
action_type_multiplier:   combat 1.3, dialogue 0.6, explore 0.7, cultivate 0.4
```

编排层在每章开头读取当前卷与阶段，把强度目标交给行为树的权重计算器。高潮阶段自动提升战斗与对峙类动作的权重。

**卷的推进**：当前卷的全部阶段走完且 `key_events` 全部发生后，编排层标记该卷完成，切换到 `arcs` 列表中的下一卷。`key_events` 未全部发生时，编排层提升对应事件的触发权重，并记录警告。

### 8.4 伏笔管理

行为树的动作节点可以标记为种伏笔，也可以在运行时由编排层登记。

```json
{
  "id": "fs_mr_mo_identity",
  "content": "墨先生是柳昭容的弟弟",
  "planted_chapter": 8,
  "planted_by": "discover_clue",
  "reap_in_arc": "arc_reveal_mr_mo",
  "deadline_chapter": 25,
  "candidate_actions": ["confront_lord_mo", "discover_hidden_letter"],
  "reap_policy": "layered",
  "layers": [
    { "revealed": "墨先生与柳家有往来", "at_chapter": 15 },
    { "revealed": "墨先生替柳昭容传递消息", "at_chapter": 20 },
    { "revealed": "墨先生是柳昭容的弟弟", "at_chapter": 23 }
  ],
  "misleading": false,
  "status": "pending"
}
```

| 字段 | 说明 |
|:--|:--|
| `reap_in_arc` | 期望回收的卷 |
| `deadline_chapter` | 最后回收期限 |
| `candidate_actions` | 候选回收动作 |
| `reap_policy` | `full`（一次回收）、`partial`（分次回收）、`layered`（分层揭示） |
| `layers` | 分层揭示的内容与章节 |
| `misleading` | 红鲱鱼标记，回收时指向错误结论 |
| `status` | `pending`、`partial`、`reaped`、`overdue`、`orphaned` |

**三种回收方式**：

| 方式 | 说明 | 适用 |
|:--|:--|:--|
| `full` | 一次揭示全部内容 | 单一信息 |
| `partial` | 分次揭示，每次揭示一部分 | 长跨度伏笔 |
| `layered` | 分层揭示，每一层改变读者对前文的解释 | 身份、立场、动机 |

`layered` 的每一层都产生一次重新解释。第一层让读者以为墨先生是敌人，第二层让读者以为他是中立者，第三层让读者明白他是亲属。

**误回收**：`misleading` 为 `true` 的伏笔在回收时指向错误结论，读者会以为答案已经揭晓。误回收之后，原伏笔仍然保持 `pending`，在后续章节被真正回收。

**自动回收检测**在每章编排前执行：

```
对每个 pending 或 partial 状态的伏笔：
  match_score = 0

  当前场景包含伏笔关联的角色          +30
  当前场景在伏笔关联的地点            +25
  当前动作类型匹配候选回收动作        +20
  卷阶段处于高潮或收尾                +15
  距离截止章少于三章                  +10

  match_score >= 50  → 提升候选回收动作的权重，倍数为 1 + match_score / 100
  match_score >= 75  → 把回收动作插入为本章的强制事件
```

分层伏笔的每一层单独计算 `match_score`，达到阈值就揭示该层。全部层揭示完毕后，状态转为 `reaped`。

**逾期处理**：距离截止章少于三章时，编排层强制插入回收事件。超过截止章后，伏笔状态转为 `overdue`，进入人工审核队列。

`reap_in_arc` 与自动检测同时存在时，`reap_in_arc` 提供期限，自动检测提供场景。

### 8.5 强制汇合

多个角色需要在特定章节相遇时，编排层介入世界层。

```mermaid
flowchart TD
    A["读取当前卷的 convergence 配置"] --> B{"距离截止章还有几章"}
    B -->|"三章以上"| C["提升相关角色的返回权重"]
    B -->|"两章"| D["提升权重并投放引导事件"]
    B -->|"一章"| E["投放强制事件，制造见面理由"]
    E --> F["角色行为树响应事件"]
    C --> G["持续监测位置"]
    D --> G
    F --> G
    G --> H{"是否汇合"}
    H -->|"是"| I["汇合完成"]
    H -->|"否"| E
```

| 剩余章节 | 处理 |
|:--|:--|
| 三章以上 | 提升相关角色「返回」分支的权重 |
| 两章 | 提升权重，并向世界层投放引导事件 |
| 一章 | 投放强制事件，例如紧急军报、故人到访 |

`mechanism` 为 `natural` 时，全部手段通过世界层的事件系统与行为树响应完成，角色自己走向汇合点。`mechanism` 为 `forced` 时，允许直接修改角色位置，用于处理异常情况。

### 8.6 作者意图

前面几节处理故事的结构。作者意图处理故事的意义：这本书想问什么，哪些意象反复出现，哪些价值在互相冲突。

```json
{
  "authorial_intent": {
    "theme": "一个人能否在不伤害他人的前提下追求真相",
    "value_opposition": [
      { "pole_a": "真相", "pole_b": "安宁" }
    ],
    "motifs": [
      { "id": "motif_door", "description": "角色在门口停下", "recurrence_interval": 6 },
      { "id": "motif_counting", "description": "角色用数数压制情绪", "recurrence_interval": 4 }
    ],
    "images": [
      { "id": "img_wrench", "object": "扳手", "meaning": "被夺走的正当防卫" }
    ]
  }
}
```

| 字段 | 说明 |
|:--|:--|
| `theme` | 一句话说明这本书要讨论的问题 |
| `value_opposition` | 两组互相冲突的价值 |
| `motifs` | 反复出现的动作、场景、关系模式，附复现间隔 |
| `images` | 反复出现的具体事物，承载主题 |

**主题与目标的区别**：目标是角色要的，主题是书要问的。林墨的目标是救人，这本书的主题是真相与安宁能否兼得。主题不驱动行为树，它为表达层提供筛选依据。

```mermaid
flowchart TD
    T["主题陈述"] --> M["母题"]
    T --> I["意象系统"]
    T --> V["价值对立"]

    M --> R["跨章复现"]
    I --> R
    V --> S["关键场景的价值冲突"]

    R --> C["章节正文"]
    S --> C
```

**母题复现**：编排器维护每个母题的计数。

```
母题间距 = 当前章 - 上次复现章
间距超过复现间隔 → 提升对应动作或场景的权重，倍数为 1 + (间距 - 间隔) / 间隔 × 0.5
```

**意象复现**：意象绑定到词库与模板。同一个意象在不同章节用不同措辞出现，读者会自己连起来。

**价值对立的呈现**：表达层在关键场景中让两种价值各说一句话。价值对立呈现冲突，不给出结论。

### 8.7 情绪曲线

情绪曲线控制章节基调与强度变化，与叙事阶段相互独立。

```json
{
  "emotion_curves": [
    {
      "id": "curve_arc_seize_power",
      "arc_id": "arc_seize_power",
      "points": [
        { "chapter": 5, "emotion": "压抑", "intensity": 0.4 },
        { "chapter": 6, "emotion": "紧张", "intensity": 0.7 },
        { "chapter": 7, "emotion": "爆发", "intensity": 0.9 },
        { "chapter": 8, "emotion": "空虚", "intensity": 0.5 }
      ]
    }
  ]
}
```

**情绪的三处作用**：

| 作用位置 | 方式 |
|:--|:--|
| 描写密度 | 强度越高，描写越少；`12.5` 的描写插入概率乘以情绪修正 |
| 句式选择 | 压抑用长句，爆发用短句；影响风格过滤器的句长上限 |
| 词库选择 | 情绪词域决定形容词与动词的来源 |

```
情绪修正 = 1 - (强度 - 0.5) × 0.6
强度 0.2 → 修正 1.18，描写更多
强度 0.9 → 修正 0.76，描写更少
```

**情绪与阶段的关系**：阶段决定允许哪些卷，情绪决定当前章节的基调。两者独立配置，同时作用于表达层。

**情绪的累积与释放**：连续多章维持高强度会产生疲劳感。编排器在连续三章强度超过 0.7 时，自动插入一章低强度章节。

### 8.8 时间跳跃

章节之间的时间可以不连续。跳跃用于跨越等待、旅程、恢复期与岁月。

```json
{
  "time_skips": [
    {
      "from_chapter": 12,
      "to_chapter": 13,
      "span": { "days": 90 },
      "render": "summary",
      "sync": ["needs", "relationships", "world_events"],
      "forbid_events": ["arc_seize_power"]
    }
  ]
}
```

| 字段 | 说明 |
|:--|:--|
| `span` | 跳跃的时长，单位为刻、日、月或年 |
| `render` | `omit`（不写）、`summary`（一句概述）、`montage`（蒙太奇） |
| `sync` | 跳跃期间需要推进的状态 |
| `forbid_events` | 跳跃期间不允许发生的事件 |

**三种呈现方式**：

| 方式 | 效果 | 适用 |
|:--|:--|:--|
| `omit` | 直接切到跳跃后的场景 | 无意义的等待 |
| `summary` | 一句概述，交代时间与关键变化 | 旅程、恢复期 |
| `montage` | 选取两到三个片段，中间压缩 | 岁月、成长 |

**状态同步**：跳跃期间，需求按时间衰减，关系按交互频率变化，世界层按日程推进。跳跃越长，同步的粒度越粗。

```
跳跃小于七日：逐刻推进
跳跃七日到一年：按日推进
跳跃超过一年：按月推进，只保留重要事件
```

**跳跃的限制**：`forbid_events` 中的事件不允许在跳跃期间发生。如果卷的关键事件落在跳跃区间内，编排器缩短跳跃或拆分跳跃。

**跳跃后的第一章**：编排器在第一章开头用一段概述交代跳跃期间发生的事，再进入正常场景。

### 8.9 叙事结构接口

```python
class NarrativeStructure:
    def get_phase(self) -> str:
        """返回全书当前阶段。"""

    def check_phase_transition(self, blackboard: Blackboard) -> str | None:
        """检查是否需要转换阶段，返回目标阶段。"""

    def get_current_arc(self) -> Arc | None:
        """返回当前卷。"""

    def get_arc_phase(self, arc_id: str) -> str:
        """返回指定卷的当前阶段。"""

    def get_chapter_intensity(self) -> float:
        """返回本章的目标强度。"""

    def get_pending_foreshadowing(self) -> list[dict]:
        """返回全部待回收的伏笔。"""

    def get_overdue_foreshadowing(self) -> list[dict]:
        """返回已逾期的伏笔。"""

    def plant_foreshadowing(self, entry: dict) -> str:
        """登记一条伏笔。"""

    def mark_reaped(self, foreshadowing_id: str, chapter: int) -> None:
        """标记伏笔已回收。"""

    def force_convergence(self, character_ids: list[str], chapter: int) -> None:
        """触发强制汇合。"""

    def get_authorial_intent(self) -> dict:
        """返回主题、价值对立、母题与意象系统。"""

    def get_motif_urgency(self, motif_id: str, chapter: int) -> float:
        """返回母题的复现紧迫度，用于提升权重。"""

    def get_emotion(self, chapter: int) -> dict:
        """返回当前章的情绪标签与强度。"""

    def get_emotion_modifier(self, chapter: int) -> float:
        """返回情绪对描写密度的修正系数。"""

    def plan_time_skip(self, from_chapter: int, to_chapter: int) -> dict | None:
        """返回两章之间的时间跳跃配置。"""

    def sync_after_skip(self, span: dict, blackboard: Blackboard) -> None:
        """按跳跃时长推进需求、关系与世界层。"""
```

---

## 九、场景层

第八章定义全书、卷、章、场景四层。场景是章内的单位：一组连续的动作，发生在同一地点、同一段时间内，达成一个明确的结果。

场景这一层把「动作序列」变成「有目标、有阻碍、有转折、有出口的叙事单位」。没有场景层，章节是动作序列的偶然组合；有了场景层，每个场景可以被单独设计与单独判定。

### 9.1 场景的结构

```json
{
  "scene": {
    "id": "scene_garage_confrontation",
    "goal": "确认老周女儿的下落",
    "obstacle": "现场有五个人，对方掌握着老周",
    "turn": "林墨没有用武力，用信息换到了主动",
    "exit": "林墨知道了女儿的位置，老周知道了林墨三天前就知道",
    "participants": ["lin_mo", "老周", "拿扳手的人"],
    "location": "老周修车铺",
    "tick_range": [0, 6],
    "tension_curve": [0.3, 0.6, 0.9, 0.5],
    "status": "completed"
  }
}
```

| 字段 | 说明 |
|:--|:--|
| `goal` | 这个场景要达成什么 |
| `obstacle` | 什么挡住了目标 |
| `turn` | 结果与预期哪里不同 |
| `exit` | 场景结束时世界变了什么 |
| `participants` | 参与的角色 |
| `location` | 发生地点 |
| `tick_range` | 场景覆盖的时间范围 |
| `tension_curve` | 场景内的张力变化 |
| `status` | `planned`、`running`、`completed`、`aborted` |

**场景目标与角色目标的关系**：场景目标是角色目标在当前地点、当前条件下的具体化。

```
角色目标：不会再让任何人因为我的判断失误而死
场景目标：在五个人的围攻下让老周活下来
```

场景目标带有地点、人数、时间约束，可以直接交给行为树作为求值边界。

### 9.2 场景的生成

```mermaid
flowchart TD
    A["章节开始"] --> B["读取主导目标"]
    B --> C["具体化为场景目标"]
    C --> D["从世界层读取在场角色"]
    D --> E["确定阻碍"]
    E --> F["行为树产出动作序列"]
    F --> G{"场景目标是否达成"}
    G -->|"否"| H["调整阻碍或引入新角色"]
    H --> F
    G -->|"是"| I["写入场景出口"]
    I --> J["更新黑板与关系"]
```

| 步骤 | 责任方 | 输出 |
|:--|:--|:--|
| 读取主导目标 | 目标系统 | 主导目标与约束目标 |
| 具体化 | 场景层 | 场景目标与阻碍 |
| 读取在场角色 | 世界层 | 参与者列表 |
| 产出动作 | 行为树 | 动作序列 |
| 判定 | 场景层 | 达成或未达成 |
| 写入出口 | 场景层 | 黑板变更与关系变化 |

### 9.3 场景的转折

转折是场景的核心。没有转折的场景只是过场。

| 转折类型 | 说明 | 例子 |
|:--|:--|:--|
| 手段失效 | 原本有效的手段不适用 | 拔枪但不敢开枪 |
| 信息反转 | 已知信息被推翻 | 解药是假的 |
| 立场变化 | 角色的立场改变 | 背叛事件 |
| 代价出现 | 达成目标要付出代价 | 救人但暴露自己 |
| 目标偏移 | 原始目标被替换 | 救人变成交易 |

转折由三处产生：

| 来源 | 说明 |
|:--|:--|
| 叙事陷阱 | 第十一章的反转事件、隐藏规则、背叛事件 |
| 行为树的失败分支 | 条件不满足时走另一条路径 |
| 世界层的突发事件 | 其他角色的动作、传闻、事件 |

**转折的强度**：`tension_curve` 记录场景内的张力变化，转折点是曲线的峰值。表达层在峰值处降低描写密度、加快句式。

### 9.4 场景与行为树

场景给行为树提供边界：时间范围、在场角色、可用动作。行为树在这个边界内产出动作。

```mermaid
flowchart LR
    G["场景目标与阻碍"] --> B["行为树"]
    B --> A["动作序列"]
    A --> C{"目标状态"}
    C -->|"达成"| E["写入出口"]
    C -->|"未达成"| R["调整阻碍或引入新角色"]
    R --> B
```

**场景对行为树的四个约束**：

| 约束 | 作用 |
|:--|:--|
| 时间范围 | 限制动作的实际耗时总和 |
| 在场角色 | 限制动作的目标 |
| 可用动作 | 由目标禁忌与场景类型共同决定 |
| 场景状态 | 场景开始后不允许重复已完成的动作 |
| 地点 | 动作把主角带到另一个地点时，当前场景立即收束，新场景从目的地开始 |

场景目标从角色目标的 `scene_goals` 轮换给出，写成可核对的证据动作，例如「核对值班表缺掉的那一天」，不使用「找到下一条线索」这类缺少判定标准的说法。`scene_goals_by_location` 按地点类型给出目标，修车铺核对工具架，码头核对浮标编号，避免在码头找抽屉。每个场景最多引入 `scene_settings.clues_per_scene` 条新物证，其余细节必须回扣已有证据；调查动作达到这个数量时，场景的线索分满额，场景随即收束。

### 9.5 场景与章节

一个章节包含一到三个场景。场景之间用转场连接。

| 场景数量 | 章节形态 | 适用 |
|:--|:--|:--|
| 一个 | 单场景章 | 对峙、决战、高潮 |
| 两个 | 双场景章 | 因果推进、前后对照 |
| 三个 | 多场景章 | 多视角、并行推进 |

场景边界是章节边界的候选位置。`14.2` 的自然断点判断以场景边界为优先。

**场景的转场**：场景切换时，表达层插入转场句，交代的要素包括地点变化、时间流逝、视角变化。转场句带出发地，写成「他离开青石镇，赶到断剑门时，早。」，把赶路写出来；转场模板按最近使用记录轮换，同一地点不会连续取到同一句。转场之后改用续接框，只写目标与阻碍，避免同一地点连续出现两个时间标记。同一地点在本章再次进入时，场景框改用 `revisit_frame_templates`，用光线、天气与物件位置交代时间已经过去，避免两版场景首尾拼接。

```
地点变化："三个小时后，青云镇。"
时间流逝："等他再站起来，天已经亮了。"
视角变化："***"
再次进入："夜，老周修车铺。距离上一次离开已经过了几个小时，林墨回来是为了核对值班表缺掉的那一天。"
```

### 9.6 章节大纲与节拍

章节开始前，大纲规划器把一章拆成三到五个节拍。每个节拍包含目标、决策、代价、证据变化与主推动作。场景规划器读取当前节拍的目标；行为树对主推动作加权。场景收束时，节拍标记完成；若场景既没有使用主推动作，也没有移动、改变道具或持续五个动作以上，节拍标记为停滞。节拍用尽后，规划器按剩余场景目标扩展新节拍。

```mermaid
flowchart LR
    A["主导目标"] --> B["章节大纲"]
    B --> C["节拍一"]
    B --> D["节拍二"]
    B --> E["节拍三"]
    C --> F["场景规划"]
    D --> F
    E --> F
```

### 9.7 状态层

状态层由三份账本组成。

| 账本 | 记录 | 写入 | 读取 |
|:--|:--|:--|:--|
| 道具账本 | 持有人、所在地、最后场景 | 动作效果、场景正文里的交接动词 | 场景简报、渲染后校验 |
| 姓名登记 | 正名、别名、禁用近形字 | 角色配置 | 渲染后姓名校验与替换 |
| 场景时钟 | 日、时辰、时段 | 世界时间 | 场景标记、渲染后时间词校验 |

道具账本与姓名登记解决跨场景的连续性：药方不会在交给别人之后又回到主角怀里，主角名字不会写成同音字。场景时钟解决时间与正文冲突：正文不自行写天色，时间由场景标记承担。

### 9.8 场景接口

```python
class SceneLayer:
    def plan_scene(self, chapter: int, dominant_goal: Goal, blackboard: Blackboard) -> Scene:
        """根据主导目标规划场景，返回目标、阻碍、参与者与时间范围。"""

    def check_completion(self, scene: Scene, actions: list[ActionResult]) -> bool:
        """判定场景目标是否达成。"""

    def pick_turn(self, scene: Scene, blackboard: Blackboard) -> dict | None:
        """为场景选择转折，来源包括叙事陷阱、行为树失败分支与世界层事件。"""

    def write_exit(self, scene: Scene, blackboard: Blackboard) -> None:
        """把场景出口写入黑板，更新关系、物品、位置与记忆。"""

    def abort_scene(self, scene: Scene, reason: str) -> None:
        """中止场景，记录原因并回滚未生效的变更。"""

    def next_scene(self, chapter: int) -> Scene | None:
        """返回同一章节内的下一个场景，用于多场景章。"""
```

---

## 十、世界层

第四章到第七章描述单个角色如何行动。本章描述多个角色同时存在时，他们如何相互影响。

单个角色内部已经具备目标、需求、记忆与行为树。角色之间还需要基础设施：地图提供移动的可能，时间提供同步的刻度，事件总线提供感知的通道，日程提供日常的轨迹，传闻提供信息的流动，阵营提供群体的归属，信念提供认知的边界，资源提供生存的约束，经济提供交换的尺度，意图提供判断的依据，学习提供判断的修正，调度器提供行动的时刻，结算器提供冲突的裁决。

```mermaid
flowchart TB
    MAP["世界地图"] --> T["时间系统"]
    T --> EV["事件总线"]
    EV --> SC["日程系统"]
    EV --> RU["传闻传播"]
    EV --> ECO["经济"]
    SC --> RU
    EV --> REL["关系动态"]
    RU --> REL
    REL --> FAC["阵营"]
    EV --> BEL["信念"]
    EV --> RES["资源"]
    ECO --> RES
    EV --> INT["意图"]
    EV --> LEARN["意图学习"]
    LEARN --> INT
    SCH["调度器"] --> PLAN["计划"]
    PLAN --> RS["回合结算"]
    BEL --> PLAN
    FAC --> PLAN
    INT --> PLAN
    RES --> PLAN
    RS --> LAY["非玩家角色分层"]
    REL --> LAY
```

### 10.1 世界地图

```json
{
  "world_map": {
    "locations": {
      "噬魂谷": {
        "type": "wilderness",
        "connections": { "天机峰": 4, "青云镇": 6 }
      },
      "天机峰": {
        "type": "sect",
        "connections": { "噬魂谷": 4, "青云镇": 2 }
      },
      "青云镇": {
        "type": "town",
        "connections": { "噬魂谷": 6, "天机峰": 2, "黑风寨": 8 }
      }
    }
  }
}
```

| 字段 | 说明 |
|:--|:--|
| `type` | 地点类型，影响传闻扩散概率 |
| `connections` | 相邻地点与移动耗时，单位为刻 |

**位置表示**：角色的位置有两种形态。

```
静态：{"location": "青云镇"}
移动中：{"location": "青云镇", "moving_to": "天机峰", "remaining_ticks": 2}
```

移动中的角色每刻减少 `remaining_ticks`，归零后位置更新为目标地点。

**地图的四种用途**：

| 用途 | 说明 |
|:--|:--|
| 移动 | 计算实际耗时，见 7.6 的距离系数 |
| 相遇 | 同一地点的角色互相可见 |
| 感知 | 相邻地点的角色可以感知到事件，延迟一刻 |
| 传闻 | 地点类型决定扩散概率 |

### 10.2 时间系统

时间与各层的关系如下。

| 单位 | 换算 |
|:--|:--|
| 刻 | 游戏内一小时 |
| 时段 | 两个刻，对应一个时辰 |
| 日 | 十二个时段 |
| 章 | 由主角动作的实际耗时累加得出 |

```
本章时间跨度 = 全部主角动作的实际耗时之和
sim_tick += 本章时间跨度
游戏内时间按 sim_tick 重新计算
```

```mermaid
flowchart LR
    A["主角动作序列"] --> B["累加实际耗时"]
    B --> C["本章时间跨度"]
    C --> D["推进 sim_tick"]
    D --> E["世界层同步推进"]
    D --> F["更新游戏内时间"]
```

世界层在相同的时间范围内推进行为树。主角行动八刻，其他角色也推进八刻。

### 10.3 事件总线

```json
{
  "event_id": "ev_0042",
  "type": "action_visible",
  "source": "噬魂兽",
  "location": "噬魂谷",
  "tick": 81,
  "content": "噬魂兽袭击主角",
  "visibility": "public",
  "perception": {
    "intensity": 0.8,
    "modality": "sound",
    "certainty": "clear"
  }
}
```

| 事件类型 | 说明 | 示例 |
|:--|:--|:--|
| `action_visible` | 可见动作 | 战斗、施法、呼喊 |
| `state_change` | 可观察的状态变化 | 受伤、进阶、获得物品 |
| `rumor` | 通过对话传播的信息 | 传闻条目 |
| `death` | 角色死亡 | 见 10.9 |

**传播规则**：

| 距离 | 延迟 | 表现 |
|:--|:--|:--|
| 同地点 | 即刻 | 同刻内处理 |
| 相邻地点 | 一刻 | 表现为「远处传来打斗声」 |
| 两跳以上 | 不直接感知 | 通过传闻传播 |

**感知强度**：感知有强度，强弱决定触发方式。

| 强度 | 说明 | 表现 |
|:--|:--|:--|
| 1.0 | 清晰 | 看得见、听得清，知道发生了什么 |
| 0.6 | 模糊 | 听到声音但不知道是什么 |
| 0.3 | 微弱 | 感觉到异常，说不清 |
| 0.1 | 无意识 | 不影响行为，只作为氛围 |

强度由三处共同决定：

```
感知强度 = 距离系数 × 遮挡系数 × 状态系数
```

| 系数 | 取值 |
|:--|:--|
| 距离系数 | 同地点 1.0，相邻 0.6，两跳 0.3 |
| 遮挡系数 | 无遮挡 1.0，有墙 0.5，关窗 0.2 |
| 状态系数 | 清醒 1.0，受伤 0.7，睡眠 0.1 |

强度影响两处：

| 强度 | 处理 |
|:--|:--|
| 大于等于 0.6 | 写入记忆，重要度为事件基础值乘以强度 |
| 0.3 到 0.6 | 写入记忆，内容标记为「不清楚」，可作为对话素材 |
| 0.2 到 0.3 | 只作为氛围描写，不写入记忆 |
| 小于 0.2 | 忽略 |

**订阅**：角色通过行为树的条件节点查询自己是否感知到某类事件。

```
event.type == "action_visible" and event.perception.intensity >= 0.6
```

**事件与记忆的衔接**：角色感知到事件后，事件内容写入该角色的情景记忆，重要度为事件基础重要度乘以感知强度。模糊感知写入的记忆带有「不确定」标记，角色在引用时会加上「好像」「似乎」。

### 10.4 日程系统

```json
{
  "npc_schedules": {
    "师尊": {
      "daily": [
        { "tick_range": [5, 7], "location": "天机峰·后山", "action": "cultivate" },
        { "tick_range": [7, 9], "location": "天机峰·大殿", "action": "teach_disciple" },
        { "tick_range": [9, 11], "location": "天机峰·书房", "action": "read" },
        { "tick_range": [11, 13], "location": "天机峰·山门", "action": "patrol" },
        { "tick_range": [13, 5], "location": "天机峰·后山", "action": "rest" }
      ],
      "overrides": [
        { "condition": "characters.主角.hp < 30", "action": "rush_to_aid" },
        { "condition": "locations.天机峰.under_attack == true", "action": "defend_sect" }
      ]
    }
  }
}
```

`tick_range` 支持跨日，例如 `[13, 5]` 表示从十三刻到次日五刻。

**日程与行为树的关系**：日程是默认计划，行为树是决策覆盖。每刻先检查行为树的紧急分支，命中则覆盖日程；未命中则执行日程中的动作。

```mermaid
flowchart TD
    T["当前刻"] --> E{"行为树紧急分支是否命中"}
    E -->|"是"| A["执行行为树动作"]
    E -->|"否"| O{"override 条件是否满足"}
    O -->|"是"| V["执行 override 动作"]
    O -->|"否"| S["执行日程动作"]
```

### 10.5 传闻传播

```json
{
  "rumor_id": "r_0042",
  "content": "噬魂谷发生了激烈战斗",
  "origin": { "location": "噬魂谷", "tick": 81 },
  "path": ["噬魂谷", "青云镇", "天机峰"],
  "current_reach": ["青云镇", "天机峰"],
  "spread_radius": 2,
  "reliability": 0.9,
  "carriers": ["药铺掌柜", "酒馆老板"],
  "mutations": []
}
```

**两个传播渠道**：

| 渠道 | 触发时机 | 说明 |
|:--|:--|:--|
| 地点扩散 | 每刻一次 | 从已到达地点向相邻地点扩散 |
| 非玩家角色携带 | 非玩家角色移动时 | 携带者到达新地点后立即传播 |

地点扩散概率由地点类型决定：

| 地点类型 | 每刻扩散概率 |
|:--|:--|
| 酒馆、客栈 | 0.8 |
| 市集、广场 | 0.6 |
| 宗门、道场 | 0.4 |
| 荒野、山林 | 0.05 |

非玩家角色携带是跨跳传播的主要方式。一个角色移动三个地点，传闻跨越三跳，比地点逐跳扩散快得多。

**可信度衰减**：

```
每跳可信度：1.0 → 0.9 → 0.8 → 0.6 → 0.4 → 0.2

可信度低于 0.5：记忆标记为「不太可信」
可信度低于 0.3：传播时加上「听说」「好像」「据传」前缀
可信度低于 0.1：不再被主动传播
```

**变异**：

```
变异概率 = 基础变异率 × (1 - 当前可信度) × 跳数系数
```

| 变异类型 | 示例 |
|:--|:--|
| 夸张 | 打斗声 → 大战 → 血战 |
| 模糊 | 黑风寨被袭 → 黑风寨出事了 |
| 嫁接 | 主角在噬魂谷战斗、主角中毒 → 主角中毒了还在战斗 |
| 反转 | 铁匠帮了主角 → 主角抢了铁匠的东西 |

变异后的传闻作为新条目继续传播，原条目不受影响。同一事件可能在世界中并行存在多个版本。

**叙事价值**：同一事件产生真相、夸张版与反转版三个版本。主角知道第一个，师尊听到第二个，黑风寨根据第三个发动进攻。信息差产生戏剧冲突。

### 10.6 非玩家角色分层

| 层级 | 名称 | 叙事角色 | 模拟深度 | 典型例子 |
|:--|:--|:--|:--|:--|
| **T0** | 布景 | 填充真实感，无剧情作用 | 名字、位置、一句描述 | 茶摊伙计、城门守卫、路人 |
| **T1** | 反应式 | 出现一两章，基础交互 | 响应表 | 药铺掌柜、信使、被抢劫的商人 |
| **T2** | 有日程 | 反复出现，推动局部剧情 | 日程、简化行为树、有限记忆 | 铁匠、酒馆老板、情报贩子 |
| **T3** | 完整 | 核心配角，推动主线 | 全套四支柱 | 师尊、反派、关键盟友 |

| 层级 | 行为树 | 日程 | 需求 | 性格 | 记忆 | 每刻运行 |
|:--|:--|:--|:--|:--|:--|:--|
| T0 | 无 | 出勤时段 | 无 | 无 | 无 | 否 |
| T1 | 无 | 出勤时段 | 无 | 无 | 无 | 否 |
| T2 | 简化 | 完整 | 无 | 仅交互权重 | 仅主角交互 | 是 |
| T3 | 完整 | 完整 | 有 | 完整 | 完整 | 是 |

**T0 布景**：

```json
{
  "id": "teahouse_waiter",
  "name": "茶摊伙计",
  "tier": 0,
  "location": "青云镇·茶摊",
  "description": "一个瘦削的年轻人，肩上搭着一条发黄的毛巾。",
  "one_liners": ["客官请坐！", "来壶龙井？", "今儿生意不错——"],
  "active_hours": [6, 20]
}
```

T0 不参与世界层模拟，只在主角到达该地点时被编排器引用一句描述或环境对话，或由其他角色转述。

**T1 反应式**：

```json
{
  "id": "pharmacist",
  "name": "药铺掌柜",
  "tier": 1,
  "location": "青云镇·药铺",
  "active_hours": [5, 19],
  "responses": {
    "greet": ["客官抓药？", "哪里不舒服？"],
    "ask_about": {
      "黑风寨": ["最近买金疮药的人不少。听说那边不太平。"],
      "default": ["老汉只管卖药，江湖上的事不打听。"]
    }
  }
}
```

T1 的响应内容可以被世界事件更新。黑风寨确实出事后，`ask_about` 的回复被替换为更具体的内容。

**分层的意义**：一个镇子五十个 非玩家角色，只有四到八个需要每刻模拟。其余的成本接近于零，叙事效果靠 T0 与 T1 的环境对话、T2 与 T3 的深度交互共同营造。

**层级升降**：层级在配置时确定，也允许在运行时变化。

```json
{
  "tier_rules": {
    "promote": [
      { "condition": "characters.{id}.memory.importance_max >= 70", "to": 2 },
      { "condition": "event.involves_protagonist == true", "to": 2 },
      { "condition": "characters.{id}.relationships.{protagonist}.value >= 80", "to": 3 }
    ],
    "demote": [
      { "condition": "chapters_since_last_appearance >= 20", "to": 1 },
      { "condition": "chapters_since_last_appearance >= 40", "to": 0 }
    ],
    "cooldown_chapters": 5
  }
}
```

| 规则 | 说明 |
|:--|:--|
| `promote` | 升级条件，按列表顺序判定，命中即升级 |
| `demote` | 回退条件，按列表顺序判定 |
| `cooldown_chapters` | 两次升降之间的最小间隔 |

升级路径：

```
T0 到 T1：角色被主角注意到，或被其他角色频繁提及
T1 到 T2：角色与主角产生实质交互，或掌握关键信息
T2 到 T3：角色成为主线的一部分
```

回退路径：

```
T3 到 T2：主线事件结束，角色退出当前卷
T2 到 T1：角色长期未出场
T1 到 T0：角色长期未出场
```

**升降的限制**：一次升级最多跨一级，T0 不能直接变成 T3。升降记录写入角色记忆，角色会记得「我曾经被主角注意过」。

**升级的处理**：升级时，引擎按目标层级补齐缺失的组件。

| 目标层级 | 补齐内容 |
|:--|:--|
| T1 | 生成响应表 |
| T2 | 生成简化行为树与日程 |
| T3 | 生成完整行为树、需求、性格、记忆 |

响应表与日程由配置生成器产出骨架，写入前经过人工审核。

### 10.7 关系动态

```
交互事件 → 写入记忆 → 更新关系值 → 影响后续交互
```

| 环节 | 机制 |
|:--|:--|
| 交互事件 | 动作的 `completion_effects` 中包含 `change_relationship` |
| 写入记忆 | 同一动作写入一条情景记忆，记录交互内容 |
| 更新关系值 | 关系值范围负一百到一百 |
| 影响行为 | 关系值作为行为树条件与权重修正 |

关系值影响三处：

| 关系值 | 影响 |
|:--|:--|
| 大于 80 | 解锁「主动帮忙」分支 |
| 小于负三十 | 解锁「拒绝交易」「散布传闻」分支 |
| 小于负八十 | 解锁「主动陷害」分支 |

关系值与记忆同时存在。关系值给出方向，记忆给出理由。角色会记得「铁匠在我困难时帮了我」，而不只是「好感六十五」。

### 10.8 物品冲突

两个角色同时想拿同一件物品时，按层级决定优先级。

| 优先级 | 角色 |
|:--|:--|
| 1 | 主角 |
| 2 | T3 |
| 3 | T2 |
| 4 | T1 |

同级冲突按顺序处理：

1. 按刻的先后，先到先得
2. 冲突升级为争夺事件，双方行为树响应
3. 编排器标记该事件，插入主角视角或作为背景叙事

T0 不参与物品争夺。

### 10.9 角色死亡

```mermaid
flowchart TD
    D["角色死亡"] --> B["行为树停止执行"]
    D --> M["记忆保留"]
    D --> I["物品分配"]
    D --> E["死亡作为最高优先级传闻传播"]

    M --> R["其他角色可以引用回忆"]
    I --> P["按 inheritance 规则分配，或留在地点可被拾取"]
    E --> S["传播速度加倍，变异率降低"]
```

| 处理项 | 规则 |
|:--|:--|
| 行为树 | 停止执行 |
| 记忆 | 保留，其他角色可以引用 |
| 物品 | 按 `characters.json` 的 `inheritance` 规则分配 |
| 传闻 | 死亡作为最高优先级传闻，传播速度加倍 |
| 叙事 | 已死亡角色可以作为回忆中的形象出现在闪回段落 |

世界观扩展：修仙世界可以把死亡角色转为魂魄状态，替换为新的行为树；科幻世界可以上传意识。这些由配置决定，引擎不硬编码。

校验器增强：输出前检查本章是否把已死亡角色作为在场参与者。作为在场参与者时报错并阻止输出，作为回忆或引用时正常渲染。

### 10.10 远距离降频

| 距离 | 频率 | 处理方式 |
|:--|:--|:--|
| 零跳，同地点 | 每刻 | 全模拟 |
| 一跳，相邻 | 每刻 | 全模拟 |
| 两到三跳 | 每三刻 | 批量处理积压时刻，只检测高优先级事件 |
| 三跳以上 | 每六刻 | 仅推进日程与传闻携带，不检测事件 |

降频的处理方式是「每个周期处理积压的若干刻，按日程执行，过滤低优先级事件」，跳过的时刻会被补上。

主角进入某角色的一跳范围时，该角色立即恢复每刻频率。积压的低优先级事件以摘要形式插入叙事。

T0 与 T1 不受此影响，它们本来就不参与每刻模拟。

**规模预估**：

| 角色数量 | 每刻计算量 | 每章开销 | 适用场景 |
|:--|:--|:--|:--|
| 5 到 10 | 毫秒级 | 小于 0.05 秒 | 单主角加少量 非玩家角色 |
| 20 到 50 | 毫秒级 | 小于 0.3 秒 | 多主角加完整村镇 |
| 100 以上 | 可能达到 1 到 2 秒 | 1 到 2 秒 | 需要配合降频与传闻批量处理 |

二十到五十个角色（含二到五个主角）足以支撑一个有生机的小世界。

### 10.11 世界层与主角章节的衔接

```mermaid
flowchart TD
    A["主角行为树产出动作序列"] --> B["累加实际耗时，得到本章时间跨度"]
    B --> C["世界层在相同范围内推进"]
    C --> D["其他主角各自行动"]
    C --> E["非玩家角色按日程与行为树行动"]
    C --> F["事件与传闻扩散"]
    D --> G["编排器按视角规则组装"]
    E --> G
    F --> G
    G --> H["主角在场的事件直接描写"]
    G --> I["主角通过传闻知道的事件，作为对话引用"]
    G --> J["传闻的多版本制造信息差"]
```

三层过滤决定哪些世界层内容进入正文：

| 层级 | 判定 | 处理 |
|:--|:--|:--|
| 主角在场 | 地点相同 | 直接描写 |
| 主角不在场，通过传闻知道 | 传闻到达主角 | 作为对话或内心独白引用 |
| 主角不知道 | 无 | 只作为背景，或通过其他角色的视角段落呈现 |

### 10.12 传闻的叙事呈现

传闻到达主角之后，需要决定它以什么形式进入正文。呈现方式由三个因素决定：主角是否在场、可信度、传播路径长度。

| 情形 | 呈现方式 | 模板类别 |
|:--|:--|:--|
| 主角亲眼所见 | 直接描写 | `action` |
| 主角从一手来源听到 | 对话引用，保留说话人 | `dialogue` |
| 主角从多手传闻听到 | 对话引用，加「听说」前缀 | `dialogue` |
| 主角自己推断 | 内心独白 | `description` |
| 主角不在场，读者需要知道 | 切换视角段落 | `transition` |

**版本选择**：同一事件可能同时存在多个版本。编排器按以下顺序选择。

1. 主角已经知道的版本优先，避免角色突然知道超出记忆范围的内容
2. 可信度最高的版本优先
3. 与当前主导目标最相关的版本优先

未被选中的版本留在世界层，可能在后续章节被其他角色引用。

**信息差处理**：读者可以看到主角看不到的版本，主角的视角段落只呈现他知道的内容。

```
世界层同时存在三个版本
  真相版，可信度 0.95
  夸张版，可信度 0.60
  反转版，可信度 0.40

主角视角段落：只呈现真相版
其他角色视角段落：呈现各自听到的版本
读者：同时看到三个版本
```

**传闻驱动的对话**：非玩家角色引用传闻与主角对话时，对话管理器把传闻内容作为台词素材，并按可信度决定是否加前缀。

```
可信度 0.8：铁匠说："噬魂谷那边打起来了。"
可信度 0.5：铁匠说："听说噬魂谷那边打起来了。"
可信度 0.2：铁匠说："好像……噬魂谷那边出了什么事，具体不知道。"
```

**传闻与伏笔的配合**：一条传闻可以在多个章节反复出现，每次被不同角色引用，逐步拼出完整图景。

### 10.13 非玩家角色模拟循环

主角每次行动推进世界时间，`WorldSimulation.tick` 在同一时间范围内结算所有角色。

```mermaid
flowchart TD
    A["主角动作推进时间"] --> B["世界层：时间 · 地图 · 日程 · 传闻"]
    B --> R["资源按刻衰减，临界发出告警"]
    B --> C["调度器收集 T1 以上角色"]
    C --> D{"频率到点"}
    D -->|"否"| C
    D -->|"是"| E["激活目标与仲裁"]
    E --> F["行为树选动作"]
    F --> G["执行器：效果 · 记忆 · 关系"]
    G --> H["广播世界事件"]
    G --> I["同地点 非玩家角色交换已知事件"]
    H --> J["主角 known.events"]
    H --> K["写入信念与意图"]
    J --> L["场景简报的世界动态"]
```

| 环节 | 规则 |
|:--|:--|
| 参与角色 | T1 以上、存活、排除当前视角角色 |
| 多视角调度 | 可切换视角按优先级与本章已用次数选择；当前视角角色从 非玩家角色模拟中排除，避免同一角色被控制两次 |
| 结算频率 | 由确定性调度器按与主角的距离分配：同地每刻、相邻三刻、更远六刻 |
| 行动顺序 | 调度器按角色层级与视角权重排序，同优先级按种子打乱，同一输入产生同一顺序 |
| 资源 | 按刻施加衰减，跌破临界值时发出告警，告警由编排层转成目标紧迫度、需求变化与事件 |
| 目标 | 每个角色用自己的目标激活与仲裁，没有目标时使用默认动作池 |
| 计划 | 按目标生成三到四步计划，例如查探、赶路、对峙；计划按顺序执行，完成后重新规划 |
| 计划记忆 | 记录计划结果，按历史成功率选择下一步动作；类别由 `world.goal_categories` 配置驱动，全局与类型包按编号合并，可显式指定或按关键词推断，同类别其他目标贡献半权重 |
| 对白 | 两个 非玩家角色在场交谈时单独渲染一到三句，写入 `npc_dialogues`，主角在场时作为旁听进入场景简报；对白使用独立预算，调参日志统计调用、失败与模板回退 |
| 感知 | 视觉、听觉、嗅觉按距离、时段与介质透过率过滤事件；角色可覆盖三档范围与气味类型，地点可声明闭塞与逐通道介质；气味由基础集合与 `custom_scent_types` 注册，动作可声明 `scent` 与 `loudness`，配置校验拒绝未声明类型 |
| 行为树 | 有绑定时用自己的树，没有绑定时使用无目标动作组成的默认树 |
| 执行 | 不渲染正文、不推进时间，只应用效果、写记忆、更新关系、广播事件 |
| 反应 | 读取自己的已知事件，被攻击或目睹死亡时调整关系并提升目标紧迫度 |
| 意图 | 从动作类别、标签与目标推断意图，累积证据；首次出现的敌意意图降低关系并提升紧迫度 |
| 台词 | 按关系强度给出称呼、语气、话题与回避项，写入场景简报 |
| 关系 | 对抗类动作降低双方关系，交谈类提高；关系反过来影响对抗、交谈与外交的权重 |
| 事件 | 写入 `world_events`，并按距离投递到角色的 `known.events` |
| 叙事筛选 | 场景简报只读取主角 `known.events` 里本章开始之后的事件，主角不在场的非玩家角色行动不会直接写成场景 |
| 信念 | 观察事件写入信念，记录地点与生死；计划按信念前往目标位置，误判由此产生 |
| 阵营 | 成员归属与阵营关系参与关系修正与对白语气；攻击本阵营成员降低攻击者的个人声望 |
| 交流 | 同地点 非玩家角色按概率交换最近一次已知事件，关系加一 |

主角的行动仍然主导章节结构；非玩家角色模拟负责让世界在主角看不到的地方继续运行，并通过事件与关系反过来影响主角下一场遇到的人。

### 10.14 世界层接口

```python
class WorldLayer:
    def tick(self, ticks: int, blackboard: Blackboard) -> list[WorldEvent]:
        """推进世界层若干刻，返回本段产生的事件。"""

    def broadcast(self, event: WorldEvent) -> None:
        """向世界层投放一个事件，按距离与传播规则分发。"""

    def move(self, character_id: str, target_location: str) -> int:
        """开始移动，返回预计耗时。"""

    def get_present_characters(self, location: str) -> list[str]:
        """返回某地点的全部角色。"""

    def schedule_action(self, character_id: str, tick: int) -> ActionResult | None:
        """按日程计算某角色在指定刻的动作。"""

    def spread_rumors(self, tick: int) -> None:
        """推进传闻的地点扩散与非玩家角色携带。"""

    def resolve_item_conflict(self, item_id: str, claimants: list[str]) -> str:
        """解决物品争夺，返回获得物品的角色。"""

    def handle_death(self, character_id: str, blackboard: Blackboard) -> None:
        """执行角色死亡后的全部处理。"""

    def get_simulation_frequency(self, character_id: str) -> int:
        """返回某角色的模拟频率，单位为每几刻一次。"""

    def adjust_resource(self, character_id: str, resource_id: str, delta: float) -> float:
        """调整某角色的资源存量，返回截断后的值。"""
```

### 10.15 阵营层

单个角色之间的关系是有向边。阵营把角色组织成群体，让角色在群体层面相互对待。

```mermaid
flowchart LR
    A["角色"] -->|"成员"| F["阵营"]
    F -->|"阵营关系"| G["阵营"]
    F -->|"领地"| L["地点"]
    F -->|"个人声望"| A
```

配置示例：

```json
{
  "factions": [
    {
      "id": "dock_union",
      "name": "码头帮",
      "kind": "gang",
      "territory": ["第三码头", "码头仓库"],
      "stance": { "syndicate": -70 },
      "goals": ["控制码头货运"]
    }
  ]
}
```

| 字段 | 说明 |
|:--|:--|
| `kind` | 阵营种类：`faction`、`gang`、`family`、`sect`、`nation`、`organization`、`school` |
| `territory` | 阵营控制的地点 |
| `stance` | 对阵营编号的关系值，负一百到一百 |
| `goals` | 阵营目标，供计划与叙事引用 |

| 机制 | 说明 |
|:--|:--|
| 成员归属 | 角色 `faction` 字段声明，运行时可用 `current.faction` 覆盖 |
| 阵营关系 | 单向声明，反向自动取相反数 |
| 个人声望 | 角色在某阵营里的名望，独立于双边关系 |
| 态度合成 | 对白与反应把双边关系与阵营关系相加 |
| 领地 | 阵营占据的地点，可用于旅行目标与传闻扩散 |

角色受到本阵营成员攻击时，攻击者在本阵营里的声望下降。声望变化写入黑板，读取时按负一百到一百截断。

### 10.16 信念与认知

角色不直接读取世界的真实状态，而是持有关于世界的信念。信念带有置信度、来源与有效期。

```mermaid
flowchart LR
    E["观察到的事件"] --> B["写入信念"]
    B --> Q["查询信念"]
    Q --> P["生成计划"]
    R["传闻与转述"] --> B
    T["时间推进"] --> X["过期失效"]
```

| 字段 | 说明 |
|:--|:--|
| `subject` | 信念对象，例如 `location:heijiake` 或 `dead:heijiake` |
| `value` | 信念内容 |
| `confidence` | 置信度，零到一 |
| `source` | 来源角色 |
| `tick` | 写入时刻 |
| `expires_tick` | 失效时刻，为空表示不过期 |
| `contested` | 是否出现过冲突的说法 |

修订规则：同一对象的新信念与旧信念一致时提高置信度；新信念置信度更高时替换旧值并标记冲突；新信念置信度更低时保留旧值，降低旧值置信度并标记冲突。

计划使用信念而不是真实位置。角色追捕目标时，前往它相信目标所在的地方；错失与误判由此产生。

### 10.17 感知通道

感知按三条通道过滤事件。每条通道有两道门：距离与介质透过率。

| 通道 | 距离 | 介质 |
|:--|:--|:--|
| 视觉 | 不超过视觉范围 | 途经地点的视觉透过率累乘 |
| 听觉 | 不超过听觉范围乘以事件响度 | 途经地点的声音透过率累乘 |
| 嗅觉 | 不超过嗅觉范围 | 途经地点的气味透过率累乘 |

介质透过率由地点声明，范围零到一。`sealed` 是一种便捷写法，它把视觉与气味设为零，声音降为四分之一。`world_map.locations[].media` 可以逐通道覆盖。

```json
{
  "world_map": {
    "locations": {
      "雾巷": { "type": "street", "media": { "sight": 0.3, "sound": 0.8 } },
      "密室": { "type": "room", "sealed": true }
    }
  }
}
```

信号强度按最短路径累乘。信号低于 `perception.medium_thresholds` 时，通道判定为不可达。

| 参数 | 默认值 | 说明 |
|:--|:--|:--|
| `medium_thresholds.sight` | 0.2 | 视觉可达的最小信号强度 |
| `medium_thresholds.sound` | 0.05 | 听觉可达的最小信号强度 |
| `medium_thresholds.scent` | 0.01 | 嗅觉可达的最小信号强度 |

视觉另走可见关系。`world_map.locations[].views` 声明一个地点能直接看见哪些地点，未声明时等于相邻地点；`world.sight_hops` 限制视线穿过的跳数。门窗、走廊与遮挡都通过可见关系表达。

```json
{
  "world_map": {
    "locations": {
      "前厅": {
        "connections": { "后堂": 2, "庭院": 2 },
        "views": ["庭院"]
      }
    }
  }
}
```

夜间修正按 `perception.night_penalty` 降低视觉与听觉范围；状态修正按 `perception.status_penalties` 降低范围。

### 10.18 资源层

资源是角色持有的通用存量。引擎不认识「食物」「货币」「燃料」，它只认识编号、上下限、衰减与临界告警。类型包决定世界里存在哪些资源。

```json
{
  "resources": [
    {
      "id": "oxygen",
      "label": "氧气",
      "initial": 100,
      "minimum": 0,
      "maximum": 120,
      "decay_per_tick": -2,
      "critical_below": 30,
      "critical_cooldown": 24,
      "on_critical": { "goal_id": "goal_escape", "urgency": 15 }
    }
  ]
}
```

| 字段 | 说明 |
|:--|:--|
| `initial` | 初始值 |
| `minimum` / `maximum` | 截断范围 |
| `decay_per_tick` | 每刻变化量，可以为正 |
| `critical_below` | 临界值，低于它触发告警 |
| `critical_cooldown` | 两次告警之间的最小刻数 |
| `on_critical` | 告警后的效果：提升目标紧迫度、降低需求、广播事件 |

资源穿过两层：动作的 `completion_effects` 里 `change_resource` 写入增减，资源层按刻施加衰减。临界告警由编排层转成目标与需求的变化，资源层本身不认识目标系统。

**资源经济**：资源可以价格交易。类型包声明货币与商品价格，引擎负责报价、买卖与确定性价格漂移。

```json
{
  "economy": {
    "enabled": true,
    "currency": "credits",
    "prices": { "ammo": 10, "medicine": 40 },
    "spread": 0.1,
    "drift": 0.02,
    "min_price": 1,
    "max_price": 1000
  }
}
```

| 机制 | 说明 |
|:--|:--|
| 报价 | 买入价加 `spread`，卖出价减 `spread` |
| 买卖 | 动作的 `completion_effects` 里 `buy` 与 `sell` 调用经济系统 |
| 余额 | 买入受货币存量约束，卖出受持有量约束 |
| 漂移 | 每刻按 `drift` 与种子做确定性涨跌，价格写入黑板并保留最近四十条历史 |

引擎不认识「货币」「货物」这类题材词，只认识配置里的资源编号。

### 10.19 意图推断

角色不仅看到动作，还从动作推断意图。意图规则按动作类别、标签与目标判定，命中后累积证据并提高置信度。

```json
{
  "intent_rules": [
    {
      "id": "attacked",
      "intent": "被攻击",
      "categories": ["combat"],
      "target_self": true,
      "hostile": true,
      "confidence": 0.7
    },
    {
      "id": "watched",
      "intent": "被监视",
      "categories": ["surveillance"],
      "confidence": 0.4
    }
  ]
}
```

| 字段 | 说明 |
|:--|:--|
| `categories` | 命中的动作类别 |
| `tags` | 命中的动作标签 |
| `target_self` | 动作目标是否为观察者本人 |
| `hostile` | 是否标记为敌意 |
| `confidence` | 首次命中的置信度，之后每次命中提高 |
| `urgency` | 首次命中时提升的目标紧迫度 |
| `relation_delta` | 首次命中时修正的关系值 |

意图写入黑板 `intents.{observer}.{actor}`，每次命中累积证据。首次出现的敌意意图会降低关系并提升紧迫度。

**意图学习**：规则给出先验，学习从历史行为给出后验。非玩家角色每次完成计划，引擎记录计划动作类别与该计划的目标类别、是否成功。

```json
{
  "intent_learning": {
    "enabled": true,
    "window": 40,
    "decay": 0.9,
    "min_evidence": 2,
    "labels": {
      "force": { "label": "被敌意针对", "hostile": true, "urgency": 12 },
      "deal": { "label": "被交易", "hostile": false }
    }
  }
}
```

| 机制 | 说明 |
|:--|:--|
| 证据 | 计划动作类别到目标类别的共现，按时间衰减，保留窗口条 |
| 预测 | 观察到某动作类别时，取证据最强的目标类别 |
| 门限 | 证据条数达到 `min_evidence` 才给出预测 |
| 置信度 | 最强目标类别的权重除以全部权重 |
| 标签 | 目标类别到意图标签的映射，可标记敌意与紧迫度 |

规则意图与学习意图写入同一份意图记录，标签相同时累积证据。学习不需要改引擎代码，类型包通过 `labels` 定义自己的意图语义。

### 10.20 确定性调度器

世界模拟不再是固定顺序遍历角色，而是由调度器分配行动时刻。每个角色有频率与优先级。

| 参数 | 来源 | 说明 |
|:--|:--|:--|
| 频率 | 与主角的距离 | 同地每刻、相邻三刻、更远六刻 |
| 优先级 | 角色层级与视角权重 | 层级越高越先行动 |
| 打乱 | 种子与时刻 | 同优先级内按种子打乱，结果可复现 |

```mermaid
flowchart LR
    A["本轮到期角色"] --> B["按优先级排序"]
    B --> C["同优先级按种子打乱"]
    C --> D["依次行动"]
    D --> E["写入行动预算"]
```

同一个种子与同一串输入产生同一个行动顺序。调度器只负责顺序与频率，不决定角色做什么。

**回合结算**：调度器给出顺序后，角色先各自产出计划动作，再由结算器统一消解冲突，最后依次应用效果。

```mermaid
flowchart LR
    A["到期角色"] --> B["各自产出计划动作"]
    B --> C["结算器消解冲突"]
    C --> D["依次应用效果"]
    D --> E["关系 · 记忆 · 事件"]
```

| 冲突 | 规则 |
|:--|:--|
| 同一目标 | `hostile_target` 为 `highest_priority` 时，只有优先级最高的行动生效，其余标记为中断并写明原因 |
| 移动容量 | `movement_capacity` 大于零时，超过容量的目的地拒绝后续移动 |
| 中断 | 中断的计划步骤记为失败，触发中断事件，但不影响其他角色 |

```json
{
  "conflict": {
    "hostile_target": "highest_priority",
    "movement_capacity": 0
  }
}
```

结算器只做消解，不决定角色做什么；优先级来自调度器，冲突策略来自配置。

---

## 十一、反转与隐藏规则

行为树擅长处理「条件成立就行动」。故事还需要另一类东西：「条件成立，但结果与预期相反」。本章定义四类叙事陷阱：反转事件、隐藏规则、背叛事件、绝境翻盘。

四类陷阱的共同点是：行为树按正常逻辑产出意图，陷阱系统在意图的结果端介入。

```mermaid
flowchart TD
    B["行为树产出动作"] --> T{"是否命中叙事陷阱"}
    T -->|"否"| N["按正常结果执行"]
    T -->|"是"| R["替换结果"]
    R --> R1["反转事件：结果与预期相反"]
    R --> R2["隐藏规则：揭示世界规则"]
    R --> R3["背叛事件：立场翻转"]
    R --> R4["绝境翻盘：非常规路径"]
```

### 11.1 反转事件

```json
{
  "twist_events": [
    {
      "id": "twist_antidote_fake",
      "name": "解药是假的",
      "trigger": {
        "condition": {
          "all": [
            { "path": "characters.{id}.items", "op": "contains", "value": "解毒丹" },
            { "path": "action.params.giver_role", "op": "==", "value": "antagonist" }
          ]
        },
        "chapter_range": [5, 15],
        "probability": 0.8
      },
      "effect": {
        "type": "item_trait_reveal",
        "item": "解毒丹",
        "actual_effect": "服用后中毒加深",
        "reveal_delay_ticks": 3
      },
      "foreshadowing": {
        "plant_before_chapter": 3,
        "hints": ["瓷瓶入手冰凉，比想象中轻", "瓶底有一个极小的刻痕"]
      }
    }
  ]
}
```

| 字段 | 说明 |
|:--|:--|
| `trigger.condition` | 触发条件，使用第七章的表达式语法 |
| `trigger.chapter_range` | 允许触发的章节区间 |
| `trigger.probability` | 条件满足时的触发概率 |
| `effect.type` | 效果类型，由效果处理器注册表提供 |
| `effect.reveal_delay_ticks` | 从触发到揭示的延迟 |
| `foreshadowing` | 触发前需要种下的提示 |

反转不修改行为树的意图。行为树仍然决定「我去找解药」，反转决定「找到的解药是假的」。意图符合角色逻辑，结果出乎读者意料。

### 11.2 隐藏规则

```json
{
  "hidden_rules": [
    {
      "id": "hidden_rule_core",
      "surface_rule": "存活至天亮即可通关",
      "actual_rule": "必须在天亮前摧毁核心，否则天亮后诡异等级翻倍",
      "discovery": {
        "methods": ["investigate", "touch_core", "survivor_tell"],
        "min_clues": 2,
        "min_chapter": 3
      },
      "narrative_on_discovery": "系统面板上的倒计时还在走。但他忽然意识到一个问题——系统从来没有说过，天亮了雾就会散。",
      "consequence_if_not_discovered": {
        "at_chapter": 5,
        "event": "雾区扩大两倍，全部诡异等级加一"
      }
    }
  ]
}
```

隐藏规则独立于行为树。行为树继续执行「存活至天亮」的策略，世界层在后台倒计时。揭示本身是叙事反转。

### 11.3 背叛事件

```json
{
  "betrayal_events": [
    {
      "id": "betrayal_zhizhi",
      "character": "zhizhi",
      "trigger": {
        "condition": {
          "all": [
            { "path": "characters.{protagonist}.items", "op": "contains", "value": "系统核心权限" },
            { "path": "characters.zhizhi.relationships.{protagonist}.value", "op": ">", "value": 60 }
          ]
        },
        "chapter_range": [10, 20]
      },
      "effect": {
        "relationship_value": -80,
        "behavior_tree": "traitor_bt",
        "tier": 3,
        "immediate_action": "ambush_protagonist"
      },
      "retroactive_foreshadowing": {
        "reinterpret": [
          { "chapter": 3, "original": "她出现得正是时候", "reinterpretation": "不是巧合" },
          { "chapter": 7, "original": "她怎么知道那个密道", "reinterpretation": "她有系统地图" }
        ]
      }
    }
  ]
}
```

`retroactive_foreshadowing` 在背叛发生后生效：编排器在下一章的回顾段落中重新解释过去的可疑细节。

### 11.4 绝境翻盘

```mermaid
flowchart TD
    A["主角状态检测"] --> B{"是否满足绝境条件"}
    B -->|"否"| C["正常推进"]
    B -->|"是"| D["扫描携带隐藏属性的物品"]
    D --> E["扫描未揭示的隐藏规则"]
    E --> F["扫描标记为绝境专用的反转事件"]
    F --> G{"是否有可用项"}
    G -->|"是"| H["触发对应效果"]
    G -->|"否"| I["生成极端选择事件"]
    I --> J["注入三个非常规分支"]
    J --> K["交互模式下等待用户选择"]
```

绝境条件：

```
主角生命低于 20%
且 物品栏为空
且 行为树中除逃跑外的全部动作条件均不满足
```

绝境是另一条叙事路径，处理顺序按资源稀缺程度排列：先消耗已有物品，再揭示世界规则，最后才生成非常规分支。

### 11.5 陷阱与行为树的关系

```mermaid
flowchart LR
    A["行为树产出动作"] --> B["陷阱检测器"]
    B --> C{"是否命中"}
    C -->|"否"| D["正常执行"]
    C -->|"是"| E["覆盖动作参数"]
    E --> F["覆盖实际效果"]
    F --> G["覆盖叙事标签"]
    D --> H["动作执行"]
    G --> H
```

陷阱系统工作在行为树的输出端与世界层之间。它读取动作参数与黑板状态，判定是否命中，命中则替换结果。

### 11.6 叙事陷阱接口

```python
class NarrativeTrapSystem:
    def check_twists(self, action: ActionResult, blackboard: Blackboard) -> TwistResult | None:
        """检查动作是否命中反转事件。"""

    def check_hidden_rules(self, character_id: str, blackboard: Blackboard) -> list[dict]:
        """检查隐藏规则是否满足揭示条件。"""

    def check_betrayals(self, blackboard: Blackboard) -> list[dict]:
        """检查背叛事件是否满足触发条件。"""

    def check_desperation(self, character_id: str, blackboard: Blackboard) -> bool:
        """判断角色是否处于绝境。"""

    def resolve_desperation(self, character_id: str, blackboard: Blackboard) -> list[dict]:
        """扫描可用的绝境资源，返回可用项。"""

    def apply_retroactive_foreshadowing(self, betrayal_id: str, blackboard: Blackboard) -> list[dict]:
        """生成背叛事件的事后重新解释列表。"""
```

---

## 十二、无限流实例系统

无限流的核心循环是：Hub 过渡、进入实例、完成或失败、回归 Hub 结算、强化、进入下一个实例。每个实例是自包含的微型世界，有独立规则。

### 12.1 实例生命周期

```mermaid
stateDiagram-v2
    state "Hub 过渡" as H
    state "实例生成" as G
    state "进入实例" as E
    state "探索与冲突" as X
    state "揭示与高潮" as C
    state "结算" as S
    state "回归 Hub" as R

    [*] --> H
    H --> G: 选择或生成实例
    G --> E
    E --> X
    X --> C
    C --> S
    S --> R
    R --> H
    S --> [*]: 失败且积分归零
```

### 12.2 实例配置

```json
{
  "instance_id": "inst_horror_hospital_003",
  "instance_name": "废弃仁济医院",
  "difficulty": 3,
  "world_rules": {
    "setting": "1998 年，一所废弃二十年的医院。凌晨三点。",
    "physics": "normal",
    "power_restriction": "all_powers_sealed",
    "map": {
      "locations": {
        "急诊大厅": { "connections": { "走廊甲": 1, "走廊乙": 1 } },
        "手术室": { "connections": { "走廊乙": 2 }, "locked_until": "找到手术室钥匙" },
        "太平间": { "connections": { "走廊乙": 3, "地下通道": 1 }, "danger_level": "high" },
        "地下通道": { "connections": { "太平间": 1, "结界核心": 1 }, "hidden": true }
      }
    },
    "surface_rule": "存活六小时，或在六小时内找到出口",
    "hidden_rules": [
      {
        "id": "hr_core_destruction",
        "actual_rule": "出口不存在，必须摧毁地下室的结界核心",
        "clues": [
          { "location": "护士站", "item": "值班日志", "content": "第七天，他们全死了。我把门封上了。" },
          { "location": "太平间", "event": "所有尸体的手指都指向同一个方向" }
        ],
        "discovery_action": "investigate",
        "min_clues_for_discovery": 2
      }
    ],
    "twist_events": [],
    "npcs": [
      { "id": "survivor_01", "name": "被困护士", "tier": 1, "role": "clue_giver" },
      { "id": "ghost_mother", "name": "产妇的鬼魂", "tier": 2, "role": "ambiguous" }
    ],
    "boss": {
      "id": "core_guardian",
      "name": "缝合者",
      "tier": 3,
      "trigger": {
        "path": "characters.{protagonist}.location",
        "op": "==",
        "value": "地下通道"
      },
      "defeat_condition": {
        "all": [
          { "path": "flags.core_destroyed", "op": "==", "value": true },
          { "path": "characters.{protagonist}.hp", "op": ">", "value": 0 }
        ]
      }
    }
  },
  "entry_condition": {
    "all": [
      { "path": "characters.{protagonist}.power_level", "op": ">=", "value": 5 },
      { "path": "characters.{protagonist}.instances_completed", "op": ">=", "value": 2 }
    ]
  },
  "reward": {
    "base": { "points": 500, "random_items": 2 },
    "hidden_rule_discovered": { "points_multiplier": 2, "title": "真相追寻者" },
    "all_npcs_saved": { "points_multiplier": 3 }
  },
  "failure_consequence": {
    "death": "扣除 50% 积分，随机失去一件物品，强制退出",
    "timeout": "扣除 30% 积分，强制退出"
  }
}
```

`world_rules` 覆盖实例内的世界观参数。`power_restriction` 为 `all_powers_sealed` 时，力量体系的 `get_power_level` 在实例内统一返回 0，行为树的能力查询全部返回空列表。

### 12.3 Hub 世界

Hub 是持久世界，不随实例销毁。

| 区域 | 内容 |
|:--|:--|
| 系统广场 | T0 交易面板、T1 情报贩子、T1 强化师 |
| 个人空间 | 仓库、技能树、社交 |
| 竞技场 | 可选对战，使用 T2 对手 |
| 组队大厅 | T1 组队邀请、招募公告板 |

Hub 在行为树层面是一张特殊地图。主角行为树检查 `current_location == "hub"` 时执行 Hub 分支，检查 `current_location == "instance"` 时执行实例分支。

时间关系：实例内过六小时，Hub 只过一刻。Hub 有隐藏时间限制，每十刻必须进入下一实例，否则强制传送并惩罚。

### 12.4 跨实例状态迁移

```mermaid
flowchart LR
    subgraph KEEP["实例间保留"]
        K1["主角属性"]
        K2["非实例物品"]
        K3["称号与成就"]
        K4["系统认知度"]
        K5["已解锁分支"]
        K6["队友关系"]
    end

    subgraph RESET["实例间重置"]
        R1["实例内位置"]
        R2["实例专属 非玩家角色"]
        R3["实例绑定物品"]
        R4["实例内传闻"]
        R5["地图探索进度"]
    end
```

状态迁移由动作配置的 `state_transition` 字段定义，见 3.4。

### 12.5 难度曲线

```
next_difficulty = base_difficulty
                + floor(完成实例数量 / 3)
                + hidden_rule_discovery_rate × 0.5
```

`hidden_rule_discovery_rate` 是最近三个实例的隐藏规则发现率。

| 发现率 | 调整 |
|:--|:--|
| 大于 0.7 | 难度额外加一 |
| 小于等于 0 | 难度降低一档，基础奖励减少 |

难度影响实例规模：

| 难度 | 非玩家角色数量 | 隐藏规则 | 首领 |
|:--|:--|:--|:--|
| 1 到 2 | 3 到 5 | 1 个 | 无 |
| 3 到 5 | 8 到 12 | 2 到 3 个 | 有 |
| 6 到 8 | 15 以上 | 3 到 5 个 | 多个 |
| 9 以上 | 15 以上 | 不揭示规则内容 | 多个 |

难度 9 以上时，系统不再告知规则内容，由角色自行推断世界如何运作。

### 12.6 实例生成器

```mermaid
flowchart TD
    A["读取主角当前难度档"] --> B["筛选难度正负一的候选模板"]
    B --> C["排除最近三个实例用过的类型"]
    C --> D["随机化地图布局"]
    D --> E["按难度调整 非玩家角色数量与层级"]
    E --> F["按难度选择隐藏规则"]
    F --> G["调整首领强度"]
    G --> H["应用实例专属配置变体"]
    H --> I["加载实例专属词库与模板"]
    I --> J["写入黑板实例状态"]
    J --> K["生成系统通知"]
```

实例生成器从预设计的模板库中抽取并参数随机化。模板库由人工编写，十个到二十个模板足以支撑五十个以上的实例变体。

### 12.7 编排器的实例感知

```mermaid
flowchart LR
    A["章节开头"] --> B["实例标识与剩余时间"]
    C["关键事件"] --> D["隐藏规则线索计数"]
    E["通关时刻"] --> F["结算面板"]
    F --> G["回归 Hub 过渡段落"]
    G --> H["强化选项"]
```

结算面板是结构化渲染，不产出叙述文本。编排器识别 `action_type == instance_settlement` 后切换渲染模式。

### 12.8 实例系统接口

```python
class InstanceSystem:
    def generate_instance(self, difficulty: int, history: list[str]) -> dict:
        """按难度与历史生成实例配置。"""

    def enter_instance(self, instance: dict, blackboard: Blackboard) -> None:
        """加载实例配置，写入实例状态槽。"""

    def settle(self, instance: dict, result: str, blackboard: Blackboard) -> dict:
        """结算，返回奖励与惩罚。"""

    def migrate_state(self, blackboard: Blackboard, transition: dict) -> None:
        """按 state_transition 迁移状态槽。"""

    def next_difficulty(self, blackboard: Blackboard) -> int:
        """计算下一个实例的难度。"""

    def is_in_hub(self, character_id: str) -> bool:
        """判断角色是否处于 Hub。"""
```

---

## 十三、表达层

### 13.1 核心组件

```mermaid
flowchart LR
    A["动作序列"] --> B["叙事编排器"]
    B --> C["模板引擎"]
    C --> D["编织器"]
    D --> E["风格过滤器"]
    E --> F["一致性校验器"]
    F --> G["章节正文"]
    B --> H["对话管理器"]
    H --> D
```

| 组件 | 职责 |
|:--|:--|
| **模板引擎** | 查找模板、填充变量、输出原始文本 |
| **叙事编排器** | 把多个动作的渲染结果组织为连贯段落 |
| **编织器** | 分析句间关系，调整连接方式 |
| **风格过滤器** | 按风格参数调整句长、选词、标点与修辞 |
| **对话管理器** | 管理对话轮次、潜台词、打断与称呼 |
| **一致性校验器** | 输出前强制检查逻辑一致性 |

### 13.2 模板条目

```json
{
  "template_id": "confront_information_02",
  "category": "action",
  "tags": ["confront", "information", "calm"],
  "template": "{char}看着{target}的眼睛，{spoke}。",
  "variables": {
    "char": { "source": "action.params.char", "required": true },
    "target": { "source": "action.params.target", "required": true },
    "spoke": { "source": "lexicon:confront_speech.calm | literal:'开口'", "required": false, "fallback": "开口" }
  },
  "conditions": [
    { "path": "characters.{char_id}.status_effects", "op": "not_contains", "value": "unconscious" }
  ],
  "weight": 1.0,
  "cooldown_turns": 2,
  "variants": ["confront_information_05", "confront_information_09"]
}
```

| 字段 | 类型 | 必填 | 说明 |
|:--|:--|:--|:--|
| `template_id` | string | 是 | 唯一标识 |
| `category` | enum | 是 | `action`、`dialogue`、`description`、`transition` |
| `tags` | string[] | 否 | 用于筛选 |
| `template` | string | 是 | 模板字符串，`{var}` 为占位符 |
| `variables` | object | 是 | 每个占位符的解析规则 |
| `conditions` | object[] | 否 | 使用此模板的前提条件 |
| `weight` | float | 否 | 同一动作的多个模板之间的选择权重 |
| `cooldown_turns` | int | 否 | 使用后 N 轮不可再用 |
| `variants` | string[] | 否 | 同义变体模板标识 |

多个模板对应同一个动作时，引擎按权重随机选择，`cooldown_turns` 保证短期内不重复。

### 13.3 变量解析

每个占位符按 `source` 字段定义的来源链依次查找，第一个非空值生效。

```
action.params.X                从当前动作的参数取值
blackboard.path.to.X           从黑板路径取值
blackboard.current_character.X 黑板中当前执行行为树的角色
lexicon:category.subcategory   从指定词库类别随机取值
lexicon_by_type:file           按当前地点类型取词，类型缺失时取 file.default
context.time_period            上下文推导：早、晚、昼、夜
context.location_type          上下文推导：地点类型，如 workshop、dock、corridor
literal:"固定文本"              字面量
```

```
变量：{light_source}
来源链："context.time_period | lexicon:scene_atmospheres.light_sources | literal:'远处'"

解析过程：
  1. 当前时间为申时，尚未入夜，跳过
  2. 从 scene_atmospheres 的 light_sources 词库随机取，得到"月光"
  3. 词库为空时使用字面量"远处"
```

`required: true` 且来源链全部为空时，发出警告并保留原始占位符。`required: false` 时使用 `fallback`。

### 13.4 词库与语言指纹

**词库查找语法**：

```
lexicon:category.subcategory          随机取一个词
lexicon:category.subcategory@tag      筛选带标签的词后随机取
lexicon:category.subcategory[N]       取指定索引
lexicon:category.subcategory@tag[N]   筛选后取指定索引
```

引擎维护每个词的使用计数，随机选择时倾向使用计数最低的词，保证轮换均匀。

**地点类型词库**：`lexicon_by_type:file` 先查 `file.<location_type>`，再查 `file.default`，两者都没有时配置校验报错。地点类型来自世界地图，实例内的地点从实例地图取类型。`place_props` 是约定俗成的地点物件池：模板用它替代写死的道具，场景渲染提示词也用同一份池子列出「本地点可用物件」，约束模型不把其他地点的设施写进当前场景。

**语言指纹**是词库之上的角色级过滤器。

```json
{
  "character_id": "lin_mo",
  "language_fingerprint": {
    "preferred_verbs": ["推测", "判断", "排除"],
    "avoided_verbs": ["觉得", "大概"],
    "signature_phrases": ["有意思", "说重点", "我从来不学"],
    "sentence_preference": {
      "favorite_patterns": ["短句陈述", "短句反问"],
      "avoid_patterns": ["长定语", "感叹句连发"]
    },
    "dialogue_rhythm": {
      "pace": "slow",
      "interrupt_tendency": 0.2,
      "turn_length": "medium"
    },
    "manner": "先说事实再下判断，不解释自己的动机；问句短，答话也短",
    "emotional_registers": {
      "confinement": ["短句", "省略主语", "关键句前停顿"],
      "anger": ["升级为反问句", "省略称呼"],
      "triumph": ["插入口头禅", "放慢语速"]
    }
  }
}
```

模板填充时经过两层过滤。

```
模板："{char}{opinion_verb}，{content}。"

第一层（风格词库过滤）
  冷硬派 opinion_verb 池：["道", "说", "开口", "沉吟"]

第二层（语言指纹过滤）
  preferred_verbs ∩ 词库 = ["沉吟"] → 选"沉吟"
  交集为空 → 从词库余下部分随机

渲染：
  林墨："'他没有说谎。'林墨沉吟片刻。'他说的是他认为的真相。'"
```

`dialogue_rhythm.pace` 为 `slow` 时，对话管理器在发言之间插入更多叙述停顿。`emotional_registers` 在特定情绪状态下切换语言模式。

`manner` 是一段可直接写进提示词的人物说话方式。场景渲染把每个在场人物的表达习惯写成一行：语速、句长、打断倾向、偏好的句式、避免的句式、口头禅与 `manner`。通用节拍（「停顿了一下」「没有抬头」「低声说」）不作为人物特征传给模型，它们属于动作层，不属于人物。

语言指纹是可选的。未配置的角色使用词库默认过滤。

### 13.5 叙事编排器

叙事编排器把离散的动作序列组织为连贯段落。编排器不内置任何动作类型的渲染知识，它通过动作配置的 `render_mode` 与 `triggers_dialogue_manager` 字段决定如何处理。

```python
def compose(actions, profiles, target_words):
    buffer = ""
    current_group = []
    current_mode = None

    for action in actions:
        profile = profiles[action.action_id]
        mode = profile.render_mode

        if profile.triggers_dialogue_manager:
            buffer += dialogue_manager.render(action)
            current_group = []
            continue

        if mode != current_mode and current_group:
            buffer += strategies[current_mode].render(current_group)
            current_group = []

        current_group.append(action)
        current_mode = mode

        if word_count(buffer) >= target_words:
            break

    buffer += strategies[current_mode].render(current_group)
    return buffer
```

**渲染策略**：

| 策略 | 行为 |
|:--|:--|
| `narrative` | 标准段落渲染：分组后按"定场、动作、感官插入、收尾"结构编排 |
| `montage` | 时间压缩：重复动作首尾详细描写，中间合并为时间跳跃段落 |
| `panel` | 结构化数据渲染，不产出叙述文本 |
| `custom` | 用户注册的渲染函数 |

**句式交替**：编排器维护句子结构缓冲区，对所有 `narrative` 模式的渲染统一应用。

```
句式类型池：SVA（主谓宾）、SV（主谓）、VS（谓主）、DESC（纯描写）、INNER（内心独白）

规则：
  同一句式不连续出现三次
  同一主语开头不连续出现两次
  每五句至少一句 DESC 或 INNER
```

**描写密度**：

```
描写插入概率 = base_density × tension_modifier × pacing_modifier × emotion_modifier

base_density      由风格参数决定
tension_modifier  当前场景紧张度：战斗中 0.5，对峙 1.0，日常 1.5
pacing_modifier   Arc 阶段：铺垫 1.3，高潮 0.4
emotion_modifier  情绪强度：1 - (强度 - 0.5) × 0.6
```

### 13.6 编织器

编织器在模板渲染完成后、风格过滤之前工作。它分析相邻句子之间的语义关系，调整连接方式。

```mermaid
flowchart TB
    S["句子序列"] --> J{"判断句间关系"}

    J -->|"因果"| A["省略连接词，或用因而、于是"]
    J -->|"转折"| B["加然而、但是，或插入对比描写"]
    J -->|"递进"| C["省略主语，制造加速感"]
    J -->|"反转"| D["独立成段，留白"]
    J -->|"并列"| E["用与此同时，或切换视角"]
    J -->|"高潮"| F["末句独立成段，不加连接词"]

    A --> O["叙事节奏"]
    B --> O
    C --> O
    D --> O
    E --> O
    F --> O
```

| 关系 | 判断依据 | 编织方式 |
|:--|:--|:--|
| CAUSE | 前句的动作是后句动作的前置条件 | 省略连接词，或用"因而""于是" |
| CONTRAST | 两个动作的风格标签反差大，或视角切换 | "然而""但是"，或插入对比描写 |
| PROGRESS | 同类型动作连续出现 | 省略重复主语与过渡词，制造加速感 |
| REVERSAL | 前句建立预期，后句打破预期 | 独立成段，用"但是""没想到""下一秒" |
| PARALLEL | 多个角色同时在不同地点行动 | "与此同时"，或切换视角 |
| CLIMAX | 连续短句后到达顶点 | 最后一句独立成段，不加连接词 |

编织器不修改句子内容，只修改句间连接。它的工作是纯规则性的：分析动作的标签与时序关系，匹配编织规则。

编织规则是 `style_profiles.json` 的一部分。冷硬派用短句与省略连接词，传统文学风用完整的转折词与长段落。

### 13.7 风格过滤器

风格过滤器按参数处理文本的表面特征，覆盖句长、选词、标点与修辞四层。

| 过滤器 | 功能 | 参数 |
|:--|:--|:--|
| **句长过滤器** | 按最大长度拆分或合并句子 | `max_sentence_length` |
| **词库过滤器** | 从指定词库域替换通用词汇 | `descriptor_pool`、`verb_pool` |
| **修辞过滤器** | 按密度参数插入比喻与意象 | `metaphor_density`、`imagery_domain` |
| **标点过滤器** | 调整标点偏好 | `prefer_period`、`prefer_exclamation` |

```json
{
  "noir_cold": {
    "sentence": { "max_length": 12, "prefer_period": true },
    "lexicon": { "descriptor_pool": "cold", "verb_pool": "restrained" },
    "imagery": { "domain": "城市", "density": 0.35 },
    "punctuation": { "period_ratio": 0.75, "exclamation_ratio": 0.05, "ellipsis_ratio": 0.2 }
  },
  "轻松网文风": {
    "sentence": { "max_length": 30, "prefer_period": false },
    "lexicon": { "descriptor_pool": "modern", "verb_pool": "colloquial" },
    "imagery": { "domain": "日常", "density": 0.2 },
    "punctuation": { "period_ratio": 0.4, "exclamation_ratio": 0.4, "ellipsis_ratio": 0.2 }
  }
}
```

风格过滤器只能改变表面特征，即句长、词汇选择与标点，不能改变叙事结构或文学质量。需要更精细的风格效果时，使用风格分析师生成的参数，或人工调校。

### 13.8 对话管理器

对话需要轮次管理、潜台词、打断与称呼选择，因此作为表达层中的独立组件运行，受叙事编排器调度。

#### 13.8.1 会话生命周期

```mermaid
stateDiagram-v2
    state "会话初始化" as S0
    state "轮次竞争" as S1
    state "台词渲染" as S2
    state "打断判定" as S3
    state "动作插入" as S4
    state "会话结束" as S5

    [*] --> S0: 行为树触发对话动作
    S0 --> S1
    S1 --> S2: 确定发言者
    S2 --> S3
    S3 --> S1: 未打断
    S3 --> S4: 有参与者触发非对话动作
    S4 --> S1: 动作结束且会话继续
    S4 --> S5: 动作终止会话
    S3 --> S5: 话题穷尽或主动离开
    S5 --> [*]
```

终止条件：

- 行为树触发离开或攻击动作，对话转为动作
- 话题穷尽且发言轮次超过最小值
- 外部中断：新角色入场或突发事件

#### 13.8.2 轮次竞争

```
urgency = 意图强度 × 性格修正

意图强度：
  必须回应（被直接提问）        1.0
  强烈想说（有重要信息要透露）  0.8
  正常参与                      0.5
  被动应答                      0.3

性格修正：
  sociability > 0.7 → ×1.3
  sociability < 0.3 → ×0.5
```

打断判定：当某角色的 urgency 超过当前发言者 urgency 的 1.5 倍时，可以打断。编排器插入打断叙述。

语言指纹的 `interrupt_tendency` 修正这个阈值。`pace` 为 `slow` 时，编排器在发言之间插入沉默。

#### 13.8.3 潜台词

每段台词携带三层标注。

```json
{
  "speaker": "老周",
  "surface": "别来。",
  "subtext": "他们已经在了。你来了也会被抓。",
  "intent": "阻止对方靠近",
  "knowledge_state": {
    "speaker_knows": ["对方已经收到消息", "现场有五个人"],
    "speaker_doesnt_know": ["林墨已经知道女儿的位置"],
    "listener_knows": [],
    "listener_doesnt_know": []
  }
}
```

叙事编排器按信息差决定渲染策略。读者同时看到两层时，张力最强。

#### 13.8.4 称呼选择

称呼根据关系、场合与情绪动态选择，规则配置在 `address_rules` 中。

```json
{
  "address_rules": {
    "private": {
      "intimacy > 80": "{given_name}",
      "intimacy 30-80": "{full_name}",
      "intimacy < 30": "{title}",
      "emotion = anger": "{full_name} + 你"
    },
    "public": {
      "speaker_is_superior": "{title}",
      "speaker_is_subordinate": "{honorific}+{title}"
    },
    "hostile": {
      "any": "{full_name}"
    }
  }
}
```

同一句"帮我查一件事"，在三种场合渲染为三种称呼：

```
私下亲密：清辞，帮我查一件事。
公开场合：顾正君，此事交由你去办。
愤怒对峙：顾清辞，你到底站在哪边？
```

#### 13.8.5 对话与动作交错

对话进行中，行为树不停止运行。任何参与者可以在任意时刻触发非对话动作。

```
"你到底站在哪边？"林墨盯着老周。
老周没有说话。他的手移向袖口——
林墨比他更快。手已经扣住了他的手腕。
"我再问一遍。"
```

处理流程：对话管理器检测到动作触发，暂停对话，动作执行完毕，对话继续或终止。

### 13.9 一致性校验器

在文本输出前强制执行检查。校验器只检查可形式化的矛盾，不评判文学性。

| 检查项 | 机制 | 处理 |
|:--|:--|:--|
| 角色状态一致性 | 检查黑板中的生命与状态效果 | 文本与状态矛盾时追加修正句 |
| 物品一致性 | 检查物品是否在角色物品栏中 | 物品不在时替换为物品栏中的物品 |
| 位置一致性 | 检查角色当前位置 | 文本位置与黑板不符时替换 |
| 关系一致性 | 检查两个角色的关系值 | 关系为负却出现友好对话时追加修正 |
| 已死亡角色 | 检查角色是否标记为已死亡 | 作为在场参与者时报错并阻止输出，作为回忆时正常渲染 |
| 目标一致性 | 检查动作是否符合主导目标的禁忌 | 违反禁忌时报错并阻止输出 |
| 场景一致性 | 检查场景参与者、地点与时间范围 | 与场景配置不符时替换或报错 |
| 地点物件一致性 | 检查其他地点的独有物件是否出现在当前场景 | 作为阻塞性错误，回退模板 |
| 母题一致性 | 检查意象的措辞是否与已登记的意象系统一致 | 不一致时替换为登记的意象 |

```python
class ConsistencyChecker:
    def validate(self, text: str, blackboard: Blackboard) -> ValidationResult:
        """
        返回：
            text: 修正后的文本
            warnings: 警告信息
            errors: 阻塞性错误，存在时文本不可用
        """
```

一致性修正可能降低文笔质量，这是可接受的取舍。

**渲染后约束修订**：一致性校验之后、写入场景之前，`ConstraintRepairer` 再做一轮确定性替换，不再依赖提示词。

| 修订项 | 规则 | 记录 |
|:--|:--|:--|
| 姓名 | 近形字按人物动词上下文替换为正名 | `name:原词->正名` |
| 时间 | 与场景时段冲突的时间词替换为该时段的词 | `time:原词->替换词` |
| 地点 | 其他地点名替换为当前地点；词库与物品名里的地名保留 | `location:原词->当前地点` |
| 地点物件 | 其他地点的独有物件替换为当前地点的第一件可用物件 | `prop:原词->替换词` |
| 物品 | 主角不持有的物品在持有动作里替换为「旧物」 | `item:原词->旧物` |

修订记录写入章节报告的 `constraint_repairs`，按场景保存。修订后的文本仍会经过一致性校验；仍有阻塞错误时回退模板。

### 13.10 叙述者可靠性

信息差处理的是「角色不知道」。叙述者可靠性处理的是「叙述者说了，但说的是偏差的版本」。

```json
{
  "narration": {
    "reliability": "biased",
    "bias_source": "mem_self_deception_01",
    "withhold": ["墨先生的真实身份"]
  }
}
```

| 取值 | 说明 | 效果 |
|:--|:--|:--|
| `reliable` | 叙述者忠实呈现角色认知 | 读者与角色知道的一样多 |
| `biased` | 叙述者呈现角色相信的内容，即使与现实不符 | 读者被角色的自我欺骗带着走 |
| `withholding` | 叙述者跳过关键信息 | 读者感觉少了什么，但说不出少了什么 |

**偏差的来源**：`bias_source` 指向一条记忆条目。角色相信自己记得的版本，叙述者就呈现这个版本。

```
真实事件：林墨开了枪，搭档死了
角色记忆：他当时没有选择
叙述呈现：他试过了，没有用
```

**隐瞒的处理**：`withhold` 中的内容不进入视角段落，但世界层照常推进。读者后来从别的视角或别的角色那里看到被隐瞒的部分。

**三种可靠性的配合**：

| 可靠性 | 读者知道 | 角色知道 | 效果 |
|:--|:--|:--|:--|
| `reliable` | 与角色相同 | 与读者相同 | 共情 |
| `biased` | 与角色相同，但角色错了 | 与读者相同，但错了 | 反转 |
| `withholding` | 少于角色 | 多于读者 | 悬念 |

### 13.11 表达层接口

```python
class ExpressionLayer:
    def render_action(self, action: ActionResult, blackboard: Blackboard) -> str:
        """渲染单个动作，输出不含风格过滤的原始文本。"""

    def compose_chapter(
        self,
        actions: list[ActionResult],
        blackboard: Blackboard,
        target_words: int,
        style_profile: str,
        constraints: list[Goal],
    ) -> ComposedChapter:
        """
        编排完整章节：分组、渲染、编织、过滤、校验。
        这是表达层的主入口。
        """

    def switch_style(self, profile_name: str) -> None:
        """切换当前风格配置。"""

    def get_available_styles(self) -> list[str]:
        """列出全部可用风格。"""
```

---

## 十四、编排层

### 14.1 主循环

```mermaid
flowchart TD
    A["章节预备<br/>章节号加一 · 本章时间跨度归零 · 状态效果推进"] --> B["检查叙事阶段转换"]
    B --> C["消费上一章评估结果"]
    C --> D["需求读取与记忆触发"]
    D --> E["目标激活与仲裁"]
    E --> F["场景规划<br/>目标 · 阻碍 · 参与者 · 时间范围"]
    F --> G["行为树执行与陷阱检测<br/>产出动作序列"]
    G --> H{"场景目标是否达成"}
    H -->|"否"| F2["调整阻碍或引入新角色"]
    F2 --> G
    H -->|"是"| I["写入场景出口"]
    I --> J{"本章场景是否完成"}
    J -->|"否"| F
    J -->|"是"| K["时间结算<br/>累加耗时 · 推进需求与记忆衰减"]
    K --> L["世界层同步推进"]
    L --> M["叙事编排与渲染"]
    M --> N{"章节边界判定"}
    N -->|"继续生成"| F
    N -->|"硬终章"| O["后处理"]
    N -->|"软终章且处于自然断点"| O
    O --> P["输出章节"]
```

**Step 1：章节预备**

- 章节号加一
- 本章时间跨度归零
- 更新持续性状态效果，例如中毒加深、伤势恢复
- 游戏内时间不在此处推进，留到第 9 步统一结算

**Step 2：叙事阶段转换**

检查全书阶段与当前卷是否需要转换。转换后更新黑板中的阶段字段与当前卷标识。

**Step 3：消费评估结果**

若上一章触发了评估且带有调整建议，调整行为树权重与描写密度。

**Step 4：需求读取与记忆触发**

- 读取每个活跃角色的需求值与阈值状态
- 低于紧急阈值的需求提升关联目标的紧迫度
- 低于临界阈值的需求登记强制分支
- 按当前场景匹配记忆，收集命中条目
- 命中的记忆可以提升目标紧迫度，或标记为待插入的闪回

**Step 5：目标激活与仲裁**

- 遍历活跃角色，激活满足条件的目标
- 计算决策权重，选出主导目标与约束目标
- 汇总禁忌集合与表达约束

**Step 6：场景规划**

- 把主导目标具体化为场景目标与阻碍
- 从世界层读取在场角色
- 确定场景的时间范围
- 规划场景的转折点

**Step 7：行为树执行与陷阱检测**

- 按主导目标定位子树
- 在场景给定的边界内求值
- 产出动作序列，并计算每个动作的实际耗时
- 动作序列交给叙事陷阱检测器，命中时按第十一章替换结果

**Step 8：场景判定**

- 检查动作序列是否达成场景目标
- 未达成时调整阻碍或引入新角色，回到 Step 7
- 达成时写入场景出口，更新关系、物品、位置与记忆
- 本章还有场景时，回到 Step 6

**Step 9：时间结算**

```
本章时间跨度 = 全部主角动作的实际耗时之和
sim_tick += 本章时间跨度
游戏内时间按 sim_tick 重新计算
```

同时推进需求衰减、记忆衰减与状态效果持续时间。

**Step 10：世界层同步**

按第十章的世界层规则，在相同的时间范围内推进全部角色。

- 其他主角各自执行行为树，产出自己的动作序列
- 非玩家角色按日程与行为树行动，T0 与 T1 不参与
- 事件按距离与感知强度分发
- 传闻按地点扩散与非玩家角色携带两个渠道推进
- 远距离角色按 10.10 的频率降频处理

多主角时，所有主角共享同一时间范围，各自有不同的动作密度。

**Step 11：叙事编排与渲染**

- 按视角规则组装段落
- 委托对话管理器处理对话动作
- 编织句间关系
- 应用风格过滤与情绪修正
- 执行一致性校验

**Step 12：章节边界判定**

**Step 13：后处理**

- 按间隔调用质量评估器
- 运行世界状态自检
- 保存检查点与章节文本

### 14.2 章节边界

| 类型 | 触发条件 | 处理 |
|:--|:--|:--|
| **硬终章** | 字数达到安全上限 | 立即结束 |
| **硬终章** | 主角失去意识、死亡或进入新世界 | 立即结束 |
| **硬终章** | 单次动作跨度超过阈值 | 立即结束 |
| **软终章** | 字数达到最小阈值，且处于自然断点 | 在断点处结束 |
| **继续** | 以上均不满足 | 回到行为树执行 |

软终章的附加条件，满足任一即可：

- 场景或地点切换之后
- 高张力动作收尾，例如战斗或对峙结束
- 关键信息揭示完成
- 对话回合自然收束
- 多视角章节完成一轮全部主角

自然断点由编排器在以下位置标记：场景边界、动作类型切换、地点变化、时间跳跃、视角切换。场景边界优先。

### 14.3 交互模式

批处理模式适合草稿。实际创作中需要更细粒度的控制。

**决策点暂停**：行为树执行到标记为 `interactive` 的 `WeightedRandom` 节点时，暂停并等待用户选择。

```json
{
  "type": "WeightedRandom",
  "name": "关键抉择",
  "interactive": true,
  "interactive_prompt": "林墨站在岔路口。面前有三条路——",
  "children": [
    { "type": "Action", "action_id": "seek_mentor", "weight": 4, "label": "去天机峰找师尊" },
    { "type": "Action", "action_id": "raid_alone", "weight": 3, "label": "独自闯黑风寨" },
    { "type": "Action", "action_id": "gather_intel", "weight": 3, "label": "先去青云镇酒馆" }
  ]
}
```

非交互模式下，这些节点退化为普通加权随机。

**段落重生成**：重生成时，黑板状态回退到该段落生成前的检查点，行为树从同一位置重新执行，模板引擎使用不同的随机种子。

**生成中状态干预**：生成过程中修改的状态只影响当前章节。需要永久修改时，明确确认后写入黑板。

**检查点分支**：从指定章节的检查点分叉，创建独立分支。分支之间共享分叉点之前的检查点与章节文件。

### 14.4 编排层接口

```python
class Orchestrator:
    def __init__(self, genre: str, style: str = "default"): ...

    def generate_chapter(self) -> Chapter:
        """生成一章。"""

    def generate_batch(self, count: int) -> list[Chapter]:
        """批量生成。"""

    def set_style(self, style_name: str) -> None:
        """切换文风。"""

    def set_flag(self, key: str, value: Any) -> None:
        """设置黑板标志位。"""

    def set_character_state(self, char_id: str, attr: str, value: Any) -> None:
        """修改角色状态。"""

    def set_goal_urgency(self, goal_id: str, urgency: float) -> None:
        """调整目标紧迫度。"""

    def add_memory(self, char_id: str, entry: dict) -> str:
        """为角色添加记忆。"""

    def intervene(self, instruction: str) -> None:
        """用自然语言指定下一段的动作类别。"""

    def get_status(self) -> EngineStatus:
        """获取引擎状态。"""

    def save_checkpoint(self) -> None:
        """保存完整状态。"""
```

### 14.5 多主角视角编排

主角数量由 `characters.json` 中 `role` 为 `protagonist` 的数量决定。一个主角是单视角章节，多个主角是多视角章节。

#### 14.5.1 叙事优先级

每个主角在每一刻有动态计算的叙事优先级，决定谁获得当前视角。

```
叙事优先级 = 基础权重 × (0.4 × 阶段系数 + 0.3 × 紧迫系数 + 0.3 × 新鲜度系数)

基础权重      配置中定义，主线主角 1.0，支线主角 0.6 到 0.8
阶段系数      处于高潮期的主角 1.5，铺垫期 0.8
紧迫系数      生命低于 30、被追杀、关键抉择取 2.0，其余取 1.0
新鲜度系数    距离上次视角段落越久越高，范围 1.0 到 2.0
```

三个系数用加权求和。连乘会让任何一个系数趋近于零时优先级归零，某个主角会被永久排除在视角之外。加权求和保留了下限。

```mermaid
flowchart LR
    A["基础权重"] --> D["叙事优先级"]
    B["阶段系数"] --> D
    C["紧迫系数"] --> D
    E["新鲜度系数"] --> D
    D --> F["视角分配"]
```

#### 14.5.2 切换时机

视角切换必须有叙事理由。

| 切换时机 | 触发条件 | 效果 |
|:--|:--|:--|
| **动作类型切换** | 当前主角的动作从战斗变为对话或移动 | 自然段落结束，可以切换 |
| **悬念切断** | 当前主角触发高张力事件 | 停在悬念处，切到另一个主角 |
| **优先级反超** | 另一个主角的优先级超过当前主角的 1.5 倍 | 更紧急的事正在别处发生 |
| **汇合点** | 两个主角的位置距离不超过一跳 | 即将相遇，先交代双方视角 |
| **章节边界** | 每个活跃主角至少获得一次视角 | 保证叙事不偏废 |

#### 14.5.3 时间同步

同一章内所有主角共享相同的刻范围，各自有不同的动作密度。

```
本章时间跨度 = 各主角动作序列覆盖刻数的最大值

主角甲：三个动作，覆盖五刻
主角乙：一个动作（赶路），覆盖八刻
主角丙：一个动作（修炼），覆盖十二刻

本章时间跨度 = 12 刻
主角甲在零到五刻活跃，五到十二刻无动作
主角乙在零到八刻赶路
主角丙全程修炼
```

编排器优先展示活跃的主角。长时间无动作的主角用简短过渡段落交代。

#### 14.5.4 章节结构

| 模式 | 结构 | 适用场景 |
|:--|:--|:--|
| **单主角章** | 整章跟随一个主角 | 关键剧情节点、角色高光时刻 |
| **交替章** | 两到三个主角交替视角，切换处用分隔标记 | 多线并行推进 |
| **汇合章** | 多主角走向同一事件，视角快速交替 | 高潮、决战 |

```json
{
  "chapter": {
    "mode": "alternating",
    "min_pov_paragraphs": 3,
    "pov_switch_marker": "***"
  }
}
```

`min_pov_paragraphs` 限定每次切换前至少渲染的段落数，避免视角频繁跳动。

#### 14.5.5 视角切换的渲染

视角切换由表达层的叙事编排器执行，编排器在段落之间插入分隔标记，并调整叙述的信息范围。

```
当前视角主角的行动 → 完整描写
其他主角在同一时刻的行动 → 简短交代或省略
其他主角的内心 → 不进入，除非切换视角
```

信息范围规则：视角段落只呈现该主角知道的信息。角色不知道的内容不通过视角段落透露。

---

## 十五、模型辅助模块

### 15.1 定位

模型是辅助工具，不参与正文生成。它在三个场景发挥作用。

| 模块 | 触发方式 | 输入 | 输出 |
|:--|:--|:--|:--|
| 配置生成器 | 用户主动调用 | 自然语言描述 | JSON 配置包 |
| 风格分析师 | 用户主动调用 | 范文文本 | 风格参数 |
| 质量评估器 | 编排层按间隔自动调用 | 章节文本与上下文 | 评分与调整建议 |

### 15.2 配置生成器

输入一句描述，输出完整的 JSON 配置包骨架，包含世界观、角色、目标、需求、记忆、动作、行为树、卷、场景模板、作者意图、情绪曲线、叙事陷阱、模板与词库。生成结果使用结构化输出，受 JSON Schema 约束。

生成结果需要人工审核与调整。写入前经过与内置配置相同的校验。

### 15.3 风格分析师

输入一篇范文，输出可量化的风格参数：句长分布、词库偏好、修辞密度、标点比例、对话节奏。

输出格式与 `style_profiles.json` 一致，可直接被风格过滤器消费。

### 15.4 质量评估器

**输入**：

```json
{
  "chapter_text": "完整章节正文",
  "recent_chapters_summary": "最近三章的情节摘要",
  "character_states": "主要角色当前状态摘要",
  "goal_states": "主要角色当前目标与紧迫度",
  "evaluation_history": "最近三次的评分记录"
}
```

**输出**：

```json
{
  "scores": {
    "tension": { "value": 72, "trend": "stable" },
    "coherence": { "value": 88, "trend": "stable" },
    "variety": { "value": 55, "trend": "declining" },
    "motivation": { "value": 81, "trend": "stable" }
  },
  "risk_signals": [
    { "signal": "action_type_overused", "action_tag": "combat", "severity": 75 },
    { "signal": "repetitive_phrasing", "severity": 45 },
    { "signal": "goal_drift", "goal_id": "goal_never_again", "severity": 62 }
  ],
  "weight_adjustments": [
    { "match": "action_tag=combat", "multiply": 0.5 },
    { "match": "action_tag=dialogue", "multiply": 1.4 }
  ],
  "narrative_guidance": [
    { "type": "increase_description_density", "multiplier": 1.5, "reason": "本章缺乏感官描写" },
    { "type": "slow_down_dialogue", "insert_narration_probability": 0.3, "reason": "对话节奏过快" }
  ],
  "comment": "本章对峙占比过高，建议增加探索与信息搜集内容。"
}
```

**风险信号的强度决定调整力度**：

| severity | 处理 |
|:--|:--|
| 小于 30 | 不触发调整 |
| 30 到 60 | 温和调整，权重乘以 0.8 或 1.2 |
| 60 到 90 | 强力调整，权重乘以 0.5 或 1.5 |
| 大于 90 | 建议人工审核，不自动修改 |

**权重调整使用通配符匹配**，不硬编码任何动作名称。

```
match 支持的形式：
  action_tag=combat        匹配动作配置中 tags 包含 combat 的动作
  action_id=action_*.rest  前缀匹配
```

**验证机制**：权重调整后同时生成两个版本，一个应用新权重，一个保留旧权重，两个版本同时送评估。

| 结果 | 处理 |
|:--|:--|
| 新版本评分高出 5 分以上 | 保留新权重 |
| 两个版本评分相差不超过 5 分 | 回退，标记该调整为低效 |
| 新版本评分更低 | 回退，标记该调整为负效，不再自动应用 |

**评估频率**：

| 条件 | 行为 |
|:--|:--|
| 每 N 章，默认 5 | 常规评估 |
| 用户手动触发 | 立即评估 |
| 上次评估后连续三章无风险信号 | 跳过本次常规评估 |
| 上次评估的多样性评分低于 40 | 每章评估直到恢复 |

**回退策略**：优先使用本地模型。本地模型不可用或置信度低时，回退到云端模型。全部不可用时跳过评估，使用内置规则做权重调整。

### 15.5 反馈链条

```mermaid
flowchart LR
    A["章节正文"] --> B["质量评估器"]
    B --> C{"风险信号强度"}
    C -->|"低"| D["不调整"]
    C -->|"中"| E["温和调整权重"]
    C -->|"高"| F["强力调整权重"]
    C -->|"极高"| G["转人工审核"]
    E --> H["下一章生成"]
    F --> H
    D --> H
    H --> A
```

### 15.6 模型接口

```python
class AIAssistant:
    def generate_config(self, description: str, schema: dict) -> dict:
        """根据描述生成配置。"""

    def analyze_style(self, sample_text: str) -> dict:
        """分析范文，输出风格参数。"""

    def evaluate_chapter(self, chapter: Chapter, context: dict) -> EvaluationResult:
        """评估一章，返回评分与调整建议。"""
```

### 15.7 场景诊断与修复

场景渲染后先诊断、再决定是否修复。诊断分两层：规则层便宜，检查短语重复、对话占比、动作重复与场景过短；大模型层按预算复核，给出证据句与严重度。

```mermaid
flowchart LR
    R[场景渲染] --> D[规则诊断]
    D --> L{大模型复核}
    L -->|开启| P[问题列表]
    L -->|关闭| P
    P --> S{严重度与预算}
    S -->|足够| W[带诊断重写]
    W --> V[复评]
    V -->|严重度下降| A[采用修复稿]
    V -->|未下降| O[保留原稿]
    S -->|不足| O
    A --> M[记账]
    O --> M
```

| 项目 | 说明 |
|:--|:--|
| 问题类型 | `repetition`、`dialogue_dominant`、`action_repeat`、`short_scene`、`location_mixed`、`prop_mismatch`、`hook_weak`、`pacing_slow` |
| 建议动作 | `rewrite_scene`、`replace_action`、`adjust_tuning`、`next_chapter_guidance` |
| 严重度 | 0 到 100，规则诊断按重复率、对话占比、动作占比换算 |
| 修复预算 | `diagnosis.repair_budget`，每章最多修复的场景数 |
| 修复轮数 | `review.max_passes`，每章最多执行几轮修复与复评 |
| 修复失败 | 场景文本未匹配或模型返回空时写入 `critiques[].repair_failures` |
| 整章回退 | 场景替换三级失败且 `review.chapter_repair` 开启时，回退整章重写 |
| 诊断预算 | `diagnosis.llm_budget`，每章最多调用大模型诊断的场景数 |
| 记账 | `critiques[].diagnosis` 记录问题、修复前后严重度与采用的动作 |

修复只对 `rewrite_scene` 生效。`replace_action`、`adjust_tuning`、`next_chapter_guidance` 目前只记录，不执行；它们留给行为树与调参流程，避免诊断器直接改动作或参数。

### 15.8 虚拟读者

编辑视角回答“这一章写得规整吗”，读者视角回答“我会不会点下一章”。虚拟读者按画像独立读同一章，输出评分、追读意愿、弃书点、下一章期待与一条带原文证据的评论。

```mermaid
flowchart LR
    C[章节正文] --> R1[追更党]
    C --> R2[通勤读者]
    C --> R3[细节党]
    R1 --> A[聚合报告]
    R2 --> A
    R3 --> A
    A --> S[追读率 · 弃书点 · 摘要]
    S --> F[feedback.jsonl 校准]
```

| 项目 | 说明 |
|:--|:--|
| 画像 | `config/global/readers.json`，包含偏好、容忍度与说话方式 |
| 独立评论 | 每个读者单独调用模型，输入同一章正文，不共享结论 |
| 聚合 | 平均分、追读率、弃书点分布、评论摘要；保留每条原始评论 |
| 模式 | `shadow` 默认只记录；`online` 才允许进入后续校准 |
| 频率 | `readers.interval`，默认每三章跑一次，控制成本 |
| 校准 | 真实反馈的追读率、人工编辑分与人工读者分分别对照三个视角，调整画像、提示词与 `readers.calibration` |

虚拟读者、编辑视角与市场评估的分工：

- 市场评估看结构：钩子、释放、字数、信息密度。
- 编辑按人设判断：给总分、结论、具体问题与修改建议，不套固定评分维度。
- 虚拟读者看读者反应：会不会追、在哪里弃、期待什么。

三者可以同时存在。编辑评审的总分可以按权重混入质量目标；虚拟读者的分数默认不进入质量目标与 bandit，先 shadow，积累与真实反馈的对照，再决定是否校准。

虚拟读者的边界：它由同一个模型扮演，评论会带模型的自洽性，不能替代真实读者。它的价值在于把“读者可能在哪里弃书”变成可聚合、可比较、可回归的信号。

### 15.9 三个评估视角

```mermaid
flowchart LR
    C[章节正文] --> M[市场评估<br/>程序结构]
    C --> E[编辑评审<br/>一个编辑人设]
    C --> R[虚拟读者<br/>多个读者人设]
    M --> O[质量目标]
    E -->|总分| O
    R -->|shadow 记录| S[弃书点 · 追读率]
    R -->|online 指导| N[下一章读者反馈]
```

| 视角 | 判断者 | 输出 | 是否进目标 |
|:--|:--|:--|:--|
| 市场评估 | 程序 | `retention`、`market_fit` 及结构指标 | 是 |
| 编辑评审 | 一个编辑人设，可指定模型 | 总分、结论、问题、建议 | 可选，按 `editorial.weight` 混合 |
| 虚拟读者 | 多个读者人设，可指定模型 | 阅读评分、追读意愿、弃书点、期待、评论 | 否，shadow 只记录 |

编辑与读者都用人物视角判断。编辑不输出「连贯性、多样性」这类固定维度，读者也不被要求按统一评分标准打分；两者各自给出自己的判断，聚合时保留原始意见。编辑的每个问题带原文引文、场景编号、问题类型与修复动作；场景编号由引文与场景正文的重合度补全。

`ReviewPipeline` 一次跑完三个视角，输出 `ReviewReport`：

```mermaid
flowchart LR
    C[章节正文] --> P[ReviewPipeline]
    P --> M[市场视角]
    P --> E[编辑视角]
    P --> R[读者视角]
    M --> I[统一问题列表]
    E --> I
    R --> I
    I --> X[RepairPlanner]
    X -->|rewrite_scene| S[场景修复]
    X -->|rewrite_chapter| H[整章修复]
    X -->|adjust_guidance| G[下一章反馈]
```

| 组件 | 职责 |
|:--|:--|
| `ReviewReport` | 章节号、三个视角、统一问题列表、修复记录、摘要、发布闸门 |
| `ReviewIssue` | 视角、类型、证据、严重度、建议、场景编号、原文引文、问题类型、修复动作、置信度 |
| `RepairPlanner` | 按 `repair_action` 把 `rewrite_scene`、`rewrite_chapter` 映射到修复动作；`adjust_guidance` 转成下一章反馈 |
| `BudgetTracker` | 按用途限制每章模型调用，记录延迟与失败；超限跳过对应视角 |
| 运行记录 | 评审摘要、预算、修复写入 `critiques[].review`、`critiques[].budget`、`critiques[].repairs` 与调参日志；`llm_stats` 记录场景、对白、编辑三路调用，状态接口返回最近五章趋势 |
| 章节报告 | 每章 `reports/{number}.json` 记录大纲、场景来源、动作、道具、时间、告警、评审、修复、预算与闸门 |

预算按用途分为 `render`、`diagnosis`、`editorial`、`readers`、`decision`。编辑与读者默认关闭；开启后按 `budget` 限制调用，超限不会中断章节，只会跳过对应视角并记录。

---

## 十六、接入层

| 方式 | 适用场景 | 技术选择 |
|:--|:--|:--|
| **命令行** | 开发调试、脚本批量生成 | argparse 加 rich |
| **REST 接口** | 前端集成、其他应用调用 | Fast接口 |
| **图形界面** | 个人创作、可视化操作 | tkinter 或 PyQt |

**核心指令**：

```text
generate                    生成一章
generate --count 10         批量生成
load-genre noir             加载类型包
set-style noir_cold         切换文风
reload-config               热加载配置

set-flag has_truth_sword true       设置全局标志
set-state lin_mo hp 50              修改角色状态
set-goal goal_never_again urgency 95  调整目标紧迫度
add-memory lin_mo mem_dock_sighting  添加记忆
set-phase conflict_escalation        强制切换叙事阶段

ai-gen-config "克苏鲁加赛博朋克世界"  生成配置包
ai-analyze-style sample.txt          分析范文风格
ai-evaluate 5                        评估第五章

export --format txt --output novel.txt   导出全部章节
```

**界面分区**：

| 区域 | 内容 |
|:--|:--|
| 配置中心 | 类型包、文风、配置加载与保存、模型辅助入口 |
| 创作控制台 | 当前进度、叙事阶段、累计字数、生成按钮 |
| 目标面板 | 每个角色的目标、状态、紧迫度、禁忌 |
| 记忆面板 | 每个角色的记忆条目、重要度、最近触发时间 |
| 需求面板 | 每个角色的需求值与阈值状态 |
| 预览区 | 当前章节正文，可编辑 |
| 状态栏 | 就绪状态、生成速度、错误提示 |

---

## 十七、错误处理与世界状态自检

### 17.1 错误分级

| 级别 | 说明 | 处理策略 |
|:--|:--|:--|
| **FATAL** | 引擎不能继续运行 | 保存检查点，报告错误，退出 |
| **ERROR** | 当前操作失败，可跳过 | 记录日志，跳过当前动作，继续下一个 |
| **WARNING** | 非理想但可接受 | 记录日志，继续执行 |

### 17.2 各层错误处理

| 层 | 情形 | 级别 | 处理 |
|:--|:--|:--|:--|
| 数据层 | 配置缺失或格式错误 | 启动阶段 FATAL，热加载阶段 ERROR | 热加载失败时保留旧配置 |
| 数据层 | 黑板键不存在 | WARNING | 返回空值，由调用方决定 |
| 数据层 | 模板未找到 | ERROR | 记录并跳过该动作 |
| 决策层 | 行为树解析失败 | 启动阶段 FATAL | 保存检查点并退出 |
| 决策层 | 行为树执行超时 | ERROR | 中断并记录该角色本轮无动作 |
| 决策层 | 条件表达式解析失败 | ERROR | 视为条件不满足 |
| 表达层 | 模板变量解析失败 | WARNING | 保留原始占位符 |
| 表达层 | 一致性校验发现矛盾 | WARNING | 自动修正 |
| 表达层 | 一致性校验发现禁忌违反 | ERROR | 阻止输出 |
| 世界层 | 传闻的源地点已不存在 | WARNING | 标记为孤立，仅保留在记忆中 |
| 模型模块 | 接口超时或不可用 | WARNING | 跳过本次评估，使用规则兜底 |
| 模型模块 | 返回格式不符合结构定义 | WARNING | 丢弃结果，使用上次评估值 |

### 17.3 实现约定

- 模块的公开方法返回 `Result[T]` 或抛出明确类型的异常。
- 日志使用 loguru，分级记录。
- 致命错误前调用 `save_checkpoint()`。

### 17.4 世界状态自检

长时间运行后，黑板可能积累静默错误。每 N 章（默认五）运行一次自检。

```mermaid
flowchart TD
    A["达到自检间隔"] --> B["数值完整性检查"]
    B --> C["引用完整性检查"]
    C --> D["世界模拟完整性检查"]
    D --> E["叙事完整性检查"]
    E --> F{"是否有失败项"}
    F -->|"否"| G["记录通过"]
    F -->|"是"| H{"是否可自动修复"}
    H -->|"是"| I["修复并记录 ERROR"]
    H -->|"否"| J["FATAL，保存检查点"]
    I --> K["连续三次同一项失败则升级人工审核"]
```

#### 17.4.1 断言规则

**数值完整性**

```
全部生命值、等级、物品数量大于等于零
全部好感度值在负一百到一百之间
sim_tick 单调递增
total_words 与已生成章节字数之和的误差小于 5%
```

**引用完整性**

```
全部角色的位置指向地图中存在的地点，或合法的移动状态
全部角色的行为树引用存在于行为树配置
全部角色物品栏中的物品存在于物品注册表
全部关系中的目标角色指向存在的角色
```

**世界模拟完整性**

```
全部活跃传闻的扩散半径大于等于零且不超过地图最大跳数
没有剩余刻数为负数的移动状态
没有重复的传闻标识
全部日程的刻区间合法
```

**叙事完整性**

```
当前卷的全部必需角色存在
全部伏笔的截止章大于当前章
已死亡角色未出现在活跃角色列表中
```

#### 17.4.2 修复策略

| 错误类型 | 策略 |
|:--|:--|
| 数值溢出 | 收敛到合法区间，记录 ERROR |
| 引用断裂 | 回退到角色的常驻地点，记录 ERROR |
| 语义矛盾 | 重置为「已到达」，记录 WARNING |
| 因果断裂 | 标记传闻为孤立，仅保留在记忆中，不再传播 |
| 不可自动修复 | FATAL，保存检查点，提示手动恢复 |

自检失败不阻塞生成，只记录与修复。连续三次在同一项失败时，升级为人工审核提示。

### 17.5 错误处理接口

```python
class ErrorHandler:
    def handle(self, error: EngineError) -> ErrorAction:
        """
        按错误级别决定处理动作。
        ErrorAction:
            continue_running, skip_current_action, save_and_exit, escalate_to_review
        """

    def run_self_check(self, blackboard: Blackboard) -> SelfCheckReport:
        """
        执行全部断言，返回失败项与修复结果。
        SelfCheckReport:
            passed: bool
            failures: list[dict]
            repairs: list[dict]
        """
```

---

## 十八、完整数据流示例

### 18.1 配置

```text
小说定义
  world: modern_urban
  power: none
  characters: noir/detective_lin, universal/informant
  style: noir_cold
  lexicons: noir
  templates: crime

侦探 林墨
  personality: bravery 0.4, sociability 0.3, curiosity 0.9, compassion 0.7
  goals
    goal_never_again（priority 10）
      statement: 上任搭档死在眼前。发誓不会再让任何人因为他的判断失误而死。
      activation: ally_in_danger → base_urgency 85
      taboo: fire_weapon, hesitate
    goal_find_truth（priority 8）
      statement: 任何谜题必须追到底，即使答案会伤害在乎的人。
    goal_keep_wall（priority 7）
      statement: 不交朋友。不信任人。把自己裹起来。
      taboo: seek_help, show_vulnerability, reveal_plan
  language_fingerprint
    preferred_verbs: 推测、判断、排除
    avoided_verbs: 觉得、大概
    pace: slow

线人 老周
  tier: 2
  personality: bravery 0.2
  memory
    上周林墨给他留了一笔钱，没说为什么
    三天前在码头看到一个不该出现的人

世界状态
  林墨在调查一桩失踪案。失踪者是老周的女儿。

本章时间
  凌晨 2:17，老周的修车铺。
  林墨破门而入。他收到了老周的最后一条消息："别来。但他们已经在了。"
```

### 18.2 生成过程

```mermaid
sequenceDiagram
    autonumber
    participant U as 用户
    participant O as 编排器
    participant N as 需求系统
    participant M as 记忆系统
    participant G as 目标系统
    participant B as 行为树
    participant E as 表达层
    participant BB as 黑板

    U->>O: 生成一章
    O->>BB: 章节号加一，本章时间跨度归零
    O->>N: 读取需求状态
    N-->>O: 真相需求 22，低于紧急阈值，安全需求 41，疲劳 62
    O->>M: 按当前场景匹配记忆
    M-->>O: 命中来源记忆 mem_partner_death，场景相似度 0.82
    O->>G: 收集激活目标并仲裁
    G-->>O: 主导 goal_never_again，约束 goal_keep_wall
    O->>B: 按主导目标定位子树
    B->>BB: 读取现场人数、角色状态、已知信息
    B-->>O: 动作序列，言语对峙
    O->>E: 提交动作序列与约束清单
    E->>BB: 查询模板、词库、语言指纹
    E->>E: 编织句间关系，应用风格过滤，校验一致性
    E-->>O: 章节正文
    O->>BB: 保存检查点与章节
    O-->>U: 返回章节
```

### 18.3 引擎产出

```text
修车铺的卷帘门半开着。灯光从底下漏出来——不是日光灯的那种白。是黄色的。手电筒的光。在晃。

林墨在门口站了五秒。

不是犹豫。是在数——地上三双脚印，门口两双，里面至少还有两双。五个人。最少。

他从腋下枪套里拔出枪。没有上膛。上膛有声。

修车铺里很安静。不是没人——是有人在等。

老周跪在升降机旁边。脸上有血。不多。嘴被堵着。他身后站着两个穿黑夹克的人——其中一个手里拿着扳手。老周自己的扳手。

老周看到林墨的时候，眼睛里的东西变了。不是希望。是恐惧。他在摇头。很轻。几乎看不见。

林墨把枪放在地上。

"放了他。"他说。

拿扳手的那个人笑了笑——不是觉得好笑。是觉得有意思。"就你一个人？"

"就我一个。"

那个人走到老周面前，蹲下来。扳手搁在老周的肩膀上——不是打。是放。像在挑一块肉。

"林警官。"他说。"我以为你学乖了。"

"我从来不学。"

后面有人动了。林墨听到了——皮靴踩在水泥地上的声音，从他的左后方靠近。他没有回头。他的眼睛里只有老周。

老周还在摇头。

林墨想起了一件事。很突然。不是现在的事。是两年前——另一个人，另一间修车铺。他的搭档躺在地上。和现在一样——嘴被堵着，脸上有血。他当时做了另一个选择。他开了枪。搭档死了。

不是因为他打偏了。是因为他开了枪。

扳手举起来了。

林墨开口。他的声音很轻——轻得不像是在对着五个人说话。像是只对着老周一个人。

"你女儿在第三码头。集装箱号 K-7742。她还活着。"

拿扳手的人停下了。

老周瞪大了眼睛。他的嘴被堵着。但他的眼睛在喊——你怎么知道的、你什么时候知道的、你为什么现在才说。

"我三天前就知道了。"林墨说。"我没告诉你——因为告诉你，你就会去。你去了，他们会跟着你找到她。"

拿扳手的人转过身。他的表情变了。不是愤怒——是惊讶。他没想到这个。

林墨看着他的眼睛。"你们在找的那批货——我知道在哪里。老周不知道。他女儿不知道。只有我知道。"

"你说谎。"

"我搭档死的那天——"林墨顿了一下。就一下。"我没说谎。我说了实话。他死了。"

修车铺里很静。

扳手放下来了。
```

### 18.4 决策链对照

| 段落 | 引擎做了什么 |
|:--|:--|
| "林墨在门口站了五秒。""不是犹豫。是在数——" | 编织器判定为因果：站与数之间省略连接词。语言指纹过滤：优先动词为推测、判断、排除，感官动词被排除，因此用「数」，不用「看」。句长上限 12 字，长句被切成短句。 |
| "不是日光灯的白。是黄色的。手电筒的光。在晃。" | 句式交替：纯描写、纯描写、主谓，三句结构不同。 |
| "他从腋下枪套里拔出枪。没有上膛。上膛有声。" | 编织器判定为因果：拔出之后说明不上膛的理由。"上膛有声"独立成句，给出理由而不解释。 |
| "不是希望。是恐惧。他在摇头。" | 潜台词：老周的摇头是对林墨说的，读者通过林墨的视角看到这个动作。两人各自保留着对方不知道的部分，老周不知道林墨已经找到女儿，林墨不知道这五个人要做什么。 |
| "他把枪放在地上。" | 目标系统：主导目标 goal_never_again 的禁忌包含 fire_weapon，动作候选中的开枪被移除。约束目标 goal_keep_wall 要求不示弱，因此他放下武器，但语气与姿态不退让。 |
| "我以为你学乖了。""我从来不学。" | 对话管理器：轮次竞争，语言指纹 pace 为 slow，发言之间插入沉默。情感寄存器 confinement 触发，短句，省略主语。 |
| "两年前——另一个人，另一间修车铺。" | 记忆系统：来源记忆 mem_partner_death 被场景相似度触发，插入闪回段落。触发由场景相似度决定，同一段记忆在别的场景不会被提起。 |
| "你女儿在第三码头。" | 目标反转：主导目标要求救人，禁忌排除了武力，手段收敛为信息交换。行为树在允许集合中产出言语对峙。 |
| "我三天前就知道了。我没告诉你。" | 信息不对称：老周记忆中有"林墨给他留了一笔钱"，读者由此推断这笔钱是后手。编排器不解释，让读者自己拼。 |
| "我搭档死的那天——我没说谎。我说了实话。他死了。" | 目标来源被引用。语言指纹 pace 为 slow，两个句号之间的停顿表示他不想说但必须说。 |
| "扳手放下来了。" | 编织器判定为高潮：末句独立成段，不加连接词。句长上限 12 字，一句收尾。冷硬派拒绝正义战胜式的收场，事情停在这一刻，扳手放下来了。 |

### 18.5 各机制的分工

| 机制 | 这一章中的贡献 |
|:--|:--|
| 目标系统 | 决定"救人"优先于"把自己裹起来"；通过禁忌移除开枪；通过约束目标限制语气与姿态 |
| 场景层 | 把救人具体化为「在五个人围攻下让老周活下来」；转折是林墨用信息换到主动；出口是双方各自知道了对方不知道的事 |
| 行为树 | 在允许的动作集合中产出言语对峙 |
| 记忆系统 | 提供闪回的素材与触发时机；机油与铁锈的气味触发来源记忆；提供"三天前就知道"这一信息的时间锚点 |
| 需求系统 | 真相需求 22，低于紧急阈值，因此提升 goal_find_truth 的紧迫度，使林墨在凌晨两点仍然行动；疲劳需求 62，尚未到达临界，因此不插入休息分支 |
| 作者意图 | 主题「真相与安宁能否兼得」在本章只呈现冲突，不给出结论；扳手作为意象出现两次 |
| 情绪曲线 | 本章强度从 0.3 升到 0.9 再回落到 0.5，对应场景的张力曲线 |
| 表达层 | 句式交替、编织器句间关系、语言指纹、对话轮次与潜台词 |
| 一致性校验器 | 确认林墨持有手枪、老周在场、现场人数与动作描述一致 |
| 世界层 | 本章是单层场景，五名角色同处一室，事件按同地点即刻分发；传闻与日程未参与 |

---

## 十九、测试策略

### 19.1 测试层级

| 层级 | 范围 | 工具 |
|:--|:--|:--|
| 单元测试 | 条件表达式求值、模板填充、权重归一化、目标仲裁、记忆匹配、需求衰减、阶段转换、伏笔评分、传闻扩散与版本选择、陷阱命中、实例结算、配置合并 | pytest |
| 集成测试 | 层与层之间的接口契约 | pytest |
| 端到端测试 | 完整生成一章，验证输出可读、字数达标、无矛盾 | pytest 加人工抽查 |
| 回归测试 | 固定种子下的输出比对 | pytest 加快照 |

### 19.2 关键断言

**目标系统**

```
同一组目标与同一场景下，仲裁结果确定且可复现
主导目标的禁忌集合正确出现在动作候选的排除列表中
约束目标的表达约束正确传递到风格过滤器与对话管理器
目标达成后按 on_complete 正确处理
```

**记忆系统**

```
场景相似度计算可复现
感官线索权重达标时直接触发，不参与相似度加权
同一记忆在冷却期内不重复触发
衰减后细节降为概要，条目不丢失
转述记忆的可信度按来源衰减
```

**需求系统**

```
需求值单调衰减，直到被满足行为提升
低于紧急阈值时关联目标紧迫度提升
低于临界阈值时强制分支被注入
需求值始终位于 0 到 100 之间
```

**行为树**

```
禁忌动作不出现在产出结果中
目标绑定失效时回退到默认子树
条件表达式解析失败时视为条件不满足
执行超时后中断并记录
```

**场景层**

```
场景目标由主导目标具体化，带有地点、人数与时间约束
场景判定未达成时调整阻碍后重新求值
场景出口写入黑板后，关系与物品同步更新
场景边界优先作为章节的自然断点
多场景章的场景之间生成转场句
```

**叙事结构**

```
阶段转换条件全部满足时，转换按优先级最高的一条执行
卷的 key_events 未全部完成时，对应事件权重被提升
伏笔评分达到 50 时权重提升，达到 75 时插入强制事件
分层伏笔的每一层单独评分，全部揭示后状态转为 reaped
误回收的伏笔保持 pending，在后续章节被真正回收
伏笔逾期后状态转为 overdue 并进入审核队列
强制汇合在剩余一章时投放强制事件
母题间距超过复现间隔时权重提升
情绪强度超过 0.7 连续三章时插入低强度章节
时间跳跃的区间不与卷的关键事件重叠
跳跃后的第一章生成概述段落
```

**叙述者可靠性**

```
忠实模式下，视角段落只呈现角色知道的内容
偏差模式下，叙述呈现与角色记忆一致，与黑板状态可以不一致
隐瞒模式下，被隐瞒的内容不进入视角段落，但世界层照常推进
叙述者可靠性在章节之间可以切换，同一章内保持不变
```

**世界层**

```
事件按同地点即刻、相邻地点延迟一刻的规则分发
感知强度低于 0.2 时忽略，0.2 到 0.6 时写入模糊记忆
传闻可信度每跳递减，低于 0.1 后不再传播
传闻变异产生新条目，原条目不受影响
T0 与 T1 不参与每刻模拟
层级升级一次最多跨一级，回退按未出场章数执行
远距离角色按频率降频，积压时刻被完整处理
角色死亡后行为树停止，记忆保留，物品按规则分配
```

**叙事陷阱**

```
反转事件命中后，动作参数与实际效果被替换
反转事件在 chapter_range 之外不触发
隐藏规则揭示后，主角认知槽写入对应条目
背叛事件触发后，关系值、行为树与层级同时更新
绝境条件下，资源按物品、规则、非常规分支的顺序消耗
事后重新解释只影响回顾段落，不修改历史章节文本
```

**无限流实例**

```
实例生成器排除最近三个实例用过的类型
难度按完成数量与发现率计算，结果可复现
实例内力量体系被限制时，能力查询返回空列表
结算按基础奖励与加成项计算
跨实例迁移只保留 KEEP 列表中的状态
```

**错误处理**

```
致命错误前检查点已保存
热加载失败时旧配置仍然生效
自检可以定位到具体断言项
可自动修复的错误修复后生成继续
连续三次同一项失败时升级为人工审核
```

**表达层**

```
渲染结果不含未填充的占位符
编织器不修改句子内容，只修改连接
句式交替规则被遵守
校验器报错时文本不被输出
```

### 19.3 不可自动化测试的内容

| 内容 | 原因 |
|:--|:--|
| 文学性 | 依赖主观判断 |
| 角色弧线的完整性 | 需要跨多章的整体视角 |
| 主题深度 | 缺少形式化标准 |
| 读者情绪的真实反应 | 需要真实读者 |

这些内容由人工抽查与质量评估器共同覆盖。

---

## 二十、技术选型

| 层级 | 推荐 | 说明 |
|:--|:--|:--|
| **语言** | Python 3.11 或更高版本 | 生态成熟，集成方便 |
| **配置格式** | JSON 加 JSON Schema | 人机可读，便于生成与校验 |
| **命令行** | argparse 加 rich | 标准库加美化输出 |
| **REST 接口** | Fast接口 | 性能好，自动生成文档 |
| **图形界面** | tkinter 或 PyQt | 按需选择 |
| **本地模型** | Ollama 加 Qwen2.5-7B | 质量评估与配置生成 |
| **云端模型** | DeepSeek 或 Open模型接口 | 高质量评估备用 |
| **持久化** | JSON 文件（默认），SQLite（可选） | 逐步增加配置项 |
| **日志** | loguru | 开箱即用 |
| **测试** | pytest | 行业标准 |

---

## 二十一、实现路线

```mermaid
flowchart LR
    P1["第一阶段：核心骨架<br/>配置加载与合并 · 黑板 · 行为树 · 模板引擎 · 主循环 · 命令行"]
    P2["第二阶段：动机系统<br/>目标系统 · 需求系统 · 记忆系统 · 目标绑定"]
    P3["第三阶段：叙事结构<br/>阶段机 · 卷 · 伏笔 · 汇合 · 作者意图 · 情绪曲线"]
    P4["第四阶段：场景层<br/>场景目标 · 阻碍 · 转折 · 出口 · 场景判定"]
    P5["第五阶段：世界层<br/>地图 · 事件总线 · 日程 · 传闻 · 非玩家角色分层"]
    P6["第六阶段：叙事陷阱<br/>反转事件 · 隐藏规则 · 背叛 · 绝境翻盘"]
    P7["第七阶段：实例系统<br/>实例生命周期 · Hub · 难度曲线 · 状态迁移"]
    P8["第八阶段：表达质量<br/>编织器 · 对话管理器 · 语言指纹 · 风格过滤器 · 一致性校验"]
    P9["第九阶段：反馈与接入<br/>质量评估器 · 权重调整 · 错误处理 · REST 接口 · 图形界面"]

    P1 --> P2 --> P3 --> P4 --> P5 --> P6 --> P7 --> P8 --> P9
```

---

## 附录 A：术语表

| 术语 | 定义 |
|:--|:--|
| **目标** | 角色长期持有的意图，包含优先级、激活条件、禁忌与来源 |
| **主导目标** | 决策权重最高的目标，决定本章要做什么 |
| **约束目标** | 处于激活状态但未主导的目标，限制做事的方式 |
| **禁忌** | 目标规定的禁止手段类别 |
| **需求** | 角色生理或心理的满足程度，随时间衰减，由行为满足 |
| **记忆条目** | 角色保存的一条经历或信息，带触发条件与重要度 |
| **来源记忆** | 与目标来源绑定的关键经历，触发时插入闪回 |
| **信息差** | 不同角色掌握的信息不一致，由此产生的叙事张力 |
| **行为树** | 层次化决策结构，把意图拆解为具体动作 |
| **目标绑定** | 行为树根节点与主导目标之间的映射 |
| **刻** | 模拟时间单位，一刻约等于游戏内一小时 |
| **黑板** | 运行时共享状态容器 |
| **叙事编排器** | 把离散的动作决策组织为连贯章节文本的组件 |
| **编织器** | 分析句间语义关系并调整连接方式的组件 |
| **风格过滤器** | 基于参数的规则文本处理器，调整句长、选词与标点 |
| **语言指纹** | 角色级的词汇与节奏偏好，作用于模板填充与对话渲染 |
| **一致性校验器** | 输出前检查逻辑矛盾的组件 |
| **检查点** | 恢复引擎状态所需的最小快照 |
| **卷** | 三到十五章的自包含故事子单元，包含子目标、伏笔与汇合点 |
| **阶段机** | 控制全书宏观阶段转换的有限状态机 |
| **伏笔** | 提前种下、延期回收的信息，带回收期限与候选回收动作 |
| **力量体系** | 角色能力的实现接口，引擎不内置具体体系 |
| **动作配置** | 定义动作的渲染策略、耗时与完成副作用的配置 |
| **世界层** | 多个角色同时存在时的模拟层，包含地图、时间、事件、日程与传闻 |
| **事件总线** | 在世界层中按距离分发事件的基础设施 |
| **传闻** | 通过地点扩散与角色携带传播的信息条目，带可信度与变异 |
| **非玩家角色分层** | 按叙事重要性把配角分为布景、反应式、有日程、完整四层 |
| **叙事优先级** | 多主角时决定当前视角归属的动态权重 |
| **场景** | 章内的叙事单位，包含目标、阻碍、转折与出口 |
| **场景目标** | 角色目标在当前地点与条件下的具体化 |
| **场景出口** | 场景结束时世界发生的变化 |
| **母题** | 反复出现的动作、场景或关系模式 |
| **意象** | 反复出现的具体事物，承载主题 |
| **情绪曲线** | 章节基调与强度的配置，影响描写密度与句式 |
| **感官线索** | 绕过场景相似度、直接触发记忆的嗅觉、听觉等线索 |
| **感知强度** | 角色接收事件的清晰程度，由距离、遮挡与状态决定 |
| **层级升降** | 非玩家角色在布景、反应式、有日程、完整四层之间的运行时变化 |
| **时间跳跃** | 章节之间不连续的时间跨度，可省略、概述或蒙太奇呈现 |
| **叙述者可靠性** | 叙述者呈现角色认知的忠实程度，分为忠实、偏差、隐瞒 |
| **叙事陷阱** | 在行为树输出端介入、替换动作结果的一类机制 |
| **反转事件** | 条件满足时，动作结果与角色预期相反 |
| **隐藏规则** | 表面规则之外的真实规则，揭示本身是叙事反转 |
| **背叛事件** | 一次性、不可逆的角色立场翻转 |
| **绝境翻盘** | 常规路径全部失败时启用的非常规叙事路径 |
| **实例** | 无限流中自包含的微型世界，有独立规则与结算 |
| **Hub** | 无限流中不随实例销毁的持久世界 |
| **难度曲线** | 按完成实例数量与隐藏规则发现率调整下一实例难度 |
| **自检** | 每若干章运行一次的断言集，检查黑板是否积累静默错误 |

## 附录 B：接口契约总览

```mermaid
flowchart LR
    UI["接入层"] -->|"用户指令"| ORCH["编排层"]
    ORCH -->|"节奏参数"| NEED["需求系统"]
    ORCH -->|"节奏参数"| GOAL["目标系统"]
    ORCH -->|"节奏参数"| MEM["记忆系统"]
    ORCH -->|"阶段与卷参数"| NARR["叙事结构"]

    NARR -->|"阶段系数与强度目标"| GOAL
    NARR -->|"强度目标与卷阶段"| SCENE["场景层"]
    SCENE -->|"场景边界与目标"| BT["行为树"]
    GOAL -->|"主导目标与约束目标"| BT
    NEED -->|"紧迫度修正与强制分支"| GOAL
    NEED -->|"强制分支"| BT
    MEM -->|"目标紧迫度修正"| GOAL
    MEM -->|"闪回与对话素材"| BT

    BT -->|"动作与事件"| WORLD["世界层"]
    WORLD -->|"感知结果与传闻"| BT
    BT -->|"动作序列"| TRAP["叙事陷阱"]
    TRAP -->|"覆盖后的结果"| EXP["表达层"]
    EXP -->|"读取模板与词库"| DATA["数据层"]
    BT <-->|"读写状态"| DATA

    ORCH -->|"实例参数"| INST["实例系统"]
    INST -->|"实例配置"| DATA

    ORCH -->|"章节与上下文"| MODEL["质量评估器"]
    MODEL -->|"评分与调整建议"| ORCH
```

| 调用方向 | 提供内容 | 返回内容 |
|:--|:--|:--|
| 数据层到决策层 | 黑板读写、词库查询、模板查询、配置查询 | 状态值、词库列表、模板文本、配置对象 |
| 叙事结构到目标系统 | 阶段系数与强度目标 | 目标紧迫度修正 |
| 叙事结构到场景层 | 强度目标、情绪与母题 | 场景基调与母题复现 |
| 场景层到行为树 | 场景边界与场景目标 | 动作序列 |
| 叙事结构到行为树 | 强度目标与卷阶段 | 分支可用性调整 |
| 需求系统到目标系统 | 紧急需求列表 | 目标紧迫度修正 |
| 记忆系统到目标系统 | 命中的记忆条目 | 目标紧迫度修正 |
| 目标系统到行为树 | 主导目标与约束目标 | 动作序列 |
| 行为树到世界层 | 动作与事件 | 感知结果与传闻 |
| 世界层到行为树 | 感知结果与传闻 | 条件判断依据 |
| 行为树到叙事陷阱 | 动作序列与黑板状态 | 是否命中、覆盖后的结果 |
| 叙事陷阱到表达层 | 覆盖后的动作结果 | 章节正文 |
| 编排层到实例系统 | 难度与历史记录 | 实例配置、结算结果 |
| 实例系统到数据层 | 实例配置与状态迁移 | 实例状态槽 |
| 行为树到表达层 | 动作结果 | 动作标识、参数、风格标签、实际耗时 |
| 表达层到数据层 | 模板与词库查询 | 模板文本、词库列表 |
| 编排层到质量评估器 | 章节文本与上下文 | 评分、风险信号、调整建议 |
| 接入层到编排层 | 用户指令 | 章节、引擎状态 |

---

## 十九、市场层

前十八章保证故事写得出、写得稳、写得像。市场层回答另一个问题：读者会不会点下一章。

市场层不改变叙事主链，它在主链两端加约束与记录：

```mermaid
flowchart LR
    R["recipe.json<br/>类型配方"] --> C["章节契约"]
    R --> B["节拍记账"]
    R --> G["成长账本"]
    C --> E["市场评估"]
    B --> E
    G --> E
    E --> O["质量目标"]
    O --> W["bandit 奖励"]
    W --> BT["行为树动作选择"]
```

### 19.1 类型配方

每个类型包用 `recipe.json` 声明自己的市场参数。配方描述内容，算法参数留在 `tuning.json`；算法参数仍在 `tuning.json`。

| 字段 | 作用 |
|:--|:--|
| `pace.words` | 目标字数，评估器据此判断本章是否写够 |
| `pace.scenes` | 目标场景数 |
| `pace.dialogue_ratio` | 目标对话比例 |
| `market.retention` | 该类型对追读的要求 |
| `market.flush_density` | 释放场景的密度 |
| `market.info_gap` | 信息差的浓度 |
| `market.relationship_tension` | 关系张力的权重 |
| `market.growth` | 是否启用成长账本 |
| `market.cost_actions` | 视为“付出代价”的动作类别 |
| `contract.opening_hook` | 是否强制开篇钩子 |
| `contract.mid_beats` | 中段最少类别变化次数 |
| `contract.closing_hook` | 是否强制章末钩子 |
| `beats.release_every` | 多少章必须释放一次 |

### 19.2 章节契约

章节契约检查三件事：

```mermaid
flowchart LR
    A["开篇 320 字"] --> H1{"钩子信号"}
    B["中段动作序列"] --> H2{"类别变化 ≥ N"}
    C["章末 260 字"] --> H3{"钩子信号"}
    H1 --> R["retention"]
    H2 --> R
    H3 --> R
```

钩子信号包括：问号、省略号、感叹号、转折词、数字。开篇钩子从 `opening_hooks` 池选择，优先与第一个场景的目标共享词组；没有匹配时按章轮换。钩子写进第一个场景的场景框，由场景渲染一起兑现，不单独成块。章末钩子从 `closing_hooks` 池轮换。运行器写入结构标记，契约优先读结构标记，再退回文本信号。

契约承担结构作用，不计入评分。没有钩子的章节，评估器会在 `retention` 上直接扣分，并在风险信号里记 `opening_hook_missing` 或 `closing_hook_missing`。

### 19.3 节拍记账

情绪曲线给整章定基调，节拍记账给章内定释放。

```mermaid
flowchart LR
    L["BeatLedger"] -->|"距上次释放 ≥ release_every"| F["本章需要释放"]
    F --> S["第二个场景标记为 release"]
    S --> P["release_goals / release_obstacles"]
    P --> X["release_closes"]
    X --> L
```

释放场景与普通场景共用行为树与表达层，只是场景目标、阻碍与收束从释放池取。没有释放的章节会留下欠账，下一章继续要求释放；连续欠账会在 `market_fit` 上扣分。

### 19.4 成长账本

成长账本记录等级、资源、关系、状态与生命的变化，并检查变强的代价。

| 检查 | 违规信号 |
|:--|:--|
| 单章等级跳级超过 `growth_max_jump` | `growth_jump_too_large` |
| 变强但没有掉血、掉资源、掉关系，也没有战斗类动作 | `growth_without_cost` |
| 等级高于每章期望等级 1 级以上 | `growth_ahead` |
| 等级低于每章期望等级 1 级以上 | `growth_behind` |

`growth` 只在 `recipe.market.growth` 为真时启用。无限流与都市系统启用，黑色侦探关闭。

### 19.5 市场评估

`MarketEvaluator` 输出两项分数，与文本四项一起进入质量目标。

| 分数 | 组成 |
|:--|:--|
| `retention` | 开篇钩子 25、章末钩子 30、中段推进 20、字数贴合 15、实体信息密度 10 |
| `market_fit` | 释放场景 40、场景数贴合 25、对话比例贴合 15、成长与代价 10、双场景以上释放 10 |

`objective` 的六项权重默认是：张力 0.15、连贯 0.20、多样 0.15、动机 0.10、追读 0.25、类型符合 0.15。

### 19.6 与市场反馈的边界

引擎能检查结构、节拍、字数、信息密度与成长代价，不能替代真实读者。市场层的职责是把“读者会不会追”拆成可检查的结构，让同一类型的不同章节可以比较、可以标定、可以回归。

外部反馈从 `projects/current/feedback.jsonl` 读取，每行一条：

```json
{"chapter": 3, "retention": 72, "market_fit": 65, "source": "platform", "comment": "开头太慢"}
```

`MarketEvaluator` 按 `market.feedback_weight` 把平台数据与结构分混合。没有反馈时只用结构分；反馈权重为 0 时退回纯结构分。反馈接入不需要改质量目标、bandit 与调参流程。

`uv run novel-engine feedback --input feedback.csv` 把平台导出的章节、追读、类型符合数据转成 JSONL；CSV 列名为 `chapter,retention,market_fit,source,comment`，非法行跳过。

`FeedbackCalibrator` 用真实反馈对照三个视角，输出三个偏差并写入 `critiques[].calibration`：

| 字段 | 计算 |
|:--|:--|
| `market_bias` | 真实 `retention` 减去市场视角的 `retention` |
| `reader_bias` | 真实 `retention` 减去读者追读率乘 100 |
| `editorial_bias` | 真实 `market_fit` 减去编辑总分 |

偏差为正，说明结构分或读者分低估了真实表现；偏差为负，说明高估。

人工反馈可以只给追读与类型符合，也可以同时给 `editorial` 与 `reader` 分。有标注时优先用人工分，没有时退回平台分。

偏差按章累计，用于调整 `objective` 权重、`editorial.weight` 与读者画像，不直接改分数。校准报告给出具体建议与结构化调整，例如提高 `objective.retention` 并补偿 `objective.variety`、调整 `editorial.weight`。建议写入 `critiques[].calibration`。

`uv run novel-engine feedback --input feedback.csv --apply` 会应用这些调整，保持权重之和为 1，并按 `reader_bias` 放宽或收紧 `readers.json` 的容忍度（字段名 `tolerance`）。没有真实反馈时，`baseline` 为 `none`，校准计算三个视角的分歧并给出提示，不调整权重。
