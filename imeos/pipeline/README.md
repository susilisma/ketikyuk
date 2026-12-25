# RegIntel pipeline — 印尼法规情报流水线

```
crawl_bpk.py   peraturan.bpk.go.id 列表 → 详情元数据（编号/日期/状态/修订与废止关系/PDF 链接）→ state/bpk/<bpk_id>.json
seeds.py       curated/watchlist.json 里的核心法规（FORM-YEAR-NUMBER）按编号解析并抓取，顺带抓一跳修订/废止关系
crawl_portals.py 每日读 21 个来源：10 个部委/机构 JDIH 列表、财政部 JDIH 的 JSON Feed（含海关、税务司长令）、peraturan.go.id 按发文部委的 10 个列表、两个全国汇总 → BPK 还没有的法规存为 state/portal/<ID>.json（站上标“BPK 未收录”），BPK 收录后自动删除
parse_pdf.py   下载 PDF → pypdf 文本层；扫描页走 Tesseract(ind) OCR（倒置/横置页先用 OSD 转正；每份最多 150 页扫描页）；自带文本层但读不通的扫描页也重新识别；文字层从页尾往上存的扫描件（条号倒着走）按页面坐标重排；清洗页眉页脚与 OCR 伪影
articles.py    BAB/Pasal 拆分，按前后条号纠正误读的条号（“2OA”→20A），前后条号之间缺的那一条从走样的标题里认出来（125 和 127 之间的“Pasal 1Z6”，`fill_gaps`）；改了读法就把 `PARSE_VERSION` 加 1，缓存里的旧文本会在下次构建时重新拆分；解析 "Perubahan atas ..." 的 Pasal I 修订指令（modify/insert/delete/annex），只有指令点名的条文才换新文字，拆开或误读的条号（“Pasal 1 1”“Pasa1 208”）按下面的条文标题还原
diff.py        把修订指令应用到旧版条文 → 合并版本；词级 Diff；附件（Lampiran）数值表对比（只读带 Rp 或 % 的数字；两张表的数字个数或单位对不上就不比，读到的数字都没变时页面也不列表）；指令点名、却读不到新文字的条文记为 `unparsed`；从条文最后的“mulai berlaku”条款读生效日期（与 BPK 不一致时以条文为准，BPK 原值留在 `dvb`）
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
- `curated/relations.json` — 人工核对原文后补的修订/废止关系（BPK 与门户都没写成数据的，如 PP 废止机构条例）：`source` 对 `target` 是 `Mencabut` / `Mencabut sebagian` / `Mengubah`，`why` 写条款出处；`none` 表示来源把两部法规连错了，两边的这条关系都去掉。
- `curated/records.json` — BPK 和门户都没收的法规（如 JDIH Kemenkeu 只在档案页有、feed 里没有的 PMK），字段同 `state/portal/*.json`，`source` 写 `curated`，`why` 写在哪一页核对的。BPK 或门户收录后以它们的记录为准，到时可删掉这一条。
- `curated/overrides.json` — 来源写错的字段（如 BPK 把签署日当成 Tanggal Berlaku）：`id`、`set`（要改的字段，如 `date_effective`、`date_promulgated`、`status_bpk`；BPK 把“只废止某一条”录成整部废止时，两部法规各写一条 `relations`）、`why`（条款或 JDIH 页面出处）。在 `compute_status` 之前生效，所以改生效日或状态会直接影响“现行 / 未生效”。这里写了 `date_effective` 的，程序不再用条文读出的日期覆盖（`null` = 没有确定日期）；条文写“公布后 N 个工作日（hari kerja）生效”的，程序不算（要扣法定假日和集体休假），BPK 手填的常是按日历日数的，要对照部委页面或通告后写在这里；`reread`（写日期）让机器人把这一部的 PDF 重读一次。
- `curated/by_image.json` — 自带文字层错字太多或行序错乱的扫描件（编号：换读法前后的条文数和错字率）。名单上的法规不用文字层，整部逐页从页面图像识别（`parse_pdf._rows` 按词的位置拼行，款号留在自己那一行），用 `cache/` 里的 PDF，不占每次的份数，一页约 0.4 秒，只读一次；页眉、页码和页脚的预告行（“14. Di antara ...”）去掉，数字、款号引用再与原文字层互相核对（`figures.settle`）；从名单上拿掉就改回文字层。加之前先两种读法都跑一遍：条文一条不少、词汇通顺度更高才换。
- `figures.py` — 改正扫描误读的数字：数字后面括号里有大写文字的以文字为准（“7590 (tujuh puluh lima persen)”是 75%，“Rp1O.OOO.OOO,OO (sepuluh juta rupiah)”是 Rp10.000.000,00），文字本身错一两个字母（“rniliar”“tqiuh”）也认得；只改扫描会看错的字符和印刷上不可能的金额（“Rp10.000.C00.000,00”），数字和文字真的不一致的照原样留着；款号按前后顺序改（(1) 和 (3) 之间的“(21”是 (2)），引用里的“ayat (21,”同理。条号、规章号、年份、日期里混进的字母也改（“Pasal 4O2”“Nomor L7 Tahun 20L4”“2O 19”，`numbers`），“Pasal 28I”这类真字母留着；列表里读成 1 的 i、l 款，读不出来的款号（“(£)”“()”，前后各差一个时），“lzin”“lndonesia”开头的小写 l，粘在一起的“hurufd”（拆成“huruf d”），“Limbah 83”（B3）同理。扫描件按页面图像读的，再逐词、逐个引用和原文字层对（`settle`）：“Turan”按文字层改成“Iuran”，“Pasal 211”按文字层改成“Pasal 21”。所有全文解析前都过一遍。
- `curated/readings.json` — 两种读法都读不对、又没有大写文字可对的数字，看过页面图像后手工登记：错的原样、对的写法、出处。
- `classify.py` — 主题正则与行业权重；`PROFILES` 可加新的客户画像。
- `build_site.py` 只为相关度 ≥ 55 的法规（和核心清单、被修订的旧法规）下载全文；分数降到 55 以下的法规，本机已解析过的全文照样用上，从全文读出的废止关系和 Diff 不会因为改评分规则而丢失。废止条款里“某某事项 sebagaimana diatur dalam 某法规”、带“sepanjang mengatur …”（只在某范围内）或“kecuali …”（某条除外）的都算部分废止；BPK 写成整部废止、条文只废止一部分时，以条文为准。索引里同一类型、同一目标的关系只留一条。
- `state/` 进入 git（元数据小），`state/text/` 与 `cache/` 不进 git（只在跑流水线的电脑上）。
- `crawl_portals.py` 的 `PORTALS` — 每个门户一条：列表网址、条目链接正则、PDF 链接正则；`feed` 为 JSON Feed 地址，`pgo` 为 peraturan.go.id 的发文部委编号（pemrakarsa，见该站 /permen 页的下拉框），`detail` 表示到条目自己的页面补主题、PDF、签发日期（每门户每次最多 12 页；PDF 认链接和嵌入框，跳过摘要、佐证材料；`detail_pdf` 为不带 .pdf 的下载链接样式，如通信部的 /produk_hukum/unduh/），`cards` 表示按 peraturan.go.id 首页的卡片读（编号在主题链接之前，按“链接到链接”读会把下一张卡片的编号配给这一条）。门户改版时改这里。同一编号只归 `PORTALS` 里排在前面的门户。`ADMIN` 过滤机关内部事务。核对门户读法：BPK 也有的条目，门户上的主题应与 BPK 标题一致。
- 修订 / 废止关系按 BPK 链接里的页面编号对应，不靠名称：“Permenkum No. 14 Tahun 2026”“Permen ATR/Kepala BPN No. 3 Tahun 2025”这类简称程序认不全。BPK 偶尔把方向录反（旧法规“修订”新法规），这种不用。废止它的新法规还没生效时，旧法规仍算现行，到那天构建时自动变成已废止。新法规那一页写“Mencabut sebagian”、旧法规那一页却同时列了部分和整部废止的，按部分废止算。标题写“Perubahan atas 某法规”的一律算修订它，BPK 录成废止也不算废止；被修订的那部废止时，历次修订一起失效。修订它的法规不在库里时，状态同样显示“已修订·有效”。
- 详情页每 30 天复查一次。内容没变时不改写 `state/bpk/*.json`，复查时间记在 `cache/bpk_checked.json`；这个文件丢了也没关系，只是会按 `fetched_at` 多复查一轮。

## 已知限制

- 计划任务“ketikyuk RegIntel daily”2026-12-15 起 07:00 首次触发、之后每 2 小时重复一次（持续 17 小时，到 24:00），电脑在睡眠中错过的那一档醒来后补跑；当天已成功的就直接退出。改动前的任务定义备份在 `D:\ketikyuk-drive-sync\task_backups\ketikyuk_RegIntel_daily_before_2026-12-15.xml`。
- 一次完整运行约 3 小时：BPK 抓取 45 分钟，其余是扫描版 PDF 的 OCR（每次最多 40 份、每份最多 150 页；同分先做新的）。2026-12-14 已在本机清完积压（273 份）。`classify.LOW_VALUE` 把机关内部行政（公文格式、档案、职位、公务员、战略规划、政府补助发放、各机关的法规文献网 JDIH、评奖，以及财政部为各机关定的实验室检测、培训、数据查询等“浮动”收费表）压到 20 分，这些不进提醒，也不占 OCR 名额；加词时用词边界，防止误伤（"anggaran" 曾匹配到 "pelanggaran"，把消费税和清真的处罚规定压到 20）。主题正则同理："faktur" 在 "manufaktur" 里、"visa" 在 "devisa" 里、"angkutan" 在 "bersangkutan" 里，银行、保险、基金规定里的 "industri jasa keuangan"、"tingkat kesehatan"（稳健性）也不是工业或卫生；改正则后用整库模拟对比分数和提醒的变化再提交。一般 PMA 画像里清真权重为 4：BPJPH 的规定多为机构令，权重 2 时连“必须取得清真认证的产品清单”也只有 39 分。
- BPK 汇聚有滞后，部委门户只补“新出的”；门户条目的日期、状态以原页为准。海关的 jdih.beacukai.go.id 已停用，海关法规改从财政部 JDIH 的 feed.json 读；移民部 JDIH 有工作量证明拦截、环境部新 JDIH（jdih.kemenlh.go.id）靠脚本加载，两者改读 peraturan.go.id。jdih.setneg.go.id 只有内部接口，不接入：PP、Perpres 以 BPK 为准（2026-12 实测 BPK 比 peraturan.go.id 和 JDIHN 都新）。移民总局司长级规定（签证、KITAS 通函）没有公开的现行来源。
- 扫描件 OCR 质量影响条文拆分与 Diff；`needs_ocr` 会标记。以前读反的全文，升级后第一次运行时用 `cache/` 里的 PDF 重读一次（不联网，不占每次的份数）；重排的办法再改进时把 `parse_pdf.READER_VERSION` 加 1。
- 修订链若缺中间版本，`diff.confidence` 降为 low 并在页面提示。合并版顶部写明没有合并进去的修正法规（`not_merged`）和点了名却没能换上新文字的条文（`not_applied`）；一部改多部的综合法（UU 11/2020、UU 6/2023、UU 4/2023、POJK 46/2024 等）不参与合并，既不并进别的法规，自己也不出合并版。页序错乱的扫描件不做对比，除非改从图像识别后顺序正常（如 Perpres 89/2025）。
