# 墨机 · 小说生成引擎设计文档

**项目**：`novel-engine`
**当前版本**：0.1.4
**文档状态**：与 `main` 分支实现同步
**适用范围**：引擎架构、模块职责、配置契约、运行时行为与扩展方式

本文描述引擎“为什么这样设计”与“现在怎样实现”。字段级清单见 [`README.md`](../README.md)，测试约定见 [`TESTING.md`](TESTING.md)，发布流程见 [`RELEASE.md`](RELEASE.md)。

阅读顺序建议：先读第一、二章建立整体模型，再按角色、世界、叙事、表达、编排、评审的顺序进入各层。每章末尾的接口小节给出该层对外的稳定契约。

---

## 一、定位

### 1.1 一句话定义

墨机是一套**目标驱动型中文小说生成引擎**：程序控制结构与一致性，配置决定内容，模型负责文字与辅助判断，人负责方向。

> **目标定义意图，行为树执行意图，记忆与信念提供判断的来处，需求与资源提供动机的去处，世界继续运行，叙事保持结构，表达负责呈现，评审负责把关。**

### 1.2 四个支柱与五个尺度

单个角色如何行动，由四个支柱回答四个问题：

| 支柱 | 职责 | 回答的问题 |
|:--|:--|:--|
| 目标系统 | 维护长期意图，决定此刻做什么 | 他要什么 |
| 行为树 | 把意图拆解为可执行动作 | 他怎么做 |
| 记忆系统 | 保存经历与信息，触发判断与台词 | 他记得什么 |
| 需求系统 | 维持生理与心理平衡，提供日常动机 | 他缺什么 |

支柱之间是刚性分工：目标系统负责“要什么”，行为树负责“怎么做”。行为树不判断意图，只在主导目标给定的范围内寻找动作；目标系统不产出动作，只决定优先级、禁忌与表达约束。

一个故事还需要五个尺度，四个支柱解决不了：

| 尺度 | 子系统 | 解决的问题 |
|:--|:--|:--|
| 认知 | 信念与意图 | 角色如何理解世界与他人 |
| 世界 | 地图、事件、关系、阵营、资源、经济 | 角色不在场时世界怎样继续 |
| 叙事 | 阶段、卷、伏笔、节拍、陷阱、实例 | 故事如何跨章推进 |
| 表达 | 模板、词库、编织、渲染 | 结构化决策如何变成可读正文 |
| 评审 | 市场、编辑、读者、修复 | 成稿是否达到可发布标准 |

### 1.3 设计原则

| 原则 | 含义 |
|:--|:--|
| 程序负责逻辑 | 目标仲裁、行为树求值、时间推进、冲突消解、一致性校验由确定性代码完成，结果可复现、可调试 |
| 数据负责内容 | 世界观、角色、目标、需求、动作、行为树、词库、模板、配方全部以 JSON 保存，换配置即换类型 |
| 模型负责文字 | 大模型可以渲染场景、写对白、写评审，但结构、状态与一致性由程序保证 |
| 模型辅助判断 | 模型可以评估质量、诊断场景、生成配置骨架，但不替代结构决策 |
| 人负责方向 | 用户设定参数、审核关键输出、干预生成方向、编辑正文 |
| 显式失败 | 配置错误、状态不一致、修复失败就地报告，不静默降级 |

### 1.4 能力边界

| 能做到 | 做不到 |
|:--|:--|
| 按目标优先级驱动角色行动，产出有动机的行为序列 | 产出超越配置与模板上限的文学性 |
| 让行为与经历、禁忌、需求、资源保持一致 | 自主构思超越配置范围的主题与价值判断 |
| 通过目标冲突产出“赢了但付出代价”的选择 | 在零配置的前提下生成内容 |
| 通过记忆、信念与信息差制造张力 | 替代作者完成审美判断 |
| 让非玩家角色在主角看不到的地方继续生活 | 保证每一章都达到同一文学高度 |

边界是设计选择，不是缺陷：引擎把“可控、可复现、可扩展”放在“自由发挥”之前。

### 1.5 与同类方案的对比

| 维度 | 纯模板生成 | 纯大模型生成 | 墨机 |
|:--|:--|:--|:--|
| 行为动机 | 无 | 有但不可控 | 有，由目标、需求、资源决定，可调试 |
| 逻辑一致性 | 高 | 低 | 高，程序强制校验 |
| 角色连续性 | 低 | 中 | 高，记忆与信念跨章保存 |
| 世界连续性 | 无 | 低 | 高，事件、关系、阵营、资源持续演化 |
| 文笔多样性 | 低 | 高 | 中高，词库轮换加风格参数加模型渲染 |
| 可控性 | 高 | 低 | 高，目标权重、禁忌与分数线均可调 |
| 扩展成本 | 高，改代码 | 低，改提示词 | 低，改配置；引擎只保留通用语义 |

---

## 二、系统架构

### 2.1 分层与包

引擎按职责分为十四个包。包之间只有单向依赖，方向由 `tests/test_architecture.py` 强制。

| 层 | 包 | 职责 |
|:--|:--|:--|
| 接入 | `access` | REST 接口、WebSocket、静态控制台 |
| 编排 | `orchestration` | 章节流水线、世界模拟、调度、结算、装配、检查点、干预 |
| 决策 | `decision` | 目标、需求、记忆、信念、行为树、力量体系、决策顾问 |
| 叙事 | `narrative` | 阶段、卷、伏笔、节拍、场景、陷阱、实例、情绪、跳跃 |
| 世界 | `world` | 地图、遮蔽、时间、事件、感知、关系、阵营、传闻、日程、资源、经济 |
| 行为 | `agency` | 非玩家角色计划、计划记忆、执行、反应、意图、对白 |
| 表达 | `expression` | 模板、词库、风格、编织、渲染、一致性、场景简报 |
| 评审 | `review` | 三视角评审、预算、校准、结构化问题、修复 |
| 市场 | `market` | 类型配方、章节契约、节拍记账、成长账本、市场评估、反馈 |
| 模型辅助 | `ai` | 配置生成、风格分析、质量评估、场景诊断、虚拟读者 |
| 数据 | `config` | 配置堆叠、合并、校验、仓库 |
| 运行时 | `core` | 黑板、条件、模型、随机、事件、地点、文本、动作类别 |
| 状态 | `state` | 道具账本、姓名登记、场景时钟 |
| 算法参数 | `tuning` | 参数模型、标定、日志、赌博机、边界 |

```mermaid
flowchart TB
    UI["接入层 access"]
    ORCH["编排层 orchestration"]
    DEC["决策层 decision"]
    NARR["叙事层 narrative"]
    WORLD["世界层 world"]
    AGENCY["行为层 agency"]
    EXP["表达层 expression"]
    REVIEW["评审层 review"]
    MARKET["市场层 market"]
    AI["模型辅助 ai"]
    DATA["数据层 config"]
    CORE["运行时 core"]
    STATE["状态层 state"]
    TUNING["算法参数 tuning"]

    UI --> ORCH
    ORCH --> DEC
    ORCH --> NARR
    ORCH --> WORLD
    ORCH --> AGENCY
    ORCH --> EXP
    ORCH --> REVIEW
    ORCH --> MARKET
    DEC --> CORE
    NARR --> CORE
    WORLD --> CORE
    AGENCY --> DEC
    AGENCY --> WORLD
    EXP --> CORE
    REVIEW --> MARKET
    AI --> DATA
    DATA --> CORE
    STATE --> CORE
    TUNING --> CORE
```

### 2.2 端到端数据流

一次章节生成经过七段处理，每段的输入输出都是确定的数据结构。

```mermaid
flowchart LR
    A["配置与状态"] --> B["叙事结构<br/>阶段 · 卷 · 大纲 · 节拍"]
    B --> C["角色认知<br/>目标 · 需求 · 记忆 · 信念"]
    C --> D["世界推进<br/>调度 · 结算 · 事件 · 关系"]
    D --> E["场景执行<br/>动作 · 效果 · 表达"]
    E --> F["章节装配<br/>块序列 · 字数 · 边界"]
    F --> G["评审与修复<br/>市场 · 编辑 · 读者 · 可发布判定"]
    G --> H["持久化与报告"]
```

### 2.3 决策主链

从叙事结构到动作执行，主链如下：

```mermaid
flowchart LR
    A["阶段与卷"] --> B["目标激活与仲裁"]
    B --> C["计划与节拍"]
    C --> D["行为树求值"]
    D --> E["动作"]
    E --> F["效果与世界同步"]
    F --> G["表达与渲染"]
    B -.->|"禁忌与表达约束"| G
```

目标系统只决定优先级、禁忌与表达约束，不产出动作；行为树只在主导目标给定的范围内寻找动作。

### 2.4 模型的接入位置

模型不是主链的一环，而是可替换的旁路与渲染器：

| 用途 | 位置 | 是否必需 |
|:--|:--|:--|
| 场景渲染 | 表达层，`renderer: llm` 时启用 | 否，默认模板 |
| 非玩家角色对白 | 行为层，独立预算 | 否，模板回退 |
| 编辑评审 | 评审层，人设提示 | 否，可关闭 |
| 虚拟读者 | 评审层，人设提示 | 否，可关闭 |
| 场景诊断 | 模型辅助，异步 | 否 |
| 配置生成 | 模型辅助，离线 | 否 |
| 风格分析 | 模型辅助，离线 | 否 |

模型接入支持多模型、思考模式、重试、回退与缓存。模型不可用时，引擎回退到模板与确定性逻辑，并在统计中记录。

### 2.5 包依赖规则

依赖方向由测试固定：

| 包 | 不得依赖 |
|:--|:--|
| `world` | `agency`、`expression`、`review`、`orchestration` |
| `decision` | `world`、`agency`、`orchestration`、`review` |
| `agency` | `world` 可读，但不得依赖 `orchestration`、`review` |
| `expression` | `world`、`agency`、`orchestration`、`review` |
| `state` | `world`、`agency`、`orchestration`、`review` |
| `narrative` | `agency`、`orchestration`、`review` |

新增依赖前先确认方向；违反时 `pytest tests/test_architecture.py` 直接失败。

### 2.6 通用性边界

引擎代码只包含通用机制：状态、目标、需求、记忆、信念、行为树、计划、场景、表达、世界、评审与持久化。它不认识任何具体题材的目标编号、动作编号、地点、角色、资源或阵营。

题材差异全部放在配置包：

| 层 | 题材相关字段 |
|:--|:--|
| 世界 | 地点、连接、可见关系、时间、日程、传闻、感知范围、介质、遮蔽体、资源、经济、阵营 |
| 角色 | 姓名、称呼、阵营、目标、计划步骤、需求、记忆、语言指纹、感知 |
| 动作 | 动作编号、类别、标签、目标、完成效果、气味、响度、模板池 |
| 叙事 | 阶段、卷、伏笔、情绪曲线、时间跳跃、陷阱、实例、节拍 |
| 配方 | 字数、场景数、钩子、释放节拍、成长与市场参数 |
| 词库与模板 | 场景氛围、物件、对白、动作句式 |

引擎保留七个动作类别：`movement`、`dialogue`、`confrontation`、`combat`、`investigation`、`rest`、`action`。这是跨题材的通用语义，不是题材内容；配置可以用保留类别获得引擎语义，也可以自定义显示类别。

中文时间词、持有动词、姓名近形字规则属于语言层，所有中文类型共用。新增类型包时，引擎代码不需要改动；配置校验会报告缺失的模板池、未知动作、未知气味、未知类别、未知阵营、未知领地、未知资源、未知货币、未知意图标签与不存在的计划动作。

---

## 三、数据层

数据层回答三个问题：配置从哪里来、怎样合并、怎样验证。运行时状态不在这里，而在 `core` 的黑板与 `orchestration` 的持久化里。

### 3.1 配置堆叠

一份可运行的配置由若干层叠加而成。默认两层：

```mermaid
flowchart LR
    G["global<br/>通用全局配置"] --> S["stack<br/>类型包声明"]
    S --> GENRE["genres/xxx<br/>题材内容"]
    GENRE --> B["ConfigBundle"]
```

`config/global` 提供所有类型共用的默认值：算法参数、模型配置、读者画像、世界规则与通用词库。类型包只覆盖题材相关内容。

堆叠声明示例：

```json
{
  "name": "武侠",
  "config_stack": {
    "layers": [
      { "name": "global", "path": "../../global", "required": true },
      { "name": "genre", "path": "../wuxia", "required": true }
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
| `arrays: append` | 后加载层把列表追加到先加载层尾部 |
| `arrays: override` | 后加载层整体替换列表 |
| `objects: deep_merge` | 后加载层递归合并对象，同名字段覆盖 |
| `scalars: override` | 后加载层覆盖标量 |

### 3.2 分层职责

| 层 | 放什么 | 不放什么 |
|:--|:--|:--|
| `global` | 算法参数、模型、读者画像、通用世界规则、通用词库 | 具体角色、地点、动作编号、配方 |
| 类型包 | 角色、地点、动作、行为树、叙事结构、配方、模板、词库 | 引擎代码、算法参数 |

这条分工保证“换类型不改引擎，调算法不换内容”。

### 3.3 配置包结构

一个类型包通常包含：

```text
genres/wuxia/
├── meta.json              # 标识、主角、字数目标、阶段、章模式
├── world.json             # 世界地图、遮蔽体、时间、日程、传闻、感知、资源、经济、阵营、目标类别
├── characters.json        # 角色、目标、需求、记忆、语言指纹、阵营
├── actions.json           # 动作档案
├── behavior_trees.json    # 行为树
├── narrative.json         # 场景设置、场景文本、陷阱、视角
├── arcs.json              # 卷与伏笔
├── foreshadowing.json     # 伏笔登记
├── instances.json         # 无限流实例模板
├── recipe.json            # 类型配方：字数、场景数、钩子、释放节拍、成长、市场
├── style_profiles.json    # 文风：句长、词库、意象、标点、编织
├── templates/             # 动作模板组
└── lexicon/               # 分级词库
```

### 3.4 配置模型

配置模型分两类：

- **结构化字段**：引擎理解的字段，带类型、范围与校验，例如 `ActionProfile.category`、`CharacterConfig.tier`、`ResourceConfig.decay_per_tick`。
- **扩展字段**：`FlexibleModel` 允许额外字段，供类型包与模板自由携带，例如 `persistent`、`known`、`params`。

结构化字段是契约，扩展字段是自由度。引擎只读取契约字段；扩展字段由配置与模板消费。

### 3.5 动作与类别

动作是决策层与表达层之间的接口。行为树产出 `action_id`，表达层按 `action_id` 查找模板。

```json
{
  "action_profiles": {
    "confront_with_information": {
      "label": "用信息对峙",
      "category": "confrontation",
      "tags": ["confront", "information"],
      "target": "lao_zhou",
      "base_duration": 3,
      "min_duration": 1,
      "max_duration": 8,
      "default_template_pool": "confront",
      "goal_affinity": { "goal_find_truth": 1.2 },
      "completion_effects": [
        { "type": "lower_goal_urgency", "goal_id": "goal_find_truth", "amount": 10 },
        { "type": "add_memory", "owner": "lao_zhou", "content": "他知道了" }
      ]
    }
  }
}
```

引擎保留七个类别：

| 类别 | 语义 |
|:--|:--|
| `movement` | 改变地点，执行器处理目的地与耗时 |
| `dialogue` | 交谈，提高关系，触发对白渲染 |
| `confrontation` | 语言对抗，降低关系，触发对白渲染 |
| `combat` | 物理对抗，降低关系，广播可见事件 |
| `investigation` | 调查取证，受线索上限约束 |
| `rest` | 休整恢复 |
| `action` | 普通动作，无附加语义 |

动作档案的关键字段：

| 字段 | 语义 |
|:--|:--|
| `category` | 动作类别，决定引擎语义 |
| `tags` | 自由标签，行为树禁忌与意图规则按标签匹配 |
| `target` / `target_role` | 默认目标，或按角色定位目标 |
| `goal_affinity` | 目标编号到亲和度，决定计划里的主推动作 |
| `completion_effects` | 完成后的副作用 |
| `scene_effects` | 写入场景、标志位或角色状态 |
| `state_transition` | 实例切换时的状态槽迁移 |
| `scent` / `loudness` | 气味类型与响度，供感知通道使用 |
| `required_items` | 执行前置物品，缺件时行为树不选、执行器拒绝 |
| `consumes_items` | 执行后消耗的物品 |
| `default_template_pool` | 模板池，决定表达层选哪组模板 |

完成效果按类型分派：

| 作用 | 处理器 |
|:--|:--|
| 角色成长 | `add_progress`、`unlock_skill` |
| 状态变化 | `apply_status_effect`、`move_character`、`change_status` |
| 资源与经济 | `change_resource`、`buy`、`sell` |
| 目标与需求 | `raise_goal_urgency`、`lower_goal_urgency`、`satisfy_need` |
| 记忆与关系 | `add_memory`、`change_relationship` |
| 世界层 | `spawn_event`、`kill_character` |
| 叙事结构 | `reveal_hidden_rule`、`trigger_twist`、`force_convergence`、`set_flag` |

### 3.6 黑板与状态槽位

黑板是运行时唯一共享状态。按路径组织：

| 路径前缀 | 内容 |
|:--|:--|
| `characters.{id}.persistent` | 跨章保存：关系、资源、阵营、成长 |
| `characters.{id}.current` | 当前状态：位置、生命、状态效果、物品 |
| `characters.{id}.known` | 已知信息：事件、记忆、线索、规则 |
| `characters.{id}.goals` | 目标状态：激活、紧迫度、主导 |
| `characters.{id}.needs` | 需求状态：数值、紧急 |
| `beliefs.{id}` | 信念条目 |
| `intents.{observer}.{actor}` | 意图记录 |
| `relations` | 关系边 |
| `faction_reputation` | 阵营个人声望 |
| `economy.prices` | 资源价格 |
| `world_events` | 世界事件 |
| `rumors` | 传闻 |
| `flags` | 全局标志位 |
| `scene` | 当前场景快照 |

黑板支持路径读写、监听、快照与恢复。持久化时按分片写入，避免单文件过大。

### 3.7 持久化与检查点

一个项目按分片保存：

```text
projects/{book}/
├── .project.lock         # 文件锁
└── current/
    ├── project.json      # 索引与元信息
    ├── checkpoint.json   # 检查点快照
    ├── chapters/0001.json
    ├── reviews/0001.json
    ├── reports/0001.json
    ├── tuning.jsonl
    ├── feedback.jsonl
    └── runs.jsonl
