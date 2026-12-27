# Cycles 精修、復拍與分層

本地渲染先看第一節。硬體光追核實、原版簽發、顯影、選區、印刷及 UE5 按需查閱。建模與鏡頭命令見 [工作室](studio.md)，驗收與交接見 [交付](delivery.md)。

## 超高精度與修改後重渲

母圖確定後，按 [精建與環拍復驗](precision.md) 量地標、查視差，從同一母版做多站 360° 環視、平移、穿門和反打。灰模只供定位，補視角生成圖只供設計。按最近鏡頭補足實體厚度、接縫與倒角，用真實尺度材質檢查紋理、粗糙度及反射。從斜光近景與側移畫面核對承托接觸、遮擋、投影與間接光。可見破綻回工程修正。

**原寸對照與主圖分開拍。** `base/plan.json` 保留母圖尺寸。原寸鏡用 `production` 做 [同機位配對](registration.md) 與診斷。主圖按指定尺寸拍攝。未指定時保留原比例，預設長邊至少 5000 px，原圖已達標就保留原尺寸。用最簡整數寬高比取足以達標的整倍數，將 `size` 明寫入主圖鏡單。相同尺寸可共用一次精渲。不同尺寸鎖定同一相機、裁幅、陳設、燈光、天氣與曝光，用 Cycles 以 100% 原生重渲。禁止縮放成圖、拉伸配對或用 AI 放大代交。

以 1672×941 的母圖 `ref-1` 為例，已建 `source` 相機及原生布光。以下原寸鏡存為專案下的 `A01.json`，按實際母圖填寫狀態及 [地標](registration.md)。主圖改動檔 `main.json` 寫入 `{"id":"A08","size":[5016,2823],"passes":true}`。若母圖恰為 16∶9 且指定 8K，可用 7680×4320。指定新比例則另建取景，保留原寸對照。

```json
{
  "id":"A01", "camera":"source", "state":"日景", "view":"原機位",
  "look":{"lighting":"native","weather":"clear"},
  "quality":"production", "size":[1672,941], "samples":512,
  "threshold":0.005, "seed":0, "denoise":true, "save_blend":true
}
```

從 Skill 目錄執行，`$P` 指向專案目錄。每鏡用同一份鏡單分區實拍、檢查後再拍全幅。任一步未通過就先排查。

```powershell
python -B -X utf8 scripts/scene.py tiles $P "$P\A01.json"
python -B -X utf8 scripts/scene.py shoot $P "$P\A01.json"
python -B -X utf8 scripts/scene.py match $P A01 ref-1 "$P\marks.json"
python -B -X utf8 scripts/scene.py diagnose $P A01
python -B -X utf8 scripts/scene.py derive $P A01 "$P\main.json" --out "$P\A08.json"
python -B -X utf8 scripts/scene.py tiles $P "$P\A08.json"
python -B -X utf8 scripts/scene.py shoot $P "$P\A08.json"
python -B -X utf8 scripts/scene.py compare $P A01 A08 --lock-camera
python -B -X utf8 scripts/scene.py verify $P
```

產生對外精渲對照頁前，先重開核對兩鏡。命令中的 A01 是母圖原寸鏡，A08 是高解析主圖。若同一張原寸鏡已達標，可填 A01 A01。其後按需追加已檢查過的側拍、近景等鏡號。指定較小或更大的交付長邊時用 --min-edge 指定實際像素。

```powershell
python -B -X utf8 scripts/deliver.py $P A01 A08
```

交付入口為 `delivery.html`，另有 `delivery.json` 記錄所選鏡號和檔案雜湊。首屏左側固定為已確認的母圖，右側為同取景的高解析實渲。原寸地標、像素診斷仍放在原寸鏡。這一步只選片和生成頁面，不處理影像。它會拒絕試拍、退回鏡、原寸配對缺失、主圖不同相機或燈光、缺少兩份 16 區曝光等情況。完整工作頁 `review.html` 保留供內部返修。重拍、改動審片結論或更新環視後要重新產生交付頁。

