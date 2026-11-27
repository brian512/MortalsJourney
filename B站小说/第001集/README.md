# 第 1 集

- 素材：`素材/`（字幕、台词.json、场景.json、导入记录）
- 工作单：`工作单.md`
- 成稿：`成稿/`（01.md、02.md …）

流程：

```bash
python3 tools/anim.py ingest B站小说/第001集/素材/ep001.srt --episode 1
python3 tools/anim.py outline --episode 1
python3 tools/anim.py brief 1 --write
```