```

| 机制 | 说明 |
|:--|:--|
| 原子替换 | 先写临时文件，再替换目标文件 |
| 文件锁 | 用 `filelock` 防止并发写 |
| 备份 | 替换前保留 `.bak` |
| 增量跳过 | 未变化的章节不重写 |
| 检查点 | 保存黑板快照，可恢复继续生成 |

### 3.8 校验

`config/validate.py` 在生成前报告配置缺口。错误分级：

| 级别 | 含义 | 例子 |
|:--|:--|:--|
| `error` | 不修复无法生成 | 模板池不存在、动作不存在、未知货币、阵营关系指向不存在的阵营 |
| `warning` | 能生成但可能不符合预期 | 地点类型没有氛围词库、资源临界目标不存在、自定义动作类别无引擎语义 |

校验覆盖：模板变量、模板池、行为树引用、动作类别、目标类别、计划动作、气味、阵营、领地、资源、经济、意图规则、场景地点类型。

### 3.9 随机与可复现

引擎只通过 `core/rng.py` 取随机值。同一个种子产生同一串结果。

| 用途 | 种子来源 |
|:--|:--|
| 行为树权重随机 | 全局种子 |
| 调度器打乱 | 全局种子与当前刻 |
| 价格漂移 | 全局种子与当前刻 |
| 传闻扩散 | 全局种子 |

复现一个章节需要：同一份配置、同一个种子、同一份初始状态。三者确定，结果确定。

### 3.10 力量体系

引擎不内置力量体系。每种体系实现统一接口，行为树的条件节点通过接口查询，不感知实现差异。

| 类型 | 说明 |
|:--|:--|
| `none` | 无成长 |
| `level_based` | 等级与经验 |
| `skill_based` | 技能与熟练 |
| `custom` | 用户实现 |

成长通过 `add_progress`、`unlock_skill` 写入，升级事件写入章节报告。

### 3.11 数据层接口

```python
class ConfigRepository:
    def load_stack(self, stack_id: str) -> ConfigBundle:
        """按堆叠声明合并层，返回配置包。"""

    def list_stacks(self) -> list[str]:
        """列出可用配置堆叠。"""


class Blackboard:
    def get(self, path: str = "", default: Any = None) -> Any: ...
    def set(self, path: str, value: Any) -> None: ...
    def snapshot(self) -> dict[str, Any]: ...
    def restore_checkpoint(self, data: dict[str, Any]) -> None: ...


def validate_bundle(bundle: ConfigBundle) -> GenreReport:
    """返回错误与警告列表。"""
```

---

## 四、角色认知

角色认知由六层组成：目标、需求、记忆、信念、意图、行为树。前四层回答“他为什么这样做”，后两层回答“他具体怎么做”。

```mermaid
flowchart LR
    G["目标"] --> A["仲裁"]
    N["需求"] --> A
    M["记忆"] --> A
    B["信念"] --> A
    I["意图"] --> A
    A --> T["行为树"]
    T --> P["计划"]
    P --> ACT["动作"]
    ACT --> G
```

### 4.1 目标

目标是角色长期意图的载体。

```json
{
  "id": "goal_find_truth",
  "statement": "查清码头的真相",
  "category": "investigate",
  "priority": 8,
  "lifetime": "persistent",
  "activation": { "base_urgency": 40, "conditions": [] },
  "scene_goals": ["确认船期", "找到证人"],
  "scene_goals_by_location": { "码头": ["查看货单"] },
  "plan_steps": [
    { "goal": "确认船期", "action": "investigate" },
    { "goal": "找到证人", "action": "travel" }
  ],
  "taboo": ["combat"],
  "completion": { "conditions": [{ "path": "flags.truth_found", "op": "==", "value": true }] }
}
```

| 字段 | 说明 |
|:--|:--|
| `priority` | 基础优先级，参与仲裁 |
| `lifetime` | `persistent` 跨章保留，`episode` 章节结束清理 |
| `category` | 目标类别，供类别学习与计划记忆使用 |
| `activation` | 激活条件与基础紧迫度 |
| `scene_goals` | 场景级目标，供场景规划与计划使用 |
| `plan_steps` | 多步计划，动作必须存在于动作档案 |
| `taboo` | 禁忌类别或标签，行为树过滤 |
| `completion` | 完成条件 |

**激活与仲裁**：每章开始时按条件激活目标，计算紧迫度。仲裁取紧迫度最高的未完成任务目标作为主导目标，同时输出禁忌动作集合与表达约束。

**紧迫度**由基础值、阶段系数、需求紧急度、记忆触发、阵营关系、资源临界共同决定。任一来源提高紧迫度，目标更容易成为主导。

**生命周期**：目标可以保持、完成、失败、放弃。完成的条件满足时写入标志位，后续叙事可以引用。

### 4.2 需求

需求维持角色的生理与心理平衡。

```json
{
  "id": "need_rest",
  "kind": "physiological",
  "value": 60,
  "decay": { "per_tick": 1 },
  "satisfy": ["rest"],
  "threshold": { "urgent": 30, "critical": 15 },
  "on_urgent": { "force_branch": "rest" },
  "on_critical": { "force_branch": "rest" }
}
```

| 字段 | 说明 |
|:--|:--|
| `kind` | 生理、安全、社交、尊重、心理 |
| `decay` | 每刻衰减量与条件 |
| `consumes` | 每刻消耗的资源，资源不足时需求加速下降 |
| `satisfy` | 能满足该需求的动作类别 |
| `threshold` | 紧急与危急阈值 |
| `on_urgent` / `on_critical` | 触发时的强制分支与权重修正 |

需求影响两处：行为树权重（紧急需求对应的动作倍率提高）与目标紧迫度（需求危急时相关目标更容易主导）。

### 4.3 记忆

记忆保存角色经历过或听说过的信息。

| 类型 | 来源 | 用途 |
|:--|:--|:--|
| `episodic` | 亲自经历 | 触发闪回、台词、判断 |
| `hearsay` | 他人转述 | 信息差、误判 |
| `inferred` | 自己推断 | 基于证据的结论 |
| `origin` | 初始设定 | 背景设定 |

```json
{
  "memory_id": "m_001",
  "type": "episodic",
  "tick": 12,
  "location": "第三码头",
  "participants": ["lin_mo", "lao_zhou"],
  "content": "老周在码头接受了钱",
  "importance": 70,
  "trigger": { "location_type": "dock", "keywords": ["码头"] },
  "effects": { "raise_goal_urgency": { "goal_find_truth": 8 } },
  "decay": { "enabled": true, "half_life": 40 }
}
```

记忆按 `importance` 与时间衰减。触发时匹配场景的地点类型、关键词与参与者，命中后写入场景简报，并执行 `effects`。

**信息差**：只有角色知道的记忆才会进入它的判断。主角不知道的事，不会出现在主角的正文里；非玩家角色知道的事，可以通过对白与传闻流出。

### 4.4 信念

记忆回答“发生过什么”，信念回答“世界现在是什么样”。

```json
{
  "subject": "location:heijiake",
  "value": "废弃仓库",
  "confidence": 0.9,
  "source": "witness",
  "tick": 12,
  "expires_tick": 40,
  "contested": true
}
```

| 字段 | 说明 |
|:--|:--|
| `subject` | 信念对象，例如 `location:heijiake`、`dead:heijiake` |
| `value` | 信念内容 |
| `confidence` | 置信度，零到一 |
| `source` | 来源角色 |
| `tick` | 写入时刻 |
| `expires_tick` | 失效时刻，为空表示不过期 |
| `contested` | 是否出现过冲突说法 |

修订规则：

| 情况 | 处理 |
|:--|:--|
| 新信念与旧信念一致 | 提高置信度 |
| 新信念置信度更高 | 替换旧值，标记冲突 |
| 新信念置信度更低 | 保留旧值，降低旧值置信度，标记冲突 |

计划使用信念而不是真实位置。角色追捕目标时前往它相信目标所在的地方，错失与误判由此产生。

传闻也会写入信念：角色所在地点的传闻按可信度乘以 `belief_settings.rumor_confidence` 写入，作为低置信度来源。传闻与直接观察使用同一套修订规则，置信度高的来源覆盖置信度低的来源。

**欺骗**：动作的完成效果 `plant_belief` 可以给目标角色写入一条信念，来源标记为行动者。目标角色会按这条信念行动，形成误导、嫁祸与错失。信念的修订规则对欺骗同样生效：后续的高置信度证据会覆盖假信念。

```json
{
  "type": "plant_belief",
  "target": "heijiake",
  "key": "location:lao_zhou",
  "value": "废弃仓库",
  "confidence": 0.9
}
```

### 4.5 意图

意图回答“对方想干什么”。两条来源合并：

| 来源 | 机制 |
|:--|:--|
| 规则 | `world.intent_rules` 按动作类别、标签、目标匹配 |
| 学习 | `world.intent_learning` 从历史计划估计动作类别与目标类别的共现 |

```json
{
  "intent_rules": [
    { "id": "attacked", "intent": "被攻击", "categories": ["combat"], "target_self": true, "hostile": true, "confidence": 0.7 }
  ],
  "intent_learning": {
    "enabled": true,
    "window": 40,
    "decay": 0.9,
    "min_evidence": 2,
    "labels": { "force": { "label": "被敌意针对", "hostile": true, "urgency": 12 } }
  }
}
```

| 机制 | 说明 |
|:--|:--|
| 证据 | 计划动作类别到目标类别的共现，按时间衰减 |
| 预测 | 观察到动作类别时取证据最强的目标类别 |
| 门限 | 证据条数达到 `min_evidence` 才预测 |
| 标签 | 目标类别到意图标签的映射 |

意图写入 `intents.{observer}.{actor}`。首次出现的敌意意图降低关系并提升紧迫度。

**伪装识别**：观察到的动作与已推断意图冲突时，观察者积累怀疑。友好意图遇到敌意动作提高怀疑，怀疑按 `world.deception.decay` 逐刻衰减，超过 `threshold` 写入认知简报。

```json
{
  "deception": { "enabled": true, "dissonance": 0.3, "decay": 0.98, "threshold": 0.6 }
}
```

怀疑不改变关系，只改变观察者对对方的判断。它让“口蜜腹剑”与“先礼后兵”在行为上可被读者察觉。

### 4.6 行为树

行为树把主导目标拆成可执行动作。

```mermaid
flowchart TD
    R["根节点"] --> S{"条件"}
    S -->|"成立"| A["动作"]
    S -->|"不成立"| W["加权随机"]
    W --> A1["动作一"]
    W --> A2["动作二"]
    W --> SEQ["序列"]
    SEQ --> C1["条件"] --> A3["动作三"]
```

| 节点 | 作用 |
|:--|:--|
| `Sequence` | 顺序执行子节点，一个失败则失败 |
| `Selector` | 顺序尝试子节点，一个成功则成功 |
| `GoalSelector` | 按主导目标选择子树 |
| `WeightedRandom` | 按权重随机选择子节点 |
| `Condition` | 求值条件表达式 |
| `Action` | 产出一个动作 |
| `Loop` | 在迭代上限内重复子节点 |

行为树支持目标绑定：`goal_bindings` 把目标编号映射到子树根，主导目标决定用哪棵树。没有绑定时使用默认动作池。

**条件表达式**支持路径、比较、集合、逻辑组合，以及角色、目标、需求、记忆、场景、力量体系对象。条件在 `_Context` 上求值，不直接访问黑板。

**权重**由基础权重、目标亲和、关系修正、需求修正、阶段系数、重复惩罚、赌博机倍率共同决定。每个动作都有软上限与硬上限，避免连续重复。

**时间推进**：动作有基础耗时，按距离、状态、工具修正。世界时间随动作推进，非玩家角色在同一时间轴上结算。

### 4.7 计划

计划把目标拆成三到四步意图。

```mermaid
flowchart LR
    G["主导目标"] --> P["规划器"]
    P --> S1["步骤一"]
    S1 --> S2["步骤二"]
    S2 --> S3["步骤三"]
    S3 --> E["执行器"]
    E --> M["计划记忆"]
    M --> P
```

| 组件 | 职责 |
|:--|:--|
| `PlanPlanner` | 按目标、配置计划步骤、亲和动作与计划记忆生成步骤 |
| `PlanExecutor` | 把当前步骤转成具体动作，处理移动与目标在场 |
| `PlanMemory` | 记录计划结果，按历史成功率选择动作 |

计划步骤的来源优先级：配置 `plan_steps` 高于默认计划，默认计划由场景目标与亲和动作组成。计划记忆按目标与类别加权，成功动作会被用于相似目标。

每个步骤可以声明 `alternatives`。规划器按计划记忆的成功率在主行动与备选之间选择，成功率达到一半才采用备选，否则使用主行动。计划失败会记录为失败结果，下一轮重新规划时优先选择成功率更高的动作。

步骤还可以声明 `when` 条件，条件按黑板与场景求值，不成立时整步跳过。全部步骤都被跳过时，该目标本轮不行动，角色保持待机。

```json
{
  "plan_steps": [
    { "goal": "有证人时询问", "action": "interrogate", "when": { "path": "scene.has_witness", "op": "==", "value": true } },
    { "goal": "总是查看", "action": "investigate" }
  ]
}
```

### 4.8 认知层接口

```python
class GoalSystem:
    def activate(self, character_id: str, scene: dict) -> None: ...
    def arbitrate(self, character_id: str) -> ArbitrationResult: ...
    def adjust_urgency(self, goal_id: str, amount: float, character_id: str) -> None: ...


class MemorySystem:
    def add(self, character_id: str, entry: dict) -> str: ...
    def match(self, character_id: str, scene: dict) -> list[MemoryHit]: ...
    def decay(self, character_id: str, ticks: int) -> None: ...
    def share(self, from_id: str, to_id: str, memory_id: str, reliability: float) -> str: ...


class BeliefSet:
    def hold(self, character_id: str, subject: str, value: Any, confidence: float, source: str) -> Belief: ...
    def query(self, character_id: str, subject: str) -> Belief | None: ...


class BehaviorTreeEngine:
    def run_for(self, character_id: str, goal: Any, constraints: Any, max_actions: int) -> list[ActionResult]: ...
    def run_action(self, action_id: str, character_id: str, goal: Any, constraints: Any) -> ActionResult: ...
```

---

## 五、世界

世界层回答“主角不在场时，世界怎样继续”。核心是：时间推进、事件传播、关系演化、资源约束、群体归属、意图判断与确定性结算。

```mermaid
flowchart TB
    T["时间"] --> EV["事件总线"]
    T --> SCH["调度器"]
    EV --> PER["感知"]
    EV --> REL["关系"]
    EV --> RUM["传闻"]
    EV --> FAC["阵营"]
    EV --> BEL["信念"]
    EV --> INT["意图"]
    SCH --> N["角色行动"]
    PER --> N
    REL --> N
    FAC --> N
    BEL --> N
    INT --> N
    N --> RS["回合结算"]
    RS --> E["效果"]