回讀 `shots/鏡號/` 的規格、實際 PNG 尺寸和 `checks/鏡號/` 的 A1–D4 獨立曝光。格線、診斷熱圖和全幅裁片均不能替代 `tiles`。請未參與建模的審片者對原圖看整幅，再按 1∶1 查兩鏡細節。記錄差距、未核項和返修結果。`verify` 只查檔案完整性。對外審片只列本次選定的 `production` 實渲與對應原圖。一般試鏡與退件另存，低解析環視經 `orbit-index.json` 核對後只作空間核查。

- **本地 Cycles**　`proof` 試鏡預設 32 樣本、閾值 0.03。`production` 預設 512 樣本、閾值 0.005，要求取樣上限至少 256、閾值至多 0.01，總反彈上限至少 12、透明反彈至少 16。`derive` 切換品質時會重設尺寸、樣本和閾值，要保留指定值就寫入改動檔。頂層 `seed` 控制光線採樣，`look.seed` 控制天氣。以 100% 畫幅獨立拍攝 A1–D4，再看全幅與原寸細節。
- **同次曝光**　`scene.py shoot` 全幅輸出 RGB 16 位 PNG。開啟 `passes` 會從同次渲染結果另存 32 位浮點 ZIP 多層 `passes.exr`，含深度、法線、漫反射色、光澤色、物件與材質 Cryptomatte（深度 6）。查 `result.json` 的 `multilayer`、檔案雜湊和實際通道。8K 每個全幅浮點通道展開約 127 MiB，多層讀寫前留足記憶體與磁碟。`stage` 只存工程，分區不出這份 EXR。
- **用畫面決定何時足夠**　挑暗部間接光、亮金屬邊、玻璃後的細線、葉縫和霧中光束，在相同機位、光位和曝光下逐項測試。對比取樣加倍前後及降噪開關。斑點隨種子移動就調取樣，細紋被抹平就查降噪與材質。玻璃變黑查厚度、法線、透射次數，葉片查透明反彈，霧分層查體積步長，輪廓破綻回到幾何。勿以面數、PPI、顯卡名稱或放大像素代替驗收。
- **每次改動留新結果**　換光、天氣、取景或單鏡調整用新鏡號。永久改動另建母版版本，套回舊鏡規格。先補拍受影響區、鄰格、陰影與倒影，再重拍完整分區及全幅，回看母圖、上版同位圖和新圖。重查涉及的反打與環繞鏡。只改光或天氣用 `scene.py compare` 加 `--lock-camera` 核對同版機位與網格。保留舊版和變更說明，檢查成圖後再更新採用版本。

用已安裝 OpenEXR 的 Python 先讀標頭，確認名稱後再解碼要用的像素與選區。

```powershell
python -B -X utf8 -c "import OpenEXR,sys; f=OpenEXR.File(sys.argv[1],separate_channels=True,header_only=True); [print(p.name(),[c.name for c in p.header['channels']]) for p in f.parts]" "$P\shots\A08\passes.exr"
```

## 硬體、分區與正式輸出

本地 `scene.py` 用 `--device auto|gpu|cpu`。自動模式遇到可辨認的 GPU 故障可用同畫幅和取樣重試 CPU。要證明某次曝光有硬體光追，使用下述原版記錄。

**環境**　`scene.py`、`lab.py` 從本 Skill 執行。其餘腳本見 `lab.py doctor` 列出的 COS Backplate Lab v1.1 目錄，可用 `--lab` 或 `COS_LAB_HOME` 指定。命令省略 `python -B -X utf8 scripts/` 前綴，每輪用新輸出名。原版推薦 Blender 5.3、獨立 Python 3.12（最低 3.11），勿用 `-O`。按需在專案獨立環境使用原版 `requirements.txt`，勿混裝進編輯器。圖像測量主要用 NumPy、OpenCV、OpenEXR，選區另需 Pillow，顯影驗證另需 PyOpenColorIO，PSD 組裝另需 psd-tools。

