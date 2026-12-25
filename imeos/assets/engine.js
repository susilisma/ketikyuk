/* Rules engine: wizard input -> structured market-entry report (trilingual via L/T) */
addI18N({
  "e.access": ["市场准入与结构", "Market access & structure", "Akses pasar & struktur"],
  "e.entity": ["主体设立、NIB / KBLI / OSS", "Entity, NIB / KBLI / OSS", "Badan usaha, NIB / KBLI / OSS"],
  "e.product": ["产品合规：BPOM / SNI / 清真 / 其他注册", "Product compliance: BPOM / SNI / halal / other", "Kepatuhan produk: BPOM / SNI / halal / lainnya"],
  "e.import": ["进口许可与关税", "Import licensing & duties", "Perizinan impor & bea masuk"],
  "e.tax": ["税务", "Tax", "Perpajakan"],
  "e.labor": ["用工与社保", "Employment & social security", "Ketenagakerjaan & BPJS"],
  "e.kitas": ["外籍人员签证与 KITAS", "Expat visas & KITAS", "Visa & KITAS tenaga kerja asing"],
  "e.site": ["场地、土地与环境", "Site, land & environment", "Lokasi, tanah & lingkungan"],
  "e.foreignAccess": ["外资准入：{s}", "Foreign access: {s}", "Akses asing: {s}"],
  "e.sectorNotes": ["行业要点：{s}", "Sector notes: {s}", "Catatan sektor: {s}"],
  "e.kbliSuggest": ["建议 KBLI：", "Suggested KBLI: ", "KBLI yang disarankan: "],
  "e.kbliRisk": ["以上为 KBLI 2025 编号（BPS 第 7/2025 号条例）；风险等级取自 OSS 2026-12-24 的大型企业页面，申报时以 OSS 判定为准。已有许可继续有效；仅编号变化的旧码由 OSS 自动转换，拆分或合并的由企业在 OSS 自行选择（BKPM 7/2026 第 393 条）", "Codes above are KBLI 2025 (BPS Regulation 7/2025); risk levels were read on OSS for large companies on 24 Dec 2026, and OSS decides when you file. Existing licences stay valid; OSS converts codes that only changed number, and the business chooses among split or merged codes in OSS (BKPM 7/2026 Art. 393)", "Kode di atas memakai KBLI 2025 (Peraturan BPS 7/2025); tingkat risiko dibaca di OSS untuk usaha besar pada 24 Des 2026 dan ditentukan OSS saat pengajuan. Perizinan yang ada tetap berlaku; kode yang hanya berubah nomor dikonversi otomatis oleh OSS, kode yang dipecah atau digabung dipilih Pelaku Usaha di OSS (BKPM 7/2026 Pasal 393)"],
  "e.threshOk": ["投资额门槛：满足（按单一 KBLI、单一地点计）", "Investment threshold: met (one KBLI at one location)", "Ambang investasi: terpenuhi (satu KBLI di satu lokasi)"],
  "e.threshNo": ["投资额门槛：未满足", "Investment threshold: not met", "Ambang investasi: belum terpenuhi"],
  "e.threshBody": ["计划投资 Rp{z} 亿；要求每个 5 位 KBLI、每个地点 > Rp100 亿（不含土地建筑；批发按 KBLI 前 4 位计，餐饮按前 2 位、每个县市计），实缴资本 ≥ Rp25 亿。2026-11-19 起实缴资本入账后 12 个月内不得转出公司账户，只能用于购置资产、建造建筑或采购机器设备，不再允许用于日常运营（BKPM 5/2025，经 7/2026 修改）。", "Planned investment Rp{n}bn; required > Rp10bn per 5-digit KBLI per location (excl. land & buildings; wholesale counts per first 4 digits, food service per first 2 digits per regency/city), paid-up capital ≥ Rp2.5bn. From 19 Nov 2026 the paid-up capital must stay in the company account for 12 months except to buy assets, construct buildings or procure machinery and equipment; running costs no longer qualify (BKPM 5/2025 as amended by 7/2026).", "Rencana investasi Rp{n} miliar; wajib > Rp10 miliar per KBLI 5 digit per lokasi (di luar tanah & bangunan; perdagangan besar per 4 digit awal, jasa makanan dan minuman per 2 digit awal per kabupaten/kota), modal disetor ≥ Rp2,5 miliar. Sejak 19 Nov 2026 modal disetor tidak dapat dipindahkan dari rekening perusahaan selama 12 bulan kecuali untuk pembelian aset, pembangunan gedung, atau pengadaan mesin/sarana/peralatan; operasional tidak lagi dikecualikan (BKPM 5/2025 jo. 7/2026)."],
  "e.threshFix": ["选项：减少 KBLI 数量、集中在一个地点、先以代表处或分销商模式启动，或提高投资计划（投资额为承诺，按 LKPM 逐步落实）。", "Options: fewer KBLIs, one location, start with a rep office or distributor, or raise the plan (the figure is a commitment realised via LKPM).", "Opsi: kurangi KBLI, satu lokasi, mulai dengan kantor perwakilan/distributor, atau naikkan rencana (angka adalah komitmen yang direalisasikan lewat LKPM)."],
  "e.mode": ["进入模式：{m}", "Entry mode: {m}", "Mode masuk: {m}"],
  "e.pros": ["优势：", "Advantages: ", "Keunggulan: "], "e.cons": ["限制：", "Limits: ", "Keterbatasan: "],
  "e.retail": ["零售环节受限", "Retail is restricted", "Ritel dibatasi"],
  "e.retailBody": ["线下零售（KBLI 47xxx）的小型业态和部分专门店保留给本地企业；外资可经营超市（> 400 m²）、大卖场和百货（≥ 400 m²，须开在购物中心内）。持批发 KBLI 的 PMA 不得直接零售给消费者，可供货给本地零售商、加盟商或平台上的本地商家。", "Small formats and some specialist shops in offline retail (KBLI 47xxx) are reserved for locals; foreigners may run supermarkets (> 400 m²), hypermarkets and department stores (≥ 400 m², inside a shopping centre). A PMA with wholesale KBLIs may not retail to consumers itself; it can supply local retailers, franchisees or local marketplace merchants.", "Format kecil dan sebagian toko khusus ritel luring (KBLI 47xxx) dialokasikan untuk lokal; asing dapat menjalankan supermarket (> 400 m²), hypermarket, dan department store (≥ 400 m², di dalam pusat perbelanjaan). PMA dengan KBLI perdagangan besar dilarang mengecer langsung ke konsumen; dapat memasok peritel lokal, penerima waralaba, atau pedagang lokal di marketplace."],
  "e.ecom": ["电商与平台", "E-commerce & platforms", "E-commerce & platform"],
  "e.ecomBody1": ["电商平台 PMA（KBLI 2020 编号 63122，KBLI 2025 已拆分，综合平台为 47901）没有单独的 Rp1,000 亿要求，适用一般门槛（> Rp100 亿）；网上零售（KBLI 2020 编号 47911–47913）保留给合作社和中小微企业。批发 PMA 可向零售商或平台商家供货，不得直接零售给消费者。", "A platform PMA (KBLI 2020 code 63122, split in KBLI 2025, general marketplaces under 47901) has no separate Rp100bn requirement; the general threshold (> Rp10bn) applies. Online retail (KBLI 2020 codes 47911–47913) is reserved for cooperatives and MSMEs. A wholesale PMA may supply retailers and marketplace merchants but may not retail to consumers itself.", "PMA platform (KBLI 2020 kode 63122, dipecah dalam KBLI 2025, marketplace umum pada 47901) tidak memiliki syarat khusus Rp100 miliar; berlaku ambang umum (> Rp10 miliar). Ritel daring (KBLI 2020 kode 47911–47913) dialokasikan untuk koperasi dan UMKM. PMA perdagangan besar dapat memasok peritel atau pedagang marketplace, tetapi dilarang mengecer langsung kepada konsumen."],
  "e.ecomBody2": ["面向印尼用户的网站/APP 须 PSE 注册；社交电商平台不得在自己的系统内处理付款（Permendag 19/2026 第 25 条）。", "Sites/apps for Indonesian users need PSE registration; social-commerce platforms may not process payments in their own system (Permendag 19/2026 Art. 25).", "Situs/aplikasi untuk pengguna Indonesia wajib PSE; platform social-commerce dilarang memfasilitasi transaksi pembayaran pada sistemnya (Permendag 19/2026 Pasal 25)."],
  "e.steps": ["设立步骤", "Set-up steps", "Langkah pendirian"],
  "e.ossOut": ["OSS 风险分级与许可产出", "OSS risk levels & licence outputs", "Tingkat risiko OSS & keluaran izin"],
  "e.ossNib": ["NIB 同时作为进口识别号（API-U 贸易型 / API-P 生产型，二选一）和海关注册号；仅低风险活动的 NIB 同时作为 SPPL 环境承诺。", "The NIB doubles as importer ID (API-U trading / API-P producer, one only) and customs registration; for low-risk activities only it also serves as the SPPL undertaking.", "NIB sekaligus API (API-U dagang / API-P produsen, pilih satu) dan registrasi kepabeanan; hanya untuk kegiatan risiko rendah NIB juga menjadi SPPL."],
  "e.ongoing": ["设立后持续义务", "Ongoing obligations", "Kewajiban berkelanjutan"],
  "e.apiClash": ["API-P 与 API-U 冲突", "API-P vs API-U conflict", "Konflik API-P dan API-U"],
  "e.apiClashBody": ["生产型企业持 API-P 只能进口自用原料/设备，不得进口成品转售；如需贸易成品，需另设贸易公司或申请 API-P 成品进口例外。", "An API-P producer may only import inputs/equipment for its own use, not finished goods for resale; trading finished goods needs a separate trading company or the API-P exception for complementary goods.", "Produsen API-P hanya boleh mengimpor bahan/mesin untuk kebutuhan sendiri, bukan barang jadi untuk dijual; perlu perusahaan dagang terpisah atau pengecualian barang komplementer."],
  "e.noCert": ["未识别到强制产品认证", "No mandatory product certification identified", "Tidak ada sertifikasi produk wajib yang teridentifikasi"],
  "e.noCertBody": ["仍需印尼语标签与流通规定；请用 HS 编码在“进口许可查询”页复核。", "Indonesian labelling and distribution rules still apply; re-check by HS code on the Import Lookup page.", "Label berbahasa Indonesia dan ketentuan peredaran tetap berlaku; periksa ulang kode HS di halaman Cek Impor."],
  "e.weeksCost": ["周期约 {a}–{b} 周", "About {a}–{b} weeks", "Sekitar {a}–{b} minggu"], "e.cost": ["费用约 {a}–{b}", "Cost about {a}–{b}", "Biaya sekitar {a}–{b}"],
  "e.agency": ["主管：{a}。适用：{w}", "Authority: {a}. Applies to: {w}", "Instansi: {a}. Berlaku untuk: {w}"],
  "e.impQual": ["进口资质", "Importer status", "Status importir"],
  "e.impPma": ["NIB 载明 API（API-U 或 API-P）；海关注册随 NIB 生效；建议委托报关行 PPJK。", "The NIB carries the API (API-U or API-P); customs registration is automatic; use a customs broker (PPJK).", "NIB memuat API (API-U atau API-P); registrasi kepabeanan otomatis; gunakan PPJK."],
  "e.impLocal": ["以印尼进口商（持 API-U）为进口记录人；你方为境外供应商，负责 CFS、检测报告等文件。", "The Indonesian importer (API-U) is importer of record; you supply CFS, test reports and other documents.", "Importir Indonesia (API-U) sebagai importir tercatat; Anda menyediakan CFS, hasil uji, dan dokumen lain."],
  "e.insw": ["通过 INSW（insw.go.id）按 HS 编码核对 Lartas 清单。", "Check restrictions (lartas) by HS code on INSW (insw.go.id).", "Periksa lartas per kode HS di INSW (insw.go.id)."],
  "e.hsRef": ["参考 KBLI：{k}", "Reference KBLI: {k}", "KBLI rujukan: {k}"],
  "e.hsVerify": ["税率与管制以 INSW/BTKI 2022 当前版本为准", "Rates and controls per the current INSW/BTKI 2022", "Tarif dan kendali sesuai INSW/BTKI 2022 terkini"],
  "e.hsUnknown": ["知识库暂无该编码规则；请到 INSW 查询。", "No rule for this code yet; check INSW.", "Belum ada aturan untuk kode ini; periksa INSW."],
  "e.impTax": ["进口税费结构", "Import tax stack", "Struktur pungutan impor"],
  "e.impTax1": ["关税（MFN 或 ACFTA/RCEP 协定税率，需原产地证）+ 增值税 11%（须缴奢侈品税的货物按 12% 全额）+ PPh 22（一般货物：持 API 2.5%、无 API 7.5%；PMK 51/2025 附件所列货物如化妆品、鞋、手机、服装、玩具：7.5% 或 10%，有无 API 均同；大豆、小麦、面粉持 API 0.5%）+ 如适用的奢侈品税与消费税。", "Duty (MFN or ACFTA/RCEP with certificate of origin) + VAT 11% (12% on the full value for goods subject to luxury tax) + PPh 22 (ordinary goods: 2.5% with API, 7.5% without; goods listed in the annex to PMK 51/2025 such as cosmetics, footwear, phones, garments and toys: 7.5% or 10%, with or without API; soybeans, wheat and flour 0.5% with API) + luxury tax and excise where applicable.", "Bea masuk (MFN atau ACFTA/RCEP dengan SKA) + PPN 11% (12% dari nilai penuh untuk barang yang dikenai PPnBM) + PPh 22 (barang umum: 2,5% dengan API, 7,5% tanpa; barang dalam lampiran PMK 51/2025 seperti kosmetik, alas kaki, ponsel, pakaian, mainan: 7,5% atau 10%, dengan atau tanpa API; kedelai, gandum, tepung terigu 0,5% dengan API) + PPnBM dan cukai bila berlaku."],
  "e.impTax2": ["增值税与 PPh 22 可抵扣；反倾销/保障措施税不可抵扣。", "VAT and PPh 22 are creditable; anti-dumping/safeguard duties are not.", "PPN dan PPh 22 dapat dikreditkan; BMAD/BMTP tidak."],
  "e.impTax3": ["保税区或 KITE 可暂免原料税费；Masterlist 可免设备关税。", "Bonded zones or KITE suspend duties on inputs; Masterlist exempts capital goods.", "Kawasan Berikat atau KITE menangguhkan pungutan bahan baku; Masterlist membebaskan bea masuk mesin."],
  "e.noImport": ["本方案不涉及进口环节", "No import step in this plan", "Rencana ini tidak mencakup impor"],
  "e.noImportBody": ["如后续进口设备/原料，需在 NIB 中启用 API-P 并核对 Lartas。", "If you later import equipment/inputs, enable API-P on the NIB and check lartas.", "Jika nanti mengimpor mesin/bahan, aktifkan API-P pada NIB dan periksa lartas."],
  "e.citVat": ["企业所得税与增值税", "Corporate income tax & VAT", "PPh Badan & PPN"],
  "e.cit": ["企业所得税 {r}；{s}", "Corporate income tax {r}; {s}", "PPh Badan {r}; {s}"], "e.vat": ["增值税：{s}", "VAT: {s}", "PPN: {s}"],
  "e.pkp": ["年营收 > Rp48 亿必须登记 PKP 并使用 e-Faktur。", "Revenue > Rp4.8bn must register as PKP and use e-Faktur.", "Omzet > Rp4,8 miliar wajib PKP dan e-Faktur."],
  "e.wht": ["预提税与中印税收协定", "Withholding tax & the China–Indonesia treaty", "Pemotongan pajak & P3B Tiongkok–Indonesia"],
  "e.tp": ["关联交易与转让定价", "Related-party transactions & transfer pricing", "Transaksi afiliasi & transfer pricing"],
  "e.tpBody": ["母公司收取的管理费/特许权使用费须有真实性证明，否则不得扣除且补征 PPh 26。", "Management fees/royalties charged by the parent need substance evidence or they are non-deductible with PPh 26 assessed.", "Biaya manajemen/royalti dari induk wajib dibuktikan substansinya, jika tidak, tidak dapat dibiayakan dan dikenai PPh 26."],
  "e.filing": ["申报节奏", "Filing calendar", "Kalender pelaporan"],
  "e.incent": ["可争取的税收优惠", "Available tax incentives", "Insentif pajak yang dapat diupayakan"],
  "e.incentV": ["Tax Holiday 是否延续说法不一，截至 2026-12 无新 PMK", "Officials disagree on whether the tax holiday continues; no new PMK as of December 2026", "Kelanjutan tax holiday masih simpang siur; belum ada PMK baru per Desember 2026"],
  "e.tobTax": ["烟草制品三层税负", "Three-layer tobacco tax burden", "Tiga lapis pungutan hasil tembakau"],
  "e.tobTaxBody": ["定价倒算：HJE ≥ 最低零售价；消费税 + 9.9%×HJE 增值税 + 10%×消费税烟草税（电子烟适用，HPTL 不适用）。用“计算器 → HPTL 消费税”测算。", "Price backwards: HJE ≥ minimum; excise + VAT 9.9%×HJE + cigarette tax 10%×excise (e-cigarettes, not HPTL). Use Calculators → HPTL excise.", "Hitung mundur: HJE ≥ minimum; cukai + PPN 9,9%×HJE + Pajak Rokok 10%×cukai (rokok elektrik, bukan HPTL). Gunakan Kalkulator → Cukai HPTL."],
  "e.minWage": ["最低工资：{r} {v}/月（{y}）", "Minimum wage: {r} {v}/month ({y})", "Upah minimum: {r} {v}/bulan ({y})"],
  "e.laborCost": ["按 {n} 名员工、平均工资 1.5 倍最低工资估算，年人力成本（含雇主 BPJS、THR）约 {v}", "For {n} staff at 1.5× minimum wage, annual labour cost (incl. employer BPJS, THR) ≈ {v}", "Untuk {n} pekerja dengan 1,5× upah minimum, biaya tenaga kerja tahunan (termasuk BPJS pemberi kerja, THR) ≈ {v}"],
  "e.umpSrc": ["官方依据：{s}", "Official source: {s}", "Sumber resmi: {s}"],
  "e.umpV": ["2027 年最低工资已由各省长公布；这里的数值已与省长决定或省、市政府官网核对。定薪前请再看决定原文，并确认所在行业有没有更高的行业最低工资（UMSP/UMSK）", "The governors have set the 2027 minimum wages; the figures here were checked against their decrees or official provincial and city sites. Read the decree before setting pay, and check whether your sector has a higher sectoral minimum (UMSP/UMSK)", "Upah minimum 2027 sudah ditetapkan gubernur; angka di sini dicocokkan dengan keputusan gubernur atau situs resmi pemerintah provinsi/kota. Baca keputusannya sebelum menetapkan upah, dan periksa apakah sektor Anda memiliki upah minimum sektoral (UMSP/UMSK) yang lebih tinggi"],
  "e.contracts": ["合同与工时", "Contracts & working hours", "Kontrak & waktu kerja"],
  "e.bpjs": ["社保 BPJS（雇主负担约工资的 10–12%）", "BPJS (employer share ≈ 10–12% of wages)", "BPJS (beban pemberi kerja ≈ 10–12% upah)"],
  "e.bpjsTk": ["劳动保障：JKK {j}（按风险等级）+ JKM 0.30% + JHT 3.7% + JP 2%（基数上限 {c}）", "Employment: JKK {j} (by risk class) + JKM 0.30% + JHT 3.7% + JP 2% (cap {c})", "Ketenagakerjaan: JKK {j} (per kelas risiko) + JKM 0,30% + JHT 3,7% + JP 2% (batas {c})"],
  "e.bpjsKes": ["健康保障：雇主 4% + 员工 1%，基数上限 {c}", "Health: employer 4% + employee 1%, cap {c}", "Kesehatan: pemberi kerja 4% + pekerja 1%, batas {c}"],
  "e.jpV": ["JP 基数上限每年 3 月调整", "The JP cap is adjusted every March", "Batas JP disesuaikan setiap Maret"],
  "e.sever": ["解雇成本", "Termination cost", "Biaya PHK"], "e.oblig": ["用工合规义务", "Employment compliance", "Kepatuhan ketenagakerjaan"],
  "e.noStaff": ["暂无本地雇员", "No local employees yet", "Belum ada pekerja lokal"],
  "e.noStaffBody": ["分销商员工不得受你方直接指挥，否则有劳动关系与 PE 风险。", "Do not direct the distributor's staff, or employment and PE risks arise.", "Jangan mengarahkan pekerja distributor secara langsung, agar tidak timbul risiko hubungan kerja dan BUT."],
  "e.expats": ["外籍人员 {n} 名：办理路径", "{n} expatriates: process", "{n} TKA: alur"], "e.expatStep": ["{a}：{b}（约 {w1}–{w2} 周）", "{a}: {b} (~{w1}–{w2} weeks)", "{a}: {b} (±{w1}–{w2} minggu)"],
  "e.notes": ["注意事项", "Notes", "Catatan"], "e.tkaV": ["新《劳动保护法》UU 27/2026 已生效，含外籍劳工专章，细则以法律文本和后续条例为准", "The new labour law UU 27/2026 is in force and has a foreign-worker chapter; check the text and implementing rules", "UU 27/2026 sudah berlaku dan memuat bab TKA; periksa teks UU dan peraturan pelaksananya"],
  "e.fees": ["费用", "Fees", "Biaya"], "e.kitasFee": ["工作 KITAS 每人约 {a}–{b}，另 DKP-TKA USD {d}/人/年", "Work KITAS ≈ {a}–{b} per person, plus DKP-TKA USD {d} per person per year", "KITAS kerja ≈ {a}–{b} per orang, ditambah DKP-TKA USD {d}/orang/tahun"],
  "e.expatTax": ["外籍人员薪酬缴 PPh 21（税务居民）并加入 BPJS（在印尼工作超过 6 个月；不足 6 个月须投保商业保险）。", "Expat pay is subject to PPh 21 (residents) and BPJS (working more than 6 months; private insurance is compulsory if shorter).", "Gaji TKA dikenai PPh 21 (SPDN) dan BPJS (bekerja lebih dari 6 bulan; kurang dari itu wajib program asuransi)."],
  "e.noExpat": ["无常驻外籍人员", "No resident expatriates", "Tanpa TKA menetap"],
  "e.noExpatBody": ["短期考察使用商务签证不得从事有偿工作；安装设备、售后等技术工作，或在分公司审计、质检超过 1 个月的，应办理临时工作 RPTKA（最长 6 个月，不可延期）+ 工作签证。", "Business visas do not allow paid work; installing machinery, after-sales work, or audit and quality control at a branch for more than 1 month need a temporary-work RPTKA (max 6 months, not extendable) + work visa.", "Visa bisnis tidak mengizinkan bekerja; pemasangan mesin, layanan purnajual, atau audit dan kendali mutu di cabang lebih dari 1 bulan perlu RPTKA pekerjaan sementara (maks. 6 bulan, tidak dapat diperpanjang) + visa kerja."],
  "e.envLevel": ["环境文件等级（按行业和投资额粗估）：{l}。以法定清单的活动规模和选址为准；在已有园区 AMDAL 的工业园内改用 RKL-RPL 细化文件", "Environmental document (rough estimate from sector and investment): {l}. The statutory list (type and scale) and the site decide; inside an estate with its own AMDAL a detailed RKL-RPL applies", "Dokumen lingkungan (perkiraan kasar dari sektor dan nilai investasi): {l}. Ditentukan daftar jenis dan skala kegiatan serta lokasi; di kawasan industri yang ber-Amdal berlaku RKL-RPL rinci"],
  "e.landBld": ["土地与厂房", "Land & buildings", "Tanah & bangunan"],
  "e.officeSite": ["办公/仓储场地", "Office / warehouse premises", "Kantor / gudang"],
  "e.officeBody1": ["租赁写字楼或仓库即可；注意租金预提税（PPh 4(2) 10%）与增值税。", "Lease an office or warehouse; note rent withholding (PPh 4(2) 10%) and VAT.", "Sewa kantor atau gudang; perhatikan PPh 4(2) 10% atas sewa dan PPN."],
  "e.officeBody2": ["仓库若存放待清关进口货物需海关保税仓许可。", "Storing uncleared imports needs a bonded-warehouse licence.", "Menyimpan barang impor belum diselesaikan perlu izin gudang berikat."],
  /* checklist groups & items */
  "c.inc": ["公司设立", "Incorporation", "Pendirian"], "c.rep": ["代表处", "Rep office", "Kantor perwakilan"], "c.dist": ["分销商", "Distributor", "Distributor"], "c.prod": ["产品合规", "Product compliance", "Kepatuhan produk"], "c.imp": ["进口", "Import", "Impor"], "c.tax": ["税务", "Tax", "Pajak"], "c.lab": ["用工", "Employment", "Ketenagakerjaan"], "c.exp": ["外籍人员", "Expatriates", "TKA"], "c.site": ["场地", "Site", "Lokasi"], "c.exc": ["消费税", "Excise", "Cukai"], "c.risk": ["风险应对", "Risk actions", "Mitigasi risiko"],
  "c.i1": ["确定 KBLI 组合与投资计划（一般每个 KBLI、每个地点 > Rp100 亿）", "Fix KBLI set and investment plan (generally > Rp10bn per KBLI per location)", "Tetapkan KBLI dan rencana investasi (umumnya > Rp10 miliar per KBLI per lokasi)"],
  "c.i2": ["股东决议、章程条款", "Shareholder resolutions, articles", "Keputusan pemegang saham, anggaran dasar"],
  "c.i3": ["股东文件公证认证与宣誓翻译", "Legalised, sworn-translated shareholder documents", "Dokumen pemegang saham dilegalisasi dan diterjemahkan tersumpah"],
  "c.i4": ["名称预留、公证处签署 Akta", "Name reservation, sign the deed", "Pemesanan nama, tanda tangan akta"],
  "c.i5": ["取得 SK Kemenkum（法律部批准）、NPWP", "Obtain SK and NPWP", "Peroleh SK dan NPWP"],
  "c.i6": ["OSS 注册 NIB、勾选 API 类型", "Register NIB on OSS, choose API type", "Daftar NIB di OSS, pilih jenis API"],
  "c.i7": ["银行开户并实缴资本", "Open bank account, inject capital", "Buka rekening, setor modal"],
  "c.i8": ["首次 LKPM 与 BO 申报", "First LKPM and BO filing", "LKPM pertama dan pelaporan BO"],
  "c.r1": ["总公司授权书与章程认证", "Parent's appointment letter and articles legalised", "Surat penunjukan dan anggaran dasar dilegalisasi"], "c.r2": ["BKPM/贸易部代表处许可", "BKPM/Trade rep-office licence", "Izin kantor perwakilan BKPM/Kemendag"], "c.r3": ["首席代表 KITAS", "Chief representative KITAS", "KITAS kepala perwakilan"],
  "c.m1": ["INSW 核对每个 HS 编码", "Check every HS code on INSW", "Periksa setiap kode HS di INSW"], "c.m2": ["原产地证（Form E / RCEP）安排", "Arrange certificates of origin (Form E / RCEP)", "Siapkan SKA (Form E / RCEP)"], "c.m3": ["委托报关行，测试首单", "Appoint a broker, run a test shipment", "Tunjuk PPJK, uji pengiriman pertama"],
  "c.t1": ["注册 Coretax 与 e-Faktur", "Register on Coretax and e-Faktur", "Daftar Coretax dan e-Faktur"], "c.t2": ["确定会计政策与转让定价文档", "Set accounting policy and TP documentation", "Tetapkan kebijakan akuntansi dan dokumen TP"], "c.t3": ["月度申报日历", "Monthly filing calendar", "Kalender pelaporan bulanan"],
  "c.l1": ["劳动合同模板本地化", "Localise employment contracts", "Lokalisasi kontrak kerja"], "c.l2": ["BPJS 企业登记", "BPJS company registration", "Registrasi BPJS perusahaan"], "c.l3": ["公司规章（≥10 人）报批", "Company regulation (≥10 staff) ratified", "Peraturan Perusahaan (≥10 pekerja) disahkan"], "c.l4": ["WLTK 劳动力报告", "WLTK manpower report", "WLTK"], "c.l5": ["工资结构与最低工资核对", "Wage scale vs minimum wage", "Struktur upah vs upah minimum"],
  "c.s1": ["工业园区选址与 KKPR", "Industrial-estate site and KKPR", "Lokasi kawasan industri dan KKPR"], "c.s2": ["环境文件（预估 {l}；园区内为 RKL-RPL 细化文件）", "Environmental document (estimate {l}; detailed RKL-RPL inside an estate)", "Dokumen lingkungan (perkiraan {l}; RKL-RPL rinci di dalam kawasan)"], "c.s3": ["PBG/SLF 核对", "Check PBG/SLF", "Periksa PBG/SLF"], "c.s4": ["PLN 电力报装", "PLN power connection", "Sambungan listrik PLN"],
  "c.e1": ["NPPBKC 申请", "NPPBKC application", "Permohonan NPPBKC"], "c.e2": ["商标与 HJE 核定", "Brand and HJE determination", "Penetapan merek dan HJE"], "c.e3": ["税票订购与 CEISA 开通", "Stamp ordering and CEISA activation", "Pemesanan pita cukai dan aktivasi CEISA"], "c.e4": ["PP 28/2024 包装与渠道合规审查", "PP 28/2024 packaging and channel review", "Kajian kemasan dan saluran sesuai PP 28/2024"],
});

