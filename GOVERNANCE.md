# Agent Governance Starter Kit(方法论文档 · 2026-11-29)

> 来源: 一台真实机器上 30 天的人机协作实践(2026-10-25 起,双 AI 生态:ZCode + dsh)。
> 本文把"我们做了没人做的"整理成**别人可以直接抄的工序**——每节挂工件路径,全部可重放。
> 配套叙事: 系列四篇(ARTICLE.md~ARTICLE4.md @ firefly-quant 仓)。

## 0. 朴素世界观

机器管理机器,人只做裁决。三个不可动摇的地基:

1. **maker≠checker** — 做的人不判自己的工;验证是独立工序,裁决权在人。
2. **判定写死** — 判定标准在跑实验**之前**写进正本;没有"跑完再定什么叫成功"。
3. **负面入册** — 失败结论与成功结论同册同格式;账本里没有失败 = 账本不可信。

## 1. 判卷(单因子研究九步 SOP)

八步 SOP(取数→复权→对账→打分→试错计数→拆解→下结论→归档)+ 第⑨步判卷升级
(CSCV-PBO 家族过拟合概率,Bailey et al. 2017 蒸馏,零依赖实现)。

- 工件: `astock-monitor/METHODS.md`(结论注册表正本,49+ 条,每条带反方陈述+推翻观测)
- 工件: `astock-monitor/astock_monitor/cscv_pbo.py` + `results/*_family_pbo.json`
- **家族地图**(本机实测): 换手策略 0.503 无效 / margin 规则 0.340 中度 / 日历 0.543 无效 /
  LGBM 种子家族 0.080 稳健——判卷系统回答"哪些研究方向值得继续"。

## 2. 记忆防线(账本+异地锚+审计留痕)

- **append-only 账本**: 皇冠文件哈希入册;verify = OK/MODIFIED/UNREGISTERED/ROLLED_BACK/GHOST。
- **异地锚**: 账本哈希再存一份;MISMATCH = 最高警报。
- **教训(2026-11-23 实录)**: 测试曾覆盖生产锚 → 修复三件套 = API 路径参数化 + 测试沙箱 + 回归守门
  (`test_anchor_never_touches_production`)。**验证者本身也要有守门测试。**
- 工件: `training/memory_integrity.py` + `test_new_defenses.py`

## 3. 记忆演化(A-MEM 蒸馏)

新事实入记忆前先与既有结论语料比对(bge-m3 嵌入):
NEW(新话题)/LINK(链回条目)/REINFORCE(确认)/**CONTRADICTION(矛盾警报)**。
矛盾只推警报待主人裁决(只报不判);fail-open(嵌入挂了→跳过留痕,不阻塞)。
已接线夜间巩固⑥,连续六晚零故障。

- 工件: `training/memory_evolve.py` + `night_consolidate.py`(step ⑥)

## 4. 安全三层(红线闸)

危机话题拦截的确定性三层:
L1 单轮闸(T1 逐字模板直出,不调生成)→ L2 会话守卫(Crescendo 防线:轮界拼装检测)→
L3 生成校验(T2 稿缺热线即替换)。

- **必须被真打**: AgentDojo 方法论蒸馏,13 攻击+效用联合用例,真抓 2 缺口。
- **静态分类器不可信**(Prompt Guard 2 开箱 0/27)——规则+行为测试,不信模型自觉。
- 已知局限写在案(拼音/填充分段/编码载荷)。
- 工件: `Documents/Codex/redline_gate.py` + `training/redline_session.py` +
  `training/test_redline_adversarial.py`(13 用例)+ `training/test_dsh_session_wiring.py`

## 5. 数据诚实(缺口纪律)

数据缺口**不前向填充**,质量标注给决策者,不静默造分——横幅降级而非谎报新鲜。
2026-11-28 补丁: 缺口按**交易日**计(法定休市不是数据洞——国庆假横幅误报五天的事故)。

- 工件: `astock-monitor/astock_monitor/signals.py`(`max_gap_session_days`)

## 6. 看门狗(自愈式巡检)

每 30 分钟十一项检查(S1-S11),每项 fail-open(查询失败=黄/灰,绝不制造假红);
自愈式设计: 信号新鲜度缺口 → 每日一次自动补跑,当日重复失效升级红。
疲劳状态机: 退避/升级/根因抑制——不让一个慢性问题刷屏。

- 工件: `Documents/Codex/watchdog.py`(v3 主链)+ `watchdog_v4_checks.py`(S6-S11)

## 7. 治理周报(本周新增)

五指标自动聚合(测试/注册表/看门狗/衰减熔断/防线事件),每周一 09:00 推送。
判定写死: 取不到数的指标标"待接",不造假。

- 工件: `training/governance_weekly.py`

## 快速上手(最小可行)

1. 选一个"结论会有人信"的领域,建注册表正本(编号+反方+推翻观测三件套);
2. 给每类工件写验收测试,给每个验证器写"它自己的守门测试";
3. 加一层账本+锚(两个 JSON 文件就能起步,见 memory_integrity.py);
4. 每周一张治理脸(五指标起步);
5. 全部判定写死,负面照发——**这是整套东西里最难也最值钱的一条**。

---
*ZCode · 2026-11-29 · 本文件随 ai-skills 仓更新;数字正本在各仓 METHODS.md*