| 入口 | 執行方式與證據 |
|---|---|
| 連接已封存的鏡頭 | 從本 Skill 執行 `python -B -X utf8 scripts/lab.py regions $P A08`。依 [交付](delivery.md) 辦理逐區逐件獨立複核。簽發後執行 `lab.py check $P A08`，取得 `DETAIL_OK` 再用 `lab.py render $P A08 --format multilayer`。可各用新輸出目錄另拍 `png`、`exr`。 |
| 指定硬體或輔助任務 | 直接執行原版 `gpu_render.py probe 新目錄` 或 `gpu_render.py render 新目錄 --scene 鏡頭.blend --frame 1 --task tiles --mode auto`。後者已含探針。用 `--blender` 或 `BLENDER_BIN` 指向執行檔，`--cache` 或 `COS_BLENDER_CACHE` 指向技能外快取。輸出目錄必須位於技能外且尚未建立。與包裝命令擇一。 |
| 分區與全幅 | 工程為單視圖、全片門、100%，關閉渲染邊界和序列輸出。原版 `tiles` 預設取工程上限與 160 的較小值，可用 `--samples` 提高，`--padding` 設邊緣餘量。`still` 缺 `--detail` 會改拍分區，`TILES_OK`／`DETAIL_PENDING` 只代表採集。通過後才用同一工程、幀及 `--task still --detail 分區目錄 --format png`。改工程、依賴、相機或幀要重新取證。缺簽發時繼續本地精修與重拍，註明原版待核。 |
| 排程與回退 | `cycles_worker.py` 隔離試渲，每次用一張卡。`auto` 先試 OptiX、HIP RT、oneAPI RT 或 MetalRT，再試 CUDA 或關閉加速的其他 GPU，最後 CPU。`rt` 只收日誌確證的硬體光追，`gpu` 限普通 GPU，`cpu` 限 CPU。指定 `--backend` 或 `--device` 會取消 CPU 回退。正數 `--min-free-mib` 排除顯存未知者。記憶體不足跳過該卡，正式超時、場景或輸出異常先排錯。保留失敗記錄與原畫質。 |
| 進階設定 | 探針每程序預設 180 秒，正式任務不限時，分別用 `--probe-timeout`、`--render-timeout`。正式預設沿用工程取樣與尺寸，僅試樣用 `--percent` 降比例。工作程序會靜音合成器檔案輸出節點。路徑引導限 CPU，原版靜幀的 OSL 限 CPU 或 OptiX。 |
| 回讀 | 整幅核對退出碼 0、`CYCLES_OK` 和該次 `gpu.json`。依報告目錄加 `selected.output` 找檔，查 SHA-256、尺寸、實際 `Path tracing on`、`hardware_rt`、後端、`fallback` 及降噪器。空值代表未證實。探針和降噪裝置都不能證明正式曝光。成片與淨底分別連結 `files.gpu`、`files.clean_gpu`。 |

## 畫質有疑問時分開查光線、底片和顯影

測光詳見 [單燈和接景](precision.md)。原版輔助任務需已存為 Cycles。將 `--task ball`、`--task light` 或 `--task coverage` 放在 `gpu_render.py render 新目錄 --scene 鏡頭.blend` 後面，具體參數含幀號、取樣放在 `--` 之後。切換裝置後重拍整組對照。