window.ENGINE = (() => {
  const K = () => window.KB;
  const sectorOf = (id) => K().sectors.find((s) => s.id === id) || K().sectors.find((s) => s.id === "other");

  function hsMatches(codes) {
    const out = [];
    for (const raw of codes) {
      const c = raw.replace(/[^0-9.]/g, "");
      if (c.length < 4) continue;
      let best = null;
      for (const row of K().hs) {
        const [pref] = row;
        const ok = pref.includes("-") ? (() => { const [a, b] = pref.split("-"); const n = +c.slice(0, 4); return n >= +a && n <= +b; })() : c.replace(".", "").startsWith(pref.replace(".", ""));
        if (ok && (!best || pref.length > best[0].length)) best = row;
      }
      out.push({ code: raw, row: best });
    }
    return out;
  }

  function build(input) {
    const S = sectorOf(input.sector);
    const mode = K().entryModes[input.mode];
    const acts = input.activities;
    const hs = hsMatches(input.hs);
    const certIds = [...new Set([...S.certs, ...(acts.includes("ecommerce") ? ["pse"] : [])])].filter((c) => K().certs[c]);
    const lartasIds = [...new Set([...S.lartas, ...hs.flatMap((h) => h.row ? h.row[2] : [])])];
    const envLevel = acts.includes("manufacture") ? (input.investment >= 200 || ["steel", "energy", "auto"].includes(S.id) ? "AMDAL" : "UKL-UPL") : "SPPL";
    const sections = [];
    const push = (key, items) => sections.push({ n: sections.length + 1, key, title: T("e." + key), items });
    const Ls = (arr) => arr.map(L);

    const access = [];
    access.push({ title: T("e.foreignAccess", { s: L(S.zh) }), body: [L(S.foreign.note), T("e.kbliSuggest") + S.kbli.map(([c, n, r]) => `${c} ${L(n)} (${L(K().ossRisk[r]?.zh) || r})`).join("; ")], refs: ["PERPRES-2021-10", "PERPRES-2021-49"], v: T("e.kbliRisk") });
    if (S.notes?.length) access.push({ title: T("e.sectorNotes", { s: L(S.zh) }), body: Ls(S.notes) });
    if (input.mode === "pma") {
      const ok = input.investment > 10; // PerBKPM 5/2025 Art. 26: more than Rp10bn
      access.push({ title: ok ? T("e.threshOk") : T("e.threshNo"), body: [T("e.threshBody", { n: num(input.investment), z: num(input.investment * 10) }), ...(ok ? [] : [T("e.threshFix")]), ...Ls(K().pma.notes.slice(1, 3))], refs: ["PERBKPM-2025-5", "PERBKPM-2026-7"], tag: ok ? "ok" : "bad" });
    }
    access.push({ title: T("e.mode", { m: L(mode.zh) }), body: [T("e.pros") + Ls(mode.pros).join("; "), T("e.cons") + Ls(mode.cons).join("; ")], refs: input.mode === "pma" ? ["UU-2007-25", "UU-2007-40"] : input.mode === "ecom" ? ["PERMENDAG-2026-19"] : [] });
    if (acts.includes("retail")) access.push({ title: T("e.retail"), body: [T("e.retailBody")], refs: ["PERPRES-2021-10", "PERPRES-2021-49", "PP-2021-29"], tag: "warn" });
    if (acts.includes("ecommerce")) access.push({ title: T("e.ecom"), body: [T("e.ecomBody1"), T("e.ecomBody2")], refs: ["PERMENDAG-2026-19", "PERMENKOMINFO-2020-5"] });
    push("access", access);

    const ent = [];
    ent.push({ title: T("e.steps"), body: Ls(mode.steps), refs: input.mode === "pma" ? ["UU-2007-40", "PP-2025-28"] : ["PP-2025-28"] });
    if (input.mode === "pma") {
      ent.push({ title: T("e.ossOut"), body: S.kbli.map(([c, n, r]) => `${c}: ${L(K().ossRisk[r]?.need) || "OSS"}`).concat([T("e.ossNib")]), refs: ["PP-2025-28"] });
      ent.push({ title: T("e.ongoing"), body: Ls(K().pma.reporting), refs: ["PERBKPM-2025-5", "PERPRES-2018-13"] });
      if (acts.includes("import") && acts.includes("manufacture")) ent.push({ title: T("e.apiClash"), body: [T("e.apiClashBody")], tag: "warn", refs: ["PERMENDAG-2025-16"] });
    }
    push("entity", ent);

    const certs = certIds.map((id) => {
      const c = K().certs[id];
      const meta = [c.weeks[1] ? T("e.weeksCost", { a: c.weeks[0], b: c.weeks[1] }) : "", c.cost[1] ? T("e.cost", { a: idr(c.cost[0], { short: true }), b: idr(c.cost[1], { short: true }) }) : ""].filter(Boolean).join("; ");
      return { title: L(c.zh), body: [T("e.agency", { a: L(c.agency), w: L(c.who) }), ...Ls(c.how), ...(meta ? [meta] : [])], refs: c.regs, v: c.v ? L(c.v) : null };
    });
    if (!certs.length) certs.push({ title: T("e.noCert"), body: [T("e.noCertBody")], refs: ["PERMENDAG-2021-25"] });
    push("product", certs);

    const imp = [];
    if (acts.includes("import") || input.mode !== "pma") {
      imp.push({ title: T("e.impQual"), body: [input.mode === "pma" ? T("e.impPma") : T("e.impLocal"), T("e.insw")], refs: ["PERMENDAG-2025-16"] });
      for (const l of lartasIds) { const x = K().lartas[l]; if (x) imp.push({ title: L(x.zh), body: [], refs: x.ref ? [x.ref] : [], v: x.v ? L(x.v) : null }); }
      for (const h of hs) imp.push(h.row ? { title: `HS ${h.code} · ${L(h.row[1])}`, body: [L(h.row[3]), T("e.hsRef", { k: h.row[4] })], refs: [], v: T("e.hsVerify") } : { title: `HS ${h.code}`, body: [T("e.hsUnknown")], refs: [] });
      imp.push({ title: T("e.impTax"), body: [T("e.impTax1"), T("e.impTax2"), T("e.impTax3")], refs: ["PMK-2022-26", "PMK-2024-131", "PMK-2025-51"] });
    } else imp.push({ title: T("e.noImport"), body: [T("e.noImportBody")], refs: [] });
    push("import", imp);

    const X = K().tax;
    const tax = [
      { title: T("e.citVat"), body: [T("e.cit", { r: pct(X.cit, 0), s: L(X.citSmallReduction) }), T("e.vat", { s: L(X.vatNote) }), T("e.pkp")], refs: ["UU-2021-7", "PMK-2024-131", "PP-2026-20"] },
      { title: T("e.wht"), body: X.wht.map((w) => `${w[0]} | ${L(w[1])} | ${L(w[2])}`), refs: ["UU-2021-7"] },
      { title: T("e.tp"), body: [L(X.tp), T("e.tpBody")], refs: ["PMK-2023-172"] },
      { title: T("e.filing"), body: Ls(X.compliance), refs: [] },
    ];
    if (input.mode === "pma" && input.investment >= 100) tax.push({ title: T("e.incent"), body: Ls(X.incentives), refs: ["PMK-2020-130", "PMK-2024-81", "PMK-2024-136"], v: T("e.incentV") });
    if (S.excise) tax.push({ title: T("e.tobTax"), body: [L(K().excise.note), T("e.tobTaxBody")], refs: ["PMK-2024-96", "PMK-2022-63", "PMK-2025-11", "PMK-2026-26"] });
    push("tax", tax);

    const Lb = K().labor, lab = [];
    if (input.staff > 0) {
      const ump = Lb.ump.find((u) => u[0] === input.province) || Lb.ump[0];
      lab.push({ title: T("e.minWage", { r: ump[0], v: idr(ump[1]), y: ump[2] }), body: [T("e.umpSrc", { s: ump[3] }), L(Lb.minWage), L(Lb.umpNote), T("e.laborCost", { n: input.staff, v: idr(input.staff * ump[1] * 1.5 * 14.3, { short: true }) })], refs: ["UU-2026-27", "PP-2021-36", "PP-2025-49"], v: T("e.umpV") });
      lab.push({ title: T("e.contracts"), body: Ls([Lb.pkwt, Lb.pkwtt, Lb.hours, Lb.thr]), refs: ["UU-2026-27", "PP-2021-35", "PERMENAKER-2016-6"] });
      lab.push({ title: T("e.bpjs"), body: [T("e.bpjsTk", { j: K().bpjs.tk.jkk.map((j) => (j[1] * 100).toFixed(2) + "%").join("/"), c: idr(K().bpjs.tk.jpCap) }), T("e.bpjsKes", { c: idr(K().bpjs.kes.cap) }), L(K().bpjs.tk.jkp)], refs: [], v: T("e.jpV") });
      lab.push({ title: T("e.sever"), body: Ls(Lb.severance), refs: ["UU-2026-27", "PP-2021-35"] });
      lab.push({ title: T("e.oblig"), body: Ls(Lb.obligations), refs: ["UU-2026-27", "PERBKPM-2025-5"] });
    } else lab.push({ title: T("e.noStaff"), body: [T("e.noStaffBody")], refs: [] });
    push("labor", lab);

    const tk = [];
    if (input.expats > 0) {
      tk.push({ title: T("e.expats", { n: input.expats }), body: K().tka.steps.map((s) => T("e.expatStep", { a: L(s[0]), b: L(s[1]), w1: s[2][0], w2: s[2][1] })), refs: ["UU-2026-27", "PP-2021-34", "PERMENAKER-2021-8", "UU-2011-6"] });
      tk.push({ title: T("e.notes"), body: Ls(K().tka.notes), refs: ["KEPMENAKER-2019-349", "PERMENKUMHAM-2023-22"], v: T("e.tkaV") });
      tk.push({ title: T("e.fees"), body: [T("e.kitasFee", { a: idr(K().tka.cost.kitasWork[0], { short: true }), b: idr(K().tka.cost.kitasWork[1], { short: true }), d: K().tka.cost.dkptkaUsdPerYear }), T("e.expatTax")], refs: [] });
    } else tk.push({ title: T("e.noExpat"), body: [T("e.noExpatBody")], refs: ["UU-2011-6", "PP-2021-34"] });
    push("kitas", tk);

    const site = [];
    if (acts.includes("manufacture") || input.land === "buy") {
      site.push({ title: T("e.envLevel", { l: envLevel }), body: K().site.env.map((e) => `${e[0]}: ${L(e[1])} — ${L(e[2])}`), refs: ["PERMENLH-2026-16", "PP-2021-22", "PP-2025-28"] });
      site.push({ title: T("e.landBld"), body: Ls(K().site.land).concat(Ls(K().site.building)), refs: [] });
    } else site.push({ title: T("e.officeSite"), body: [T("e.officeBody1"), T("e.officeBody2")], refs: [] });
    push("site", site);

    const start = input.startDate ? new Date(input.startDate) : new Date();
    const base = K().timeline[input.mode] || K().timeline.pma;
    const phases = [];
    let cursor = 0;
    base.forEach(([name, lo, hi, crit], idx) => {
      const zh = name[0];
      if (zh.startsWith("NPPBKC") && !S.excise) return;
      if (zh.startsWith("外籍") && !input.expats) return;
      if (zh.startsWith("场地") && !(acts.includes("manufacture") || input.land === "buy")) return;
      if (zh.startsWith("产品认证") && !certIds.length) return;
      const dur = input.urgency === "fast" ? lo : Math.round((lo + hi) / 2);
      const s = crit ? cursor : Math.max(2, cursor - 2);
      phases.push({ name: L(name), start: s, end: s + dur, crit, lo, hi });
      if (crit) cursor = s + dur;
    });
    const total = Math.max(...phases.map((p) => p.end));
    const timeline = { start: dateISO(start), phases, totalWeeks: total, goLive: dateISO(addWeeks(start, total)) };

    const risks = K().risks.filter((r) => { try { return r.when(input, S); } catch (e) { return false; } }).map((r) => ({ ...r, zh: L(r.zh), detail: L(r.detail) }));
    const budget = CALC.setupBudget(input, certIds, envLevel);

    const checklist = [];
    const add = (g, t, m) => checklist.push({ group: T(g), text: t, meta: m || "" });
    if (input.mode === "pma") ["c.i1", "c.i2", "c.i3", "c.i4", "c.i5", "c.i6", "c.i7", "c.i8"].forEach((k) => add("c.inc", T(k)));
    if (input.mode === "rep") ["c.r1", "c.r2", "c.r3"].forEach((k) => add("c.rep", T(k)));
    if (input.mode === "distributor") K().entryModes.distributor.steps.forEach((t) => add("c.dist", L(t)));
    certIds.forEach((c) => add("c.prod", L(K().certs[c].zh), K().certs[c].weeks[1] ? `${K().certs[c].weeks[0]}–${K().certs[c].weeks[1]} ${T("week")}` : ""));
    if (acts.includes("import") || input.mode !== "pma") { add("c.imp", T("c.m1")); lartasIds.forEach((l) => K().lartas[l] && add("c.imp", L(K().lartas[l].zh))); add("c.imp", T("c.m2")); add("c.imp", T("c.m3")); }
    ["c.t1", "c.t2", "c.t3"].forEach((k) => add("c.tax", T(k)));
    if (input.staff > 0) ["c.l1", "c.l2", "c.l3", "c.l4", "c.l5"].forEach((k) => add("c.lab", T(k)));
    if (input.expats > 0) K().tka.steps.forEach((s) => add("c.exp", L(s[0])));
    if (acts.includes("manufacture")) [T("c.s1"), T("c.s2", { l: envLevel }), T("c.s3"), T("c.s4")].forEach((t) => add("c.site", t));
    if (S.excise) ["c.e1", "c.e2", "c.e3", "c.e4"].forEach((k) => add("c.exc", T(k)));
    risks.forEach((r) => add("c.risk", r.zh));

    return { input, sector: S, mode, sections, certIds, lartasIds, hs, envLevel, timeline, risks, budget, checklist, generated: new Date().toISOString() };
  }

  return { build, sectorOf, hsMatches };
})();