```

### 5.1 地图与几何

地图由地点、连接、可见关系与介质组成。

```json
{
  "world_map": {
    "locations": {
      "前厅": {
        "type": "room",
        "connections": { "后堂": 2, "庭院": 2 },
        "views": ["庭院"],
        "sealed": false,
        "media": { "sight": 1.0, "sound": 0.8, "scent": 0.6 }
      },
      "密室": { "type": "room", "sealed": true }
    }
  }
}
```

| 字段 | 说明 |
|:--|:--|
| `connections` | 相邻地点与移动耗时，单位为刻 |
| `views` | 可直接看见的地点，未声明时等于相邻地点 |
| `sealed` | 闭塞：视觉与气味为零，声音降为四分之一 |
| `media` | 逐通道透过率，范围零到一 |
| `x` / `y` | 平面坐标，用于计算方位与视野锥 |
| `elevation` | 地面高度 |
| `ceiling` | 顶面高度，为空表示开顶 |
| `obstructions` | 指向相邻地点的遮挡墙高度 |
| `placement_radius` | 角色未声明坐标时的站位半径 |

**距离**按连接权重求最短路径。**视线**沿 `views` 求最短跳数，受 `sight_hops` 限制。**声音与气味**沿 `connections` 传播，按 `media` 累乘。

**三维视线**：地点可以声明平面坐标、地面高度、顶面高度与遮挡墙。

```json
{
  "locations": {
    "前厅": {
      "x": 0,
      "y": 0,
      "elevation": 0,
      "ceiling": 4,
      "views": ["庭院", "后堂"],
      "obstructions": { "后堂": 2.4 }
    },
    "庭院": { "x": 10, "y": 0, "elevation": 0 },
    "阁楼": { "x": 10, "y": 10, "elevation": 6 }
  }
}
```

| 机制 | 说明 |
|:--|:--|
| 方位 | 由两点坐标计算方位角，判断是否在视野锥内 |
| 视野锥 | `perception.fov` 与角色 `current.facing` 共同决定可见方向 |
| 射线 | 观察者与目标的视线在中点插值，低于遮挡墙即被挡住 |
| 高度 | 目标地面更高时，射线抬高，可以越过矮墙 |
| 顶面 | 目标高出起点的顶面时，射线被顶面挡住 |
| 回退 | 未声明坐标与高度时，沿用可见关系与介质，行为与二维一致 |

视野锥与射线只在声明了坐标或高度时生效；没有三维数据的地点保持二维可见关系。

信号低于 `perception.medium_thresholds` 时判定为不可达。

**空间遮蔽**：除了砌在地图拓扑上的固定结构，世界上还有带位置、带尺寸、会移动的遮蔽体。人群、马车、雾墙、倒下的树干都属于这一类。

| 字段 | 说明 |
|:--|:--|
| `occluder_id` | 遮蔽体编号 |
| `x` / `y` | 平面位置 |
| `length` | 沿朝向的边长 |
| `width` | 与朝向垂直的边长 |
| `orientation` | 朝向角度，正北为零度，顺时针增加 |
| `height` | 自 `base` 向上的高度 |
| `base` | 底部世界高度 |
| `opacity` | 逐介质不透明度，范围零到一 |
| `mobile` | 是否会移动 |
| `label` | 可读名称，用于事件与简报 |
| `location` | 所在地点，用于投递消失事件 |
| `born` | 放置时刻 |
| `lifetime` | 生存刻数，为空表示常驻 |
| `drift` | 漂移路径、每刻速度与是否循环 |
| `openings` | 可穿透开孔，每项含宽度、偏移、下沿与高度 |

遮蔽体在水平面上是旋转矩形。求交先把线段换到遮蔽体的局部坐标，再按两个轴分别裁剪，得到进入与离开的参数；任一端点落在矩形内部时不遮挡。

信号沿两点连线穿过遮蔽体时，剩余强度乘以 `1 - opacity`。视线还要比较进入点的射线高度与遮蔽体顶面，射线高于顶面时不被挡住。长方形可以表达墙、床、马车与队伍，正方形等于过去的圆柱。

```mermaid
flowchart LR
    A["观察者"] --> R["连线"]
    B["目标"] --> R
    R --> C{"穿过遮蔽体"}
    C -->|"视线"| H{"射线低于顶面"}
    H -->|"是"| D["剩余强度乘以 一减不透明度"]
    H -->|"否"| P["保持强度"]
    C -->|"声音与气味"| D
```

```json
{
  "occluders": [
    {
      "occluder_id": "crowd",
      "x": 5,
      "y": 0,
      "radius": 1.2,
      "height": 2.0,
      "opacity": { "sight": 1.0, "sound": 0.25, "scent": 0.15 }
    }
  ]
}
```

遮蔽体写入黑板 `world.occluders`，因此随时间变化：

| 操作 | 含义 |
|:--|:--|
| `place_occluder` | 放下遮蔽体，可带生存刻数与漂移路径 |
| `move_occluder` | 移动遮蔽体，同时清除漂移 |
| `drift_occluder` | 改写漂移路径 |
| `shade_occluder` | 调整某一介质的不透明度 |
| `remove_occluder` | 移除遮蔽体 |

初始位置来自 `world.occluders` 配置。一旦写入黑板，状态以黑板为准，配置只提供起点。隔离推演中两个行动各自新增的遮蔽体按编号合并。

动作可以声明 `place_occluder`、`move_occluder`、`drift_occluder`、`shade_occluder` 与 `remove_occluder` 五种效果，表达人群散开、城门落下与雾气吹散。

**时间演化**：世界每推进一次时间，遮蔽体先按刻数重算位置，再移除活满生存刻数的遮蔽体。

| 机制 | 说明 |
|:--|:--|
| 漂移 | 路径按弧长等分，位置等于经过刻数乘以速度 |
| 循环 | 声明 `loop` 时沿路径循环，否则停在末点 |
| 生存 | `lifetime` 到达后遮蔽体消失，视线与声音恢复 |
| 事件 | 消失时广播 `occluder_gone`，内容为可读名称，所在地点为 `location` |
| 分块无关 | 位置是刻数的函数，时间跳跃分成几块结果相同 |

位置只由刻数决定，不累加增量，因此隔离推演回滚与时间跳跃分块都不会让遮蔽体漂到错误的位置。

```json
{
  "occluder_id": "cart",
  "born": 0,
  "lifetime": 12,
  "drift": { "path": [[5, 0], [5, 12], [9, 12]], "speed": 2, "loop": false }
}
```


**遮挡报告**：`PerceptionSystem.occlusion` 返回目标方向上的剩余强度与遮挡体编号，超出感知范围时不提供数值。角色因此知道那里看不透，而不必知道后面有什么。

**覆盖率**：遮蔽体不只衰减介质，还决定目标轮廓被挡住多少。

| 字段 | 说明 |
|:--|:--|
| `perception.body_height` / `body_width` | 目标身高与肩宽，与世界坐标同单位 |
| `perception.cover_hide_above` | 覆盖率超过该值时，敌对行动按不可见处理 |

覆盖率按加权面积求并。目标按身高与肩宽张成角矩形；每个遮蔽体在角空间里占据一块矩形，开孔从矩形中挖去，重叠处按透射率相乘，最后算加权面积占目标轮廓面积的比例。

| 规则 | 含义 |
|:--|:--|
| 并集 | 并排的遮蔽体各盖住目标一部分，覆盖率按并集计算，不重复累加 |
| 叠放 | 前后两块遮蔽体按透射率相乘，两块半透明板不等于一块板的透明度 |
| 半透明 | 不透明度直接加权，遮住一半轮廓的毛玻璃只遮蔽一半 |
| 前后 | 位于目标之后或覆盖不到目标的遮蔽体不计入 |
| 开孔 | 门与窗从轮廓中挖去，射线穿过开孔时不计入遮挡 |
| 端点 | 目标站在遮蔽体内部时不算遮挡 |
| 朝向 | 角跨度由矩形四顶点求出，墙横过来挡得更严 |

`WorldMap.cover(observer, target)` 返回覆盖率，`WorldMap.attenuation(start, target, medium)` 返回射线穿过的剩余强度。

**站位**：角色可以声明 `current.x` 与 `current.y` 精确站位。未声明时引擎按地点半径 `placement_radius` 与角色编号的摘要算出固定方位，同一角色每次得到同一位置，同一地点内的掩体因此无需手工坐标即可生效。半径为零时全部回到地点中心。

覆盖率有三处消费：

| 位置 | 消费 |
|:--|:--|
| 感知 | 轮廓可见比例 `1 - 覆盖率` 乘以路径强度，得到感知强度后与阈值比较 |
| 场景 | 场景状态给出 `cover`，渲染与决策读取 |
| 结算 | 敌对行动覆盖率超过 `cover_hide_above` 时不广播 `action_visible`，行动静默完成，覆盖率写入行动元数据 |

**衰减与覆盖率耦合**：路径强度只计介质透过率与静态遮挡，空间遮蔽体由覆盖率单独表达，两者在感知处相乘。

```text
感知强度 = 路径强度 × (1 - 覆盖率)
```

路径强度沿用 `sight_hops`、`media`、`sealed` 与三维射线；覆盖率计空间遮蔽体的轮廓与开孔。两个量各管一件事，避免同一块遮蔽被算两次。

### 5.2 时间

| 单位 | 换算 |
|:--|:--|
| 刻 | 最小时间片，使用浮点数 |
| 时段 | 两刻，十二时段一天 |
| 日 | 二十四刻 |
| 阶段 | 早、昼、晚、夜，由小时决定 |

时间只由主角行动推进。主角行动消耗刻，世界在同一时间范围内结算。非玩家角色不单独推进时间，但会在主角消耗的刻里完成自己的动作。

刻使用浮点数，动作耗时与时间窗口可以是任意小数。日与小时在显示时取整数，事件与行动区间保留精确时间戳。

**天气与环境**：天气按确定性概率在状态之间切换，影响三档感知范围与移动耗时。

```json
{
  "weather": {
    "enabled": true,
    "start": "clear",
    "transition": 0.2,
    "states": [
      { "id": "clear", "label": "晴", "sight": 1.0, "sound": 1.0, "scent": 1.0, "movement": 1.0 },
      { "id": "rain", "label": "雨", "sight": 0.7, "sound": 0.6, "scent": 0.5, "movement": 1.4 },
      { "id": "fog", "label": "雾", "sight": 0.3, "sound": 0.8, "scent": 0.6, "movement": 1.2 }
    ]
  }
}
```

| 字段 | 说明 |
|:--|:--|
| `start` | 初始状态，必须存在于 `states` |
| `transition` | 每刻切换状态的概率 |
| `sight` / `sound` / `scent` | 对三档感知范围的乘数 |
| `movement` | 对移动耗时的乘数 |

天气状态写入黑板 `weather.state`，切换使用全局种子，结果可复现。场景简报的时钟标记附带天气。

### 5.3 事件与感知

事件按距离与传播规则分发：

| 事件 | 产生者 | 传播 |
|:--|:--|:--|
| `action_visible` | 主角调查、对抗、战斗 | 同地即刻，相邻延迟一刻 |
| `npc_action` | 非玩家角色行动 | 同地即刻，相邻延迟一刻 |
| `npc_dialogue` | 非玩家角色对白 | 同地即刻 |
| `death` | 角色死亡 | 最高优先级，写入传闻 |
| `resource_critical` | 资源跌破临界 | 同地即刻 |
| `trap` | 叙事陷阱 | 同地即刻 |

每个事件带 `importance`。世界事件超过 `max_world_events`、角色已知事件超过 `max_known_events` 时，优先保留高重要性事件，并按时间顺序保留剩余部分。

**投递队列**：待投递事件保存在黑板 `events.pending`，每一项记录到期时刻、目标角色与事件。队列可由黑板快照完整恢复，隔离推演前后无需额外重建。

```json
{
  "events": {
    "pending": [
      { "tick": 12.0, "character": "lao_zhou", "event": { "event_id": "e1" } }
    ]
  }
}
```

捕获期间不写队列；合并完成后重放广播，队列由黑板与捕获结果共同重建。

事件可以声明 `causes`，记录导致它的事件编号。`EventBus.chain` 沿 `causes` 反查，从当前事件回溯到根因，形成因果链。因果链用于复盘、评审与叙事解释，不改变传播规则。

```json
{
  "event_id": "ev_fight",
  "type": "npc_action",
  "causes": ["ev_insult", "ev_rumor"]
}
```

**感知通道**：

| 通道 | 判定 |
|:--|:--|
| 视觉 | 距离与视线跳数均在范围内，方位在视野锥内，射线未被遮挡，空间遮蔽后信号仍达到阈值 |
| 听觉 | 距离不超过听觉范围乘以响度，且空间遮蔽后信号仍达到阈值 |
| 嗅觉 | 距离不超过嗅觉范围，气味类型允许，且空间遮蔽后信号仍达到阈值 |

夜间修正按 `night_penalty` 降低视觉与听觉；状态修正按 `status_penalties` 降低范围。

**警戒与朝向**：`characters.{id}.current.alertness` 缩放三档范围，范围为零时等于失去感知。`world.alertness` 给出全局默认值。`world.facing_enabled` 开启后，角色的 `current.facing` 与地点的 `view_directions` 共同决定可见方向。

**拓扑遮蔽与空间遮蔽**：`WorldLayer.block_path` 与 `open_path` 临时封闭或打开一条可见边，写入黑板 `occlusions`，表达门开关、落闸与路障，属于地图拓扑。遮蔽体表达站在路上的东西，属于世界状态。两者在 `WorldMap.attenuation` 汇合，对信号强度共同生效。

### 5.4 关系与阵营

关系是有向边：

```json
{
  "source": "lin_mo",
  "target": "lao_zhou",
  "relation_type": "trust",
  "strength": 62,
  "debt": 0,
  "last_tick": 12,
  "history": [{ "tick": 12, "reason": "bribe", "strength": 62 }]
}
```

| 关系值 | 影响 |
|:--|:--|
| 大于 40 | 解锁帮忙、信任分支 |
| 小于负 40 | 解锁拒绝、敌意分支 |

**多维轴线**：关系可以是多维的。每条边带一组轴线值，类型包声明轴线与对应的语气、话题与回避项。

```json
{
  "relation_axes": [
    {
      "id": "fear",
      "label": "畏惧",
      "tone": "压着，句子短",
      "topics": ["眼前这一招"],
      "avoid": ["求"]
    },
    {
      "id": "respect",
      "label": "敬重",
      "tone": "客套而正式",
      "topics": ["规矩", "旧账"],
      "avoid": ["轻慢"]
    }
  ]
}
```

| 机制 | 说明 |
|:--|:--|
| 轴线写入 | 完成效果 `change_relationship` 带 `axis` 时写入对应轴线 |
| 主导轴线 | 取绝对值最大的轴线，决定对白语气 |
| 语气配置 | 每条轴线声明 `tone`、`topics`、`avoid` |
| 标量保留 | 没有轴线配置时，关系仍是单维强度 |

轴线让同一个关系强度产生不同的相处方式：畏惧与敬重都可能表现为客套，但话题与回避项不同。

**关系的两层模型**：每条关系有当前态度与长期羁绊。

| 层 | 含义 | 作用 |
|:--|:--|:--|
| `strength` | 当前态度，随每次互动变化 | 行为树权重、对白语气 |
| `bond` | 长期羁绊，互动后缓慢靠近当前态度 | 关系冷却的落点，重逢的依据 |

```mermaid
flowchart LR
    I["互动"] --> S["当前态度"]
    I -->|"bond 向 strength 靠近"| B["长期羁绊"]
    T["静默"] -->|"strength 向 bond 回落"| B
    T -->|"bond 极慢冷却"| Z["缓慢淡出"]
    B -->|"重逢时仍在"| R["关系延续"]
```

```json
{
  "relation_decay": {
    "enabled": true,
    "per_tick": 0.05,
    "bond_per_tick": 0.002,
    "bond_follow": 0.25,
    "idle_ticks": 48,
    "floor": 0
  }
}
```

| 字段 | 说明 |
|:--|:--|
| `per_tick` | 静默时当前态度向羁绊回落的速率 |
| `bond_per_tick` | 羁绊自身的冷却速率，通常远小于 `per_tick` |
| `bond_follow` | 每次互动后羁绊向当前态度靠近的比例 |
| `idle_ticks` | 静默多少刻后开始冷却 |
| `floor` | 下限，低于它归零 |

深交的羁绊高，久别后当前态度回落到羁绊，重逢时关系仍在；一面之缘的羁绊低，久别后自然淡出。衰减只依赖时间，不依赖随机数，结果可复现。

阵营把角色组织成群体：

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

| 机制 | 说明 |
|:--|:--|
| 成员归属 | 角色 `faction` 声明，运行时 `current.faction` 覆盖 |
| 阵营关系 | 单向声明，反向取反 |
| 个人声望 | 角色在某阵营里的名望，独立于双边关系 |
| 态度合成 | 对白与反应把双边关系、阵营关系与个人声望按权重相加 |
| 领地 | 阵营占据的地点，可用于旅行目标与传闻扩散 |

攻击本阵营成员会降低攻击者在该阵营的声望。声望按负一百到一百截断，保留最近二十条历史。

**阵营演化**：`factions[].dynamics` 控制声望反馈、加入与退出。个人声望越过 `reputation_threshold` 后，阵营关系按 `reputation_to_stance` 移动，双向同步并保留历史。`join` 与 `leave` 修改成员的运行时归属，受 `join_enabled` 与 `leave_enabled` 限制。

**招募**：无阵营的角色在模拟中会被声望最高的阵营招募，招募线由 `recruit_threshold` 控制，受 `recruit_enabled` 限制。招募改变成员归属，阵营关系与个人声望随之参与态度合成。

**领地控制**：地点由在场成员与个人声望决定控制者。成员多、声望高的阵营占据该地；没有成员时回退到配置的 `territory`。控制者写入 `faction_control.{location}`，进入认知简报。

```mermaid
flowchart LR
    M["在场成员"] --> S["成员数加声望"]
    S --> W["控制者"]
    T["配置领地"] -->|"无人时回退"| W
    W --> B["认知简报"]
