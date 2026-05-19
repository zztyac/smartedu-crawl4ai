# SmartEdu 爬取结构修复说明

本文记录当前项目在全量爬取过程中发现并修复的目录结构、元数据和日志问题。

## 1. 输出目录迁移到 D 盘

### 问题

原输出目录在项目内：

```text
C:\Users\Administrator\Desktop\smart-crawl4ai\outputs\smartedu
```

数据量增长后，用户将 `outputs` 移动到：

```text
D:\outputs
```

### 修复

配置已改为：

```yaml
output:
  root_dir: "D:/outputs/smartedu"
```

同时已将已有元数据中的旧路径替换为新路径：

```text
D:\outputs\smartedu
```

涉及文件：

```text
configs/smartedu.yaml
D:\outputs\smartedu\manifest.jsonl
D:\outputs\smartedu\checkpoint.json
D:\outputs\smartedu\report.json
```

## 2. 新教材 / 旧教材 / 未标注新旧教材分层

### 问题

原目录结构没有区分新旧教材：

```text
学段\学科\版本\年级\册次\章节\课时\资源类型
```

导致同一版本、年级、册次下的新教材和旧教材混在一起。

### 字段来源

教材索引中存在标签维度：

```text
tag_dimension_id = zxxxjjc
tag_name = 新教材 / 旧教材
```

部分教材没有该标签，统一归入：

```text
未标注新旧教材
```

### 修复后结构

```text
学段\学科\版本\新教材|旧教材|未标注新旧教材\年级\册次\章节\课时\资源类型
```

示例：

```text
D:\outputs\smartedu\小学\语文\统编版\未标注新旧教材\四年级\上册
```

### 代码改动

涉及文件：

```text
scripts/smartedu_common.py
scripts/smartedu_migrate_generation_dirs.py
scripts/smartedu_report.py
```

关键变化：

```text
TAG_DIMENSIONS 新增 zxxxjjc -> textbook_generation
classified_dir() 增加 新教材/旧教材/未标注新旧教材 层级
report 缺失统计加入 textbook_generation 维度
```

### 迁移结果

已执行：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_migrate_generation_dirs.py --apply
```

结果：

```text
manifest_rows: 97723
移动资源文件: 97694
移动 detail JSON: 97694
目标已存在: 23
源文件缺失: 6
未标注新旧教材: 52071
旧教材: 21430
新教材: 24222
```

备份：

```text
D:\outputs\smartedu\manifest.jsonl.generation-migration-2026-05-19T234604+0800
D:\outputs\smartedu\checkpoint.json.generation-migration-2026-05-19T234604+0800
```

## 3. 清理新旧教材迁移后的空目录

### 问题

迁移后，部分旧层级目录仍残留为空目录。例如：

```text
D:\outputs\smartedu\小学\语文\统编版\一年级
D:\outputs\smartedu\小学\语文\统编版\二年级
```

这些目录没有文件，但会造成“新旧教材是否已归类”的误解。

### 修复

已全局删除空目录。

结果：

```text
removed_empty_dirs: 33004
```

并增强迁移脚本，后续执行迁移时会自动清理空目录。

涉及文件：

```text
scripts/smartedu_migrate_generation_dirs.py
```

## 4. 多级章节目录拆分

### 问题

原逻辑把章节树中多层目录合并为一个文件夹。例如：

```text
第一单元 _ 3_ 现代诗二首
```

实际应保留章节层级：

```text
第一单元\3_ 现代诗二首
```

### 修复后结构

原错误结构：

```text
D:\outputs\smartedu\小学\语文\统编版\未标注新旧教材\四年级\上册\
  第一单元 _ 3_ 现代诗二首\
    秋晚的江上\
    花牛歌\
```

修复后：

```text
D:\outputs\smartedu\小学\语文\统编版\未标注新旧教材\四年级\上册\
  第一单元\
    3_ 现代诗二首\
      秋晚的江上\
      花牛歌\
```

### 代码改动

涉及文件：

```text
scripts/smartedu_common.py
scripts/smartedu_migrate_chapter_dirs.py
```

关键变化：

```text
chapter 支持 "第一单元 / 3_ 现代诗二首" 这样的逻辑路径
chapter_parts 保存为 ["第一单元", "3_ 现代诗二首"]
classified_dir() 按 chapter_parts 创建多级目录
```

### 迁移结果

已执行：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_migrate_chapter_dirs.py --apply
```

