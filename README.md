# 墨机 · 小说生成引擎

[![CI](https://github.com/hongweifei/novel-engine/actions/workflows/ci.yml/badge.svg)](https://github.com/hongweifei/novel-engine/actions/workflows/ci.yml) [![Release](https://img.shields.io/github/v/release/hongweifei/novel-engine?label=release)](https://github.com/hongweifei/novel-engine/releases) [![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

仓库：<https://github.com/hongweifei/novel-engine>

目标驱动型小说生成引擎。

> **目标定义意图，行为树执行意图，记忆与需求提供动机的来处与去处，程序保证一致性，数据决定内容，模型辅助创意与质量判断。**

完整架构设计见 [`docs/DESIGN.md`](docs/DESIGN.md)。

仓库约定：[贡献指南](CONTRIBUTING.md) · [更新日志](CHANGELOG.md) · [安全策略](SECURITY.md) · [测试说明](docs/TESTING.md) · [许可证](LICENSE)

## 四个支柱

| 支柱 | 职责 | 回答的问题 |
|---|---|---|
| 目标系统 | 维护角色的长期意图，决定此刻做什么 | 他要什么 |
| 行为树 | 把意图拆解为可执行的动作 | 他怎么做 |
| 记忆系统 | 保存经历与信息，触发闪回、台词与判断 | 他记得什么 |
| 需求系统 | 维持生理与心理的平衡，提供日常动机 | 他缺什么 |

目标系统负责“要什么”，行为树负责“怎么做”。行为树不判断意图，它只在主导目标给定的范围内寻找动作；目标系统不产出动作，它只决定优先级、禁忌与表达约束。

## 快速开始

要求 Python 3.11 或更高版本，使用 [uv](https://docs.astral.sh/uv/) 管理环境与依赖。

```bash
uv sync
uv run novel-engine serve
```

`uv sync` 会创建 `.venv`、安装运行时依赖与 `dev` 依赖组，并以可编辑模式安装本项目。`uv.lock` 已提交，复现环境时使用 `uv sync --frozen`。

打开 <http://127.0.0.1:8000>。首次进入选择配置堆叠，再选择文风并开始新书。

引擎不自带类型包。首次使用前用 `--stacks` 指向配置包目录，或把堆叠放在 `config/stacks`。

也可以直接运行：

```bash
uv run python run.py serve
```

## 架构

```mermaid
flowchart TB
    UI["接入层<br/>Web 控制台 · CLI · REST 接口"] --> ORCH["编排层<br/>章节流水线 · 块模型 · 检查点 · 评估调度"]

    subgraph DEC["决策层"]
        NARR["叙事结构<br/>阶段机 · 卷 · 伏笔 · 汇合 · 情绪 · 场景 · 陷阱"]
        WORLD["世界层<br/>地图 · 时间 · 事件 · 日程 · 传闻"]
        GOAL["目标系统<br/>激活 · 仲裁 · 禁忌"]
        NEED["需求系统<br/>衰减 · 阈值 · 强制分支"]
        MEM["记忆系统<br/>条目 · 触发 · 衰减"]
        BT["行为树引擎<br/>目标绑定 · 节点求值 · 动作产出"]
    end

    EXP["表达层<br/>模板 · 场景渲染 · 编织 · 风格过滤 · 对话 · 一致性"]
    DATA["数据层<br/>配置堆叠 · 黑板 · 书稿存储"]

    ORCH --> NARR
    ORCH --> GOAL
    NARR --> GOAL
    NEED --> GOAL
    MEM --> GOAL
    GOAL --> BT
    NEED --> BT
    MEM --> BT
    WORLD <--> BT
    BT --> EXP
    EXP --> DATA
    DEC <--> DATA
    ORCH <--> DATA
    ORCH -.->|"异步评估"| MODEL["质量评估器"]
    MODEL -.->|"评分与调整建议"| ORCH
```

| 层级 | 目录 | 职责 |
|---|---|---|
| 接入层 | `novel_engine/access` | Fast接口 REST、WebSocket、静态 Web 控制台、CLI |
| 编排层 | `novel_engine/orchestration` | 章节流水线（准备、执行、装配）、块模型、检查点、评估调度、场景简报、世界模拟、确定性调度器、回合结算、干预 |
| 决策层 | `novel_engine/decision` | 目标、需求、记忆、信念、行为树、力量体系 |
| 叙事结构 | `novel_engine/narrative` | 阶段机、卷、伏笔、强制汇合、作者意图、情绪、跳跃、场景、陷阱、实例 |
| 世界层 | `novel_engine/world` | 地图、空间遮蔽、时间、事件、日程、传闻、关系网络、阵营、感知、资源、经济 |
| 数据层 | `novel_engine/config` | 配置堆叠、合并、校验、模板与词库索引、类型包校验 |
| 状态层 | `novel_engine/state` | 道具账本、姓名登记、场景时钟 |
| 行为层 | `novel_engine/agency` | 非玩家角色计划、计划记忆、计划执行、事件反应、意图推断与学习、关系化台词、非玩家角色对白 |
| 表达层 | `novel_engine/expression` | 模板、词库、编织、风格、对话、一致性、场景渲染、场景简报 |
| 评审层 | `novel_engine/review` | 三视角评审、预算、校准、结构化问题、修复规划 |
| 模型辅助 | `novel_engine/ai` | 质量评估器、风格分析师、场景诊断器 |

## 配置堆叠

引擎不预设配置文件的目录结构。用户通过配置堆叠声明定义加载哪些层、每层的路径与合并策略。

```json
{
  "name": "示例类型",
  "config_stack": {
    "layers": [
      { "name": "global", "path": "../global", "required": true },
      { "name": "genre", "path": "../genres/your-genre", "required": true }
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
|---|---|
| `append` | 后加载的层把列表追加到先加载的层尾部 |
| `deep_merge` | 后加载的层递归合并，同名字段覆盖先加载的层 |
| `override` | 后加载的标量覆盖先加载的层 |

词库与模板目录由用户自由组织。每个文件中的顶层键是查找索引，合并后的索引键为 `文件名:顶层键`。

```text
词库：engine.get_lexicon("crime_verbs:追查")
模板：engine.get_template("confront:confront_information_02")
```

通用全局配置：

- `config/global/tuning.json`：算法参数、预算、分数线、模拟与评审参数。
- `config/global/llm.json`：大模型连接与渲染模式；默认 `renderer` 为 `template`，不连接外部服务。
- `config/global/readers.json`：读者画像与容忍度。
- `config/global/world.json`：目标类别与关键词权重，可按类型包追加。
- `config/global/lexicon/`：通用词库。

引擎不自带任何类型包。类型包由使用者提供，放在任意目录，通过 `--stacks` 指向该目录；目录里每个 JSON 是一个配置堆叠。

## 配置包结构

```text
config/genres/your-genre/
├── meta.json              # 类型元信息、主角、目标字数、阶段转换、初始场景、实例模式
├── world.json             # 世界地图、遮蔽体、时间、力量体系、日程、传闻、感知范围
├── characters.json        # 角色、目标、按地点的场景目标、需求、记忆、语言指纹、行为树绑定
├── actions.json           # 动作目录、渲染策略、耗时、完成副作用、状态迁移
├── behavior_trees.json    # 目标绑定、默认根、子树、交互节点
├── narrative.json         # 阶段、阶段转换、章节模式、作者意图、情绪曲线、时间跳跃、叙述者可靠性、叙事陷阱
├── arcs.json              # 卷、关键事件、伏笔、汇合
├── foreshadowing.json     # 伏笔登记
├── instances.json         # 实例模板、世界规则、隐藏规则、首领、奖励与失败后果
├── recipe.json            # 类型配方：字数、场景数、钩子、释放节拍、成长开关
├── style_profiles.json    # 文风：句长、词库、意象、标点、编织
├── templates/             # 动作模板组
└── lexicon/               # 分级词库
```

### 配置驱动的内容边界

引擎不包含任何具体类型的角色、地点、动作或标志位。所有类型相关内容都在配置里。中文时间词、持有动词、姓名近形字规则属于语言层，所有中文类型共用；题材差异只放在配置包。

| 位置 | 字段 | 作用 |
|---|---|---|
| `actions.json` | `target` / `target_role` | 动作默认目标，或按角色定位目标 |
| `actions.json` | `scent` | 动作留下的气味类型，可覆盖默认映射 |
| `actions.json` | `loudness` | 动作的响度，放大听觉范围 |
| `actions.json` | `required_items` / `consumes_items` | 执行前置物品与消耗物品 |
| `actions.json` | `intervention_keywords` | 自然语言干预的匹配关键词 |
| `actions.json` | `scene_effects` | 动作完成后写入场景、标志位或角色状态 |
| `actions.json` | `state_transition` | 动作完成或实例切换时的状态迁移 |
| `world.json` | `status_duration_modifiers` | 状态效果对动作耗时的影响 |
| `world.json` | `location_lexicon` / `default_location_lexicon` | 地点类型到词库分类的映射 |
| `world.json` | `simulation_frequency` | 距离到模拟频率的映射 |
| `world.json` | `perception` | 视觉、听觉、嗅觉范围、夜间修正、气味类型与自定义气味 |
| `world.json` | `goal_categories` | 目标类别、关键词权重与优先级，可配置扩展 |
| `world.json` | `factions` | 阵营、成员归属、阵营关系、领地与个人声望 |
| `world.json` | `resources` | 通用资源存量、衰减、临界告警与临界效果 |
| `world.json` | `economy` | 货币、资源价格、买卖价差与确定性价格漂移 |
| `world.json` | `intent_rules` | 意图推断规则：类别、标签、目标与敌意 |
| `world.json` | `intent_learning` | 意图学习：证据窗口、衰减、门限与类别标签 |
| `world.json` | `conflict` | 回合结算：同目标策略、物品与资源争夺、移动容量 |
| `world.json` | `deception` | 伪装识别：不协调增量、衰减与怀疑阈值 |
| `world.json` | `brief` | 场景简报包含的阵营、资源、信念与意图摘要 |
| `world.json` | `belief_settings.rumor_confidence` | 传闻写入信念时的置信度系数 |
| `world.json` | `factions[].dynamics` | 阵营声望反馈、加入与退出、声望态度权重 |
| `world.json` | `relation_decay` | 关系冷却：当前态度、长期羁绊、冷却速率与静默刻数 |
| `world.json` | `economy.elasticity` / `equilibrium` / `stock_locations` | 供需响应、目标价与库存地点 |
| `world.json` | `economy.stock_elasticity` | 地点库存对价格的压低程度 |
| `world.json` | `economy.production` | 生产链：地点、投入、产出与周期 |
| `world.json` | `economy.merchants` | 商人独立库存、加价率、收价折让与按价成交 |
| `world.json` | `relation_axes` | 关系多维轴线与轴线对应的语气、话题、回避项 |
| `world.json` | `weather` | 天气状态、切换概率与感知、移动乘数 |
| `world.json` | `resources[].on_depleted` | 资源耗尽效果，可声明 `kill` |
| `world.json` | `event_settings.max_world_events` / `max_known_events` | 世界事件与已知事件的容量，超额保留高重要性 |
| `world.json` | `sight_hops` | 视线可穿过的最大跳数 |
| `world.json` | `alertness` / `facing_enabled` / `max_skip_ticks` | 全局警戒、朝向过滤与跳跃结算分块 |
| `world.json` | `reaction_settings` | 反应的关系修正、紧迫度提升与阵营声望变化 |
| `world.json` | `belief_settings` | 信念的直接与间接置信度 |
| `world.json` | `perception.status_penalties` | 状态对感知范围的修正 |
| `world.json` | `perception.medium_thresholds` | 三种感官介质的可达阈值 |
| `world.json` | `world_map.locations[].views` | 地点能直接看见哪些地点，未声明时等于相邻地点 |
| `world.json` | `world_map.locations[].view_directions` | 可见地点的方向，配合角色朝向过滤 |
| `world.json` | `world_map.locations[].x` / `y` | 平面坐标，用于方位与视野锥 |
| `world.json` | `world_map.locations[].elevation` / `ceiling` | 地面高度与顶面高度 |
| `world.json` | `world_map.locations[].placement_radius` | 角色未声明坐标时的站位半径 |
| `world.json` | `world_map.locations[].obstructions` | 指向相邻地点的遮挡墙高度 |
| `world.json` | `occluders[]` | 空间遮蔽体的位置、朝向、长宽、高度与逐介质不透明度 |
| `world.json` | `perception.body_height` / `body_width` / `cover_hide_above` | 目标轮廓尺寸与静默阈值 |
| `world.json` | `occluders[].openings` | 开孔的宽度、偏移、下沿与高度 |
| `world.json` | `perception.eye_height` / `fov` | 视线高度与视野锥角度 |
| `world.json` | `world_map.locations[].sealed` | 闭塞地点，阻断视觉与嗅觉，不阻断听觉 |
| `world.json` | `world_map.locations[].media` | 地点对视觉、听觉、气味的逐通道透过率 |
| `characters.json` | `address` | 角色被称呼的方式，默认使用姓名 |
| `characters.json` | `faction` | 角色所属阵营 |
| `characters.json` | `perception` | 单个角色的视觉、听觉、嗅觉范围与气味类型 |
| `characters.json` | `goals[].category` | 目标类别，缺省时按关键词推断 |
| `characters.json` | `goals[].plan_steps` | 目标的多步计划，动作必须存在于 `actions.json` |
| `characters.json` | `goals[].plan_steps[].alternatives` | 步骤的备选动作，规划器按计划记忆选择 |
| `characters.json` | `goals[].plan_steps[].when` | 步骤条件，不成立时整步跳过 |
| `characters.json` | `needs[].consumes` | 需求每刻消耗的资源，资源不足时需求加速下降 |
| `meta.json` | `phases[].goal_factor` | 阶段对目标权重的影响 |
| `arcs.json` | `phase_intensity` | 卷阶段到情绪强度的默认值 |
| `narrative.json` | `pov` | 多主角优先级参数 |
| `narrative.json` | `chapter_source` | `simulated` 由目标里程碑结束，`outline` 按大纲与节拍 |
| `narrative.json` | `scene_settings` | 场景长度、章节场景数、完成标志、局势权重、节拍开关与模拟参数 |
| `narrative.json` | `scene_text` | 场景阻碍、转折、出口、开篇钩子、章末钩子、再次进入的场景框、释放场景、局势目标与局势阻碍 |
| `narrative.json` | `betrayal_events[].narration` | 背叛事件的叙述句 |
| `recipe.json` | `pace` / `market` / `contract` / `beats` | 类型配方：目标字数、场景数、追读、释放节拍、成长代价 |

更换类型包时，只需要替换这些配置，不需要改引擎代码。

## 目标系统

目标是决策的源头。每个角色持有一组目标，目标描述“他要什么”，并规定“他不能用什么手段”。

```json
{
  "id": "goal_never_again",
  "priority": 10,
  "lifetime": "persistent",
  "statement": "不会再让任何人因为我的判断失误而死。",
  "activation": {
    "condition": { "path": "scene.ally_in_danger", "op": "==", "value": true },
    "base_urgency": 85
  },
  "taboo": ["fire_weapon", "hesitate"],
  "completion": {
    "condition": { "path": "scene.ally_safe", "op": "==", "value": true },
    "on_complete": "keep"
  }
}
```

目标同时影响三件事：

- **优先级**决定仲裁结果。
- **禁忌**决定手段边界。
- **来源**决定这个角色为什么会立下这个目标，以及这个目标在什么场景下会被重新提起。

紧迫度计算：

```text
紧迫度 = base_urgency × 情境系数 × 需求修正 × 记忆修正
决策权重 = priority × 紧迫度 ÷ 100 × 阶段系数 × 新鲜度系数
```

## 需求系统

需求提供日常动机。目标解释角色为什么做大事，需求解释角色为什么在这一刻做这件小事。

```json
{
  "id": "need_truth",
  "kind": "psychological",
  "value": 22,
  "decay": { "per_tick": 0.2 },
  "satisfy": ["investigate", "confront", "interrogate", "tail"],
  "threshold": { "urgent": 30, "critical": 15 },
  "on_urgent": { "boost_goal": "goal_find_truth", "urgency_delta": 20 },
  "on_critical": { "force_branch": "investigate" }
}
```

- **正常**：不介入决策。
- **紧急**：提升关联目标紧迫度。
- **临界**：注入强制分支。

## 记忆系统

记忆决定角色如何理解当下。同一个场景，不同角色因为记忆不同，会做出完全不同的判断。

```json
{
  "memory_id": "mem_partner_death",
  "type": "origin",
  "tick": -17520,
  "location": "东城修车铺",
  "participants": ["搭档"],
  "content": "搭档躺在地上，嘴被堵着，脸上有血。我开了枪。他死了。",
  "importance": 100,
  "trigger": {
    "scene_similarity": 0.6,
    "keywords": ["修车铺", "倒地", "堵嘴"]
  },
  "effects": {
    "on_trigger": ["insert_flashback", "raise_goal_urgency"],
    "goal_id": "goal_never_again",
    "urgency_delta": 15
  }
}
```

记忆类型：情景、转述、推断、来源。触发方式：场景相似度、关键词、参与者、地点。重要度决定衰减与冷却。

## 行为树

行为树在主导目标给定的范围内，把意图拆解为具体动作。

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
          "children": [
            { "type": "Condition", "condition": { "path": "scene.ally_in_danger", "op": "==", "value": true } },
            { "type": "Action", "action_id": "confront_with_information" }
          ]
        }
      ]
    }
  }
}
```

节点类型：`GoalSelector`、`Selector`、`Sequence`、`Condition`、`Action`、`WeightedRandom`、`Loop`。

- **GoalSelector**：按目标绑定定位子树。
- **Selector**：从左到右执行，任一成功即停止。
- **Sequence**：全部成功才成功。
- **Condition**：查询黑板，表达式为真则成功。
- **Action**：输出动作决策。
- **WeightedRandom**：按权重随机选择。
- **Loop**：重复执行子节点。

禁忌过滤发生在动作候选层面：动作的 `category` 命中主导或约束目标的 `taboo` 时，节点被跳过。

## 叙事结构

三层结构：

| 层级 | 名称 | 跨度 | 控制什么 |
|---|---|---|---|
| L1 全书 | 叙事阶段机 | 全篇 | 宏观阶段，决定哪些目标与动作可用 |
| L2 卷 | 卷（Arc） | 三到十五章 | 子目标、伏笔、汇合点 |
| L3 章节 | 单章 | 一章 | 字数、强度、视角分配 |

阶段转换写在 `meta.json` 的 `phase_transitions` 中，每条包含源阶段、目标阶段、条件与优先级。同一时刻有多条满足时，取优先级最高的一条。

卷包含 `target_chapters`、`phases`、`required_characters`、`key_events`、`foreshadowing` 与 `convergence`。伏笔带回收期限与候选回收动作，逾期后进入人工审核队列。

### 作者意图与情绪曲线

作者意图写在 `narrative.json` 的 `authorial_intent` 中，包含主题、价值对立、母题与意象。母题带复现间隔与动作绑定，编排层维护每个母题的计数，间距超过复现间隔时提升对应动作的权重。

```json
{
  "authorial_intent": {
    "theme": "一个人能否在不伤害他人的前提下追求真相",
    "value_opposition": [{ "pole_a": "真相", "pole_b": "安宁" }],
    "motifs": [
      { "id": "motif_door", "description": "角色在门口停下", "recurrence_interval": 3, "tags": ["investigate"] }
    ]
  }
}
```

情绪曲线写在 `emotion_curves` 中，按卷与章节给出情绪标签与强度。强度影响句长上限与描写密度：强度越高，句子越短，描写越少。连续三章强度超过 `0.7` 时，下一章自动插入低强度章节。

### 时间跳跃

`time_skips` 定义两章之间的跳跃：时长、呈现方式与需要同步的系统。`omit` 直接切到跳跃后的场景，`summary` 用一句概述，`montage` 用两到三个片段压缩。同步会推进需求、世界时间与事件。

### 场景层

场景是章内的叙事单位，包含目标、阻碍、参与者、地点、时间范围、张力曲线、转折与出口。章节流水线按主导目标规划场景，场景在动作类型变化、地点变化或核心事件完成时结束。一个章节包含一到四个场景，章节边界优先落在场景边界。

正文按场景组织：场景开始时给出目标与阻碍，动作在场景内推进，场景结束时给出转折与出口，场景之间用转场句连接。这样章节读起来是一组有因果关系的场景，动作清单只是中间产物。

场景目标由角色目标里的 `scene_goals` 轮换给出，目标写成可核对的证据动作，例如「核对值班表缺掉的那一天」。目标可以按地点类型写成 `scene_goals_by_location`。修车铺核对工具架，码头核对浮标编号，避免在码头找抽屉。

`narrative.chapter_source` 决定章节的来源，取 `simulated` 或 `outline`，默认 `simulated`。`simulated` 先读取局势，再按局势认领场景，章节由目标里程碑结束；`outline` 按章节大纲与节拍推进，章节按字数结束。`simulated` 把 `scene_settings.beats` 设为真时保留大纲用于节奏，场景目标仍来自局势。局势按威胁、移动中的计划、新事件、代价与平静的顺序判定，分别指向对峙、移动、调查、休整与自由行动。场景目标与阻碍从 `scene_text.situation_goals` 与 `situation_obstacles` 取模板，填入相关角色、地点与事件；场景的第一个动作从推荐类别中选取，后续动作回到行为树。`scene_settings.situation_boost` 提高推荐类别的权重，`situation_scan_ticks` 控制平静时逐刻推进的世界时间。场景结算读取谈判结果，转折与出口按 `situation_turns` 与 `situation_exits` 写成预期与实际的差值。

`simulated` 用动作的 `goal_affinity` 累加主导目标进度，达到 `goals[].completion.target` 且篇幅达到 `scene_settings.simulated_min_ratio` 时结束章节；`simulated_scene_actions` 限制单场动作数，`situation_scan_ticks` 控制平静时逐刻推进的世界时间。有局势的场景登记到承诺账本，场景结束时写入回收结果，状态接口的 `commitments` 与 `chapter.situation` 可以查看。

同一地点在本章再次进入时，场景框改用 `revisit_frame_templates`，用光线、天气与物件位置交代时间已经过去；刚发生地点切换时不再叠加再次进入的场景框。每个场景最多引入 `scene_settings.clues_per_scene` 条新物证，其余细节回扣已有证据。

### 叙事陷阱

`narrative.json` 定义三类陷阱：

| 类型 | 作用 |
|---|---|
| `twist_events` | 条件满足时替换动作结果，例如“扳手不是凶器” |
| `hidden_rules` | 线索达到数量后揭示世界规则，例如“出口不存在，必须摧毁核心” |
| `betrayal_events` | 条件满足时翻转角色立场，并生成事后重新解释 |

陷阱在行为树产出动作之后、世界层执行之前介入。反转只替换结果，不修改行为树的意图。

### 实例系统

`instances.json` 定义无限流实例模板，包含独立地图、世界规则、隐藏规则、首领、奖励与失败后果。`meta.instance_mode` 打开实例循环后，章节流水线在章节开头判断：

- 角色在 Hub 且没有进行中的实例时，按难度生成并进入实例。
- 实例的首领击败条件满足时结算，发放积分并返回 Hub。
- 难度按完成实例数量与最近三个实例的隐藏规则发现率调整。

实例地图覆盖世界地图；实例 非玩家角色与首领在实例期间写入黑板，结算时移除。

### 叙述者可靠性

`narration.reliability` 控制叙述者与角色认知的距离：

| 取值 | 效果 |
|---|---|
| `reliable` | 忠实呈现角色认知 |
| `biased` | 呈现角色相信的版本，即使与现实不符 |
| `withholding` | 跳过 `withhold` 中的关键信息 |

`biased` 通过 `bias_source` 指向一条记忆，命中后使用 `bias_rendering` 中的文本。

### 多主角视角

`characters.json` 中 `role` 为 `protagonist` 或 `pov_weight` 大于零的角色都是可切换视角。`chapter_modes.mode` 决定单视角、交替视角或汇合视角。叙事优先级由基础权重、阶段系数、紧迫系数与新鲜度系数加权求和，再按本章已经使用的视角次数衰减；切换处插入 `pov_switch_marker`。模拟层为当前视角角色设置活动标记，同一角色不会在同一时刻既被视角控制又被 非玩家角色模拟。

## 世界层

世界层处理多个角色同时存在时的相互影响：

- **地图**：地点、连接、距离、移动与闭塞。
- **时间**：刻、时段、日；主角每次行动推进世界时间，非玩家角色在同一时间轴上结算。
- **事件总线**：同地点即刻、相邻地点延迟一刻、两跳以上通过传闻传播。
- **日程**：非玩家角色的默认计划与覆盖条件。
- **非玩家角色计划**：每个非玩家角色按目标生成三到四步计划，例如查探、赶路、对峙；计划按顺序执行，完成后重新规划。
- **计划记忆**：计划结果按目标与类别记录；目标可以显式指定 `category`，未指定时从编号、陈述与场景目标推断；同一类别下的其他目标贡献半权重，成功率高的动作会被用于相似目标上。配置校验拒绝未知类别。
- **信念**：角色持有关于世界的信念，带置信度、来源与有效期；观察事件写入信念，计划按信念前往目标位置，误判与错失由此产生。
- **阵营**：成员归属、阵营关系、领地与个人声望；对白与反应把双边关系与阵营关系相加，攻击本阵营成员降低攻击者的个人声望。
- **意图**：从动作类别、标签与目标推断意图，累积证据；首次出现的敌意意图降低关系并提升紧迫度。意图学习从历史计划里估计动作类别与目标类别的关联，规则给先验，行为给后验。
- **资源**：通用存量，按刻衰减，跌破临界值时提升目标紧迫度、降低需求或广播事件；类型包决定世界里存在哪些资源。
- **经济**：资源按价格买卖，买入加 `spread`、卖出减 `spread`；买卖积累供需压力，价格响应压力并向目标价回归；生产链按周期把投入转换为产出，库存地点约束买卖。
- **欺骗**：动作的 `plant_belief` 效果给目标角色写入信念，来源标记为行动者；目标会按假信念行动，后续高置信度证据可以覆盖。
- **自然死亡**：每刻检查生命，归零触发死亡流程；动作 `change_hp` 削减生命；资源耗尽可通过 `on_depleted` 声明死亡。
- **调度器**：按角色层级与视角权重排序，同优先级按种子打乱；同一输入产生同一行动顺序，结果可复现。
- **回合结算**：先收集本回合全部计划动作，再统一消解同一目标、物品与资源争夺、移动容量冲突，并检查敌对行动能否锁定目标，最后依次应用效果；被中断的行动写明原因并记为失败。
- **锁定**：敌对行动要求能看见目标；目标轮廓被完全遮蔽时判为无法锁定，标记中断并触发重规划，部分遮蔽只让行动静默。
- **搜索**：锁定失败的同时记下目标方位，`perception.search_ticks` 内即使仍被遮蔽也能锁定，掩体后的目标因此要多花一个回合。
- **中断叙述**：中断记录按主角视角过滤，用全局词库 `common.interruption` 写成一句叙述进入章节。
- **知悉传递**：知道方位就是一条 `location:{目标}` 信念；同地的社交行动把它告诉听者，置信度按 `perception.share_decay` 逐次递减，来源标为告知者，于是掩护、召唤与协同有了机制基础，误传与 contested 也由信念系统处理。
- **视线几何**：地点可声明能直接看见哪些地点，`sight_hops` 限制视线跳数，`sealed` 与 `media` 控制遮挡与透过率；`view_directions` 配合角色朝向形成视线锥，`block_path` 与 `open_path` 提供动态遮挡。
- **三维视线**：地点可声明平面坐标、地面高度、顶面高度与遮挡墙；按方位角判断视野锥，按射线中点高度判断是否被墙或顶面挡住；未声明三维数据的地点保持二维可见关系。
- **持续感知**：`current.alertness` 缩放视觉、听觉与嗅觉范围，睡着或分心时范围归零；拓扑遮蔽随时可以开关。
- **空间遮蔽**：遮蔽体在水平面上是旋转矩形，带朝向、长宽与高度；信号穿过连线时按 `1 - opacity` 衰减，视线额外比较进入点高度与顶面，端点落在矩形内部时不算遮挡。
- **遮蔽体演化**：`drift` 声明路径与每刻速度，位置是刻数的函数，时间跳跃分成几块结果相同；`lifetime` 到期后遮蔽体消失并广播 `occluder_gone`；`place_occluder`、`move_occluder`、`drift_occluder`、`shade_occluder` 与 `remove_occluder` 五种效果驱动变化，`PerceptionSystem.occlusion` 给出目标方向的剩余强度与遮挡体编号。
- **覆盖率**：目标按身高与肩宽张成角矩形，遮蔽体在角空间占据矩形，开孔从矩形中挖去，重叠处按透射率相乘，加权面积占目标轮廓的比例即为覆盖率。感知强度等于路径强度乘以轮廓可见比例，两者各管介质与遮蔽，进入场景状态 `cover`，超过 `cover_hide_above` 时敌对行动静默完成，不广播 `action_visible`。
- **角色站位**：角色可用 `current.x` 与 `current.y` 声明精细位置；未声明时按地点 `placement_radius` 与角色编号的摘要算出固定站位，同一地点内的掩体无需手工坐标。
- **认知简报**：场景简报包含阵营、资源、信念与意图摘要，传闻按可信度写入信念，角色会带着误判行动。
- **跳跃结算**：时间跳跃按 `max_skip_ticks` 分块运行世界模拟，非玩家角色在跳跃期间继续行动。
- **阵营演化**：个人声望越过阈值后推动阵营关系，支持加入与退出；经济价格随买卖压力变化，并向目标价回归。
- **关系轴线**：关系可以按信任、畏惧、敬重等多维记录；主导轴线决定对白语气、话题与回避项，轴线与阈值由类型包声明。
- **天气**：天气按确定性概率切换，改变视觉、听觉、嗅觉范围与移动耗时；雾、雨、风、雪都能表达。
- **商人竞争**：每个商人有独立库存、加价率与收价折让；同一地点多名商人按报价竞争，低价者优先成交，库存不足时拆分到次低商人。
- **计划备选**：计划步骤可以声明备选动作，规划器按计划记忆的成功率选择；失败会记录并影响下一轮规划。
- **关系冷却**：关系分当前态度与长期羁绊。静默时态度向羁绊回落，羁绊极慢冷却；有接触时不冷却，久别重逢仍能接上旧情。
- **声望态度**：个人在阵营里的声望按权重进入对白态度，名望高的人更受礼遇。
- **对白记忆**：每次对白写入双方记忆，后续场景可以引用“与谁谈过什么”。
- **物品所有权**：动作可以声明执行前置物品与消耗物品；缺件时行为树不选、执行器拒绝。
- **需求消耗**：需求按刻消耗资源，资源不足时需求加速下降。
- **阵营招募**：无阵营的角色会被声望最高的阵营招募，招募线由类型包声明。
- **谈判裁决**：对白可以带一次谈判判定，关系与确定性随机决定成败，并设置成功或失败标志。
- **多轮议价**：谈判可以分多轮报价，抗拒度逐轮下降，关系与资源筹码决定成交轮次。
- **谈判情绪**：谈判者按轮次积累耐心与压力，按让步曲线调整抗拒度；耐心耗尽或压力过高时退出，让步可以挽回。
- **地点价格**：库存多的地点价格更低，同一商品在不同地点有不同报价。
- **事件因果**：事件可以声明导致它的原因，沿因果链可以回溯到根因。
- **伪装识别**：观察到的动作与已推断意图冲突时积累怀疑，怀疑衰减并进入认知简报。
- **条件计划**：计划步骤可以声明条件，条件不成立时整步跳过，全部跳过则本轮待机。
- **领地控制**：地点由在场成员与个人声望决定控制者，无人时回退到配置领地。
- **连续时间**：一次推进按动作耗时建立时间线，逐片推进世界，同一窗口内合并冲突与事件；窗口大小由 `simulation.window` 控制。
- **浮点时间**：刻使用浮点数，动作耗时、完成时刻、事件时间戳与时间窗口支持小数，按精确时间排序。
- **严格物理时间**：行动按连续区间记录，时间线按精确端点排序；窗口为零时逐端点推进，同一端点按优先级合并，移动耗时支持小数。
- **严格并行**：行动记录开始与结束区间，区间重叠视为并发；冲突只在重叠区间裁决，并行数进入阶段报告。
- **效果隔离**：同一时间片的并行行动各自在独立世界视图上推演，只记录状态差异；地图、资源、关系、事件与信念按路径合并，列表按主键合并，同一路径由优先级高的行动胜出。
- **派生缓存**：地图、事件、传闻、阵营、资源、经济、天气、日程、感知、时间、关系、意图与意图学习均提供重建接口，世界层统一重建；隔离推演前后重建派生索引，隔离结果不依赖缓存的历史状态。
- **视图生命周期**：地图、事件、阵营、资源、经济、天气、日程、传闻、感知、时间、关系与意图分别监听数据来源路径，变化时自动失效；监听可指定优先级，高优先级先执行，同优先级按注册顺序；注册返回注销句柄，系统销毁时统一注销，热加载不累积监听。
- **事件队列**：待投递事件保存在黑板，记录到期时刻、目标角色与事件；队列可随快照恢复，隔离推演只重放捕获的广播。
- **副作用隔离**：推演期间的广播事件与章节事件先收集，按事件编号去重后在合并完成时统一发送。
- **阶段报告**：每次世界推进产出阶段、到期、计划、中断、重规划、并行、隔离、副作用、生效、事件与告警的计数，只用于观测。
- **中断重规划**：行动被结算器中断时，为同一目标重新规划并排除原动作，同回合重试一次，重规划数进入阶段报告。
- **事件反应**：非玩家角色读取自己的已知事件，被攻击或目睹死亡时调整关系、提升目标紧迫度并改变阵营声望。
- **关系化台词**：场景简报按关系强度给出称呼、语气、话题与回避项，模型据此写不同人物的对白。
- **非玩家角色对白**：两个非玩家角色在场且发生交谈时，单独渲染一到三句对白，写入 `npc_dialogues`；主角在场时作为旁听对话进入场景简报。对白使用独立的 `budget.dialogue` 上限，不再占用场景渲染预算；调参日志单独记录上限、已用、调用数、延迟、失败与模板回退次数。
- **感知通道**：视觉、听觉、嗅觉按距离与时段过滤事件；响度放大的听觉可以穿过闭塞地点，闭塞阻断视觉与嗅觉；角色可以覆盖三档范围与气味类型。气味类型由基础集合与 `custom_scent_types` 组成，配置校验拒绝未声明的类型。
- **非玩家角色模拟**：每个 T1 以上角色按自己的目标、计划与行为树行动，按与主角的距离决定结算频率；没有行为树的角色使用默认动作池。
- **关系网络**：有向边记录类型、强度、债务与最后接触时间；动作改变关系，关系反过来影响对抗、交谈与外交的权重。
- **非玩家角色交流**：同一地点的非玩家角色按概率交换最近一次已知事件，信息在角色之间流动。
- **叙事筛选**：世界事件写入角色的 `known.events`；场景简报只取主角已经知道的事件，主角不在场的事件不会直接进入正文。
- **传闻**：地点扩散、非玩家角色携带、可信度衰减与变异。
- **非玩家角色分层**：T0 布景、T1 反应式、T2 有日程、T3 完整。
- **物品冲突**：按主角、T3、T2、T1 的优先级解决。
- **角色死亡**：行为树停止，记忆保留，物品按继承规则分配，死亡作为最高优先级传闻传播。

```mermaid
flowchart LR
    T["世界时间推进"] --> W["日程与地图"]
    W --> SCH["确定性调度器"]
    SCH --> N["非玩家角色目标仲裁"]
    N --> B["非玩家角色行为树"]
    B --> PL["计划动作"]
    PL --> RS["回合结算"]
    RS --> E["动作效果"]
    E --> R["关系网络"]
    E --> V["世界事件"]
    E --> C["阵营声望"]
    E --> P["资源存量"]
    E --> M["经济价格"]
    V --> K["主角已知事件"]
    V --> B2["信念"]
    V --> I["意图"]
    B2 --> L["意图学习"]
    L --> I
    B2 --> N
    I --> N
    P --> N
    C --> N
    M --> N
    K --> S["场景简报"]
    R --> B
```

## 表达层

```mermaid
flowchart LR
    A["动作序列"] --> B["模板引擎"]
    B --> C["对话管理器"]
    C --> D["风格过滤器"]
    D --> E["一致性校验器"]
    E --> F["段落块"]
    F --> G["场景渲染器<br/>模板 / 大模型"]
    G --> H["块分组与编织器"]
    H --> I["章节正文"]
```

- **模板引擎**：查找模板、填充变量、输出原始文本。模板支持变体轮换与冷却，同一模板在近期窗口内不会重复。模板变量支持 `voice.verbs`、`voice.descriptors`、`voice.speech`，读取角色配置里的语言声音。
- **场景文本池**：场景目标、场景框、出口、转场与阻碍按池轮换；细节池按地点类型补充感官句，避免每章重复同一句开场。
- **地点物件池**：`place_props` 按地点类型给出可用物件，模板用它替代写死的道具，场景渲染提示词也用同一份池子列出「本地点可用物件」，避免码头场景写出修车铺的抽屉。提示词按场景编号轮换，只列 4 件可用物件，减少模型逐个罗列物件的倾向。提示词同时列出本章其他地点的禁用地点与禁用物件；一致性校验把其他地点的独有物件当作阻塞错误，回退模板。
- **场景渲染器**：默认使用模板段落；启用大模型时按 `llm.mode` 选择整场重写（`rewrite`）或草稿润色（`polish`）。
  重写只在事实边界内调整叙述顺序；润色保留草稿的事件顺序、关键动作与结果，只提升句式、感官细节与信息密度。
  提示词先定情绪与节奏，避免写成动作清单。
  提示词列出每个在场人物的表达习惯：语速、句长、打断倾向、偏好的句式、避免的句式、口头禅与说话方式；不使用「停顿了一下」「没有抬头」这类通用节拍充当人物特征。
  改写结果经过场景一致性校验与重复度检查，失败回退模板并记录回退。
- **句长控制**：模板用 `sentence.max_length` 拆分长句，大模型用 `sentence.llm_max_length` 控制句长上限，两者分开，避免把模型逼成连续短句。
- **块分组与编织器**：章节草稿按块保存动作、场景、注释与视角；装配时合并相邻同类动作，再分析句间关系、调整连接方式。场景改写只替换动作块，不破坏后续段落。超过 `assembly.max_paragraph` 的段落按句子边界拆成短段落，便于阅读。
- **风格过滤器**：按风格参数调整句长、选词、标点与修辞；意象按最近使用记录轮换，避免连续重复。
- **对话管理器**：管理对话轮次、潜台词、打断与称呼；停顿按概率追加，避免与模板里的停顿重复。
- **一致性校验器**：动作级校验在模板渲染后执行；场景级校验在大模型改写后执行，检查死亡角色、物品归属、地点与目标禁忌。
- **渲染后约束修订器**：在一致性校验之后、写入场景之前，把正文里的时间词、其他地点、其他地点物件与不属于自己的物品改回当前场景事实；姓名近形字同样在这一步替换。修订记录写入章节报告的 `constraint_repairs`，每个场景可以单独定位改了哪些词。

模板变量支持来源链：

```text
action.params.X
blackboard.path.to.X
blackboard.current_character.X
lexicon:category.subcategory
lexicon_by_type:file
context.time_period
context.location_type
literal:"固定文本"
```

### 大模型渲染器

表达层默认使用模板渲染。界面里的「模型管理」负责维护供应商、模型、任务分配、渲染模式与密钥：

- 模型条目包含接口地址、模型名称、密钥环境变量、温度、最大输出 token、超时、思考模式与模态能力。
- 思考模式支持 `auto`（跟随模型）、`enabled`、`disabled`。以 LongCat-2.6-Flash-Preview 为例：上下文 1M，最大输出 256K，思考预算固定 65536；开启思考时 `max_tokens` 必须覆盖思考预算与正文，超时相应提高，最高 600 秒。
- 场景渲染是整场改写，逐条复述动作会失去节奏；提示词要求先确定情绪与节奏，再选择详写与略写的动作。
- 模型只返回 `reasoning_content`、没有正文时，引擎报告思考占满预算并回退模板；界面「模型管理」可以直接选择思考模式。
- 设置环境变量 `NOVEL_LLM_DISABLED=1` 可以保留模型配置但强制走模板，测试与临时停用时使用。
- 模态能力声明模型支持的输入类型与输出类型，取值为文本、图像、音频、视频、文件。大模型渲染要求当前模型同时支持文本输入与文本输出。
- 渲染模型只能从支持文本输出的模型里选择；其余模型保留在列表中，供后续的图像、音频与视频任务使用。
- 密钥写入项目根目录的 `.env`，不进入配置堆叠与版本库；配置本身保存在 `config/global/llm.json`。
- 连接测试会向模型发送一次最小请求，返回延迟与回复；失败时显示具体原因。

```json
{
  "renderer": "llm",
  "active_model": "default",
  "models": [
    {
      "id": "default",
      "label": "OpenAI · GPT-4o mini",
      "base_url": "https://api.openai.com/v1",
      "model": "gpt-4o-mini",
      "api_key_env": "OPENAI_API_KEY",
      "input_modalities": ["text", "image"],
      "output_modalities": ["text"],
      "temperature": 0.7,
      "max_tokens": 800,
      "timeout": 30,
      "thinking": "auto"
    }
  ],
  "cache": true,
  "cache_dir": ".cache/llm"
}
```

- 程序仍然负责目标、行为树、记忆、需求、场景与世界状态；大模型只改写一个场景内的动作序列。
- 输入包含场景目标、阻碍、地点、参与者、主角物品与状态、动作序列、风格、叙述视角、角色声音、参考句式与近期短语。
- 改写后检查重复度；过高时换一种句式重试一次，仍然过高则回退模板。
- 输出经过场景一致性校验；校验失败、请求失败或未配置时自动回退到模板渲染，并记录回退次数与最近错误。
- 结果按模型标识与 提示词哈希缓存到 `.cache/llm/`，相同场景不会重复调用。
- 默认 `renderer` 为 `template`，不产生外部请求。
- 界面显示本次会话的大模型场景数、模板场景数与回退次数；回退时在生成控制面板显示提示。

**A/B 评估**

`uv run novel-engine ai-ab --stack your-genre` 会生成一章，并对每个场景同时渲染模板版本与大模型版本。

启发式评估器比较连贯性、多样性、紧张感、动机与场景事实覆盖，输出两个版本的分数和胜出方。`compare_renders` 的每个场景还带 `market`，分别给出模板版本与大模型版本的 `retention` 与 `market_fit`，用于观察两种渲染在市场维度上的差异。

接口对应 `POST /api/ai/ab`。结果用于发现明显回归，不构成文学质量结论。

## 编排层

章节流水线由四部分组成：

1. **章节准备**：章节号加一，读取上一章评估给出的指导；处理时间跳跃、阶段转换、情绪曲线、实例循环、隐藏规则后果与场景开场；推进需求，重建运行时场景状态，触发记忆，激活目标并仲裁；随后生成章节大纲，把一章拆成三到五个节拍，每个节拍写清目标、决策、代价与证据变化。
2. **动作执行**：行为树在节拍内产出动作，渲染为段落，应用完成效果，推进世界时间、需求与记忆；随后检查隐藏规则与背叛事件，产出场景内块。节拍的主推动作获得额外权重，避免场景原地打转。
3. **场景收束与章节装配**：判定场景完成，生成转折与出口；把道具账本、姓名登记、场景时钟、节拍简报与上一场结尾交给场景渲染；需要时调用大模型改写场景动作块并执行场景一致性校验；按块分组、编织、定稿、保存并评估。
4. **评审与修复**：市场、编辑、虚拟读者三视角输出结构化问题，问题带场景编号、原文引文、问题类型与修复动作；修复规划器按严重度执行场景级重写，重写后再次评审；最后写入章节报告与达标结果。

章节草稿以块为单位保存动作、场景框、注释与视角标记。块分组只合并相邻同类动作，场景改写不会移动后续动作的归类。

**评估与反馈流程**：

- 质量评估器每章运行，统计紧张感、连贯性、多样性、动机，并计算唯一动作、模板重复使用与重复八字串。
- 风险信号写入 `weight_adjustments`，行为树在下一章按 `action_id`、`action_tag`、`category` 应用权重。
- 叙事指导写入 `narrative_guidance`，表达层据此调整细节密度、对话停顿与模板近期窗口。
- 章节内的动作预算与类别预算限制同一动作与同一类别的连续重复使用；模板近期窗口限制同一模板在窗口内重复。

**状态层**：

- 道具账本记录每件道具的持有人、所在地与最后出现的场景。动作效果与场景正文都会更新账本；场景渲染提示词读取账本，渲染之后校验持有人是否被凭空改变。
- 姓名登记记录每个角色的正名、别名与禁用近形字。渲染之后按人物动词上下文识别近形字并替换，例如把「石落」改回「沈落」。
- 场景时钟把世界时间映射为日、时辰与时段。场景渲染提示词携带时间标记，渲染之后检查正文里的天色、光线与更声是否与场景时段冲突。

**章节报告**：每章写入 `reports/0001.json`，包含大纲节拍、每个场景的来源（大模型或模板）、回退原因、动作清单、道具变化、时间标记、姓名与时间告警、约束修订、三视角评审、修复记录、预算、`llm_stats` 与可发布判定。

`llm_stats` 汇总场景渲染、非玩家角色对白、编辑评审三路调用与模板回退。`GET /api/stats/llm` 返回最近五章的 `llm_stats` 趋势。`GET /api/chapters/{number}/report` 返回同一份数据。

**可发布判定**：`market.retention_floor`、`market.editorial_floor`、`market.readers_floor` 分别给出三个视角的分数线。三个视角都达到各自分数线，且没有严重度八十以上的问题时，`ship_ready` 为真。`market.stop_when_unshippable` 为真时，批量生成在某一章不可发布后停止，并把章节与达标情况写入项目元数据；为假时继续生成，只在报告里记录未通过。

章节边界：

| 类型 | 触发条件 | 处理 |
|---|---|---|
| 硬终章 | 字数达到安全上限 | 立即结束 |
| 硬终章 | 主角失去意识、死亡或进入新世界 | 立即结束 |
| 软终章 | 字数达到最小阈值，且处于自然断点 | 在断点处结束 |
| 继续 | 以上均不满足 | 回到行为树执行 |

## 算法参数与标定

内容参数在配置堆叠里，算法参数在 `config/global/tuning.json`。两者分开管理：前者决定写什么，后者决定怎么选、怎么评、怎么收束。

### 参数分区

- `action`：动作权重、章节与类别预算、重复惩罚。
- `bandit`：线性上下文赌博机的先验、探索温度与倍率边界。
- `evaluation`：评估公式、风险阈值与调整倍率。
- `objective`：质量目标的四项权重、事实覆盖权重与重复惩罚。
- `scene`：场景边界打分（含类别、地点、目标、张力、线索与长度权重）、每场景线索数、最小动作数与多视角块数。
- `novelty`：模板与词库的 n-gram 新颖度、近期窗口与标签加成。
- `assembly`：段落合并上限。
- `llm`：改写模式（`rewrite` 整场重写 / `polish` 草稿润色）、重复度重试与回退阈值。
- `editorial`：可选编辑评审的开关、权重、模型、人设与 rubric。编辑按人设输出总分、结论、问题与建议，不套固定评分维度。
- `decision`：决策后端的开关、主备选择、大模型预算、阈值与缓存。
- `market`：开篇与章末的检查字数、钩子词、释放间隔、成长跳级与代价要求、外部反馈权重。
- `diagnosis`：场景诊断开关、规则或大模型模式、严重度阈值、每章修复预算与大模型诊断预算。
- `readers`：虚拟读者的开关、模型、模式、评估间隔、读者数量、超时、思考模式与评分校准。
- `review`：章节级修复开关、修复轮数与下一章反馈条数上限。
- `simulation`：非玩家角色模拟开关、与主角同地/相邻/更远地点的结算间隔、每章每个 非玩家角色的动作上限。
- `budget`：每章渲染、对白、诊断、编辑、读者、决策的模型调用上限。
- `pacing`、`memory`、`dialogue`、`consistency`、`weaver`、`power`：节奏、记忆冷却、对话停顿、一致性阈值、编织与力量阈值。

### 质量目标

`QualityObjective` 把六项分数按 `objective` 权重合成，再减去重复八字串惩罚。可选的编辑评审只给一个总分，按 `editorial.weight` 与六项综合分混合；编辑评审不拆成连贯、多样这类固定维度。

| 分数 | 衡量什么 |
|:--|:--|
| `tension` | 章节强度、动作重复率、对话比例、章末标点 |
| `coherence` | 重复八字串、重复开头、动作重复使用 |
| `variety` | 动作与类别多样性、句长方差 |
| `motivation` | 主导目标的黑板紧迫度 |
| `retention` | 开篇钩子、章末钩子、中段推进、字数贴合、实体信息密度 |
| `market_fit` | 释放场景、场景数、对话比例、成长与代价是否同时发生 |

### 市场层

市场层把“读者会不会追下去”拆成四个可检查的结构，全部落在配置与状态里，不依赖模型自觉。

```mermaid
flowchart LR
    R[recipe.json<br/>类型配方] --> C[章节契约<br/>开篇 · 中段 · 章末]
    R --> B[节拍记账<br/>压抑与释放]
    R --> G[成长账本<br/>等级 · 资源 · 代价]
    C --> E[市场评估<br/>retention · market_fit]
    B --> E
    G --> E
    E --> O[质量目标]
    O --> W[bandit 奖励]
```

- **章节契约**：`ChapterContract` 检查前 `opening_words` 字内有没有钩子信号、最后 `closing_words` 字内有没有钩子信号、动作类别变化是否达到 `recipe.contract.mid_beats`。钩子信号包括问号、省略号、感叹号、转折词、数字，以及运行器写入的结构标记。
- **钩子生成**：开篇钩子从 `opening_hooks` 池选择，优先与第一个场景的目标共享词组；没有匹配时按章轮换。钩子写进第一个场景的场景框，与场景一起渲染，不单独成块，避免钩子悬在正文之外。章末钩子从 `closing_hooks` 池轮换。钩子承担结构作用，不计入评分。
- **节拍记账**：`BeatLedger` 记录每章是否释放。`release_every` 到期时，运行器把第二个场景规划为释放场景，使用 `release_goals`、`release_obstacles` 与 `release_closes`。没有释放的章节会在下一章欠账。
- **成长账本**：`GrowthLedger` 在章节开始与结束时快照等级、资源、关系、状态与生命。升级超过 `growth_max_jump` 记违规；变强但没有代价（掉血、掉资源、掉关系、战斗类动作）记 `growth_without_cost`。`levels_per_chapter` 给出每章期望等级，领先或落后超过 1 级记 `growth_ahead` 或 `growth_behind`。
- **市场评估**：`MarketEvaluator` 输出 `retention` 与 `market_fit`，进入质量目标与 bandit 奖励。没有释放、没有钩子、字数偏离配方，都会直接反映在分数上。
- **外部反馈**：`projects/current/feedback.jsonl` 每行一条：
  ```json
  {"chapter": 1, "retention": 72, "market_fit": 65, "editorial": 58, "reader": 52, "source": "platform", "comment": ""}
  ```
  `editorial` 与 `reader` 是人工标注，可选。
- **反馈混合**：`MarketEvaluator` 按 `market.feedback_weight` 混合平台数据与结构分；没有反馈时只用结构分。
- **反馈校准**：`FeedbackCalibrator` 用真实反馈对照三个视角。有 `editorial` 与 `reader` 标注时优先用人工分；没有时退回平台追读与类型符合分。输出 `market_bias`、`reader_bias`、`editorial_bias`、三个样本数与校准建议，写入 `critiques[].calibration`。
- **导入反馈**：`uv run novel-engine feedback --input feedback.csv` 把章节、追读、类型符合数据导入；CSV 列名为 `chapter,retention,market_fit,source,comment`，非法行跳过。
- **应用校准**：加 `--apply` 后，按建议调整 `objective.retention`、`editorial.weight` 与 `readers.calibration`，并补偿 `objective.variety`，权重之和保持为 1。读者偏差同时放宽或收紧 `readers.json` 的容忍度（字段名 `tolerance`）。
- **无反馈时**：`baseline` 为 `none`，校准只给三个视角的分歧提示，不猜权重。

### 动作选择

行为树保留目标亲和、需求紧迫、近期重复、章节预算与母题；线性上下文赌博机为每个动作维护岭回归后验，用 Thompson 采样给出倍率。奖励是章节质量目标，特征随动作写入元数据，章节评估后更新，状态存在黑板。移动与调查类别每章有独立上限，避免场景来回折返与线索堆叠。

### 重复控制

模板选择不再只用硬窗口，而是用近期文本的 n-gram 重叠计算新颖度，按 `novelty.penalty` 混入权重；`hard_window` 可切回硬过滤。模板变体、冷却与近期窗口共同作用。

### 场景边界

`SceneBoundaryScorer` 把类别变化、地点变化、目标变化、张力与长度合成一个分数；阈值、权重与最小动作数都在 tuning 里。最大动作数仍由场景配置决定。主角离开当前地点时，场景立即收束，新场景从目的地开始。动作目标必须是当前在场的角色，不在场的目标会被忽略，避免把远处角色写进当前场景。

### 标定

`uv run novel-engine tune --stack your-genre --trials 10 --chapters 2 --write` 用 Optuna 的 TPE 采样搜索 tuning 参数，目标为章节质量分均值；先跑基线，再跑试验，`--write` 写回 `tuning.json`。界面的「算法参数」可以查看、编辑与恢复默认。

## 三个评估视角

引擎把“这一章好不好”拆成三个视角，每个视角独立记录，职责不重叠。

| 视角 | 谁在判断 | 输出 | 是否进质量目标 |
|:--|:--|:--|:--|
| 市场评估 | 程序 | 追读、类型符合、钩子、释放、字数、信息密度 | 是，六项中的 `retention` 与 `market_fit` |
| 编辑评审 | 一个编辑人设 | 总分、结论（继续、修改、放弃）、具体问题、修改建议 | 可选，按 `editorial.weight` 与六项综合分混合 |
| 虚拟读者 | 一组读者人设 | 阅读评分、是否点下一章、弃书点、下一章期待、带证据的评论 | 否，默认 shadow 只记录 |

编辑与读者都用人物视角判断，不套用「连贯性、多样性」这类固定评分维度。编辑按自己的职业判断给总分、结论与问题；读者按自己的偏好与容忍度说会不会追、在哪里弃。聚合时保留每条原始意见，不用一个平均分掩盖分歧。

`ReviewPipeline` 一次跑完三个视角，输出 `ReviewReport`，写入 `critiques[].review`。

`RepairPlanner` 把 `rewrite_scene` 与 `rewrite_chapter` 映射到修复动作。`ChapterRepairer` 按场景或整章执行重写。其余问题转成 `market_note`、`editorial_note`、`reader_note`，供下一章提示词使用。

`budget` 限制每章渲染、诊断、编辑、读者与决策的模型调用次数。超限时跳过对应视角并记录。`critiques[].budget` 保存调用用途、次数与延迟。`critiques[].repairs` 保存实际执行的修复。`critiques[].repair_failures` 保存未匹配到场景或模型返回空的修复。

场景替换三级都失败且开启 `review.chapter_repair` 时，回退到整章重写，记录为 `chapter_fallback`。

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

编辑评审的配置在 `tuning.json` 的 `editorial` 段，包含人设与评分标准（字段名 `persona` 与 `rubric`）；读者画像在 `config/global/readers.json`。

## 决策模型

动作选择支持两种决策后端：大模型与 System One 决策模型（Jev 这类）。大模型理解力更强、速度慢；决策模型输入状态和一组候选，直接输出概率，速度快。两者可以主备组合，也可以同时跑用于对比。

```mermaid
flowchart LR
    S[黑板状态 + 候选动作] --> P{primary}
    P -->|llm| L[大模型决策]
    P -->|jev| J[System One 决策]
    L -->|有效| V[程序校验]
    L -->|失败或超出预算| F{回退}
    J -->|p ≥ 阈值| V
    J -->|失败或低置信| F
    F -->|jev| J
    F -->|llm| L
    F -->|bandit| B[bandit 加权随机]
    V --> E[执行]
    B --> E
```

- 接口：System One 用 `POST /v1/systemone`，`state` 加 `questions`；`choice` 返回 `choice`、`confidence`、`probabilities`。大模型用配置的聊天接口，要求只输出 `{"choice": "<候选 id>", "confidence": 0.0}`。
- 配置：`tuning.json` 的 `decision` 段。
  - `mode`：`off`、`shadow`、`cascade`。
  - `primary`：`llm` 或 `jev`，主决策后端。
  - `fallback`：`llm`、`jev` 或 `bandit`，主后端失败后的备用后端。
  - `llm_budget`：每章最多由大模型决定的次数，其余交给备用后端。
  - `thinking`：大模型决策的思考模式，`auto` 沿用模型配置。
  - `threshold`：System One 的选中概率阈值，只有达到阈值才采纳。
  - `endpoint`、`model`、`api_key_env`、`timeout`、`cache`、`cache_dir`、`max_options`、`log_shadow`。
- shadow：主备两个后端都调用，只记录选择与置信度，不影响生成。用 `agreement` 与最终动作对比，积累 100 到 200 章后拟合阈值。
- cascade：主后端有效就采用；失败或超出预算时走备用后端；备用后端也失败时回退到 bandit。
- 校验：候选动作由程序构造，已排除目标禁忌、章节与类别硬上限的动作；选中的动作必须是候选之一，否则回退。每个候选的描述里带引擎先验权重，决策后端可以看到程序偏好。
- 日志：`tuning.jsonl` 的 `type: decision` 记录候选、主备选择、概率、置信度、延迟、是否一致、是否采用。
- 密钥：`api_key_env` 指向 `.env` 里的变量，默认 `TYPESAFE_API_KEY`；本地兼容服务可以留空。
- 注意：公开决策模型多在软件工程与工具调用上训练，小说的动作选择分布不同；先看 shadow 数据，再决定是否开启 cascade。阈值不要直接用 0.5，按 shadow 数据拟合。

## 命令行

以下命令都在 uv 环境中执行，统一使用 `uv run` 前缀，例如 `uv run novel-engine generate --stack your-genre`。

```bash
# 列出配置堆叠；没有时用 --stacks 指向外部配置目录
novel-engine stacks

# 生成 3 章并打印；stack id 来自你自己的配置目录
novel-engine generate --stack your-genre --chapters 3 --new-book

# 生成无限流实例
novel-engine generate --stack your-genre --chapters 4 --new-book

# 生成指定类型
novel-engine generate --stack your-genre --chapters 3 --new-book

# 校验类型包
novel-engine genre --stack your-genre

# 从显式类别标注学习关键词权重
novel-engine goal-learn --stack your-genre

# 指定文风与书稿标题
novel-engine generate --stack your-genre --style your_style --title 示例 --chapters 5

# 设置全局标志
novel-engine set-flag knows_dock true

# 修改角色状态
novel-engine set-state lin_mo hp 50

# 调整目标紧迫度
novel-engine set-goal goal_find_truth 95

# 添加记忆
novel-engine add-memory lin_mo '{"type":"episodic","content":"老周手里有一把扳手","importance":70}'

# 强制切换叙事阶段
novel-engine set-phase climax

# 热加载配置
novel-engine reload-config

# 保存检查点
novel-engine checkpoint

# 导出
novel-engine export --format md

# 分析范文风格
novel-engine ai-analyze-style sample.txt

# 对比模板渲染与大模型渲染
novel-engine ai-ab --stack your-genre

# 生成并写入配置堆叠
novel-engine ai-gen-config "克苏鲁加赛博朋克世界"

# 评估章节
novel-engine ai-evaluate --chapter 1

# 查看算法参数
novel-engine tuning

# 标定算法参数
novel-engine tune --stack your-genre --trials 10 --chapters 2 --write

# 导入平台市场反馈
novel-engine feedback --input feedback.csv --projects projects

# 启动 Web 控制台
novel-engine serve --host 127.0.0.1 --port 8000
```

运行时数据保存在 `projects/current/`。书稿索引在 `project.json`，章节正文在 `chapters/`，评审在 `reviews/`。检查点保存在 `checkpoint.json`，市场反馈保存在 `feedback.jsonl`，逐章运行摘要在 `runs.jsonl`。导出文件保存在 `outputs/`。

写入使用文件锁，未变化的文件跳过。每次覆盖前保留 `.bak` 备份，加载遇到损坏文件会提示备份路径。三者都在 `.gitignore` 中。

## 配图

封面、章节题图与正文插图三类。提示词由引擎按书名、卷、阶段、地点、情绪拼出，措辞来自配图配置。

```json
{
  "visual": {
    "enabled": true,
    "prompting": "tags",
    "medium": "电影剧照质感，自然光，克制配色",
    "templates": { "cover": "{genre} 小说封面，书名《{title}》，{style}，{medium}" },
    "tagging": {
      "mapping": { "location": { "第三码头": ["dock", "night", "rain"] } },
      "fallback": { "mood": ["neutral"] }
    },
    "inline_enabled": true,
    "inline_max": 2
  },
  "llm": { "tasks": { "cover": "art", "chapter": "art", "scene": "art", "visual": "writer" } }
}
```

| 提示词形态 | 适用模型 | 配置位置 |
|:--|:--|:--|
| `natural` 自然语言 | 接受整句描述的信息模型 | `visual.templates` |
| `tags` 逗号标签串 | 标签式模型 | `visual.tagging` |

标签式只使用题材、地点、时段、情绪四项枚举事实，书名、正文句子与人物姓名不进标签串。词表按来源分组，未命中的取值需要兜底标签，否则当场失败。

两种模型也可以一起用：`llm.tasks` 里给 `cover`、`chapter`、`scene` 各自指定模型，`visual.prompting` 决定提示词形态。要换形态时同时换模型的 `tasks` 指向即可。

**文本模型辅助**：`visual.assist` 打开后，引擎先拼好提示词，再交给任务 `visual` 的文本模型改写；改写模板写在 `assist_template`，必须含 `{prompt}` 与 `{task}`。结果按提示词摘要缓存。

**正文插图**：按场景的释放节拍与张力挑位置，上限由 `inline_max` 决定，插图落在该场景首段之后；控制台阅读区按段落序号渲染。

## 模型管理

模型按供应商组织，地址与密钥在供应商上一次写清，模型只写差异；不同任务可以各自指定模型。

```json
{
  "llm": {
    "active_model": "chat",
    "providers": [
      { "id": "local", "base_url": "http://127.0.0.1:11434/v1", "api_key_env": "LOCAL_KEY", "endpoint": "completion" }
    ],
    "models": [
      { "id": "base", "provider": "local", "model": "qwen2.5" },
      { "id": "chat", "provider": "local", "model": "qwen2.5:14b", "endpoint": "chat" }
    ],
    "tasks": { "scene": "base", "diagnosis": "chat" }
  }
}
```

| 任务 | 用途 |
|:--|:--|
| `scene` / `polish` | 场景正文与语言提升 |
| `dialogue` | 对白 |
| `diagnosis` / `readers` / `editorial` / `repair` | 诊断、虚拟读者、编辑评审、章节重写 |

任务留空跟随默认模型。模型引用的供应商必须存在，任务指向的模型必须存在。控制台的「模型管理」可以增删供应商、把模型归到某个供应商、并给七个任务各自选择模型。

## 续写模型

续写模型没有指令遵循能力，只会在原文后面接话。引擎用示例与锚点代替指令：

```json
{
  "llm": {
    "prompting": "demonstration",
    "models": [{ "id": "base", "endpoint": "completion", "model": "qwen2.5" }],
    "continuation": {
      "suffix": "　　",
      "stop": ["\n\n【", "\n\n\n"],
      "demonstrations": [{ "facts": "- investigate：林墨翻开桌面。", "text": "林墨翻开桌面，指尖在灰上停了一下。" }]
    }
  }
}
```

| 约束 | 含义 |
|:--|:--|
| 接口一致 | `endpoint=completion` 必须配 `prompting=demonstration` |
| 示例必需 | 续写式提示至少要有一组示例 |
| 结构化任务关闭 | 诊断、虚拟读者、编辑评审、决策顾问与章节重写都要求结构化输出，续写模型下不可用 |

正文约束由 `ConsistencyChecker` 与约束修订在渲染后执行：漏写道具、用错地点、写错姓名都会被修订，必要时回退模板。

## Web 控制台

- **生成控制**：文风、目标字数、叙事强度、单章/连续生成、停止、渲染模式与回退提示。
- **叙事阶段**：阶段机当前阶段与阶段说明。
- **当前卷**：卷名、阶段、关键事件、待回收与逾期伏笔。
- **干预**：用自然语言指定下一段动作类别，或使用快捷指令。
- **交互决策**：开启后行为树遇到标记为 `interactive` 的决策点时暂停，用户选择后继续生成本章。
- **阅读区**：章节正文、实时生成、复制、导出；编辑时正文与插图隐藏，只留编辑区，字数与目标差实时更新。
- **编辑**：整章编辑与段落编辑两种。双击任意一段进入段内编辑，只提交这一段；整章编辑保留原文件结构，`⌘/Ctrl + S` 保存。有未保存修改时切章、生成、导出都会先确认；可以一键还原已保存的版本。保存后按正文重新对齐场景偏移与插图锚点。
- **目录**：按卷分组折叠，支持按章号、标题与摘要搜索；每章显示阶段、字数、强度与配图数，并标出可发布或未达标；顶部给出总字数与目标进度，`↑` / `↓` 在结果中移动、`Enter` 打开。
- **目标面板**：目标状态、优先级、紧迫度、禁忌、主导与约束。
- **记忆面板**：记忆类型、内容、重要度、触发章节。
- **需求面板**：需求值、阈值、紧急与临界状态。
- **世界面板**：世界时间、地点、相邻地点与移动耗时、天气与三档透过率、资源存量与临界、当前地点价格、阵营声望与态度、空间遮蔽体的位置与朝向、世界事件、传闻。
- **认知面板**：主角对每个角色的图距离、遮挡比例、方位掌握，并标出知悉来自亲眼所见还是他人告知。
- **叙事面板**：情绪曲线、作者意图、场景记录、实例状态、叙事陷阱、视角记录。
- **评估面板**：三视角得分与各自分数线、达标情况、问题清单与严重度、修复记录与通过次数，下方附质量评分雷达、风险信号、权重调整与评估意见。
- **配置编辑器**：读取与保存配置堆叠中的 JSON 文件，保存后立即校验并重载。
- **模型管理**：维护供应商与模型、给七个任务各自选择模型、切换渲染模式与提示方式、设置模态能力与密钥，支持连接测试。
- **算法参数**：查看、编辑与恢复默认的 tuning 参数，保存后立即重载。
- **模型辅助**：配置生成器写入新的配置堆叠，风格分析师输出文风参数。

快捷键：`Ctrl/⌘ + Enter` 生成，`Ctrl/⌘ + S` 保存编辑，`Ctrl/⌘ + K` 命令面板，`Esc` 关闭弹窗或退出编辑。

## 模型辅助

模型不参与决策，只在以下位置发挥作用：

| 模块 | 触发方式 | 输入 | 输出 |
|---|---|---|---|
| 场景渲染 | 配置为大模型渲染时自动调用 | 场景动作序列、角色状态、语言声音与风格 | 校验后的场景文本 |
| 场景诊断 | 编排层每场景自动调用 | 场景文本、动作、收束 | 问题类型、证据句、严重度、建议动作 |
| 场景修复 | 诊断严重度超过阈值时自动调用 | 诊断结果、场景事实边界 | 修复后的场景文本与前后严重度 |
| 章节修复 | `review.chapter_repair` 开启时调用 | 评审问题、章节正文 | 重写后的章节正文 |
| 编辑评审 | 可选，按 `editorial` 配置调用 | 章节正文、编辑人设 | 总分、结论、问题、修改建议 |
| 虚拟读者 | 每 `readers.interval` 章自动调用 | 章节正文、读者画像 | 读者评分、追读意愿、弃书点、评论 |
| 配置生成器 | 用户主动调用 | 自然语言描述 | JSON 配置包 |
| 风格分析师 | 用户主动调用 | 范文文本 | 风格参数 |
| 质量评估器 | 编排层每章自动调用 | 章节文本与上下文 | 评分、风险信号与调整建议 |

默认使用 `HeuristicEvaluator`，不调用外部服务。它根据章节文本、动作记录、模板标识与段落结构计算紧张感、连贯性、多样性与动机，并统计唯一动作、模板重复使用率与重复八字串；风险信号驱动行为树权重调整与表达层指导，形成章节之间的反馈流程。

**场景诊断与修复**：每个场景渲染后，`SceneDiagnostician` 先执行规则诊断，检查短语重复、对话占比、动作重复与场景过短。`diagnosis.mode` 为 `llm` 时再调用大模型复核，最多 `llm_budget` 次。

诊断输出 `scene_id`、问题类型、原文证据、严重度与建议动作。建议只能是 `rewrite_scene`、`replace_action`、`adjust_tuning`、`next_chapter_guidance`。

严重度达到 `min_severity` 且本章还有 `repair_budget` 时，运行器带着诊断结果重写该场景一次；再次评审后严重度下降才采用。每章最多修复 `repair_budget` 个场景。

诊断、修复与前后严重度写入 `critiques[].diagnosis` 与调参日志，供回归测试。

**虚拟读者**：`config/global/readers.json` 定义读者画像，每个画像有偏好、容忍度与说话方式。

`ReaderPanel` 每 `readers.interval` 章让每个读者独立读同一章，输出 0 到 100 的阅读评分、是否点下一章、最想弃书的位置、下一章期待与一条带原文证据的评论。报告聚合为平均分、追读率、弃书点分布与评论摘要，写入 `critiques[].readers`。

默认 `enabled: false`，`mode: shadow`，只记录，不参与质量目标与上下文赌博机。真实平台反馈接入后，可以用 `feedback.jsonl` 的追读率与虚拟读者的追读率对比，校准画像与提示词。

配置生成器把一句题材描述编译成完整的 JSON 配置包骨架，包含世界、角色、目标、需求、记忆、动作、行为树、卷、伏笔、模板与词库。生成结果先按通用配置的规则校验，校验通过后写入 `config/stacks/` 与 `config/genres/`，新堆叠立即出现在配置堆叠列表中。

风格分析师从范文提取句长、标点比例与对话密度，输出可直接写入 `style_profiles.json` 的参数。

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/status` | 引擎状态、章节、阶段、目标、需求、记忆、世界、渲染统计 |
| GET/PUT | `/api/tuning` | 读取 / 保存算法参数 |
| GET | `/api/tuning/default` | 读取默认算法参数 |
| GET | `/api/tuning/log` | 读取调参日志 |
| GET | `/api/stacks` | 配置堆叠列表 |
| GET | `/api/stacks/{id}` | 配置堆叠详情 |
| POST | `/api/engine/start` | 启动、继续或新建书稿 |
| POST | `/api/engine/generate` | 后台生成，事件通过 WebSocket 推送 |
| POST | `/api/engine/generate-sync` | 同步生成一章 |
| POST | `/api/engine/stop` | 请求停止 |
| POST | `/api/engine/intervene` | 干预下一段 |
| POST | `/api/engine/interactive` | 开启或关闭交互决策 |
| POST | `/api/engine/choice` | 提交决策点选择并继续生成 |
| POST | `/api/engine/style` | 切换文风 |
| POST | `/api/engine/reload` | 重载配置 |
| POST | `/api/engine/checkpoint` | 保存检查点 |
| GET | `/api/blackboard` | 读取黑板 |
| PATCH | `/api/blackboard/flag` | 设置全局标志 |
| PATCH | `/api/blackboard/character` | 修改角色状态 |
| PATCH | `/api/blackboard/goal` | 调整目标紧迫度 |
| POST | `/api/memory` | 添加记忆 |
| GET | `/api/chapters` | 章节列表 |
| GET/PUT | `/api/chapters/{n}` | 读取 / 编辑章节 |
| GET/POST | `/api/critiques` | 评论历史 / 立即评估 |
| GET | `/api/export?format=md` | 导出书稿 |
| GET | `/api/config/files` | 配置堆叠文件列表 |
| GET/PUT | `/api/config/file` | 读取 / 保存单个配置文件 |
| GET/PUT | `/api/llm/config` | 读取 / 保存供应商、模型与任务分配 |
| POST | `/api/llm/test` | 测试模型连接 |
| POST | `/api/ai/analyze-style` | 分析范文风格 |
| POST | `/api/ai/generate-config` | 生成配置包骨架 |
| POST | `/api/ai/write-config` | 校验并写入新的配置堆叠 |
| POST | `/api/ai/ab` | 对比模板渲染与大模型渲染 |
| WS | `/ws` | 实时事件流 |

## 测试

```bash
uv sync
uv run pytest
uv run ruff check novel_engine tests
```

测试覆盖配置堆叠、条件表达式、目标仲裁、需求衰减、记忆匹配、行为树禁忌、叙事阶段、世界层、模板渲染、模板变体、细节池、场景池、整场改写、场景改写与回退、块分组、书稿版本、评估反馈流程、算法参数、上下文赌博机、新颖度、场景边界与参数标定。

此外覆盖决策顾问、大模型决策、Jev 适配、主备回退、类型配方、章节契约、节拍记账、成长账本、市场评估、地点物件校验、反馈导入、场景诊断、场景修复、编辑评审、虚拟读者、统一评审、调用预算、修复规划、章节修复、场景编号、反馈校准、书稿分片、都市系统堆叠、武侠堆叠、端到端生成、REST 接口、模型评估、配置生成写入、道具账本、姓名登记、场景时钟、约束修订、章节大纲、章节报告与可发布判定。

最后覆盖非玩家角色模拟、关系网络与非玩家角色交流，以及作者意图、情绪曲线、时间跳跃、场景层、叙事陷阱、实例系统、叙述者可靠性与多主角视角。

## 设计原则

- 所有可变内容以 JSON 保存，配置校验在加载时完成。
- 内容参数与算法参数分离：内容在配置堆叠，算法在 `tuning.json`。
- 质量目标可配置，评估、动作选择、重复控制与场景边界都围绕同一个目标。
- 动作选择使用线性上下文赌博机，奖励是章节质量目标，状态持久化在黑板。
- 决策后端可配置为主备：大模型优先、System One 决策模型兜底，大模型超出每章预算后交给决策模型；程序负责校验与回退。
- 目标、需求、记忆与行为树只读黑板，效果执行统一落在动作执行器。
- 章节草稿以块为单位，场景改写只替换动作块，后续段落的归类不受影响。
- 大模型改写必须通过场景一致性校验，失败回退模板并记录回退。
- 模板使用变量来源链绑定，一致性检查一致性检查读取状态，字符串替换只作为兜底。
- 场景目标、场景框、出口、转场与阻碍按池轮换，细节池按地点类型补充感官句。
- 评估结果回到行为树与表达层，动作预算、类别预算与模板近期窗口共同限制重复。
- 质量评估器在章节保存后执行，不改变章节内容。
- 书稿以带版本号的单文件保存，检查点单独保存，运行时状态与导出文件分离。
