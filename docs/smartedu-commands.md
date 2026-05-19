# SmartEdu 爬虫命令汇总

默认在项目目录执行：

```powershell
cd C:\Users\Administrator\Desktop\smart-crawl4ai
```

项目固定使用的 Python：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe
```

当前输出目录：

```text
D:\outputs\smartedu
```

当前保存层级：

```text
D:\outputs\smartedu\
  学段\学科\版本\新教材|旧教材|未标注新旧教材\年级\册次\章节\课时\资源类型\
```

## 1. 登录 / 授权

打开浏览器登录并保存状态：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_login.py
```

指定页面打开：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_login.py --url https://basic.smartedu.cn/syncClassroom/auto
```

无头登录测试：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_login.py --headless
```

打开后不等待回车：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_login.py --no-input
```

## 2. 探测 / 预检

基础探测：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_probe.py
```

跳过 UI，只探测静态/API 数据：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_probe.py --skip-ui
```

限制教材数量并预览记录：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_probe.py --skip-ui --limit-materials 10 --preview-records 20
```

探测并下载少量样本：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_probe.py --skip-ui --limit-materials 3 --preview-records 20 --download-samples 3
```

## 3. 爬取 / 下载

全量断点续跑，推荐：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_crawl.py --pending-only --log-every 20
```

全量爬取，不过滤已完成项：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_crawl.py --log-every 20
```

强制重试所有资源：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_crawl.py --force --log-every 20
```

小批量真实下载测试：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_crawl.py --pending-only --limit-resources 10 --log-every 1
```

只预览接下来未完成的资源，不下载：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_crawl.py --pending-only --limit-resources 10 --dry-run
```

预览并追加到 `preview.jsonl`：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_crawl.py --pending-only --limit-resources 10 --dry-run --append-preview
```

限制教材数量：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_crawl.py --limit-materials 3 --limit-resources 20 --log-every 1
```

只抓课件：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_crawl.py --pending-only --types coursewares --log-every 20
```

只抓教学设计：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_crawl.py --pending-only --types lesson_plandesign --log-every 20
```

只抓学习任务单：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_crawl.py --pending-only --types learning_task --log-every 20
```

只抓课后练习：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_crawl.py --pending-only --types after_class_exercise --log-every 20
```

同时抓多类资源：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_crawl.py --pending-only --types coursewares,lesson_plandesign --log-every 20
```

安静模式，只输出最终 JSON：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_crawl.py --pending-only --quiet
```

可用资源类型：

| 类型代码 | 中文名称 |
| --- | --- |
| `coursewares` | 课件 |
| `lesson_plandesign` | 教学设计 |
| `learning_task` | 学习任务单 |
| `after_class_exercise` | 课后练习 |

## 4. 报告 / 错误检查

生成当前报告：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_report.py
```

输出到指定报告文件：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_report.py --output D:\outputs\smartedu\report.json
```

压缩错误日志，只保留未解决错误：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_report.py --compact-errors
```

## 5. 新旧教材目录迁移

后续爬取已经自动区分 `新教材` / `旧教材` / `未标注新旧教材`。

只预览迁移计划，不移动文件：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_migrate_generation_dirs.py
```

实际迁移已有下载文件，并更新 `manifest.jsonl` 和 `checkpoint.json`：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_migrate_generation_dirs.py --apply
```

## 6. 多级章节目录迁移

用于把旧结构：

```text
第一单元 _ 3_ 现代诗二首\秋晚的江上
```

迁移为：

```text
第一单元\3_ 现代诗二首\秋晚的江上
```

只预览迁移计划，不移动文件：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_migrate_chapter_dirs.py
```

实际迁移已有下载文件，并更新 `manifest.jsonl` 和 `checkpoint.json`：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_migrate_chapter_dirs.py --apply
```

只测试前 20 条迁移计划：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_migrate_chapter_dirs.py --limit 20
```

## 7. 查看帮助

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_login.py --help
```

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_probe.py --help
```

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_crawl.py --help
```

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_report.py --help
```

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_migrate_generation_dirs.py --help
```

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_migrate_chapter_dirs.py --help
```

## 8. 环境检查

查看 Python 版本：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe --version
```

检查 Crawl4AI 环境：

```powershell
crawl4ai-doctor
```

## 9. 当前推荐续跑命令

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_crawl.py --pending-only --log-every 20
```