| 排查項 | 操作 |
|---|---|
| 哪盞燈真的有用 | `--task ball -- --foot X Y Z --target diffuse` 在米制腳點放灰球及四卡，換 `metal` 同位另拍，`pair` 僅供目視。`--task light -- --lamp 燈物件名 --foot X Y Z` 取得開燈、關燈、換種子重開三張線性 EXR。以 `series.json` 所在目錄交 `light_delta.py 目錄 effect.json`，查六點、四卡、重拍波動與 EV。 |
| 曝光與色偏 | `meter_report.py station.json base.exr --out a.json` 讀漫反射球與四卡，`lens_meter.py` 比較兩份同光同位報告，先看中性響應再用 18% 灰卡推 EV。只適用線性 Rec.709 讀數。衍射估算和單燈差值均不能校準鏡頭。 |
| 亮部是否已截斷 | `radiance_check.py chart.json chart.exr report.json --bias-ev 0`。單部件全幅線性測試片，至少四個不同正值中性發光級別，另測彩色塊。填實際有符號曝光偏移，查還原值、跨度與 `flat_pairs`。 |
| 顯影是否一致 | `display_verify.py beauty.exr plain.png report.json --config config.ocio --source Composite.Combined --view AgX --display sRGB --exposure 0 --tolerance16 2`。示例值換成實際部件、配置、視圖、曝光、容差及可選 `--look`。要求同源全幅 32 位浮點 RGB 和同尺寸不透明 RGB16 PNG，不含額外調色、縮放或顆粒。查最大誤差、分位數及超限通道。 |
| 噪聲是否穩定 | `repeat_read.py a.png b.png --out difference.json`，可增 `--box 左 上 右 下`，不含右下界。用同位深、同尺寸、同顯影 RGB 8/16 位 PNG 比獨立種子，差值按 0–255 顯示。不能據此判定母圖還原度。 |

## 需要接景、分層或印刷時

1. **底片**　同機位另拍含全部效果的成片、去除可動遮擋物的淨底，以及按人物前後景單拍的透明前景。保留濕痕、地面沉積和真實遮擋。人位變動重新分層。透明前景需專用工程副本，本地 RGB 出圖不提供 Alpha。勿把兩張有散焦、間接光與降噪差異的圖相減求透明度。
2. **選區**　原版 `exr` 為單層，`multilayer` 為多層，均採 32 位浮點 ZIP。先查真實部件、通道和 ID 深度。`pass_masks.py beauty.exr --list ids.json --check weights.json` 核對清單、未知 ID、負權重與總和。用實際組名寫 `{"門框":{"group":"ViewLayer.CryptoObject","pattern":"^DoorFrame$"}}`，再用 `--recipe pick.json --dest masks` 匯出灰階 16 位 PNG，查非零面積與邊緣。
3. **霧中選區**　必要時同機位另拍 `--task coverage -- --samples 256 --bounces 32`。只適用已開物件與材質 ID、單一視圖層、無運動模糊或材質覆蓋的自包含全幅工程。支援不透明網格及直連單一 Principled Alpha，可用 `--volume-object` 指定純體積網格。集合實例、幾何節點、真位移、複雜著色組、混合體積及折射需另處理。表面權重無法描述鏡中或折射後的外觀。
4. **合併**　`join_masks.py beauty.exr coverage.exr working.exr merge.json` 只換 ID 通道。需相同幀、鏡頭、窗口、相容的多部件 32 位浮點、ZIP 主底片、`Composite.Combined` 及至少四個 Crypto 部件，不支援 CryptoAsset。核對覆蓋量與所有通道回讀雜湊。關閉合成的工程可能只有 `ViewLayer.Combined`，此時分交原片及選區，或在新版本事前設直通合成並重拍，勿改名冒充。
5. **PSD**　在線性階段只對已預乘且 Alpha 可靠非零的像素解除預乘一次，零覆蓋清除雜色，顯影後驗深淺兩種底。依 `templates/layers.json` 由底向上放同尺寸 sRGB 16 位 PNG，底層為可見 RGB，其餘 RGB、直通 RGBA 或空層。可為上層全幅 RGB 加 `black_mask`，隱藏的整幅參照放 `reference_layer`。`plate_psd.py layers.json edit.psd` 可用 `--icc` 指定 sRGB 描述檔。每邊至多 30000 像素，估算須小於 20 億位元組，超限分檔。檢查同名 JSON 的通道、蒙版與合併預覽。光學合成保留在線性 EXR。
6. **密度**　原版正式 PNG、透明層、選區與標準 PSD 核對橫縱 300 PPI。`blender_print.py` 經臨時全浮點 EXR 編碼 PNG，預留快取。外部或本地檔用 `print_density.py check final.png edit.psd`，不符用 `print_density.py export 原檔 同格式新檔`，回讀後才登記雜湊與全圖 16 格。PNG 每米 11811 像素，印刷公分為像素 × 2.54 ÷ 300。不重採樣，不覆寫 EXR 或封存檔。

