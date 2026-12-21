# RegIntel pipeline — 印尼法规情报流水线

```
crawl_bpk.py   peraturan.bpk.go.id 列表 → 详情元数据（编号/日期/状态/修订与废止关系/PDF 链接）→ state/bpk/<bpk_id>.json
seeds.py       curated/watchlist.json 里的核心法规（FORM-YEAR-NUMBER）按编号解析并抓取，顺带抓一跳修订/废止关系
crawl_portals.py 每日读 21 个来源：10 个部委/机构 JDIH 列表、财政部 JDIH 的 JSON Feed（含海关、税务司长令）、peraturan.go.id 按发文部委的 10 个列表、两个全国汇总 → BPK 还没有的法规存为 state/portal/<ID>.json（站上标“BPK 未收录”），BPK 收录后自动删除
parse_pdf.py   下载 PDF → pypdf 文本层；扫描页走 Tesseract(ind) OCR（倒置/横置页先用 OSD 转正；每份最多 150 页扫描页）；清洗页眉页脚与 OCR 伪影
articles.py    BAB/Pasal 拆分；解析 "Perubahan atas ..." 的 Pasal I 修订指令（modify/insert/delete/annex）
diff.py        把修订指令应用到旧版条文 → 合并版本；词级 Diff；附件（Lampiran）数值表对比；生效日期提取
classify.py    主题分类（规则）+ 相关度评分：取“中资电子烟/HPTL 企业”与“一般中资 PMA”两种画像中较高的一个
summarize.py   Claude 生成中文摘要/影响/行动项（需 ANTHROPIC_API_KEY；curated/summaries/ 里的人工版本优先）
build_site.py  汇总为静态 JSON → ../data/regintel/{index,meta,alerts}.json, docs/, diffs/, summaries/
run_daily.py   每日任务：抓 BPK 当年+上年（DAILY_JENIS；其余类型每 7 天随全量抓一次，记在 state/last_full_crawl.txt；每次最多取 400 个详情页，积压分几天补完）→ 刷新 watchlist → 部委门户 → 重建站点数据
run_local.ps1  主人电脑上由任务计划运行（BPK 屏蔽 GitHub 等云服务器）：07:00 起每 2 小时触发一次，当天已成功就直接退出，
               没跑完或失败的下一档自动重试；互斥锁保证同一时间只有一个在跑。手动重跑加 -Force
```

## 本地运行

```bash
pip install -r requirements.txt          # OCR 可选：pytesseract + Tesseract；Windows 上 ind/osd 语言包放 ~/tessdata（Store 版 Python 看不到 AppData）
python crawl_bpk.py --years 2025 2026    # 首次全量（默认所有 BPK_JENIS，按需 --jenis 42 67 ...）
python seeds.py                          # 核心法规与修订链
python crawl_portals.py --dry            # 看各部委门户今天能抓到什么（不写文件）
python build_site.py --max-text 60       # 每次最多下载解析 60 份新 PDF
```

## 维护点

