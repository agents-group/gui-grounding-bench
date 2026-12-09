# Interface Bench

[![Deploy dashboard to GitHub Pages](https://github.com/agents-group/gui-grounding-bench/actions/workflows/pages.yml/badge.svg)](https://github.com/agents-group/gui-grounding-bench/actions/workflows/pages.yml)

一个可复现的 **computer-use 元素定位 + 下一步动作** 评测项目。

同一张截图上，模型需要完成两件事：

1. **标记关键元素**：返回 `bbox = [x, y, width, height]`，前端按坐标绘制方框。
2. **返回下一步动作**：`click / type / scroll / press_key`，点击类动作必须给出落点 `x, y`。

项目内置 96 个用例、162 个 GT 目标，覆盖真实桌面/移动端截图与可控合成界面。
Dashboard 使用 shadcn/ui 风格，可查看总榜、逐用例的 GT/预测框叠加、动作落点、
模型并排对比和原始预测 JSON；所有测试场景与详情均已中文化。

## 快速开始

```powershell
cd F:\playground2\gui-grounding-bench

# 1. 准备数据（已生成时可跳过）
python tools\fetch_screenspot.py
python tools\build_synthetic.py
python tools\build_cases.py

# 2. 跑模型（本地 magpie 网关）
python run_benchmark.py `
  --models deepseek-flash,gemini-4-neon,glm-5.3-flash,gpt-6.1-sol,claude-opus-5-5,hy4flash-free `
  --concurrency 8 `
  --run-id main-01

# 3. 通过本机 CM 上游补测 Gemini 3.8 Flash，并合并进主榜
python tools\run_gemini38_cm.py --base-run main-01

# 4. 用缓存 raw 重新评分（改了评分口径时不用重跑 API）
python tools\rescore.py --run-id main-01

# 5. 生成 Markdown 报告
python tools\report.py

# 6. 打开面板
python serve.py --port 8765
# http://127.0.0.1:8765/
```

## 在线部署（GitHub Pages）

仓库推送到 `agents-group/gui-grounding-bench` 后，`.github/workflows/pages.yml` 会自动组装并部署：

- 站点根目录 = `web/`（`index.html`、`app.js`、`styles.css`、`results.json`）
- 一并带上 `data/`（用例图片）、`docs/`（校验图）和 `results/latest.json`
- 首次运行会自动开启 Pages（Source = GitHub Actions）

线上站点：`https://agents-group.github.io/gui-grounding-bench/`

本地模拟 Pages 子路径：

```bash
mkdir -p .tmp/pages-root/gui-grounding-bench
cp -R web/. .tmp/pages-root/gui-grounding-bench/
cp -R data .tmp/pages-root/gui-grounding-bench/data
cp -R docs .tmp/pages-root/gui-grounding-bench/docs
touch .tmp/pages-root/gui-grounding-bench/.nojekyll
python -m http.server 8766 --directory .tmp/pages-root
# http://127.0.0.1:8766/gui-grounding-bench/
```

Gemini 3.8 Flash 单模型补测：

```powershell
python tools\run_gemini38_cm.py --base-run main-01 --run-id gemini38-retry
```

## 评测时间

- 主评测窗口：**2026-12-08 17:21 → 2026-12-09 15:14**（UTC+8）
- 评分更新：**2026-12-09 15:20**（UTC+8，只重算分数，没有重新请求模型）
- Gemini 3.8 Flash 补测：**2026-12-09 15:11 → 15:14**（UTC+8）

Dashboard 右上角、总览「评测时间」、每个模型行的「测试完成」都会显示对应时间；
`results/latest.json` 同时保留 `started_at`、`finished_at`、`rescored_at` 与每个模型的 `evaluated_at`。
`finished_at` 取该模型最后一次用例请求的完成时间，`rescored_at` 才是评分脚本运行时间。

## 最终结果（main-01）

96 个用例、162 个 GT 目标，8 个模型各完成 96 次请求。Gemini 3.8 Flash 有 1 次 JSON 解析失败，其余模型无失败用例。

| # | 模型 | 总分 | 元素 | 动作 | 通过率 | P50 | 成本 |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | Gemini 4 Neon | **95.55** | 90.12 | 100.00 | 100% | 27.7s | $2.4807 |
| 2 | Claude Opus 5.5 | **95.10** | 89.20 | 99.91 | 99% | 15.6s | $1.6241 |
| 3 | GPT-6.1 Sol | **94.81** | 88.48 | 99.98 | 100% | 5.3s | $0.6315 |
| 4 | GLM-5.3 Flash | **93.54** | 86.51 | 99.14 | 98% | 8.1s | $0.0577 |
| 5 | Gemini 4 Hydrogen | **90.89** | 81.74 | 98.03 | 92% | 10.3s | $1.4542 |
| 6 | DeepSeek V4.1 Flash | **90.88** | 80.90 | 98.83 | 96% | 5.2s | $0.0711 |
| 7 | Gemini 3.8 Flash | **76.78** | 55.75 | 92.88 | 69% | 7.2s | $0.5047 |
| 8 | HY4 Flash Free | **58.11** | 26.65 | 80.49 | 29% | 27.9s | $0.0000 |

Gemini 3.8 Flash 通过本机 CM 上游补齐。CM 通道返回 **1024×1024 方形坐标**，
评分时按比例映射回原始截图，得到 76.78 / 55.75 / 92.88。
若不做坐标映射，原始坐标为 51.44 / 16.36 / 75.97、通过率 20.8%。
它的动作类型与落点已经接近第一梯队，主要短板是框的精度和坐标空间约定。

HY4 Flash Free 是免费通道，但元素定位明显弱于其他模型：F1 0.32、IoU 0.14、
点中率 25%，高分用例与 0 分用例两极分化，适合做低成本初筛而不适合直接执行。

Gemini 4 Hydrogen 总分 90.89，元素 81.74、动作 98.03，与 DeepSeek V4.1 Flash（90.88）
基本持平；P50 延迟 10.3s，成本 $1.4542，JSON 解析率 100%。

> 历史 DP 路由（`dp/auto`、`dp/agy-cli`）在 2026-12-08 返回 `503 no available channel`，
> 探测证据保留在 `results/availability/gemini-3.8-flash.json`。当前结果走 CM 上游，
> 不依赖这两条 DP 路由，也不按其失败计 0 分。

![总览](docs/ui_shadcn_overview.png)

![用例浏览](docs/ui_shadcn_explorer.png)

![显著分差](docs/ui_shadcn_spread_only.png)

![评测说明](docs/ui_shadcn_method.png)

![并排对比](docs/ui_shadcn_compare.png)

![显著分差下拉](docs/ui_shadcn_compare_dropdown.png)

完整报告见 `docs/report.md`。

## 显著分差用例

Dashboard 以「当前选中模型中的最高分 − 最低分」衡量模型分歧，分差 ≥ 30 且至少选中 2 个模型时标记：

- 在用例浏览或并排对比中切换模型 chips，显著分差会立即重算。
- 用例列表显示「分差 xx.x」徽章，前 5 名高亮，其余为普通标记。
- 总览底部的「显著分差用例」列出前 8 个，点击任意一行直接打开详情。
- 并排对比的用例下拉按「显著分差 / 其他用例」分组，支持搜索、星标与分差徽章。
- 勾选「只看显著分差」可过滤用例；也可访问 `?spread=1#explorer` 直接复现。

分差只统计当前选中的模型。默认并排对比是 **DeepSeek V4.1 Flash + Gemini 4 Neon**，
这一组合下显著分差用例为 `ss-038`（63.2）、`ss-046`（60.9）、`ss-042`（43.0）、`ss-051`（42.5）。
若把 HY4 Flash Free 或 Gemini 3.8 Flash 加入选择，离群分会显著放大分差。
该指标衡量的是「所选模型之间是否打架」，不等同于用例难度。

阈值 30 用于把「模型明显打架」和普通波动分开；切换模型后阈值不变，但命中的用例会随之变化。

## Dashboard URL 参数

用例浏览与并排对比的状态会写入 URL；刷新页面、复制链接或前进后退都能恢复。

| 参数 | 含义 | 示例 |
| --- | --- | --- |
| `case` | 用例浏览中选中的用例 | `ss-038` |
| `compare` | 并排对比中选中的用例 | `ss-046` |
| `models` | 选中的模型 id，逗号分隔 | `deepseek-flash,gemini-4-neon` |
| `q` | 用例搜索词 | `account` |
| `task` | `ground` 或 `annotate` | `annotate` |
| `source` | 来源 id | `ios` |
| `spread` | `1` 表示只看显著分差 | `1` |
| `#tab` | `overview` / `explorer` / `compare` / `method` | `#compare` |

默认并排对比模型固定为 **DeepSeek V4.1 Flash + Gemini 4 Neon**。示例：

```text
http://127.0.0.1:8765/?case=ss-038&compare=ss-046&models=deepseek-flash,gemini-4-neon,gemini-3.8-flash&spread=1#compare
```

切换模型、选择用例、切换 Tab、修改筛选条件都会即时写回 URL；搜索输入做了 120ms 防抖。

## 数据集

| 类别 | 数量 | 来源 | 说明 |
| --- | ---: | --- | --- |
| 真实 · 单目标 | 64 | ScreenSpot-v2 | 8 个来源 × 8 条，覆盖 Windows/macOS/iOS/Android/Web/GitLab/论坛/电商 |
| 真实 · 多元素 | 12 | ScreenSpot-v2 | 同一截图聚合 3–5 条人工标注，做多框标注 |
| 合成 · 多元素 | 10 | 本项目 | HTML 渲染的桌面应用，GT 来自布局常量 |
| 合成 · 单目标 | 10 | 本项目 | 同上，单目标定位 + 动作 |
| **合计** | **96** | | **162 个 GT 目标** |

真实数据来源：`HongxinLi/ScreenSpot_v2`（Apache-2.0）。
原始截图与标注未重绘；脚本只做分层抽样、坐标换算和用例组装。

合成场景包含 Mail、Files、Settings、Sheets、Chat、Shop、IDE、Calendar、Analytics、Kanban 十类界面。
GT 坐标与截图逐像素对齐，检查图见 `docs/syn_all_gt.png`。

## 测试场景说明

- **真实 · 单目标（64）**：在真实截图中定位一个元素，并给出下一步点击落点。
- **真实 · 多元素（12）**：同一张截图聚合 3–5 条人工标注，要求一次标出全部关键元素。
- **合成 · 多元素（10）**：受控桌面界面中标注 4 个关键元素，验证多框输出与去重。
- **合成 · 单目标（10）**：定位单个元素并返回 `click / type / scroll / press_key` 动作。

场景来源包括 Windows、macOS、iOS、Android、电商、论坛、GitLab、工具站与合成界面。
界面中的中文标题与指令来自 `web/i18n_zh.js`；多元素用例的元素名保留界面原文，便于与截图对照。

## 数据存储

当前不是数据库，而是**文件型 JSON 存储**，不依赖 SQLite、MySQL 或任何服务端数据库：

- `data/cases.json`：96 个用例、162 个 GT，静态数据集。
- `results/runs/main-01/raw/<模型>/<用例>.json`：每个模型的原始响应与错误。
- `results/latest.json`：聚合后的总榜、逐用例分数与匹配明细。
- `web/results.json`：Dashboard 读取的结果镜像。

优点是零依赖、可审计、可 diff；如果后续需要并发写入、按模型查询或历史趋势，再迁移到 SQLite 即可。

## 评分口径

所有坐标统一为像素，原点左上，`bbox = [x, y, width, height]`。

**元素分**

```text
40% F1 + 30% mean IoU + 15% center hit + 15% label accuracy
```

- 预测框与 GT 框按几何 + 标签相似度做贪心匹配。
- 允许大容器 GT 内的小精确框：IoU ≥ 0.35，或预测中心落在 GT 内且面积比在 `0.03–30`。
- 中心点带最多 8px 容差，避免 2–3px 的坐标误差被直接判 0。

**动作分**

```text
40% action type + 45% point + 15% parameter
```

- 点击点落在 GT 框内得满分，框外按到框边距离线性衰减。
- `type` 比文字，`scroll` 比方向，`press_key` 比按键。

**总分**

```text
45% element score + 45% action score + 10% JSON/schema validity
```

逐用例分数、匹配明细、预测 JSON 都会写入 `results/latest.json`。

## 目录

```text
gui-grounding-bench/
  bench/
    api.py          # magpie /v1/chat/completions 多模态客户端
    prompts.py      # 统一任务 prompt
    scoring.py      # JSON 解析、框匹配、动作评分、聚合
    runner.py       # 并发 runner、缓存、结果 bundle
  config/models.json
  data/
    cases.json      # 96 个统一用例
    cases/real      # ScreenSpot 截图
    cases/synthetic # 合成截图
    screens/        # 合成 HTML 源文件
  results/
    runs/<run-id>/raw/<model>/<case>.json
    latest.json
  web/              # shadcn 风格 dashboard
    i18n_zh.js      # 96 个用例中文标题与指令
  tools/
    fetch_screenspot.py
    build_synthetic.py
    build_cases.py
    inspect_gt.py
    rescore.py
    report.py
    run_gemini38_cm.py
  serve.py
  run_benchmark.py
```

## 模型接入

模型配置在 `config/models.json`。每个条目包含：

```json
{
  "id": "deepseek-flash",
  "model": "cm/deepseek-flash",
  "label": "DeepSeek V4.1 Flash",
  "pricing": {"prompt": 0.15, "completion": 0.60},
  "effort": "low",
  "max_tokens": 8192
}
```

网关默认 `http://127.0.0.1:3425/v1`，可用环境变量覆盖：

```powershell
$env:MAGPIE_BASE_URL = "http://127.0.0.1:3425/v1"
$env:MAGPIE_TOKEN = "magpie"
```

请求会带浏览器 UA、`Authorization: Bearer <token>` 和 `x-openai-actor-authorization: magpie`。
非 2xx 响应会保留错误体；`503 model_not_found` 等不可用渠道会记录为失败用例，不会污染有效均分。

### Gemini 3.8 Flash 的 CM 通道

magpie 的 CM 供应商目录里有 `gemini-3.8-flash`，但默认没有勾选；直接请求
`cm/gemini-3.8-flash` 会得到 `403 model unticked`。项目不改 magpie 配置，而是在
`config/models.json` 里给该模型加了：

```json
{
  "id": "gemini-3.8-flash",
  "model": "gemini-3.8-flash",
  "gateway": "cm-upstream",
  "provider": "cm",
  "coordinate_space": [1024, 1024]
}
```

`bench/api.py` 会从 `~/.config/magpie/providers.json` 读取 CM 的 `chat` 地址和 key，
直连本机 CM 上游（通常是 `http://127.0.0.1:15721/v1`）。这样做的原因：

- CM 的 catalog 已经挂了 `gemini-3.8-flash`，但 magpie 的勾选列表没有它；
- DP 的 `dp/auto` 与 `dp/agy-cli` 在 2026-12-08 返回 `503 no available channel`；
- CM 上游本身可用，且与 magpie 使用的是同一个 CM 供应商。

`coordinate_space` 表示该通道返回的是 1024×1024 方形坐标。评分时会把落在该方形内的
框和动作点按比例映射回原始截图；不落在方形内的框保持原样，避免误伤已经输出原图坐标的响应。
总榜悬浮提示会同时给出未映射的原始分。若想让 magpie 自身也支持 `cm/gemini-3.8-flash`，
在 Magpie 的 CM provider 里勾选 `gemini-3.8-flash` 并重启即可。

## 已知限制

- **ScreenSpot 是单目标 grounding 数据集**：动作 GT 按“点击目标”推导，不含真实多步轨迹。
- **合成场景是受控界面**：验证的是坐标、OCR、图标语义与动作格式，不等价于真实 OS 的噪声与动态状态。
- **Gemini 3.8 Flash 的坐标空间**：CM 通道返回 1024×1024 方形坐标，项目映射回原图后评分，
  并在总榜保留原始坐标分。跨模型比较时应看同一口径；如果把它直接接到真实鼠标点击，
  需要由通道适配层完成同样的坐标映射。
- **不同供应商的图片预处理可能不同**：同一模型经不同网关可能有不同的缩放、坐标约定或拒答策略；
  本项目记录的是实际接入路径下的可复现结果。
- 分数用于同一套用例的横向比较，不应直接对比 ScreenSpot 官方论文表格（指标定义不同）。

## License / Attribution

- ScreenSpot-v2: Apache-2.0, https://huggingface.co/datasets/HongxinLi/ScreenSpot_v2
- 合成界面与评测代码：本项目内使用。
