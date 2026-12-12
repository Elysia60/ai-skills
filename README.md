# AI Skills

> Maintainer / 作者：**Elysia60**（[@Elysia60](https://github.com/Elysia60)）

> 在线作品页：**[https://elysia60.github.io/](https://elysia60.github.io/)**


12 个单一职责的 agent skill,按三个能力域组织:能力域(用 AI 的内功)、交付域(从需求到上线的流程)、工程域(安全与多 Agent 基础设施)。

## 💡 理念 — 为什么这样分域

AI 泡沫时代的生存策略,三句话:

1. **泡沫会出清,底座会留下。** 当年互联网的过剩带宽在泡沫破裂后成就了 Web2.0;今天过剩的算力,会在出清后成为下一波的公共底座。追概念的出局,用工具的留下。
2. **算力在平权。** 主流模型成本已降到旗舰的几十分之一——瓶颈不再是"用不用得上 AI",而是"会不会用"。
3. **价值回归真实工作流。** 泡沫期活下来的,是创造新商业模式、把技术嵌进真实工作流的人和公司;个人同理。

所以:能力域是用 AI 的内功(先把工具焐热),交付域是把内功变成产出的流水线,工程域是流水线的地基。

## 🧠 能力域 — 用 AI 的内功

| Skill | 一句话 |
|---|---|
| `prompt-crafting` | 提问力:背景+任务+要求+格式,把模糊想法变成可执行指令 |
| `ai-output-qa` | 判断力:三找不合理点 + 1-10 信任分,给 AI 输出做质检 |
| `ai-integration` | 整合力:选、改、嵌三步,把 AI 产出拼进真实业务 |
| `human-touch` | 共情力:最后一步加自己的故事,给 AI 内容去掉机器味 |
| `ai-leverage` | 工具焐热力:盘点→深用→度量,把主流AI工具嵌进真实工作流 |

## 📦 交付域 — 从需求到上线

| Skill | 一句话 |
|---|---|
| `requirement-xray` | 需求穿透:五连问 + 一页纸方案,动工前的防返工闸门 |
| `ai-build-loop` | AI 协作交付:最小闭环→健壮性→测试→部署,四类工具检查清单 |
| `demo-303030` | 演示与反馈:30秒痛点+30秒演示+30秒价值,反馈三问 |
| `skill-compounding` | 沉淀复用:第三次出现即沉淀,下次交付从3天变3小时 |

## 🛠️ 工程域 — 基础设施

| Skill | 一句话 |
|---|---|
| `glm-security-audit` | Trail of Bits 方法论安全审计:心智模型→STRIDE→证据级发现→评分卡 |
| `agent-fleet-ops` | 多 Agent 舰队运维:连接 Claude/Codex/ZCode,内置体检与同步脚本 |
| `mmd-video-pipeline` | MMD出片力:PMX+VMD+夜景水面一键渲染,零手K出角色舞蹈视频 |

> 交付域四技能连起来就是一条完整的 AI-First 交付流水线:穿透需求 → 协作交付 → 演示反馈 → 沉淀复用。

## 安装

```bash
git clone https://github.com/Elysia60/ai-skills.git
cp -r ai-skills/*/ ~/.agents/skills/   # 复制全部;或只挑你需要的
```

每个 skill 单一职责、独立可用,也可以按域组合成流水线使用。

## License

MIT