```

### 5.5 传闻

传闻按地点扩散、由角色携带、随传播衰减并可能变异。

```json
{
  "rumor_id": "r_ab12cd34",
  "content": "码头 tonight 有货",
  "origin": { "location": "第三码头", "tick": 8 },
  "path": ["第三码头", "醉生酒馆"],
  "current_reach": ["第三码头", "醉生酒馆"],
  "reliability": 0.8,
  "carriers": [],
  "mutations": [{ "type": "夸张", "tick": 9 }]
}
```

| 参数 | 说明 |
|:--|:--|
| `spread_probabilities` | 地点类型到扩散概率 |
| `reliability_decay` | 每跳可信度衰减表 |
| `base_mutation_rate` | 基础变异概率 |

可信度低于阈值时传闻淡出。主角听到的传闻进入 `known.events`，成为场景简报的素材。

### 5.6 资源与经济

资源是通用存量，引擎不认识“食物”“货币”这类题材词。

```json
{
  "resources": [
    {
      "id": "oxygen",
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

| 机制 | 说明 |
|:--|:--|
| 衰减 | 每刻按 `decay_per_tick` 变化 |
| 截断 | 按 `minimum` 与 `maximum` 夹取 |
| 临界 | 跌破 `critical_below` 发出告警，冷却后重复 |
| 告警效果 | 提升目标紧迫度、降低需求、广播事件 |

经济让资源可以交易：

```json
{
  "economy": {
    "enabled": true,
    "currency": "credits",
    "prices": { "ammo": 10, "medicine": 40 },
    "spread": 0.1,
    "drift": 0.02
  }
}
```

| 机制 | 说明 |
|:--|:--|
| 报价 | 买入价加 `spread`，卖出价减 `spread` |
| 买卖 | 完成效果 `buy` 与 `sell` 调用经济系统 |
| 余额 | 买入受货币约束，卖出受持有量约束 |
| 漂移 | 每刻按 `drift` 与种子确定性涨跌 |
| 供需 | 买入积累需求压力，卖出积累供给压力，价格按 `elasticity` 响应 |
| 回归 | `equilibrium` 给出目标价，价格每刻向目标回归 |
| 库存 | `stock_locations` 声明有库存的地点，买卖受库存约束 |
| 地点价格 | `stock_elasticity` 让库存多的地点价格更低 |

价格公式：`价格 = 价格 × (1 + 压力 × elasticity)`，再向 `equilibrium` 回归，再叠加确定性漂移，最后按上下限截断。压力每刻衰减。

**生产链**：`economy.production` 声明地点、投入、产出与周期。生产按周期运行，受库存约束。

```json
{
  "production": [
    {
      "id": "smelt",
      "location": "熔炉",
      "inputs": { "ore": 2 },
      "outputs": { "bar": 1 },
      "ticks": 1
    }
  ]
}
```

没有投入、只有产出的生产等于补货。生产与价格共同决定库存的流向：低价买入原料，生产后在高价地点卖出。

**商人竞争**：每个商人有独立库存、加价率与收价折让，同一地点可以有多名商人。

```json
{
  "merchants": [
    {
      "character": "lao_zhou",
      "resources": { "ammo": 2 },
      "capacity": 20,
      "markup": 0.0,
      "discount": 0.0,
      "stock": { "ammo": 5 }
    },
    {
      "character": "pharmacist",
      "resources": { "ammo": 1 },
      "capacity": 20,
      "markup": 0.5,
      "discount": 0.3,
      "stock": { "ammo": 3 }
    }
  ]
}
```

| 字段 | 说明 |
|:--|:--|
| `resources` | 每刻补货速率，补到自身库存 |
| `capacity` | 单个商人的库存上限 |
| `markup` | 卖出加价率 |
| `discount` | 买入折让率，越高收价越低 |
| `stock` | 初始库存 |

| 机制 | 说明 |
|:--|:--|
| 报价 | 买入价 = 基础价 × (1 + markup)；卖出价 = 基础价 × (1 − discount) |
| 选择 | 买入从最低价商人开始，卖出从最高价商人开始 |
| 拆分 | 单价低的商人库存不足时，余量转到次低商人 |
| 库存 | 每个商人的库存独立，买卖只影响成交商人 |
| 价差 | 最终报价再叠加市场 `spread` |

```mermaid
flowchart LR
    B["买家"] --> Q["按地点汇总商人报价"]
    Q --> L["按卖价升序"]
    L --> F["依次成交直到满足"]
    S["卖家"] --> Q2["按地点汇总商人报价"]
    Q2 --> H["按买价降序"]
    H --> F2["依次成交直到满足"]
```

商人没有独立行为树，只在所在地点补货与交易。竞争让同一件货物在不同摊位有不同价格，低价者优先成交。

### 5.7 日程

日程给非玩家角色提供默认轨迹。

```json
{
  "npc_schedules": {
    "lao_zhou": {
      "daily": [
        { "tick_range": [6, 12], "action": "work", "location": "老周修车铺" },
        { "tick_range": [12, 14], "action": "rest", "location": "醉生酒馆" }
      ],
      "overrides": [
        { "condition": { "path": "flags.raid", "op": "==", "value": true }, "action": "flee" }
      ]
    }
  }
}
```

日程只在角色空闲且没有主导计划时生效。覆盖条件优先于日常安排。

### 5.8 非玩家角色分层

| 层级 | 名称 | 模拟深度 | 每刻运行 |
|:--|:--|:--|:--|
| T0 | 布景 | 名字、位置、一句描述 | 否 |
| T1 | 反应式 | 响应表 | 否 |
| T2 | 有日程 | 日程、简化行为树、有限记忆 | 是 |
| T3 | 完整 | 目标、需求、信念、行为树、计划、阵营 | 是 |

模拟只遍历 T1 以上存活角色，排除当前视角角色。T0 只在主角到达时提供环境描写。

### 5.9 调度与结算

```mermaid
flowchart LR
    A["到期角色"] --> B["按优先级排序"]
    B --> C["同优先级按种子打乱"]
    C --> D["各自产出计划动作"]
    D --> E["结算器消解冲突"]
    E --> F["依次应用效果"]
```

| 参数 | 来源 | 说明 |
|:--|:--|:--|
| 频率 | 与主角的距离 | 同地每刻、相邻三刻、更远六刻 |
| 优先级 | 角色层级与视角权重 | 层级越高越先行动 |
| 打乱 | 全局种子与当前刻 | 同优先级内可复现 |

| 冲突 | 规则 |
|:--|:--|
| 同一目标 | `hostile_target: highest_priority` 时只有最高优先级生效，其余标记中断 |
| 物品争夺 | 动作 `params.claim` 声明 `kind` 与 `id`，同一物品只有优先级最高的行动获得 |
| 资源争夺 | 同类声明 `kind: resource`，同一资源只有优先级最高的行动获得 |
| 移动容量 | `movement_capacity` 大于零时，超过容量的目的地拒绝后续移动 |
| 锁定 | 敌对行动要求能看见目标，目标完全遮蔽时标记中断，理由写明 |
| 中断 | 计划步骤记为失败，触发 `npc.interrupted` 事件 |

**锁定**：敌对行动在执行前要求目标可感知。观察者到目标的覆盖率到达一时轮廓完全不可见，行动无法锁定，结算器把它标记为中断，理由是“目标被遮蔽，无法锁定”。

| 覆盖率 | 结果 |
|:--|:--|
| 小于静默阈值 | 行动照常，广播 `action_visible` |
| 大于等于静默阈值但小于一 | 行动照常，不广播 `action_visible` |
| 到达一 | 无法锁定，标记中断，记下目标方位，重规划 |

**搜索**：锁定失败的同时，观察者记下目标的方位，写入黑板 `world.awareness`，有效期由 `perception.search_ticks` 决定。知悉在有效期内时，即使轮廓仍被完全遮蔽也能锁定。于是掩体后的目标需要多花一个回合搜索，之后才能动手，不必由类型包另写搜索动作。

```json
{ "perception": { "search_ticks": 3, "cover_hide_above": 0.8 } }
```

**知悉**：角色记得某个目标的方位时，就是一条 `location:{目标}` 信念。搜索把它的置信度抬到 `belief_settings.direct_confidence`，来源留空表示亲眼所见。

| 参数 | 含义 |
|:--|:--|
| `perception.search_ticks` | 方位记忆能维持多少刻 |
| `perception.share_decay` | 每转告一次，置信度乘以这个系数 |
| `perception.lock_confidence` | 低于这个置信度就不足以锁定 |

**知悉传递**：同地的社交行动把说得出方位的信念告诉听者，置信度乘以 `share_decay`，来源标为告知者，时刻沿用最初观察的时刻。

| 规则 | 含义 |
|:--|:--|
| 同地 | 说话者与听者必须在同一地点 |
| 知道才能说 | 告知者自己的置信度与时效都要够 |
| 不告诉本人 | 听者自己就是目标时不写 |
| 转告 | 听来的人也能继续转告，置信度再降一档 |
| 时效 | 沿用最初观察的时刻，转告不刷新记忆 |
| 误传 | 假信念照样传递，只是置信度递减 |

知悉与信念共用一套结构，因此欺骗、转告、相互矛盾与 contested 标记都由信念系统处理。锁定判定读同一条信念，所以"记得目标在哪"与"敢不敢动手"不会互相矛盾。

```json
{
  "perception": { "search_ticks": 3, "share_decay": 0.8, "lock_confidence": 0.5 }
}
```

**中断叙述**：每次推进记录被中断的行动，含角色、动作、目标、理由、地点与时刻。执行主角行动时取走这些记录，只保留主角所在地点的那些，用全局词库 `common.interruption` 的句式写成一句叙述，作为注释块进入章节。视角外的中断不写。

| 词库 | 用途 |
|:--|:--|
| `common.interruption` | 中断句，变量 `character` 与 `reason` |
| `common.fallback` | 整章无内容时的兜底句，变量 `character` 与 `location` |

兜底句也从词库取，引擎代码不含正文句式。

自我目标与跨地点目标不参与锁定判定：自我目标没有遮蔽问题，跨地点行动由规划与移动规则处理。锁定判定是注入结算器的谓词，结算器本身不依赖感知实现。

**连续时间**：一次推进不再先走完整段时间再统一结算。调度器给出到期角色后，先按动作耗时建立时间线，再按完成时刻分片推进世界，同一时间窗口内的行动合并结算。

```mermaid
flowchart LR
    D["到期角色"] --> P["规划动作"]
    P --> T["按耗时建立时间线"]
    T --> W["推进到下一个完成时刻"]
    W --> R["同一窗口合并冲突"]
    R --> A["应用效果"]
    A --> T
```

| 参数 | 说明 |
|:--|:--|
| `simulation.window` | 时间窗口；为 0 时按精确端点结算，大于 0 时把相近端点合并 |
| 完成时刻 | 开始时刻加动作耗时 |
| 推进 | 每到一个完成时刻，世界推进相应刻数 |
| 冲突 | 同一窗口内先消解，再按优先级应用 |
| 事件 | 事件按完成时刻进入世界事件与已知事件 |
| 资源与关系 | 随每个分片推进，不再整段一次性结算 |

窗口为一刻时，每个完成时刻单独结算；窗口大于一时，相近完成的行动合并，同目标冲突在窗口内裁决。长时间行动先完成，短时间行动后完成，交错生效。

**浮点时间**：行动耗时、完成时刻、事件时间戳与行动区间使用浮点数。两个行动的完成时刻可以相差 0.1 刻，按精确时间排序。时间窗口也可以是分数。调参种子按千分刻取整，保证同一输入产生同一结果。

```json
{
  "simulation": { "window": 0.5 }
}
```

**严格物理时间**：行动记录连续起止区间，时间线收集全部端点，按精确时间排序。窗口为零时不做合并，每个端点单独推进；同一端点的事件按优先级合并。移动耗时也可以是分数。

```mermaid
flowchart LR
    A["行动一 0-1.5"] --> E["端点 1.5"]
    B["行动二 0-2.2"] --> F["端点 2.2"]
    C["行动三 0-0.8"] --> G["端点 0.8"]
    G --> H["按端点排序"]
    E --> H
    F --> H
    H --> I["逐端点推进"]
```

| 参数 | 说明 |
|:--|:--|
| 端点 | 行动的结束时刻 |
| 排序 | 按精确时间升序 |
| 窗口 | 为零时逐端点推进，大于零时合并相近端点 |
| 合并 | 同一端点的事件与冲突按优先级裁决 |
| 移动 | 距离乘以天气倍率，可以是分数 |

**严格并行**：每个行动记录开始与结束区间。区间重叠视为并发。同一目标或同一资源的冲突只在区间重叠时裁决，不重叠的行动各自生效。

```mermaid
flowchart LR
    A["行动一 0-3"] --> O["区间重叠"]
    B["行动二 1-2"] --> O
    O --> P["并行计数"]
    C["行动三 5-6"] --> N["无重叠"]
    N --> Q["各自生效"]
```

| 机制 | 说明 |
|:--|:--|
| 区间 | 开始时刻加动作耗时 |
| 重叠 | 两个区间相交即并发 |
| 冲突 | 只有重叠的敌意行动争同一目标 |
| 移动 | 只有重叠的移动争同一目的地容量 |
| 并行 | 重叠且未中断的行动计入 `parallel` |
| 事件 | 同一完成时刻的事件共享时间片 |

并行计数写入阶段报告。重叠的行动可以各自生效，冲突只在真正相交的时间片内裁决。

**效果隔离**：同一时间片内的并行行动各自在基础状态上推演，产生独立差异，再按优先级合并。冲突字段由优先级高的行动胜出。

```mermaid
flowchart LR
    G["同一窗口行动"] --> S["基础状态快照"]
    S --> A1["行动一推演"]
    S --> A2["行动二推演"]
    A1 --> D1["差异一"]
    A2 --> D2["差异二"]
    D1 --> M["按优先级合并"]
    D2 --> M
    M --> B["写回黑板"]
```

| 机制 | 说明 |
|:--|:--|
| 快照 | 每个行动从同一基础状态出发 |
| 差异 | 只记录变化路径，不覆盖未变化的字段 |
| 合并 | 按优先级升序叠加，高优先级后写 |
| 冲突 | 同一路径由最高优先级胜出 |
| 范围 | 地图、资源、关系、事件与信念全部按路径合并 |
| 列表 | 关系按起点终点、事件按编号、信念按对象、意图按标签合并 |
| 隔离 | `simulation.isolate` 控制，默认开启 |
| 计数 | 隔离推演的行动数写入 `isolated` |
| 缓存 | 每次推演前后重建派生索引，避免内存缓存泄漏 |

隔离对同一窗口内两个以上行动生效，包括被中断的行动。单个行动或关闭隔离时，按顺序直接应用。

**派生缓存**：各子系统把配置索引与关系边缓存在内存，并提供显式重建接口。世界层提供统一重建，隔离推演在每次替换状态后调用，合并完成后再调用一次。

| 系统 | 重建方法 |
|:--|:--|
| 阵营 | `FactionSystem.reload` |
| 资源 | `ResourceSystem.reload` |
| 经济 | `EconomySystem.reload` |
| 天气 | `WeatherSystem.reload` |
| 日程 | `ScheduleSystem.reload` |
| 传闻 | `RumorSystem.reload` |
| 感知 | `PerceptionSystem.reload` |
| 时间 | `WorldTime.reload` |
| 关系 | `RelationGraph.reload` |
| 地图 | `WorldMap.reload` |
| 事件总线 | `EventBus.reload` |
| 意图 | `IntentModel.reload` |
| 意图学习 | `IntentLearner.reload` |
| 事件队列 | 黑板 `events.pending`，随快照恢复 |
| 世界 | `WorldLayer.rebuild` |

隔离结果不依赖缓存的历史状态：替换快照后先重建，再从黑板读取。缓存只保存配置索引，不保存角色状态。

**视图生命周期**：只读视图在构造时建立缓存，重建时失效。地图的地点视图缓存同时跟踪实例覆盖对象的身份，实例切换时自动失效；事件队列的解析缓存按队列版本号失效。

| 视图 | 缓存 | 失效条件 |
|:--|:--|:--|
| 地点视图 | `WorldMap._views` | `WorldMap.reload` 或实例覆盖切换 |
| 投递队列 | `EventBus._pending_cache` | `EventBus.reload` 或队列写入 |

视图只保存规范化后的地点与事件对象，不保存会变化的业务状态。重建方法会清空缓存，隔离推演读取到的永远是当前快照对应的视图。

**监听失效**：每个系统监听自己的数据来源路径，变化时自动失效或重建。`config.revision` 由配置热加载递增，`relations` 由关系图自身写入时跳过，避免递归。黑板 `replace` 会通知路径监听，因此隔离推演替换快照时也会自动失效。

| 系统 | 监听路径 | 失效动作 |
|:--|:--|:--|
| 地图 | `instance.locations`、`config.revision` | 清空地点视图 |
| 事件 | `events.pending_version`、`config.revision` | 清空队列缓存 |
| 阵营 | `config.revision` | 重建阵营索引 |
| 资源 | `config.revision` | 重建资源定义 |
| 经济 | `config.revision` | 重建价格与商人索引 |
| 天气 | `config.revision` | 重建天气状态表 |
| 日程 | `config.revision` | 重建日程索引 |
| 传闻 | `config.revision` | 重建传闻参数 |
| 感知 | `config.revision` | 重建感知参数 |
| 时间 | `config.revision` | 重建时间参数 |
| 关系 | `relations` | 从黑板恢复关系边 |
| 意图 | `config.revision` | 重建意图规则 |

监听在构造时注册并返回注销句柄。系统通过 `ListenerScope` 集中保存句柄，销毁时一次注销。引擎重建前调用 `_close_runtime`，旧系统的监听全部移除，监听数量不随重建增长。

| 机制 | 说明 |
|:--|:--|
| 注册 | `Blackboard.watch` 返回注销句柄 |
| 作用域 | `ListenerScope` 集中保存句柄 |
| 注销 | `close` 反向调用句柄，可重复调用 |
| 重建 | `_close_runtime` 在 `_build_systems` 前注销旧系统 |
| 计数 | `Blackboard.listener_count` 查询监听数量 |
| 优先级 | `watch(..., priority)` 指定，高优先级先执行 |
| 同优先级 | 按注册顺序执行 |

监听可以指定优先级。高优先级先执行，同优先级按注册顺序。地图与事件使用 100，关系使用 90，其余为 0，保证失效顺序在复杂系统中可预测。

监听在写入方释放锁之后执行，回调收到状态副本，无法改动黑板。回调异常直接向上抛出，写入方在出错位置崩溃；跳过回调会让缓存长期过期，因此不做超时跳过与自动停用。

监听回调只做失效，不做业务计算，保证写入路径轻量。热加载重建系统时，旧监听先注销，新系统再注册，监听数量保持稳定。

```python
scope = ListenerScope()
scope.watch(blackboard, "instance.locations", invalidate, priority=100)
```

列表状态的合并按主键进行：关系边按起点与终点，世界事件与已知事件按事件编号，信念按对象，意图按标签，对白按说话人、听话人与时刻。这样两个行动各自新增的关系与事件不会互相覆盖。

**外部副作用**：推演期间的广播事件与章节事件先收集，不写入世界与外部通道。合并状态差异后，按优先级去重广播事件、重放章节事件，再统一发送。

```mermaid
flowchart LR
    G["同一窗口行动"] --> C["捕获广播与章节事件"]
    C --> M["合并状态差异"]
    M --> D["广播事件去重"]
    D --> B["写入世界事件"]
    M --> E["重放章节事件"]
    E --> O["发送到外部通道"]
```

| 机制 | 说明 |
|:--|:--|
| 捕获 | 推演期间的广播与章节事件只进收集器 |
| 去重 | 广播事件按 `event_id` 去重，保留最高优先级 |
| 重放 | 状态合并完成后统一发送 |
| 传闻 | 捕获期间不写传闻，重放时按事件类型补写 |
| 计数 | 重放的事件数写入 `side_effects` |

外部事件按合并后的状态发送，避免低优先级行动的事件先于高优先级行动的状态生效。

**阶段报告**：每次推进产出一份报告，记录刻数、到期角色、计划数、中断数、重规划数、并行数、隔离数、副作用数、生效数、事件数、资源告警与阶段顺序。报告只用于观测，不进入世界状态，不影响复现。

```python
simulation.report()
# {"ticks": 5, "due_agents": 3, "planned": 2, "interrupted": 1, "replanned": 1, "parallel": 2,
#  "isolated": 2, "side_effects": 3, "applied": 2, "events": 4, "resource_alerts": 1,
#  "phases": ["time", "settle", "decision", ...]}
```

**中断重规划**：结算器判定的中断不只放弃行动。编排层为同一目标重新生成计划，排除被中断的动作，重试一次。

```mermaid
flowchart LR
    I["行动被中断"] --> F["记录失败结果"]
    F --> R["同目标重新规划"]
    R -->|"排除原动作"| N["生成新步骤"]
    N -->|"有可用动作"| T["同回合重试"]
    N -->|"没有替代"| G["本轮待机"]
    T --> R2["计数 replanned"]
```

| 规则 | 说明 |
|:--|:--|
| 触发 | 结算器中断，或目标冲突 |
| 排除 | 被中断的动作不再出现 |
| 目标 | 沿用原目标编号 |
| 重试 | 每回合最多一次 |
| 计数 | `replanned` 进入阶段报告 |
| 失败 | 没有替代动作时本轮待机，不重复尝试 |

同一个种子与同一串输入产生同一个行动顺序与结算结果。

### 5.10 模拟循环

```mermaid
flowchart TD
    A["主角动作推进时间"] --> B["世界层推进"]
    B --> C["资源衰减与价格漂移"]
    C --> D["调度器到期角色"]
    D --> E["观察事件：信念与意图"]
    E --> F["目标激活与仲裁"]
    F --> G["计划与动作"]
    G --> H["回合结算"]
    H --> I["效果 · 关系 · 记忆 · 事件"]
    I --> J["主角 known.events"]
    J --> K["场景简报"]
```

| 环节 | 规则 |
|:--|:--|
| 参与角色 | T1 以上、存活、排除当前视角角色 |
| 计划 | 配置计划步骤优先，否则按目标与亲和动作生成三到四步 |
| 计划记忆 | 按目标与类别加权，成功动作用于相似目标 |
| 对白 | 两个非玩家角色交谈时单独渲染，写入 `npc_dialogues` |
| 交流 | 同地角色按概率交换最近事件，关系加一 |
| 叙事筛选 | 场景简报只取主角本章开始之后的事件 |
| 跳跃结算 | 时间跳跃按 `max_skip_ticks` 分块运行模拟，非玩家角色在跳跃期间继续行动 |
| 认知简报 | 场景简报包含阵营、资源、信念与意图摘要，受 `world.brief` 控制 |

### 5.11 死亡与物品

角色死亡时：

1. 行为树停止执行。
2. 记忆与信念保留。
3. 物品按 `inheritance` 分配。
4. 写入死亡事件，传播到同地与相邻地点。
5. 死亡进入传闻，可信度为一。

**自然死亡**：每刻检查 `current.hp`，归零即执行死亡流程。动作的 `change_hp` 效果负责削减生命。资源耗尽时，`resources[].on_depleted` 可以声明 `kill`，让缺氧气、缺补给的角色真正死亡。

物品冲突按主角、T3、T2、T1 的优先级解决。T0 不参与物品争夺。

### 5.12 世界层接口

```python
class WorldLayer:
    def tick(self, ticks: int) -> list[WorldEvent]: ...
    def broadcast(self, event: WorldEvent) -> None: ...
    def move(self, character_id: str, target_location: str) -> int: ...
    def get_present_characters(self, location: str) -> list[str]: ...
    def handle_death(self, character_id: str) -> None: ...
    def get_simulation_frequency(self, character_id: str) -> int: ...


class WorldMap:
    def distance(self, start: str, target: str) -> int: ...
    def views(self, location: str) -> dict[str, int]: ...
    def sight_signal(self, start: str, target: str, max_hops: int) -> float: ...
    def signal(self, start: str, target: str, medium: str) -> float: ...


class FactionSystem:
    def faction_of(self, character_id: str) -> str: ...
    def stance_between(self, source: str, target: str) -> float: ...
    def adjust_reputation(self, faction_id: str, character_id: str, delta: float) -> float: ...


class ResourceSystem:
    def get(self, character_id: str, resource_id: str) -> float: ...
    def adjust(self, character_id: str, resource_id: str, delta: float) -> float: ...
    def tick(self, ticks: int) -> list[ResourceAlert]: ...


class EconomySystem:
    def price(self, resource_id: str) -> float: ...
    def buy(self, character_id: str, resource_id: str, quantity: float) -> float: ...
    def sell(self, character_id: str, resource_id: str, quantity: float) -> float: ...
```

---

## 六、叙事

叙事层负责跨章节的结构：全书怎样分阶段，卷怎样推进，伏笔怎样埋与收，场景怎样组织，节拍怎样释放，结果怎样偏离预期。

```mermaid
flowchart TB
    L1["L1 全书<br/>阶段机"] --> L2["L2 卷<br/>子目标 · 伏笔 · 汇合"]
    L2 --> L3["L3 章节<br/>字数 · 强度 · 视角"]
    L3 --> L4["L4 场景<br/>目标 · 阻碍 · 转折 · 出口"]
    L4 --> P["节拍与动作"]
```

### 6.1 四层结构

| 层级 | 名称 | 跨度 | 控制什么 |
|:--|:--|:--|:--|
| L1 | 全书 | 全篇 | 宏观阶段，决定哪些目标与动作可用 |
| L2 | 卷 | 三到十五章 | 子目标、伏笔、汇合点 |
| L3 | 章节 | 一章 | 字数、强度、视角分配 |
| L4 | 场景 | 章内 | 目标、阻碍、转折、出口 |

叙事结构只约束结构与节奏，不写正文。正文由场景执行与表达层产出。

### 6.2 阶段机

```json
{
  "phases": [
    { "id": "setup", "name": "铺垫期", "goal_factor": 0.8 },
    { "id": "development", "name": "发展期", "goal_factor": 1.0 },
    { "id": "climax", "name": "高潮期", "goal_factor": 1.5 },
    { "id": "resolution", "name": "结局", "goal_factor": 0.6 }
  ],
  "phase_transitions": [
    { "from": "setup", "to": "development", "condition": { "path": "flags.inciting", "op": "==", "value": true } }
  ]
}
```

| 字段 | 说明 |
|:--|:--|
| `goal_factor` | 阶段对目标权重的整体倍率 |
| `phase_transitions` | 从当前阶段迁移到下一阶段的条件与优先级 |

阶段决定可用动作范围、冲突强度与释放节拍。阶段切换需要叙事理由，条件满足才迁移。

### 6.3 卷

```json
{
  "arcs": [
    {
      "id": "arc_dock",
      "name": "码头风云",
      "target_chapters": [1, 12],
      "required_characters": ["lin_mo", "lao_zhou"],
      "key_events": ["收到第一笔钱", "证人失踪"],
      "foreshadowing": { "plants": ["船期表"], "reaps": ["货单"] },
      "convergence": { "required": ["lin_mo", "heijiake"], "by_chapter": 10, "mechanism": "natural" }
    }
  ]
}
```

卷负责一段连续剧情的子目标、必需角色、关键事件与伏笔的埋收。卷结束时检查必需角色是否出现，未出现时标记为结构风险。

### 6.4 伏笔

```json
{
  "foreshadowing": [
    {
      "id": "fs_ledger",
      "content": "货单上的第三方签名",
      "planted_chapter": 2,
      "planted_by": "investigate",
      "reap_in_arc": "arc_dock",
      "deadline_chapter": 10,
      "candidate_actions": ["confront_with_information", "investigate"],
      "status": "pending"
    }
  ]
}
```

| 状态 | 含义 |
|:--|:--|
| `pending` | 已埋未收 |
| `reaped` | 已回收 |
| `overdue` | 超过截止章节 |
| `orphaned` | 埋设后没有回收路径 |

伏笔在埋设时登记，在回收动作命中时关闭。超过截止日期仍未回收时，评审层把它列为结构风险。

### 6.5 强制汇合

```json
{
  "convergence": {
    "required": ["lin_mo", "heijiake"],
    "by_chapter": 10,
    "mechanism": "forced"
  }
}
```

当必需角色在截止章节前没有自然相遇，编排器用强制汇合把他们带到同一地点。汇合可以自然发生，也可以显式强制；强制汇合会写入章节报告，供作者审查。

### 6.6 作者意图与情绪

作者意图定义主题、价值对立、母题与意象。

```json
{
  "authorial_intent": {
    "theme": "真相与代价",
    "value_opposition": [{ "pole_a": "真相", "pole_b": "安稳" }],
    "motifs": [{ "id": "water", "description": "水与船", "recurrence_interval": 6 }],
    "images": [{ "id": "ledger", "object": "货单", "meaning": "被记录的真相" }]
  }
}
```

母题按间隔在五到十章内重复一次，行为树在权重中读取母题紧迫度。情绪曲线给关键章节指定情绪与强度，场景收束时参考。

### 6.7 时间跳跃

```json
{
  "time_skips": [
    {
      "from_chapter": 5,
      "to_chapter": 6,
      "span": { "days": 30 },
      "render": "summary",
      "sync": ["needs", "relationships", "world_events"]
    }
  ]
}
```

时间跳跃允许跨章推进时间。跳跃时同步需求、关系与世界事件，避免角色状态与时间脱节。跳跃可以省略、摘要或蒙太奇呈现。

### 6.8 场景

场景是章内的叙事单位：

```json
{
  "scene_id": "s_001",
  "location": "第三码头",
  "goal": "确认船期",
  "obstacle": "货单被锁在柜子里",
  "participants": ["lin_mo", "lao_zhou"],
  "beats": ["接近柜台", "试探", "成交"],
  "turn": "货单是假的",
  "exit": "带着假货单离开"
}
```

| 字段 | 说明 |
|:--|:--|
| `goal` | 场景目标 |
| `obstacle` | 阻碍，决定张力 |
| `participants` | 在场角色 |
| `beats` | 节拍序列 |
| `turn` | 转折，结果偏离预期 |
| `exit` | 出口，场景如何结束 |

场景由编排器按章节来源生成。`narrative.chapter_source` 为 `outline` 时，场景按章节大纲与节拍生成，章节按字数结束；为 `simulated` 时，场景从局势认领，章节由目标里程碑结束。`simulated` 下把 `scene_settings.beats` 设为真时保留大纲用于节奏，场景目标仍来自局势。场景内的动作由行为树选择，动作之间由编织器连接。

#### 6.8.1 局势认领

`simulated` 从局势认领场景。局势是某一刻的局面：发生了什么、谁在场、下一步该做什么。`build_situation` 按固定顺序读取：

| 顺序 | 局面 | 判定 | 推荐类别 |
|:--|:--|:--|:--|
| 一 | `hostile_present` | 在场角色与主角关系低于 -40，或意图模型判定敌对，或阵营态度低于 -0.4 | `confrontation` |
| 二 | `threat_afoot` | 非玩家角色的计划当前步骤指向其他地点 | `movement` |
| 三 | `fresh_clue` | 主角感知游标之后出现可见事件 | `investigation` |
| 四 | `cost_due` | 生命不高于 25，或任一需求不高于 10 | `rest` |
| 五 | `calm` | 以上都不成立 | 空 |

局势读取感知事件时使用 `peek`，保留感知游标，同一事件可以在多次认领中复用。局势包含相关角色、地点、事件、计划目标、在场角色与紧迫度。

场景的目标与阻碍从 `scene_text.situation_goals` 与 `scene_text.situation_obstacles` 取模板，按 `kind` 与 `obstacle` 选择，填入 `{actor}`、`{location}`、`{event}`、`{goal}`。模板缺失时回退到原有目标池与阻碍规则。

```json
{
  "situation_goals": {
    "threat_afoot": ["赶在{actor}之前到{location}", "截住要去{location}的{actor}"],
    "hostile_present": ["当面戳穿{actor}的来意", "拖住{actor}，等增援到来"]
  },
  "situation_obstacles": {
    "distance": ["{location}还有段路，时间不等人"],
    "hostile_present": ["{actor}就在近处，任何动作都得先应付他"]
  }
}
```

场景的第一个动作从推荐类别中按行为树权重选取，后续动作回到行为树；`scene_settings.situation_boost` 提高推荐类别在候选中的权重。场景结算读取谈判结果：`metadata.negotiations` 里出现失败记为 `failure`，全部成功记为 `success`，目标角色在场而主角移动记为 `escape`。`situation_turns` 与 `situation_exits` 按结果取模板，把转折与出口写成预期与实际的差值。

平静局势下，单场动作超过 6 个且字数达到最低字数的四分之三时收束该场；局势回到平静且字数达到最低字数时结束本章。

#### 6.8.2 纯模拟

`chapter_source` 为 `simulated` 时，章节由目标里程碑结束；`scene_settings.beats` 为真时保留大纲与节拍用于节奏：

| 机制 | 规则 |
|:--|:--|
| 目标进度 | 主角动作完成后，按 `goal_affinity[主导目标]` 累加进度；动作被拒绝或谈判失败时不累加 |
| 里程碑 | 进度达到 `goals[].completion.target`（默认 4）即为到达；配合 `scene_settings.simulated_min_ratio` 保证本章篇幅 |
| 承诺账本 | 有局势的场景登记承诺，记录相关角色、地点、创建时刻与场景；场景结束时按结果标记回收 |
| 场景切分 | `simulated_scene_actions` 限制单场动作数，达到上限后按局势切场 |
| 时间推进 | 平静或代价局面下按 `situation_scan_ticks` 逐刻推进，直到出现新事件或非平静局面 |
| 章节结束 | 主导目标到达里程碑且篇幅达到下限比例，或主角生命不高于 20，或字数达到上限 |

承诺账本写入 `commitments`，状态视图的 `commitments` 与 `chapter.situation` 暴露当前承诺与局势。

### 6.9 章节大纲与节拍

章节生成前先产出大纲与节拍：

```mermaid
flowchart LR
    A["阶段与卷"] --> O["章节大纲"]
    O --> B["节拍序列"]
    B --> S["场景"]
    S --> A2["动作"]
```

| 组件 | 职责 |
|:--|:--|
| `OutlinePlanner` | 按阶段、卷、目标与场景设置生成章节大纲 |
| `Beat` | 一个节拍包含主推动作、目标、完成条件 |
| `BeatLedger` | 记录节拍完成、停滞与释放节奏 |

节拍按顺序推进。节拍的主推动作在行为树权重中提高，完成后记账。节拍停滞时编排器插入转折或收束。

`simulated` 打开 `scene_settings.beats` 时，节拍保留节奏职责：它提供目标、决策、代价与证据的分布，场景目标由局势认领。行为树不再被 `current_beat_action` 固定到某个动作，场景的第一个动作由局势类别决定。局势长期平静时，章首先逐刻推进世界时间，让世界自己产生新的计划与事件。`simulated` 未打开节拍时，章节边界由目标里程碑决定。

### 6.10 反转与隐藏规则

行为树产出“正常结果”，陷阱系统在结果端介入：

```mermaid
flowchart TD
    B["行为树产出动作"] --> T{"命中陷阱"}
    T -->|"否"| N["正常结果"]
    T -->|"是"| R["替换结果"]
    R --> R1["反转事件"]
    R --> R2["隐藏规则"]
    R --> R3["背叛事件"]
    R --> R4["绝境翻盘"]
```

| 类型 | 说明 |
|:--|:--|
| 反转事件 | 结果与预期相反，例如解药是假的 |
| 隐藏规则 | 揭示世界规则，例如镜像会吃人 |
| 背叛事件 | 立场翻转，例如盟友倒戈 |
| 绝境翻盘 | 非常规路径，例如用敌人武器反制 |

陷阱触发条件支持路径比较、章节范围与概率。触发后替换动作结果，并写入伏笔与标志位。

### 6.11 无限流实例

```json
{
  "instances": [
    {
      "instance_id": "inst_hospital",
      "instance_name": "急诊大厅",
      "difficulty": 5,
      "world_rules": {
        "surface_rule": "白天可以离开",
        "hidden_rules": [{ "id": "mirror", "content": "镜像会模仿并攻击" }]
      },
      "reward": { "base": { "points": 100 }, "hidden_rule_discovered": { "points": 300 } },
      "failure_consequence": { "death": "实例内死亡回到起点", "timeout": "扣除积分" }
    }
  ]
}
```

实例有生命周期、难度曲线、世界规则、奖励与失败后果。实例可以覆盖地图、关闭气味、限制力量体系。实例切换时按 `state_transition` 迁移状态槽。

### 6.12 叙事层接口

```python
class NarrativeStructure:
    def current_phase(self) -> str: ...
    def advance_phase(self, condition: dict) -> bool: ...
    def current_arc(self) -> dict | None: ...
    def check_convergence(self, chapter_no: int) -> dict | None: ...
    def check_twists(self, action: ActionResult) -> dict | None: ...
    def record_motif_action(self, action_id: str, tags: list[str], chapter_no: int) -> None: ...


class OutlinePlanner:
    def plan(self, chapter_no: int, scene_settings: dict) -> ChapterOutline: ...
```

---

## 七、表达

表达层把结构化决策变成可读正文。它不改变决策，只负责选模板、填变量、连段落、控风格与查矛盾。

```mermaid
flowchart LR
    A["动作与场景"] --> B["模板选择"]
    B --> C["变量填充"]
    C --> D["段落编排"]
    D --> E["编织与风格"]
    E --> F["约束修订"]
    F --> G["模型渲染"]
    G --> H["正文"]
```

### 7.1 组件

| 组件 | 职责 |
|:--|:--|
| 模板引擎 | 按动作、类别、标签、权重与冷却选择模板 |
| 词库 | 场景氛围、物件、对白、动作句式、比喻、声音 |
| 叙事编排器 | 把动作序列组织成段落与场景 |
| 编织器 | 用连接词与句式把段落连成流动文本 |
| 风格过滤器 | 按句长、标点、词库、意象调整表达 |
| 场景渲染器 | 把场景、目标、阻碍、转折写成正文 |
| 对话管理器 | 把对白节拍写成对话 |
| 一致性校验器 | 检查可形式化的矛盾 |
| 约束修订器 | 修订姓名、时间、地点、道具与物品归属 |
| 场景简报 | 把世界动态、已知事件、关系台词汇总为提示 |
| 大模型渲染器 | 在 `renderer: llm` 时把结构化内容写成正文 |

### 7.2 模板与变量

```json
{
  "confront_01": {
    "template_id": "confront_01",
    "category": "action",
    "template": "{char}盯着{target}，把{evidence}放在桌上。",
    "variables": {
      "char": { "source": "action.params.char", "required": true },
      "target": { "source": "action.params.target", "required": true },
      "evidence": { "source": "blackboard.flags.evidence_name", "required": false, "fallback": "那张纸" }
    },
    "conditions": [{ "path": "scene.tension", "op": ">=", "value": 50 }],
    "weight": 1.2,
    "cooldown_turns": 2,
    "variants": ["{char}盯着{target}，把{evidence}推过去。"]
  }
}
```

| 字段 | 说明 |
|:--|:--|
| `template` | 正文模板，`{name}` 为变量 |
| `variables` | 变量来源链，第一个非空值生效 |
| `conditions` | 模板适用条件 |
| `weight` | 选择权重 |
| `cooldown_turns` | 冷却回合 |
| `variants` | 同义变体，降低重复感 |

模板选择按动作编号与模板池过滤，再按条件、权重与冷却选择。没有可用模板时，编排器回退到默认句式。

### 7.3 词库与语言指纹

词库按分类组织：场景氛围、地点物件、对白、动作、比喻、声音、过渡。词库分级，按角色语言指纹与风格选择。

```json
{
  "lexicon": {
    "scene_atmospheres:dock": ["潮湿的风", "铁锈味", "远处汽笛"],
    "place_props:dock": ["货单", "绳结", "油布"],
    "confront_lines": ["你确定要现在说？", "这件事你瞒不住。"],
    "metaphors:water": ["像沉进黑水里", "像退潮后的礁石"]
  }
}
```

语言指纹保存角色的称呼、口头禅、句长偏好与回避词。对白与内心独白按指纹调整。

### 7.4 叙事编排

叙事编排器把动作序列切成场景与段落：

| 切分依据 | 处理 |
|:--|:--|
| 类别变化 | 新段落 |
| 地点变化 | 新场景 |
| 字数上限 | 强制收束 |
| 张力临界 | 转折或收束 |
| 节拍完成 | 场景收束 |

编排器保证每个场景有目标、阻碍与出口，避免连续同类别动作堆叠。

### 7.5 编织与风格

编织器负责段落之间的连接：

| 关系 | 处理 |
|:--|:--|
| `CAUSE` | 因果连接 |
| `PROGRESS` | 同类别推进 |
| `CONTRAST` | 类别对比，例如战斗后接对话 |
| `PARALLEL` | 并行推进 |
| `CLIMAX` | 高潮强化 |

风格过滤器按句长、标点比例、词库替换、意象密度调整句子。风格来自 `style_profiles.json`，可以按角色、场景或章节切换。

### 7.6 场景渲染与约束修订

场景渲染器把场景结构写成正文。渲染后执行约束修订：

| 约束 | 修订内容 |
|:--|:--|
| 姓名 | 统一称呼，避免近形字混用 |
| 时间 | 时刻与时段一致 |
| 地点 | 场景与角色位置一致 |
| 物件 | 提到的道具与账本一致 |
| 物品归属 | 持有者与道具账本一致 |

修订记录写入 `constraint_repairs`，评审层可以看到修订内容。

**场景简报**：渲染前把场景时钟、道具、姓名、节拍、上一场结尾、剩余节拍、世界动态、关系音色、认知摘要与旁听对话交给场景渲染。认知摘要由 `world.brief` 控制，包含阵营、资源、信念与意图；关闭某类信息时，简报不包含它。

### 7.7 对话

对话管理器按关系、语气、话题与回避项生成对白。

```json
{
  "dialogue_beats": [
    { "speaker": "lao_zhou", "listener": "lin_mo", "goal": "试探", "tone": "保留" },
    { "speaker": "lin_mo", "listener": "lao_zhou", "goal": "施压", "tone": "直接" }
  ]
}
```

非玩家角色对白使用独立预算，不占场景渲染预算。模型不可用时回退到关系模板。

每次对白写入双方的记忆，内容是“与谁谈过什么”。后续场景可以引用这段记忆，关系、阵营与个人声望决定下次见面的语气。

**谈判裁决**：对白可以带一次谈判判定。判定值是关系强度加确定性随机，达到阈值即成功。

```json
{
  "type": "negotiate",
  "target": "lao_zhou",
  "threshold": 50,
  "delta": 10,
  "success_flag": "deal_done",
  "failure_flag": "deal_refused"
}
```

| 字段 | 说明 |
|:--|:--|
| `threshold` | 判定线，默认 50 |
| `delta` | 成功时的关系增量，失败时扣除一半 |
| `success_flag` / `failure_flag` | 成功或失败时设置的全局标志 |

判定使用全局种子，结果可复现。谈判结果写入动作元数据，评审层可以看到成功与否。

**多轮议价**：一次判定可能不够，谈判可以分多轮报价，每轮目标抗拒度按 `concession` 下降。

```json
{
  "type": "negotiate_rounds",
  "target": "lao_zhou",
  "rounds": 3,
  "threshold": 50,
  "concession": 0.15,
  "gain": 5,
  "leverage": 1.0,
  "key": "credits",
  "delta": 10,
  "success_flag": "deal_done",
  "failure_flag": "deal_refused"
}
```

| 字段 | 说明 |
|:--|:--|
| `rounds` | 最大轮数 |
| `threshold` | 初始抗拒度 |
| `concession` | 每轮抗拒度下降比例 |
| `gain` | 每轮说服力增长 |
| `leverage` | 资源对说服力的权重 |
| `key` | 作为筹码的资源编号 |
| `delta` | 成功时的关系增量，失败扣除一半 |

每轮报价写入 `negotiations[].rounds`，包含轮次、报价与抗拒度。高关系或高筹码在前几轮成交，低关系会耗尽轮数。

**谈判情绪**：谈判者按轮次积累耐心、压力与让步。耐心耗尽或压力过高时退出，让步降低压力并提高成交可能。

```json
{
  "type": "negotiate_rounds",
  "target": "lao_zhou",
  "rounds": 5,
  "threshold": 50,
  "patience": 60,
  "patience_decay": 12,
  "pressure_gain": 8,
  "walkaway_pressure": 75,
  "concede_relief": 12,
  "concession_curve": [0.1, 0.2, 0.35]
}
```

| 字段 | 说明 |
|:--|:--|
| `patience` | 初始耐心 |
| `patience_decay` | 每轮耐心下降量 |
| `pressure_gain` | 每轮压力上升量 |
| `walkaway_pressure` | 压力上限，达到即退出 |
| `concede_relief` | 让步时压力回落量 |
| `concession_curve` | 每轮让步曲线，提供时覆盖固定 `concession` |

| 决策 | 条件 |
|:--|:--|
| `accept` | 报价达到抗拒度 |
| `concede` | 未成交但仍有轮次，压力回落 |
| `exit` | 耐心耗尽或压力过高 |
| `failure` | 轮次耗尽仍未成交 |

```mermaid
flowchart LR
    R["每轮报价"] --> U["耐心下降 · 压力上升 · 让步累计"]
    U --> A{"报价达到抗拒度"}
    A -->|"是"| OK["成交"]
    A -->|"否"| W{"耐心耗尽或压力过高"}
    W -->|"是"| OUT["退出"]
    W -->|"否"| C["让步 · 压力回落"]
    C --> R
```

状态写入 `negotiations.{actor}.{target}`，保留当前轮、耐心、压力、让步与结论。情绪随谈判推进变化，不再只由一次性判定决定。

### 7.8 一致性

一致性校验器只检查可形式化的矛盾：

| 检查 | 例子 |
|:--|:--|
| 目标禁忌 | 动作类别出现在目标禁忌里 |
| 角色状态 | 死亡角色仍在行动 |
| 物品归属 | 未持有某物却使用它 |
| 地点 | 角色不在场却参与对话 |
| 时间 | 事件发生在当前时刻之后 |

发现的矛盾写入评审问题，由修复流程处理。

### 7.9 模型渲染

`llm.renderer: llm` 时，场景与对白可以交给大模型渲染。

| 机制 | 说明 |
|:--|:--|
| 多模型 | 配置多个模型，按编号切换 |
| 思考模式 | `auto`、`enabled`、`disabled` |
| 重试与回退 | 失败重试，超限回退到模板 |
| 缓存 | 相同输入命中缓存，避免重复调用 |
| 预算 | 场景、对白、评审分别计量 |
| 统计 | 记录调用、延迟、失败与回退次数 |

模型只负责文字，不改变结构、状态与一致性。渲染结果仍要经过约束修订与评审。

### 7.10 表达层接口

```python
class ExpressionLayer:
    def render_action(self, action: ActionResult, board: Blackboard, constraints: Any) -> str: ...
    def render_scene(self, scene: dict, board: Blackboard) -> str: ...
    def build_brief(self, character_id: str, scene: dict) -> str: ...


class ConstraintRepairer:
    def repair(self, text: str, board: Blackboard) -> tuple[str, list[dict]]: ...


class Weaver:
    def connect(self, paragraphs: list[str], relations: list[str], style: StyleProfile) -> str: ...
```

---

## 八、编排

编排层负责把各层组织成一次章节生成，并处理边界、视角、干预、检查点与装配。

### 8.1 主循环

```mermaid
flowchart TD
    A["准备<br/>配置 · 叙事 · 场景设置"] --> B["章节大纲与节拍"]
    B --> C["执行场景"]
    C --> D{"场景结束"}
    D -->|"否"| C
    D -->|"是"| E{"章节边界"}
    E -->|"否"| C
    E -->|"是"| F["装配章节"]
    F --> G["评审与修复"]
    G --> H["持久化与报告"]
```

| 阶段 | 职责 |
|:--|:--|
| 准备 | 加载配置、恢复状态、构建系统、确定视角 |
| 局势 | 读取事件、计划、关系与需求，认领本章的第一个局面；平静时推进世界探测 |
| 大纲 | `outline` 按阶段、卷、目标与节拍生成章节大纲；`simulated` 按 `scene_settings.beats` 决定是否生成 |
| 执行 | 逐场景认领局势、选取动作、渲染正文、推进世界 |
| 收束 | 场景出口、章节收束、字数检查 |
| 装配 | 把块序列拼成章节，计算字数与统计 |
| 评审 | 三视角评审、可发布判断、修复规划 |
| 持久化 | 写章节、评审、报告，更新索引 |

### 8.2 块模型

正文用块序列表示，而不是一个字符串：

| 块类型 | 内容 |
|:--|:--|
| `action` | 一个动作的正文 |
| `dialogue` | 一段对白 |
| `description` | 场景描写 |
| `transition` | 场景过渡 |
| `summary` | 时间跳跃摘要 |

块序列支持按场景替换、按段落重组、按类别分组。场景改写替换整个场景块，避免字符串拼接造成不一致。

### 8.3 章节边界

章节边界由条件决定：

| 条件 | 处理 |
|:--|:--|
| 字数达到目标 | 收束当前场景，结束章节 |
| 节拍完成且场景结束 | 可以结束章节 |
| 局势回到平静且字数达到最低字数 | `simulated` 结束章节 |
| 主导目标到达里程碑且篇幅达到下限比例 | `simulated` 结束章节 |
| 阶段切换 | 允许结束章节 |
| 悬念点 | 优先停在悬念处 |

章节边界保证每章有开篇钩子与章末钩子。

### 8.4 多主角视角

```json
{
  "chapter_modes": { "mode": "alternating", "min_pov_paragraphs": 3, "pov_switch_marker": "***" }
}
```

| 模式 | 说明 |
|:--|:--|
| `single` | 单主角 |
| `alternating` | 多主角交替 |
| `convergence` | 多主角汇合 |

视角优先级由基础权重、阶段系数、紧迫系数与新鲜度系数加权求和：

```text
叙事优先级 = 基础权重 × (0.4 × 阶段系数 + 0.3 × 紧迫系数 + 0.3 × 新鲜度系数)
```

使用加权求和而不是连乘，避免任一系数趋近零时把主角永久排除在视角之外。

### 8.5 交互与干预

引擎支持运行时干预：

| 干预 | 入口 | 作用 |
|:--|:--|:--|
| 设置标志 | 命令行 `set-flag` | 设置全局标志位 |
| 修改状态 | 命令行 `set-state` | 修改角色状态 |
| 调整目标 | 命令行 `set-goal` | 调整目标紧迫度 |
| 添加记忆 | 命令行 `add-memory` | 添加记忆 |
| 切换阶段 | 命令行 `set-phase` | 强制切换阶段 |
| 热加载 | 命令行 `reload-config` | 重新读取配置 |
| 自然语言干预 | REST 与 Web 控制台 | 匹配关键词并改写动作选择 |

干预通过 `orchestration/intervention.py` 匹配关键词并改写动作选择，不直接改正文。

### 8.6 检查点与恢复

检查点保存黑板快照、章节列表、评审记录与项目元信息。恢复时重建系统，按检查点继续生成。

| 机制 | 说明 |
|:--|:--|
| 检查点 | 手动或按章节自动保存 |
| 恢复 | 重建引擎并载入快照 |
| 幂等 | 同一检查点重复恢复结果一致 |

### 8.7 编排层接口

```python
class Engine:
    def start(self, stack_id: str, new_book: bool = False) -> None: ...
    def generate_chapter(self) -> Chapter: ...
    def intervene(self, text: str) -> dict: ...
    def checkpoint(self) -> None: ...
    def reload(self) -> None: ...


class ChapterRunner:
    def run(self, chapter_no: int) -> Chapter: ...


class ChapterAssembler:
    def assemble(self, draft: ChapterDraft) -> Chapter: ...
```

---

## 九、评审与市场

评审层回答“这一章能不能发布”。三个视角各有判断依据，统一输出问题、分数与达标结果。

### 9.1 三个评估视角

| 视角 | 实现 | 判断依据 |
|:--|:--|:--|
| 市场 | 程序指标 | 追读、释放、信息密度、成长代价、市场契合 |
| 编辑 | 人设提示 | 结构、逻辑、人物、文笔 |
| 读者 | 人设提示 | 代入、爽点、期待、跳出 |

市场视角是确定性程序，编辑与读者是模型按人设判断，不套固定维度。模型不可用时，编辑与读者可以关闭，市场视角仍然工作。

```mermaid
flowchart LR
    C["章节"] --> M["市场视角"]
    C --> E["编辑视角"]
    C --> R["读者视角"]
    M --> P["统一问题"]
    E --> P
    R --> P
    P --> G["可发布判定"]
```

### 9.2 类型配方

```json
{
  "recipe": {
    "pace": { "words": 2200, "scenes": 3, "actions_per_scene": 3, "dialogue_ratio": 0.35 },
    "contract": { "opening_hook": true, "mid_beats": 2, "closing_hook": true },
    "beats": { "release_every": 1, "repression_ratio": 0.65 },
    "market": {
      "retention": 0.6,
      "flush_density": 0.35,
      "info_gap": 0.5,
      "relationship_tension": 0.2,
      "growth": false,
      "cost_actions": ["combat"]
    }
  }
}
```

配方定义类型的结构目标：字数、场景数、钩子、释放节拍、成长与代价。配方与市场评估、节拍记账共同工作。

### 9.3 章节契约与节拍

**章节契约**检查开篇钩子、中段节拍与章末钩子是否达成。

**节拍记账**记录每个节拍的完成、停滞与释放。停滞的节拍触发转折或收束。

| 组件 | 职责 |
|:--|:--|
| `ChapterContract` | 章节结构检查 |
| `BeatLedger` | 节拍完成与释放 |
| `ContractResult` | 契约结果 |

### 9.4 成长账本

```json
{
  "recipe": { "market": { "growth": true, "levels_per_chapter": 1.0 } },
  "tuning": { "market": { "growth_max_jump": 1, "growth_cost_required": true } }
}
```

成长账本记录等级、能力与代价。成长必须伴随代价，避免“白捡变强”。每章成长跳数受 `growth_max_jump` 限制。

### 9.5 编辑与读者

**编辑视角**：按编辑人设审视结构、逻辑、人物与文笔，输出分数与问题。

**读者视角**：按读者人设审视代入、爽点与期待，输出分数与问题。

两者的分数按 `editorial.weight` 与市场分数混合。混合权重可配置。

### 9.6 可发布判定

```json
{
  "market": {
    "retention_floor": 70,
    "editorial_floor": 55,
    "readers_floor": 55,
    "stop_when_unshippable": true
  }
}
```

| 字段 | 说明 |
|:--|:--|
| `retention_floor` | 市场视角分数线 |
| `editorial_floor` | 编辑视角分数线 |
| `readers_floor` | 读者视角分数线 |
| `stop_when_unshippable` | 为真时，某一章不可发布即停止批量生成 |

三个视角都达到各自分数线，且没有严重度大于等于八十的问题时，`ship_ready` 为真。每个视角的达标情况写入 `meets_floor`。

市场评估的结果写入黑板 `market.last`，含追读、类型符合、分数线、开场与收束钩子、节拍数与场景数。下一章的大纲读取这份结果：追读低于分数线时，按中点节拍缺口增加节拍；收束钩子缺失时，提前一个节拍释放伏笔。

### 9.7 修复流程

```mermaid
flowchart LR
    A["评审问题"] --> B["修复规划"]
    B --> C{"修复类型"}
    C -->|"场景"| D["场景重写"]
    C -->|"整章"| E["整章重写"]
    C -->|"提示"| F["调整指导"]
    D --> G["重新评审"]
    E --> G
    F --> G
    G --> H{"通过"}
    H -->|"否"| B
```

| 修复动作 | 说明 |
|:--|:--|
| `rewrite_scene` | 替换问题场景块，先精确匹配，再模糊匹配 |
| `rewrite_chapter` | 整章重写，`review.chapter_repair` 开启时可用 |
| `adjust_guidance` | 调整下一轮生成的目标与禁忌 |

修复轮数受 `review.max_passes` 限制，指导条目受 `review.max_guidance` 限制。修复失败记录 `repair_failures`，不静默丢弃。

### 9.8 校准与反馈

| 机制 | 说明 |
|:--|:--|
| 人工标注 | `editorial` 与 `reader` 反馈写入 `feedback.jsonl` |
| 反馈权重 | `market.feedback_weight` 决定平台反馈对市场分的影响 |
| 校准 | `review/calibration.py` 按标注修正评审偏差 |
| 无数据 | `baseline: none` 时按默认基线评估 |

没有真实反馈时，评审使用默认基线。有反馈后，校准逐步修正。

### 9.9 评审层接口

```python
class ReviewPipeline:
    def run(self, chapter: Chapter, protagonist: str, genre: str) -> ReviewReport: ...
    def stats(self) -> dict[str, int]: ...


class RepairPlanner:
    def plan(self, report: ReviewReport) -> list[RepairAction]: ...


class ChapterRepairer:
    def repair(self, chapter: Chapter, action: RepairAction) -> Chapter: ...
```

---

## 十、模型辅助

模型辅助模块以旁路方式工作，不进入正文主流程。它们可以离线运行，也可以按需调用。

### 10.1 定位

| 模块 | 用途 | 调用时机 |
|:--|:--|:--|
| 配置生成器 | 从一句描述生成配置骨架 | 用户请求 |
| 风格分析师 | 从范文提取风格参数 | 用户请求 |
| 质量评估器 | 给章节打分与风险信号 | 按章节 |
| 场景诊断器 | 定位场景问题与修复建议 | 按场景 |
| 虚拟读者 | 按人设给出读者反馈 | 评审 |
| 模型 A/B | 对比模板渲染与大模型渲染 | 用户请求 |

### 10.2 配置生成器

输入一句描述，输出可运行的配置骨架，包含世界观、角色、目标、需求、动作、行为树、卷、场景模板、模板与词库。

生成结果经过与类型包相同的校验。生成器产出骨架，用户审核后再写入。模型可用时可以用大模型改写骨架，模型不可用时用本地规则。

### 10.3 风格分析师

输入范文，输出可量化的风格参数：句长分布、词库偏好、修辞密度、标点比例、对话节奏。输出格式与 `style_profiles.json` 一致。

### 10.4 质量评估器

输入章节正文、最近章节摘要、角色状态、目标状态与历史评分，输出六项质量分与风险信号：

| 质量项 | 含义 |
|:--|:--|
| `tension` | 张力 |
| `coherence` | 一致性 |
| `variety` | 多样性 |
| `motivation` | 动机 |
| `retention` | 追读 |
| `market_fit` | 市场契合 |

风险信号包括动作过度使用、类别过度使用、句式重复、模板重复使用。

### 10.5 场景诊断

场景诊断器定位场景问题，输出结构化建议：

| 字段 | 说明 |
|:--|:--|
| `scene_id` | 问题场景 |
| `quote` | 原文片段 |
| `issue_type` | 问题类型 |
| `repair_action` | 建议修复动作 |
| `confidence` | 置信度 |

诊断结果进入修复规划，不直接改正文。

### 10.6 模型接入

`config/global/llm.json` 定义模型：

```json
{
  "renderer": "template",
  "active_model": "default",
  "models": [
    {
      "id": "default",
      "label": "默认模型",
      "base_url": "https://api.openai.com/v1",
      "model": "gpt-4o-mini",
      "api_key_env": "OPENAI_API_KEY",
      "temperature": 0.7,
      "max_tokens": 800,
      "timeout": 30,
      "thinking": "auto"
    }
  ],
  "cache": true
}
```

| 机制 | 说明 |
|:--|:--|
| 多模型 | `models` 列表，按 `id` 切换 |
| 思考模式 | `auto`、`enabled`、`disabled` |
| 模态 | 输入与输出模态，文本渲染要求文本输入输出 |
| 回退 | 失败重试，超限回退模板 |
| 缓存 | 相同输入命中缓存 |
| 预算 | 场景、对白、评审、诊断分别计量 |

---

## 十一、接入

### 11.1 命令行

`novel-engine` 是唯一的命令入口。命令按用途分组：

| 分组 | 命令 | 作用 |
|:--|:--|:--|
| 运行 | `serve` | 启动 Web 控制台与 REST 接口 |
| 运行 | `generate` | 生成章节 |
| 配置 | `stacks` | 列出配置堆叠 |
| 配置 | `genre` | 校验类型包 |
| 状态 | `set-flag` | 设置全局标志位 |
| 状态 | `set-state` | 修改角色状态 |
| 状态 | `set-goal` | 调整目标紧迫度 |
| 状态 | `add-memory` | 添加记忆 |
| 状态 | `set-phase` | 强制切换阶段 |
| 状态 | `reload-config` | 热加载配置 |
| 状态 | `checkpoint` | 保存检查点 |
| 输出 | `export` | 导出当前书稿 |
| 模型 | `ai-gen-config` | 生成并写入配置堆叠 |
| 模型 | `ai-analyze-style` | 分析范文风格 |
| 模型 | `ai-evaluate` | 评估章节 |
| 模型 | `ai-ab` | 对比模板与大模型渲染 |
| 调参 | `tuning` | 查看算法参数 |
| 调参 | `tune` | 用 Optuna 标定参数 |
| 调参 | `goal-learn` | 从显式类别标注学习关键词权重 |
| 反馈 | `feedback` | 导入平台市场反馈 |

### 11.2 REST 接口

| 分组 | 路径 | 方法 | 作用 |
|:--|:--|:--|:--|
| 健康 | `/api/health` | GET | 健康检查 |
| 状态 | `/api/status` | GET | 引擎状态 |
| 配置 | `/api/stacks` | GET | 配置堆叠列表 |
| 配置 | `/api/stacks/{id}` | GET | 堆叠详情 |
| 配置 | `/api/config/files` | GET | 配置文件列表 |
| 配置 | `/api/config/file` | GET/PUT | 读写配置 |
| 引擎 | `/api/engine/start` | POST | 启动或切换书稿 |
| 引擎 | `/api/engine/generate` | POST | 异步生成 |
| 引擎 | `/api/engine/generate-sync` | POST | 同步生成 |
| 引擎 | `/api/engine/stop` | POST | 停止生成 |
| 引擎 | `/api/engine/intervene` | POST | 自然语言干预 |
| 引擎 | `/api/engine/interactive` | POST | 交互模式 |
| 引擎 | `/api/engine/choice` | POST | 提交选择 |
| 引擎 | `/api/engine/style` | POST | 切换风格 |
| 引擎 | `/api/engine/reload` | POST | 热加载 |
| 引擎 | `/api/engine/checkpoint` | POST | 保存检查点 |
| 状态 | `/api/blackboard` | GET | 读取黑板 |
| 状态 | `/api/memory` | POST | 添加记忆 |
| 状态 | `/api/stats/llm` | GET | 模型调用统计 |
| 章节 | `/api/chapters` | GET | 章节列表 |
| 章节 | `/api/chapters/{n}` | GET/PUT | 读取或编辑章节 |
| 章节 | `/api/chapters/{n}/report` | GET | 章节报告 |
| 评审 | `/api/critiques` | GET/POST | 评审列表或人工标注 |
| 输出 | `/api/export` | GET | 导出书稿 |
| 模型 | `/api/ai/status` | GET | 模型状态 |
| 模型 | `/api/ai/analyze-style` | POST | 风格分析 |
| 模型 | `/api/ai/generate-config` | POST | 生成配置 |
| 模型 | `/api/ai/write-config` | POST | 写入配置 |
| 模型 | `/api/ai/ab` | POST | A/B 对比 |
| 调参 | `/api/tuning` | GET/PUT | 读写算法参数 |
| 调参 | `/api/tuning/default` | GET | 默认参数 |
| 调参 | `/api/tuning/log` | GET | 调参日志 |
| 模型 | `/api/llm/config` | GET/PUT | 模型配置 |
| 模型 | `/api/llm/test` | POST | 测试模型连接 |

### 11.3 续写模型

续写模型指只在原文后面接话的模型：它们没有指令遵循能力，靠示例与锚点决定写什么。

| 能力 | 指令式 | 续写式 |
|:--|:--|:--|
| 接口 | `/chat/completions` | `/completions` |
| 提示 | 完整指令加单轮问题 | 若干组示例加事实边界加续写锚点 |
| 输出 | 直接是正文 | 正文加停止序列之后的复述 |
| 结构化任务 | 可以 | 不可以 |

```json
{
  "llm": {
    "prompting": "demonstration",
    "models": [{ "id": "base", "base_url": "http://127.0.0.1:11434/v1", "model": "qwen2.5", "endpoint": "completion" }],
    "continuation": {
      "suffix": "　　",
      "stop": ["\n\n【", "\n\n\n"],
      "drop_prefixes": ["事实边界", "场景目标"],
      "demonstrations": [
        { "facts": "- investigate：林墨翻开桌面。", "text": "林墨翻开桌面，指尖在灰上停了一下。" }
      ]
    }
  }
}
```

| 字段 | 含义 |
|:--|:--|
| `prompting` | `instructions` 给指令，`demonstration` 给示例 |
| `models[].endpoint` | `chat` 或 `completion` |
| `continuation.suffix` | 续写锚点，模型从这里往下写 |
| `continuation.stop` | 停止序列，正文到此处截断 |
| `continuation.drop_prefixes` | 模型复述事实边界时丢弃这些行 |
| `continuation.demonstrations` | 事实边界与期望续写成对的示例 |

约束有三条：

| 约束 | 含义 |
|:--|:--|
| 接口一致 | 补全接口必须配续写式提示，配置校验拒绝 `endpoint=completion` 加 `prompting=instructions` |
| 示例必需 | 续写式提示至少要有一组示例，否则模型不知道要写什么 |
| 结构化任务关闭 | 诊断、虚拟读者、编辑评审、决策顾问与章节重写都要求结构化输出，续写模型下由构造函数拒绝，配置校验同时报错 |

正文质量由一致性校验与约束修订负责，不靠指令。续写模型漏写道具、用错地点或写错姓名时，`ConsistencyChecker` 在渲染后修订，必要时回退模板。

### 11.4 模型管理

模型按供应商组织，任务各自选模型。供应商提供连接参数，模型只写差异。

```json
{
  "llm": {
    "prompting": "instructions",
    "active_model": "chat",
    "providers": [
      { "id": "local", "label": "本地", "base_url": "http://127.0.0.1:11434/v1", "api_key_env": "LOCAL_KEY", "endpoint": "completion", "timeout": 120 }
    ],
    "models": [
      { "id": "base", "provider": "local", "model": "qwen2.5" },
      { "id": "chat", "provider": "local", "model": "qwen2.5:14b", "endpoint": "chat" },
      { "id": "cloud", "base_url": "https://api.openai.com/v1", "model": "gpt-4o-mini" }
    ],
    "tasks": { "scene": "base", "diagnosis": "chat", "readers": "chat" }
  }
}
```

| 字段 | 含义 |
|:--|:--|
| `providers` | 供应商列表，给出地址、密钥环境变量、接口与超时 |
| `models[].provider` | 所属供应商；留空表示连接参数写在该模型上 |
| `models[].base_url` 等 | 留空时继承供应商，显式填写则覆盖 |
| `tasks` | 任务到模型编号的映射，缺省跟随 `active_model` |

| 任务 | 用途 |
|:--|:--|
| `scene` | 场景正文 |
| `polish` | 语言提升 |
| `dialogue` | 对白 |
| `diagnosis` | 场景诊断 |
| `readers` | 虚拟读者 |
| `editorial` | 编辑评审 |
| `repair` | 章节重写 |

配置校验三条：模型引用的供应商必须存在，任务指向的模型必须存在，任务名必须在上面七项之内。`get_model` 先按任务取，取不到回落到 `active_model`；显式传模型编号时以编号为准。

### 11.5 配图

配图分三种：封面、章节题图与正文插图。提示词由引擎按状态拼出，措辞来自配图配置。

```json
{
  "visual": {
    "enabled": true,
    "prompting": "tags",
    "inline_enabled": true,
    "inline_max": 2,
    "size": { "cover": "1024x1536", "chapter": "1536x864", "scene": "1536x864" },
    "templates": { "cover": "{genre} 小说封面，书名《{title}》，{style}，{medium}" },
    "empty": { "location": "室内", "mood": "平静" },
    "tagging": {
      "prefix": ["masterpiece"],
      "suffix": ["highly detailed"],
      "sources": ["genre", "location", "phase", "mood"],
      "mapping": { "location": { "第三码头": ["dock", "night", "rain"] } },
      "fallback": { "mood": ["neutral"] }
    }
  }
}
```

| 字段 | 含义 |
|:--|:--|
| `prompting` | `natural` 用自然语言模板，`tags` 用逗号分隔的标签串 |
| `templates` | 自然语言模板，按任务各一条，占位符为空时取 `empty` 的值 |
| `tagging.sources` | 标签来源顺序，只能取题材、地点、时段、情绪四项 |
| `tagging.mapping` | 取值到标签列表的词表，按来源分组 |
| `tagging.fallback` | 词表未命中时的兜底标签，没有兜底时当场失败 |
| `inline_enabled` / `inline_max` | 正文插图开关与每章上限 |

标签式只使用枚举事实：题材、地点、时段、情绪。书名、正文句子与人物姓名不进标签串，因为标签模型不解析句子。

两种提示词形态各有适用模型，同一次运行只能用一种：`prompting` 是全局开关。

**文本模型辅助**：`assist` 打开后，引擎先把提示词按上面的规则拼好，再交给任务 `visual` 指定的文本模型改写。改写模板写在 `assist_template`，必须同时含 `{prompt}` 与 `{task}`。改写结果按提示词摘要缓存，同一提示词只请求一次。辅助只改措辞，不改变拼词规则；辅助关闭时行为完全确定。

```json
{
  "visual": { "assist": true, "assist_template": "把下面的中文需求改写成适合 {task} 的英文标签串：{prompt}" },
  "llm": { "tasks": { "visual": "writer" } }
}
```

**正文插图**：按场景挑位置。释放节拍所在的场景优先，其次取张力最高的场景，上限由 `inline_max` 决定；插图放在该场景首段之后。插图位置记录为段落序号，正文改写后序号越界时按末段处理。

### 11.6 Web 控制台

控制台是静态页面，通过 REST 与 WebSocket 与引擎通信。它提供：

| 区域 | 作用 |
|:--|:--|
| 状态 | 当前阶段、章号、字数、视角 |
| 生成 | 开始、停止、单章、批量 |
| 章节 | 阅读、整章编辑与段内编辑、查看报告 |
| 目录 | 按卷分组与搜索，显示章节状态、字数与目标进度 |
| 评审 | 三视角分数、各自分数线、达标结果、问题清单、修复记录 |
| 世界 | 世界时间、相邻地点与耗时、天气透过率、资源与价格、阵营声望、空间遮蔽体 |
| 认知 | 每个角色的图距离、遮挡比例、方位掌握与知悉来源 |
| 配置 | 浏览与编辑配置 |
| 模型 | 模型状态、预算、统计 |
| 调参 | 查看与调整算法参数 |

### 11.7 事件流

WebSocket 连接后先收到快照，然后接收事件：

```json
{ "type": "snapshot", "at": "2026-12-30T09:00:00Z", "data": {} }
```

主要事件：

| 事件 | 含义 |
|:--|:--|
| `engine.ready` | 引擎就绪 |
| `generation.started` | 开始生成 |
| `generation.stop_requested` | 请求停止 |
| `generation.stopped` | 已停止 |
| `chapter.updated` | 章节更新 |
| `chapter.completed` | 章节完成 |
| `phase.changed` | 阶段切换 |
| `state.updated` | 状态更新 |
| `render.summary` | 渲染统计 |
| `evaluation.started` | 评审开始 |
| `intervention.accepted` | 干预被接受 |
| `interactive.changed` | 交互状态变化 |
| `power.advanced` | 角色升级 |
| `checkpoint.saved` | 检查点保存 |
| `config.reloaded` | 配置热加载 |
| `engine.error` | 引擎错误 |

---

## 十二、算法参数与标定

### 12.1 参数文件

算法参数集中在 `config/global/tuning.json`，与内容配置分开。当前分组：

| 分组 | 内容 |
|:--|:--|
| `action` | 重复惩罚、类别上限、线索上限 |
| `bandit` | 赌博机先验、温度、上下界 |
| `evaluation` | 六项质量分的基线与惩罚 |
| `objective` | 优化目标权重 |
| `scene` | 场景切分、张力、线索权重 |
| `novelty` | 新事件和新场景的权重 |
| `assembly` | 章节装配与字数 |
| `llm` | 模型渲染预算与回退 |
| `editorial` | 编辑评审开关与人设 |
| `decision` | 决策顾问开关与阈值 |
| `market` | 市场评估、代价、分数线 |
| `diagnosis` | 场景诊断 |
| `readers` | 虚拟读者开关与人数 |
| `review` | 修复轮数与指导条数 |
| `budget` | 场景、对白、诊断、评审、决策预算 |
| `pacing` | 节奏与释放 |
| `memory` | 记忆衰减与触发 |
| `dialogue` | 对白节奏与预算 |
| `consistency` | 一致性检查 |
| `weaver` | 编织与连接 |
| `power` | 成长与升级 |
| `simulation` | 世界模拟频率与预算 |

参数文件带 `version` 字段。修改参数不改变版本号，避免历史记录失真。

### 12.2 标定

`tune` 命令用 Optuna 搜索参数：

```mermaid
flowchart LR
    A["目标函数"] --> B["采样参数"]
    B --> C["生成试作"]
    C --> D["评审打分"]
    D --> E["回传目标值"]
    E --> B
```

目标函数由 `objective` 权重组合六项质量分。标定结果写入 `tuning.jsonl`，包含时间、参数、分数与试验编号。

标定不覆盖人工调整。人工参数与标定参数分列，人工值优先。

### 12.3 调参日志

| 字段 | 说明 |
|:--|:--|
| `timestamp` | 时间 |
| `trial` | 试验编号 |
| `params` | 本轮参数 |
| `scores` | 六项质量分 |
| `objective` | 目标值 |
| `chapter` | 试作章节 |
| `notes` | 备注 |

日志是只追加文本，便于审计与回溯。

---

## 十三、错误处理与自检

### 13.1 错误分级

| 级别 | 含义 | 处理 |
|:--|:--|:--|
| `ERROR` | 无法继续 | 立即停止，报告位置与原因 |
| `WARNING` | 能继续但可能不符合预期 | 记录并继续，汇总到报告 |
| `INFO` | 状态变化 | 写入事件与日志 |

配置错误在启动前报告；运行时错误在发生位置报告；模型错误按预算回退。

### 13.2 各层职责

| 层 | 职责 |
|:--|:--|
| 配置 | 报告缺失、未知、重复与越界 |
| 决策 | 快速失败：条件非法、目标不存在、动作为空 |
| 世界 | 事件与状态一致：未知地点、未知角色 |
| 表达 | 模板变量缺失时报告，不静默留空 |
| 评审 | 修复失败记录原因，不丢弃 |
| 编排 | 错误冒泡到引擎，停止并保留检查点 |

### 13.3 世界状态自检

章节收束时检查：

| 检查 | 内容 |
|:--|:--|
| 角色位置 | 位置是否在地图里 |
| 角色存活 | 死亡角色是否仍在行动 |
| 物品归属 | 持有者与账本是否一致 |
| 关系 | 关系边是否指向存在的角色 |
| 阵营 | 成员与领地是否有效 |
| 资源 | 资源是否在范围内 |
| 事件 | 事件是否指向存在的地点与角色 |

自检结果写入章节报告，不通过的项列为结构风险。

---

## 十四、测试

### 14.1 分层

| 层级 | 内容 | 位置 |
|:--|:--|:--|
| 单元 | 单模块行为：目标、需求、记忆、信念、意图、经济、资源、调度、结算、几何 | `tests/test_*.py` |
| 集成 | 多模块协作：模拟、评审、修复、装配 | `tests/test_simulation.py` 等 |
| 端到端 | 从配置到章节：引擎、接口、控制流 | `tests/test_engine.py`、`tests/test_api.py` |
| 架构 | 包依赖方向 | `tests/test_architecture.py` |
| 通用性 | 无关配置包完成生成与模拟 | `tests/test_generic.py` |

### 14.2 关键断言

| 领域 | 断言重点 |
|:--|:--|
| 目标 | 激活、仲裁、禁忌、完成 |
| 需求 | 衰减、阈值、强制分支 |
| 记忆 | 触发、衰减、信息差 |
| 信念 | 修订、冲突、过期、计划使用信念 |
| 意图 | 规则匹配、证据累积、学习预测 |
| 行为树 | 目标绑定、条件、权重、上限 |
| 计划 | 步骤来源、执行、计划记忆 |
| 世界 | 距离、视线、感知、事件、阵营、资源、经济 |
| 叙事 | 阶段、卷、伏笔、汇合、陷阱、实例 |
| 表达 | 模板、变量、编织、风格、约束 |
| 编排 | 主循环、块、边界、视角、检查点 |
| 评审 | 三视角、达标、修复、预算 |
| 市场 | 配方、契约、节拍、成长、评估 |
| 架构 | 依赖方向、通用性 |

### 14.3 不可自动化

| 内容 | 原因 |
|:--|:--|
| 文学性 | 审美判断无法形式化 |
| 主题深度 | 需要作者价值判断 |
| 读者共鸣 | 依赖真实读者样本 |
| 长程结构美感 | 需要跨书比较 |
| 文化适配 | 依赖具体语境 |

这些内容由作者审阅、真实读者反馈与市场数据补充，不由测试断言。

---

## 十五、技术选型

| 选型 | 版本 | 用途 |
|:--|:--|:--|
| Python | 3.11+ | 运行时 |
| uv | 最新 | 环境与依赖管理 |
| pydantic | 2.7+ | 配置模型与校验 |
| FastAPI | 0.115+ | REST 接口 |
| uvicorn | 0.30+ | ASGI 服务器 |
| httpx | 0.27+ | 模型客户端 |
| websockets | 12+ | 实时事件 |
| python-dotenv | 1.0+ | 环境变量 |
| optuna | 3.6+ | 参数标定 |
| filelock | 4.7+ | 项目文件锁 |
| pytest | 8+ | 测试 |
| ruff | 0.8+ | 检查与格式化 |

选择标准：约定明确、生态稳定、能表达配置契约、运行时可观测。引擎不引入重型游戏引擎或图数据库，保持单进程可运行与可测试。

---

## 十六、实现路线

| 阶段 | 目标 | 状态 |
|:--|:--|:--|
| 1 | 通用核心：配置、黑板、目标、需求、记忆、行为树、表达、装配 | 完成 |
| 2 | 世界层：地图、遮蔽、时间、事件、日程、传闻、关系、感知 | 完成 |
| 3 | 状态层与约束修订：道具、姓名、时钟 | 完成 |
| 4 | 三视角评审、市场、可发布判定、评审与修复流程 | 完成 |
| 5 | 非玩家角色：计划、计划记忆、反应、对白 | 完成 |
| 6 | 阵营、信念、感知通道 | 完成 |
| 7 | 资源、意图、调度器、回合结算 | 完成 |
| 8 | 经济、学习式意图、视线几何 | 完成 |

后续按“通用机制优先、题材内容后置”的顺序扩展：生产链与市场参与者、长期意图学习、多书比较与风格迁移。

---

## 附录 A：术语表

| 术语 | 含义 |
|:--|:--|
| 目标 | 角色的长期意图，决定此刻做什么 |
| 需求 | 角色的生理与心理平衡，提供日常动机 |
| 记忆 | 角色经历或听说的信息 |
| 信念 | 角色对世界当前状态的判断，带置信度与来源 |
| 意图 | 角色对他人目的推断 |
| 行为树 | 把意图拆成动作的树结构 |
| 计划 | 三到四步的意图序列 |
| 动作 | 一次可执行的行为，由行为树产出 |
| 场景 | 章内的叙事单位，包含目标、阻碍、转折、出口 |
| 节拍 | 场景内的推进单位，包含主推动作与完成条件 |
| 卷 | 三到十五章的连续剧情 |
| 阶段 | 全书的宏观段落 |
| 伏笔 | 提前埋设、后续回收的信息 |
| 汇合 | 多条线索或角色在同一处相遇 |
| 实例 | 无限流的循环关卡 |
| 分数线 | 发布前各视角必须达到的最低分 |
| 修复 | 按评审问题重写场景或整章 |
| 调度器 | 按频率与优先级分配行动时刻 |
| 结算 | 统一消解同回合的目标冲突与移动容量 |
| 介质 | 视觉、听觉、气味的透过率 |
| 阵营 | 角色的群体归属，带阵营关系与个人声望 |
| 资源 | 角色的通用存量，按刻衰减 |
| 经济 | 资源价格、买卖与漂移 |

## 附录 B：配置字段总览

字段级清单按文件组织，见 [`README.md`](../README.md) 的“配置驱动的内容边界”表。核心文件：

| 文件 | 内容 |
|:--|:--|
| `meta.json` | 标识、主角、字数、阶段、章模式 |
| `world.json` | 地图、遮蔽体、时间、日程、传闻、感知、资源、经济、阵营、意图、冲突 |
| `characters.json` | 角色、目标、需求、记忆、阵营、语言指纹 |
| `actions.json` | 动作档案 |
| `behavior_trees.json` | 行为树 |
| `narrative.json` | 场景设置、场景文本、陷阱、视角 |
| `arcs.json` | 卷与汇合 |
| `foreshadowing.json` | 伏笔 |
| `instances.json` | 无限流实例 |
| `recipe.json` | 类型配方 |
| `style_profiles.json` | 文风 |
| `templates/` | 动作模板 |
| `lexicon/` | 分级词库 |

## 附录 C：事件类型

| 事件 | 产生者 | 传播 |
|:--|:--|:--|
| `action_visible` | 主角调查、对抗、战斗 | 同地即刻，相邻延迟 |
| `npc_action` | 非玩家角色行动 | 同地即刻，相邻延迟 |
| `npc_dialogue` | 非玩家角色对白 | 同地即刻 |
| `death` | 角色死亡 | 最高优先级，写入传闻 |
| `resource_critical` | 资源跌破临界 | 同地即刻 |
| `trap` | 叙事陷阱 | 同地即刻 |
| `gossip` | 角色交流 | 写入已知事件 |
| `occluder_gone` | 遮蔽体活满生存刻数 | 同地即刻，相邻延迟 |

## 附录 D：接口契约总览

| 层 | 入口 | 返回 |
|:--|:--|:--|
| 配置 | `ConfigRepository.load_stack` | `ConfigBundle` |
| 状态 | `Blackboard.get/set/snapshot` | 任意 |
| 决策 | `GoalSystem.arbitrate` | `ArbitrationResult` |
| 决策 | `BehaviorTreeEngine.run_for` | `list[ActionResult]` |
| 认知 | `BeliefSet.hold/query` | `Belief` |
| 认知 | `IntentModel.infer` | `list[Intent]` |
| 世界 | `WorldLayer.tick` | `list[WorldEvent]` |
| 世界 | `WorldMap.sight_signal` | 信号强度 |
| 世界 | `ResourceSystem.tick` | `list[ResourceAlert]` |
| 世界 | `EconomySystem.buy/sell` | 成交金额 |
| 行为 | `PlanPlanner.plan` | `Plan` |
| 行为 | `PlanExecutor.next_action` | `ActionResult` |
| 编排 | `TickScheduler.due` | `list[str]` |
| 编排 | `TurnResolver.resolve` | `list[PlannedTurn]` |
| 编排 | `Engine.generate_chapter` | `Chapter` |
| 表达 | `ExpressionLayer.render_action` | 正文 |
| 评审 | `ReviewPipeline.run` | `ReviewReport` |
| 市场 | `MarketEvaluator.evaluate` | `MarketResult` |

---

**文档结束**

