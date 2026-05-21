# smart-crawl4ai

基于 [Crawl4AI](https://github.com/unclecode/crawl4ai) 的国家中小学智慧教育平台（SmartEdu）课程资源爬取工具。

项目用于登录 SmartEdu、枚举课程包资源、按教材目录结构下载课件/教学设计/学习任务单/课后练习，并维护断点续跑、下载清单、错误日志和统计报告。

> 仅用于下载你有权限访问的公开或授权资源。请遵守目标网站服务条款、版权要求和合理访问频率。

## 功能特性

- 使用 Crawl4AI 打开浏览器并保存登录状态。
- 静态枚举教材、章节、课时和资源记录。
- 支持断点续跑，已完成资源不会重复下载。
- 支持按资源类型过滤下载。
- 支持 dry-run 预览待下载资源，不污染正式 manifest。
- 下载结果按学段、学科、版本、新旧教材、年级、册次、章节、课时、资源类型归档。
- 生成报告，统计成功记录、失败记录、资源类型、文件大小和缺失资源类型。
- 提供已有目录结构迁移脚本。

## 项目结构

```text
.
├── configs/
│   └── smartedu.yaml                 # SmartEdu 站点、认证、输出和爬取配置
├── docs/
│   ├── smartedu-commands.md          # 常用命令备忘
│   └── smartedu-fixes.md             # 目录结构和日志修复记录
├── scripts/
│   ├── smartedu_common.py            # 公共配置、枚举、下载和归档逻辑
│   ├── smartedu_login.py             # 打开浏览器并保存登录状态
│   ├── smartedu_probe.py             # 探测 UI/API 和样本资源
│   ├── smartedu_crawl.py             # 主爬取/下载脚本
│   ├── smartedu_report.py            # 生成统计报告
│   ├── smartedu_migrate_generation_dirs.py
│   ├── smartedu_migrate_chapter_dirs.py
│   └── smartedu_migrate_knowledge_micro_dirs.py
├── quickstart.py                     # Crawl4AI 最小示例
└── crawl4ai-usage-guide.md           # Crawl4AI 使用资料
```

运行时状态默认保存在 `.state/`，下载结果默认保存在 `D:/outputs/smartedu`。这些目录不应提交到 GitHub。

## 环境要求

- Python 3.10+
- Windows PowerShell（当前命令示例按 Windows 编写）
- Crawl4AI 及其浏览器运行环境

安装依赖示例：

```powershell
python -m pip install crawl4ai aiohttp PyYAML yarl
```

安装或检查 Crawl4AI 浏览器环境：

```powershell
crawl4ai-doctor
```

如果你使用的是独立 Conda 环境，可以把下面命令里的 `python` 替换成自己的解释器路径，例如：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe
```

## 配置

默认配置文件：

```text
configs/smartedu.yaml
```

常用配置项：

| 配置 | 说明 |
| --- | --- |
| `state.profile_dir` | Crawl4AI 持久化浏览器 profile 目录 |
| `state.storage_state` | 登录态 cookies/localStorage 保存位置 |
| `output.root_dir` | 下载文件、manifest、checkpoint、report 的根目录 |
| `crawler.page_concurrency` | 教材资源枚举并发数 |
| `crawler.download_concurrency` | 文件下载并发数 |
| `resources.types` | 目标资源类型 |
| `resources.prefer_pdf` | 是否优先保存 PDF 表示 |

也可以通过 `--config` 指定其他配置文件：

```powershell
python scripts\smartedu_crawl.py --config configs\smartedu.yaml
```

## 快速开始

### 1. 登录并保存状态

```powershell
python scripts\smartedu_login.py
```

浏览器打开后，完成 SmartEdu 登录并进入课程教学页。完成后回到终端按 Enter，脚本会保存登录状态。

如需指定页面：

```powershell
python scripts\smartedu_login.py --url https://basic.smartedu.cn/syncClassroom/auto
```

### 2. 探测资源

只探测静态 API，跳过 UI 网络抓取：

```powershell
python scripts\smartedu_probe.py --skip-ui --limit-materials 10 --preview-records 20
```

探测并下载少量样本：

```powershell
python scripts\smartedu_probe.py --skip-ui --limit-materials 3 --preview-records 20 --download-samples 3
```

### 3. 预览待下载资源

```powershell
python scripts\smartedu_crawl.py --pending-only --limit-resources 10 --dry-run
```

dry-run 结果写入：

```text
D:/outputs/smartedu/preview.jsonl
```

### 4. 开始爬取

推荐使用断点续跑模式：

```powershell
python scripts\smartedu_crawl.py --pending-only --log-every 20
```

小批量真实下载测试：

```powershell
python scripts\smartedu_crawl.py --pending-only --limit-resources 10 --log-every 1
```

强制重试所有资源：

```powershell
python scripts\smartedu_crawl.py --force --log-every 20
```

## 资源类型过滤

可用资源类型：

| 类型代码 | 中文名称 |
| --- | --- |
| `coursewares` | 课件 |
| `lesson_plandesign` | 教学设计 |
| `learning_task` | 学习任务单 |
| `after_class_exercise` | 课后练习 |

只下载课件：

```powershell
python scripts\smartedu_crawl.py --pending-only --types coursewares --log-every 20
```

同时下载课件和教学设计：

```powershell
python scripts\smartedu_crawl.py --pending-only --types coursewares,lesson_plandesign --log-every 20
```

## 输出文件

默认输出根目录：

```text
D:/outputs/smartedu
```

主要文件：

| 文件 | 说明 |
| --- | --- |
| `manifest.jsonl` | 真实下载/跳过记录 |
| `preview.jsonl` | dry-run 预览记录 |
| `errors.jsonl` | 下载或枚举错误日志 |
| `checkpoint.json` | 断点续跑状态 |
| `report.json` | 统计报告 |
| `probe/` | 探测阶段输出 |

默认资源归档结构：

```text
D:/outputs/smartedu/
  学段/
    学科/
      版本/
        新教材|旧教材|未标注新旧教材/
          年级/
            册次/
              单元或章节/
                课时/
                  课件/
                  教学设计/
                  学习任务单/
                  课后练习/
```

知识点微课包会单独放入 `知识点微课包` 目录层。

## 生成报告

```powershell
python scripts\smartedu_report.py
```

指定报告输出位置：

```powershell
python scripts\smartedu_report.py --output D:\outputs\smartedu\report.json
```

压缩错误日志，只保留未解决错误：

```powershell
python scripts\smartedu_report.py --compact-errors
```

## 目录迁移脚本

这些脚本用于修复旧版本下载结果的目录结构。默认只预览迁移计划，不移动文件。

预览新旧教材目录迁移：

```powershell
python scripts\smartedu_migrate_generation_dirs.py
```

执行新旧教材目录迁移：

```powershell
python scripts\smartedu_migrate_generation_dirs.py --apply
```

预览多级章节目录迁移：

```powershell
python scripts\smartedu_migrate_chapter_dirs.py
```

执行多级章节目录迁移：

```powershell
python scripts\smartedu_migrate_chapter_dirs.py --apply
```

预览知识点微课包目录迁移：

```powershell
python scripts\smartedu_migrate_knowledge_micro_dirs.py
```

执行知识点微课包目录迁移：

```powershell
python scripts\smartedu_migrate_knowledge_micro_dirs.py --apply
```

## 常用帮助命令

```powershell
python scripts\smartedu_login.py --help
python scripts\smartedu_probe.py --help
python scripts\smartedu_crawl.py --help
python scripts\smartedu_report.py --help
python scripts\smartedu_migrate_generation_dirs.py --help
python scripts\smartedu_migrate_chapter_dirs.py --help
python scripts\smartedu_migrate_knowledge_micro_dirs.py --help
```

## GitHub 提交前检查

确认不要提交运行状态和下载结果：

```powershell
git status --short
```

`.gitignore` 已忽略：

```text
.state/
outputs/
*.part
__pycache__/
```

如果你把输出目录改回项目内，请确保下载文件和登录态仍然被忽略。

## 免责声明

本项目仅提供自动化访问和文件整理能力。使用者需要自行确认账号权限、资源版权、访问频率和下载行为符合相关平台规则。