结果：

```text
移动资源文件: 22662
移动 detail JSON: 22662
清理空目录: 25961
源文件缺失: 6
```

备份：

```text
D:\outputs\smartedu\manifest.jsonl.chapter-migration-2026-05-20T001132+0800
D:\outputs\smartedu\checkpoint.json.chapter-migration-2026-05-20T001132+0800
```

## 5. 知识点微课包单独归档

### 问题

部分资源落在：

```text
未分章节\一 0～5的认识和加减法\课件
```

这些并不是常规课程包，而是知识点微课包。它们通常只有课件资源，但元数据中标记了知识点微课。

### 字段来源

在 detail JSON 中可识别：

```text
custom_properties.knowledge_mark = true
custom_properties.lesson_info.resource_type_code = knowledge_micro_lesson_package
custom_properties.lesson_info.title = 加法的意义
```

### 修复后结构

以用户给出的样例为例，原结构：

```text
D:\outputs\smartedu\小学\数学\苏教版\新教材\一年级\上册\
  未分章节\
    一 0～5的认识和加减法\
      课件\
```

修复后：

```text
D:\outputs\smartedu\小学\数学\苏教版\新教材\一年级\上册\
  一 0～5的认识和加减法\
    知识点微课包\
      加法的意义\
        课件\
```

### 代码改动

涉及文件：

```text
scripts/smartedu_common.py
scripts/smartedu_migrate_knowledge_micro_dirs.py
```

关键变化：

```text
新增 package_type 字段
常规课程包 package_type = 课程包
知识点微课包 package_type = 知识点微课包
classified_dir() 对知识点微课包增加 知识点微课包 目录层
```

### 迁移结果

已执行：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_migrate_knowledge_micro_dirs.py --apply
```

结果：

```text
识别知识点微课包资源: 3067
移动资源文件: 3067
移动 detail JSON: 3067
清理空目录: 1880
```

备份：

```text
D:\outputs\smartedu\manifest.jsonl.knowledge-migration-2026-05-20T005711+0800
D:\outputs\smartedu\checkpoint.json.knowledge-migration-2026-05-20T005711+0800
```

## 6. 错误日志与假失败修复

### 问题

曾出现：

```text
PermissionError(13, '拒绝访问。')
```

实际原因是同一资源重复 key 并发写同一个目标文件，一个任务成功，另一个任务被 Windows 文件锁拒绝，形成“假失败”。

### 修复

涉及文件：

```text
scripts/smartedu_crawl.py
scripts/smartedu_report.py
```

关键变化：

```text
同一批次按 key 去重
写 failed 前检查 key 是否已 completed
report 排除 completed 中已成功的 failed 旧项
--compact-errors 可压缩已解决错误
```

## 7. dry-run 与 manifest 分离

### 问题

早期 `--dry-run` 会把预览记录写入正式 `manifest.jsonl`，造成正式记录污染。

### 修复

新增：

```text
preview.jsonl
```

现在：

```text
manifest.jsonl 保存真实下载/跳过记录
preview.jsonl 保存 dry-run 预览记录
```

涉及文件：

```text
configs/smartedu.yaml
scripts/smartedu_common.py
scripts/smartedu_crawl.py
scripts/smartedu_report.py
```

## 8. 当前推荐目录结构

常规课程包：

```text
D:\outputs\smartedu\
  学段\
    学科\
      版本\
        新教材|旧教材|未标注新旧教材\
          年级\
            册次\
              单元/章节\
                课时\
                  课件\
                  教学设计\
                  学习任务单\
                  课后练习
```

多级章节课程包：

```text
D:\outputs\smartedu\
  小学\语文\统编版\未标注新旧教材\四年级\上册\
    第一单元\
      3_ 现代诗二首\
        秋晚的江上\
          课件\
```

知识点微课包：

```text
D:\outputs\smartedu\
  小学\数学\苏教版\新教材\一年级\上册\
    一 0～5的认识和加减法\
      知识点微课包\
        加法的意义\
          课件\
```

## 9. 当前推荐续跑命令

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_crawl.py --pending-only --log-every 20
```

## 10. 当前推荐报告命令

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_report.py
```

压缩已解决错误：

```powershell
D:\develop_software\miniconda3\envs\crawl4ai\python.exe scripts\smartedu_report.py --compact-errors
```