## 指定 UE5 才做同機位復拍

先建立真實關卡、幾何、材質、燈光、CineCameraActor、Level Sequence 與已存檔的單幀經典 MRQ 任務。配套腳本負責讀取、核對與拍攝，不會把 Blender 工程自動轉成 UE 專案。依原版 `references/08-tools.md` 的「UE 独立进程」逐次啟動獨立編輯器，所有示例值換成本案資料。

1. **同機位**　`paired-blender.json`、`paired-ue.json` 配合 `camera_blender.py`、`camera_ue.py`。Blender 座標乘單位倍率後交換 X/Y，UE 公分乘 0.01。用至少三個不共線的畫內地標核對兩側投影，查最大誤差和 RMS。方像素、全幅、水平有效片門，複查實際切鏡軌、裁幅、位移、對焦及序列覆寫。
2. **同表面**　用 `surface-src.json`、`surface-target.json` 和兩端的 `recast_mesh.py`。需要 Geometry Script，橫向適配、寬不小於高、零移軸。指定 2–2048 個像素中心及網格，分別查同射線命中、UE 獨立射線命中的毫米差與重投影像素差。僅測指定靜態網格 LOD0，另看遮擋、Nanite、實例、折射和渲染時位移。
3. **同鏡實拍**　`paired-job.json` 填已簽發的 Blender 工程、幀、分區、地圖、序列、唯一任務名、未用過的 take、畫幅及採樣下限。`render_mrq_job.py` 要求 Python、MRQ、空閒且空的編輯器佇列、已儲存 EXR 輸出和明確時空取樣。用真實 RHI 與本次獨有的絕對 `-abslog`，`-NullRHI` 只供檢查。`Auto` 依當次 D3D12/Vulkan、SM6、光追、著色器與控制變數選 PathTracer，條件不足選 Deferred，僅在副本切換。可給 `deferred_job` 或鎖定已配置的通道。執行中失敗需查錯，用新 take 重拍。
4. **交叉驗證**　核對 `PAIR DEVICE/START/PASS/SAMPLES/OUTPUT` 各行、`Finished processing Camera Cut`、`PAIR QUEUE END True`，讀 `Saved/MovieRenders/COSStills/<take>/ue_device.json` 與落盤 EXR。依 `paired-check.json` 填雙工程、地圖、序列、兩張 300 PPI PNG、UE EXR、日誌、相機與地標。執行 `verify_dual.py paired-check.json --out pair.json --reviews blender-review.json ue-review.json`。省略 `--reviews` 只做檔案、日誌及投影核對。兩端分別實看光影、體積、材質與深度。Deferred 仍可能有即時光追。

**原版環境複查**　`tools/check.py` 跑離線協定測試，`--full` 加載 NumPy、OpenCV、OpenEXR、PyOpenColorIO、Pillow、psd-tools 並增加圖像測試。`tests/devices.py` 模擬裝置與 UE 路徑，`tests/print_output.py` 用測試檔檢驗密度與佇列回呼。通過離線測試仍須以本次真實渲染及日誌判斷。進一步查原版 `05-render.md`、`11-field-validation.md`、`13-linear.md`、`17-gpu.md`、`21-print.md`。
