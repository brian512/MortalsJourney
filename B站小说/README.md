# B 站小说

把 B 站《凡人修仙传》动画版沉淀为小说。每一集一个目录：

```
B站小说/
  第001集/
    素材/         字幕、台词.json、场景.json、导入记录
    工作单.md     小说化工作单（对应原著章、出场人物、差异）
    成稿/         01.md、02.md … 每集 1–2 章
  模板/           新集目录的模板
```

## 新开一集

```bash
python3 tools/anim.py new --episode 2 --title "集标题"
```

## 导入字幕

支持 `.srt`、`.ass`、B 站字幕 JSON：

```bash
python3 tools/anim.py ingest B站小说/第002集/素材/ep002.srt --episode 2
python3 tools/anim.py outline --episode 2
python3 tools/anim.py brief 2 --write
```

然后按 `工作单.md` 与 `.cursor/skills/animation-novelize` 写 `成稿/01.md`、`02.md`。

## 当前状态

- 第 001 集为占位目录，等待字幕/台本。
- 没有素材不写正文；凭记忆写的只能标为“原著同人”，不算动画版小说。