- `sources.py` — BPK 的 jenis id；部委改名后 id 会变（2024-10 后 BKPM=280、Komdigi=278、Kemenkum=272、Imigrasi=289、LH=296、Kehutanan=292、UMKM=282）。ESDM=147、KKP=139、Perhubungan=48、ATR/BPN=111、Kemenko Perekonomian=208 于 2026-12 加入每日抓取。
- `curated/watchlist.json` — 必抓必解析的核心法规。
- `curated/summaries/<ID>.json` — 人工审核过的中文摘要，字段同 `summarize.SCHEMA`，会覆盖 AI 版本。
- `curated/relations.json` — 人工核对原文后补的修订/废止关系（BPK 与门户都没写成数据的，如 PP 废止机构条例）：`source` 对 `target` 是 `Mencabut` / `Mencabut sebagian` / `Mengubah`，`why` 写条款出处。
- `curated/records.json` — BPK 和门户都没收的法规（如 JDIH Kemenkeu 只在档案页有、feed 里没有的 PMK），字段同 `state/portal/*.json`，`source` 写 `curated`，`why` 写在哪一页核对的。BPK 或门户收录后以它们的记录为准，到时可删掉这一条。
- `curated/overrides.json` — 来源写错的字段（如 BPK 把签署日当成 Tanggal Berlaku）：`id`、`set`（要改的字段，如 `date_effective`、`date_promulgated`、`status_bpk`）、`why`（条款或 JDIH 页面出处）。在 `compute_status` 之前生效，所以改生效日或状态会直接影响“现行 / 未生效”。
- `classify.py` — 主题正则与行业权重；`PROFILES` 可加新的客户画像。
- `build_site.py` 只为相关度 ≥ 55 的法规（和核心清单、被修订的旧法规）下载全文；分数降到 55 以下的法规，本机已解析过的全文照样用上，从全文读出的废止关系和 Diff 不会因为改评分规则而丢失。废止条款里“某某事项 sebagaimana diatur dalam 某法规”算部分废止。索引里同一类型、同一目标的关系只留一条。
- `state/` 进入 git（元数据小），`state/text/` 与 `cache/` 不进 git（只在跑流水线的电脑上）。
- `crawl_portals.py` 的 `PORTALS` — 每个门户一条：列表网址、条目链接正则、PDF 链接正则；`feed` 为 JSON Feed 地址，`pgo` 为 peraturan.go.id 的发文部委编号（pemrakarsa，见该站 /permen 页的下拉框），`detail` 表示到条目自己的页面补主题、PDF、签发日期（每门户每次最多 12 页；PDF 认链接和嵌入框，跳过摘要、佐证材料；`detail_pdf` 为不带 .pdf 的下载链接样式，如通信部的 /produk_hukum/unduh/），`cards` 表示按 peraturan.go.id 首页的卡片读（编号在主题链接之前，按“链接到链接”读会把下一张卡片的编号配给这一条）。门户改版时改这里。同一编号只归 `PORTALS` 里排在前面的门户。`ADMIN` 过滤机关内部事务。核对门户读法：BPK 也有的条目，门户上的主题应与 BPK 标题一致。
- 详情页每 30 天复查一次。内容没变时不改写 `state/bpk/*.json`，复查时间记在 `cache/bpk_checked.json`；这个文件丢了也没关系，只是会按 `fetched_at` 多复查一轮。

## 已知限制

- 计划任务“ketikyuk RegIntel daily”只在 07:00 触发一次，电脑那时常在睡眠，错过就不补跑。改成每 2 小时重试一次（成功后当天其余时段自动跳过）的命令，在管理员 PowerShell 里执行：
  `$t = New-ScheduledTaskTrigger -Daily -At 07:00; $t.Repetition = (New-ScheduledTaskTrigger -Once -At 07:00 -RepetitionInterval (New-TimeSpan -Hours 2) -RepetitionDuration (New-TimeSpan -Hours 17)).Repetition; Set-ScheduledTask -TaskName "ketikyuk RegIntel daily" -Trigger $t`
- 一次完整运行约 3 小时：BPK 抓取 45 分钟，其余是扫描版 PDF 的 OCR（每次最多 40 份、每份最多 150 页；同分先做新的）。2026-12-14 已在本机清完积压（273 份）。`classify.LOW_VALUE` 把机关内部行政（公文格式、档案、职位、公务员、战略规划、政府补助发放、各机关的法规文献网 JDIH、评奖，以及财政部为各机关定的实验室检测、培训、数据查询等“浮动”收费表）压到 20 分，这些不进提醒，也不占 OCR 名额；加词时用词边界，防止误伤（"anggaran" 曾匹配到 "pelanggaran"，把消费税和清真的处罚规定压到 20）。主题正则同理："faktur" 在 "manufaktur" 里、"visa" 在 "devisa" 里、"angkutan" 在 "bersangkutan" 里，银行、保险、基金规定里的 "industri jasa keuangan"、"tingkat kesehatan"（稳健性）也不是工业或卫生；改正则后用整库模拟对比分数和提醒的变化再提交。一般 PMA 画像里清真权重为 4：BPJPH 的规定多为机构令，权重 2 时连“必须取得清真认证的产品清单”也只有 39 分。
- BPK 汇聚有滞后，部委门户只补“新出的”；门户条目的日期、状态以原页为准。海关的 jdih.beacukai.go.id 已停用，海关法规改从财政部 JDIH 的 feed.json 读；移民部 JDIH 有工作量证明拦截、环境部新 JDIH（jdih.kemenlh.go.id）靠脚本加载，两者改读 peraturan.go.id。jdih.setneg.go.id 只有内部接口，不接入：PP、Perpres 以 BPK 为准（2026-12 实测 BPK 比 peraturan.go.id 和 JDIHN 都新）。移民总局司长级规定（签证、KITAS 通函）没有公开的现行来源。
- 扫描件 OCR 质量影响条文拆分与 Diff；`needs_ocr` 会标记。
- 修订链若缺中间版本，`diff.confidence` 降为 low 并在页面提示。
