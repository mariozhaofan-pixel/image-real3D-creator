# 母場景驗收、原版盲審與導演交接

**預設在本機完成整套場景交付。** 先看使用者確認的母圖與同機位、同狀態的 Blender 實渲，再查 360° 空間和復拍能力。使用者是否滿意、工程能否復用、原版有沒有簽發，分別記錄。只有採用 [COS Backplate Lab v1.1](https://github.com/1350480356-ops/cosplay-BLender-UE5-Skill) 獨立簽發模式時，才需要下文的原版簽發流程。

## 本地驗收與復拍

1. **鎖定比較對象。** 從文字起案時先用 ImageGen 做母圖，給使用者看過並確認後才依它補側面、背面或遮擋處。已有指定原圖就沿用。記下確認的是哪一張、哪一版和哪些要求。補圖與母圖衝突時先保住母圖可見的結構和地標，依相鄰視角、尺度與通行關係調整補設計。生成補圖不能當現場量測，也不能當 Blender 已實現的證據。
2. **回拍原機位。** 先對齊視高、朝向、焦距、移軸、畫幅與裁切，保持時刻、天氣、開關、光向和陳設一致。未知的參數寫「反求」或「估計」。從母版真正渲染這個方向。新構圖、夜版、雨版和反打另編鏡號，不能用它們代替原圖對照。
3. **看同位差異。** 按 [原圖配對](registration.md) 登記地標與同方向實渲，離線打開 `review.html`。A 固定為原圖，B 為經過配對的實渲，可拖曳、並排或單看。先查整體輪廓、消失線、出入口、遮擋、影子方向和光比，再以原寸看材質紋理和接觸。用分區與錨點定位 A1–D4 問題。不同裁幅回相機重拍，不伸縮圖片湊齊。另記獨立保留點誤差、疑遮擋與待查細節。
4. **驗證整圈。** 在同一份 `base/master.blend` 裡環視，讓相鄰視野有重疊，末鏡接回首鏡。再側移或沿走位穿過門口，轉身拍機後，檢查柱背、牆角、天花與地面接續、鏡面反射、通道及遠近遮擋。純原地轉頭看不出視差。逐一核對共用地標的數量、相對位置、朝向、磨痕與實際可見面。遮住、移出畫面和整件消失分開判斷。記清實拍過的機位、移動範圍與未驗死角。
5. **回工程修正。** 同方向整體偏移先查相機與裁幅，近遠層相對滑動查深度和尺度，接縫與懸空查幾何和承托，反光或明暗異常再查表面與光源。先局部試渲，再重拍原機位和受影響的鄰鏡、反打、影子與倒影。改幾何另存母版版本，同一版只換機位或光用新鏡號。保留返修前後兩張同機位實渲，勿改封存檔。

在本 Skill 根目錄，用 [建模與拍攝命令](studio.md) 的 `$P` 和實際鏡號。以下示範 A01 為原機位，B01 為同狀態反打，A02 為原機位換光或天氣。只執行本案已有規格的鏡頭。已拍的鏡頭直接核對，不重複寫入。

~~~powershell
python -B -X utf8 scripts/scene.py tiles $P "$P\A01.json"
python -B -X utf8 scripts/scene.py shoot $P "$P\A01.json" "$P\B01.json" "$P\A02.json"
python -B -X utf8 scripts/scene.py compare $P A01 B01 --out "$P\A01-B01.json"
python -B -X utf8 scripts/scene.py compare $P A01 A02 --lock-camera --out "$P\A01-A02.json"
python -B -X utf8 scripts/scene.py verify $P
~~~

- `tiles` 會逐格獨立曝光，`--cells B2,C3` 可只查問題區。完整 16 格另用新鏡號，保留舊試片。各格和跨格物件均查擺放與承托、造型與厚度、材質與光影、使用痕跡與保護面。接著看整幅及原寸，核對降噪、光暈、體積邊界、景深和接縫。頁上格線只定位，獨立曝光要打開相應檔案看。
- `compare` 重開母版和鏡頭工程，讀 `changed`、`additional_meshes` 和 `camera_equal`。網格相同仍要看材質、UV、實例、非網格、景深與實際影像。只換燈或天氣時另核畫幅像素及曝光是否按約定。`verify` 重讀指紋、刷新頁面，無法判斷還原度或滿意度。從交付位置重開母版和代表鏡頭，核貼圖、快取、燈具與復拍結果。
- 給使用者直接並列「已確認母圖」與「同機位同狀態 Blender 實渲」，附原圖、整圈檢查、母版與鏡頭工程入口，指出最影響觀感的實際偏差和補設計。先讓使用者判斷像不像、是否滿意、哪裡仍需調整。已確認母圖只代表設計選定。未對本次實渲表態就記「待使用者確認」，不從技術結果、獨立評語或沉默推定滿意。新意見和採用範圍按鏡號、版本另外記錄。

## 選用原版獨立簽發

原版的拍前分區、整幅和拍後原寸各有獨立審查。`scripts/lab.py` 對接 `doctor`、`audit`、`regions`、`check`、`render`。匿名送審、收件、評分與原版 HTML 用原倉庫腳本另行執行。原版未裝、獨立視覺審片或簽發端未就緒時，本地 `tiles`、`shoot`、目視比對、返修、母版交付與使用者驗收照常進行。只將原版狀態記為「未選用」或「待獨立核驗」，不得自簽、自填合格分或改動原版檢查。

### 1　準備本鏡專屬目錄

讀原版 `references/16-delivery.md`、`references/blind-review.md` 與 `references/19-regions.md`。先建原版待補頁，再留同機位早期全幅、灰模、左右平移實拍及結構近景。下例 `$K` 換成本輪新鏡號，`$P` 指同一場景版本。`$D` 為原版交付根，`$E` 留給拍攝證據，提前建立 `$E` 會與 `stage` 衝突。

~~~powershell
$Lab = $env:COS_LAB_HOME
if (-not $env:COS_LAB_HOME) { throw "請先設定 COS_LAB_HOME 指向原版工具目錄" }
$S = Join-Path $Lab 'scripts'
$K = 'A03'
$D = Join-Path $P "delivery\$K"
$E = Join-Path $P "evidence\$K"
$M = Join-Path $D '审片清单.json'
$Project = Get-Content -LiteralPath "$P\project.json" -Raw -Encoding UTF8 | ConvertFrom-Json
python -B -X utf8 scripts/lab.py doctor --lab $Lab
python -B -X utf8 "$S\review_page.py" init $D --name $Project.name --edition $Project.version --shot $K
~~~

`--lab` 指向核對過的原版，也可設 `COS_LAB_HOME`，以命令首行顯示的目錄為準。`PHOTO_BANK_OK 28` 只證明圖庫完整，`PUBLIC_TRUST_OK` 只證明讀到系統信任設定，`BLIND_PENDING` 先讀實際原因。`PAGE_INIT` 只代表頁面已建立。續作沿用原清單。原版圖像依賴見 `requirements.txt`，使用獨立 Python 3.11+。`tools/check.py` 用隔離的測試憑據與合成資料檢查八組流程，`--full` 再跑原寸和完整簽發測試，不能證明實際場景合格。

### 2　查工程，取得十六次獨立曝光

~~~powershell
python -B -X utf8 scripts/scene.py stage $P "$P\$K.json"
python -B -X utf8 scripts/lab.py audit $P $K --lab $Lab
~~~

檢查 `$E\audit.json` 的幀、米制、活動機位、100% 畫幅、物件、UV、材質、燈光及外部依賴。確保單視圖、無渲染邊界、無序列輸出。`lab.py` 優先用 `stages/<鏡號>/shot.blend`，沒有才找 `shots/<鏡號>/shot.blend`。若已有保存完整的鏡頭工程，可直接從 `audit` 開始。全程使用同一個實際檔案，不能換成 `master.blend`。

~~~powershell
python -B -X utf8 scripts/lab.py regions $P $K --lab $Lab
if ($LASTEXITCODE -ne 0) { throw '先查本鏡 regions 診斷' }
$Run = Get-Content -LiteralPath "$E\regions\gpu.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$T = Split-Path -LiteralPath (Join-Path "$E\regions" $Run.selected.output)
$Detail = Join-Path $T 'review.json'
~~~

`TILES_OK` 只代表採集成功。`selected.output` 指本次成功的 `tiles.json`，不能假設第一次嘗試就成功。查同層 `detail.html`、`subjects.json`、`review.json`，逐格讀 A–D 由上到下、1–4 由左到右的 16 位 PNG，核對核心區和相鄰餘邊。包圍盒只提示候選區，另看真實陰影、玻璃後方物件、遮擋與倒影。

- `zones`、`items` 和 `parts` 各行填 `wear_detail` 的 `location`、`cause`、`intensity`（`light`、`moderate` 或 `heavy`）、`protected` 和實際 `issues`。合併網格裡可辨認的子件逐件加唯一 `id` 和 `parent`。填 `inventory_note`、`limits`，查完才標 `parts_reviewed=true`。
- 物件保留所有候選格，補實際跨格關係。`inspection` 用 `camera`、`supplement` 或 `both`。太小、無直接命中、重要遮擋、`extra_required` 和拆出的子件都補獨立 PNG，`proof` 索引填子目錄相對路徑與真實小寫 SHA-256，行內列索引鍵。測量 JSON 只能輔助。`placement`、`geometry`、`surface`、`wear`、`note` 與 `reviewer` 留給回件。

### 3　匿名送審、收件與放行

以下三輪分開送件。`$Builder` 用監督方已登記的製作代號，`$Queue` 只作當地分批存放，每個包使用新目錄。`pack` 會在原表加入 `blind_ticket`，先填完事實與限制，之後保持表、圖與附件不變。

~~~powershell
$Builder = 'studio-build'  # 換成實際登記代號
$Queue = Join-Path $P "review-packets\$K"
python -B -X utf8 "$S\blind.py" pack detail $Detail "$Queue\detail" --builder $Builder
~~~

監督方分派未參與製作、無對話歷史且只可讀匿名包的視覺審片員。先排除畫面內的身分資訊，不附作者、引擎、工程路徑、舊評語或預期分數，不擅自外傳。審片員依包內 `START.md`（來自 `references/reviewer-brief.md`）讀原寸圖、`manifest.json` 與 `rubric.json`，在獨立目錄按 `observations.json` 原順序記錄位置、觀察、成因、嚴重度、修法及未解項，不報分。每輪從 `photo-bench/index.json` 選三張符合相應 `axes` 的不同實拍，分別對照 `light`、`surface`、`depth`。母圖只作設計參考。無相近基準就記缺證，不強配。

大量物件由獨立審片端用 `blind.py split`、`merge` 分批合併。監督方直接取得回件後執行 `submit`，此時仍是 `UNSIGNED`，再由獨立簽發端依原版規範簽署。製作端只收本批 `decision.json` 和 `decision.json.sig`。三輪每個包均依下例把原表和對應來件傳入，保留有效退件，失敗不手改原表。

~~~powershell
function Import-CosShotDecision([string]$Sheet, [string]$Reply) {
    python -B -X utf8 "$S\blind.py" apply $Sheet "$Reply\decision.json" "$Reply\decision.json.sig"
    $ApplyCode = $LASTEXITCODE
    python -B -X utf8 "$S\blind.py" inspect $Sheet
    if ($ApplyCode -ne 0 -or $LASTEXITCODE -ne 0) { throw '待核驗或需返修，請讀本批原因' }
}
Import-CosShotDecision $Detail "$P\receipts\$K\detail"
python -B -X utf8 scripts/lab.py check $P $K --lab $Lab
if ($LASTEXITCODE -ne 0) { throw '先看 detail.html 和 check.json' }
~~~

原版 `blind_rules.py` 按單圖證上限 9.5 計算，具備另一次拍攝的獨立旁證和有效理由才可到 10。需要時在送審前用表內 `witnesses` 登記獨立 PNG 的 `file / sha256 / subjects`，由審片者從 `cross` 選有效旁證，不能拿同圖裁片充數。`trace / local / obvious / critical` 各扣 0.2 / 0.6 / 1.2 / 3.0，同一位置同一成因不重扣。明顯破綻、關鍵錯誤、缺證或未解問題退回。每格、每件、子件的四項和後續每張圖的分項、未進位加權總分、各版本各原寸格均需達 9.0 或更高適用門檻，不以其他項目補足。事前對齊 `minimum`、`context.user_floor`、總清單 `target` 和簽發端要求。

只有 `DETAIL_OK` 才進原版拍攝。`DETAIL_PENDING` 查缺項、低分和未解問題。`DETAIL_ERROR` 查檔案、區域、工程、相機與幀。改動幾何、材質、燈光、相機、外部相依或效果，另立版本或鏡號，重拍完整 16 區並重新送審。只改顯影也要重做受影響的整幅和原寸審查。

### 4　原版拍攝與交付清單

~~~powershell
python -B -X utf8 scripts/lab.py render $P $K --lab $Lab --format png
if ($LASTEXITCODE -ne 0) { throw '先查正式拍攝日誌' }
$Final = Get-Content -LiteralPath "$E\final-png\gpu.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$Image = Join-Path "$E\final-png" $Final.selected.output
python -B -X utf8 "$S\print_density.py" check $Image
if ($LASTEXITCODE -ne 0) { throw '先核對影像與密度' }
$Shot = "$P\stages\$K\shot.blend"
if (-not (Test-Path -LiteralPath $Shot)) { $Shot = "$P\shots\$K\shot.blend" }
[System.IO.File]::Copy($Shot, "$D\shot.blend", $false)
foreach ($Folder in 'regions','final-png') {
    if (Test-Path -LiteralPath "$D\$Folder") { throw "保留既有目錄 $Folder" }
    Copy-Item -LiteralPath "$E\$Folder" -Destination "$D\$Folder" -Recurse -ErrorAction Stop
}
$Capture = Get-Content -LiteralPath "$T\tiles.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$Delivered = Join-Path "$D\final-png" $Final.selected.output
if ((Get-FileHash -LiteralPath "$D\shot.blend").Hash -ne $Capture.source_sha256 -or
    (Get-FileHash -LiteralPath $Delivered).Hash -ne $Final.selected.sha256) { throw '工程或成圖與取證來源不符' }
~~~

核對 `CYCLES_OK`、`gpu.json` 本幀 `selected` 的後端、`hardware_rt`、回退與原圖尺寸、位深、橫縱 300 PPI、印刷尺寸。要線性母版時同鏡另跑 `--format exr` 或 `--format multilayer`，原樣保留對應目錄、日誌和實際通道。先確認場景已啟用所需通道。`lab.py` 不會自動分出淨底、前景、選區或組裝 PSD。原版主圖與淨底報告須指向同一份核准工程、幀和局部記錄。若實際更動了佈景，獨立取證，不能沿用舊報告。僅交一張無前景空景、無獨立淨底用途時，按實際約定說明，不重複拷貝同一張圖充數。

按原版 `templates/delivery.json` 補 `$M`。檔案都放在 `$D` 內，使用正斜線相對路徑。總清單以 `$D` 為準，整幅表和雙引擎表各以自身目錄為準。保留原頁所需的完整相對結構，另核素材授權及日誌內私人路徑。

| 清單欄位 | 對應內容 |
|---|---|
| `files.project / detail` | `shot.blend` 與 `regions/` 下由 `$Run.selected.output` 找出的實際目錄內 `check.json`。可復用的 `base/master.blend` 另交。 |
| `files.final / gpu` | `final-png/` 加 `$Final.selected.output`、`final-png/gpu.json`。不得套用預覽或試渲報告。淨底分填 `clean / clean_gpu / clean_review`。 |
| `files.before / clay / left / right` | 真實同機位早期全幅、灰模、等尺寸左右平移實拍。`views` 填觀察和正值平移厘米。`before` 不拿 ImageGen 母圖代替。 |
| `files.guide / exr / psd / psd_info` | 說明、線性母版、分層檔及圖層回讀。`masks` 用同尺寸灰階 PNG。`details` 填主圖原寸裁片與左上含、右下不含的 `rect`。`structure` 放俯視或側面支承。 |
| `station / lights` | 相機讀回陣列和實測站位排，含中心腳點、身高和遮擋。燈具位置、形狀、測量高度、`probe` 與 `tap` 取自實測。 |
| `scope / excluded / ue` | 階段頁填 `stage`，原版正式場景用 `scene`。只排除明確不需要或客觀不適用的項目，逐項寫原因。僅 Blender 設 `ue.requested=false`。選用 UE5 依 `references/11-field-validation.md` 實拍雙工程，保留關卡、序列、設備、完成日誌與獨立圖證。 |

### 5　逐張整幅與原寸審查

依 `references/06-review.md`，在 `$D\review\final` 複製原版 `templates/review.json`、`templates/assets.csv` 並填寫。`files.review` 綁定 `review/final/review.json`。獨立淨底和 UE5 分別另建 `clean`、`ue` 表，不共用分數。

- `camera_lock` 記相機、尺寸、焦距、曝光、幀。`iteration` 記上輪問題、實改項與複查圖。`render_sha256` 填本次交付 PNG 位元組的 SHA-256 小寫值。資產表逐件有唯一 ID、來源、尺度、結構、材質、年代、支承、變體與 `proof`，查實後才標 `pass`。
- `views` 需六份不同圖證。匿名包傳 `whole / hero / ground / background` 四張不同 PNG。`before / after` 為同位置同尺寸、不同階段的局部，留在本機核驗。可用 `target_image` 另附表目錄或子目錄內的脫敏母圖 PNG。逐一查任務、無人空景、資產、物理接觸、可重開、原寸、接景與授權八個硬條件。確認才設相應 `gates` 為真。
- 整幅八項依次為鏡頭 15%、構圖 10%、建造 15%、材質 20%、接觸 12%、照明 15%、空氣感 5%、輸出 8%。由驗簽回件產生成績。

~~~powershell
$Role = 'final'
$Sheet = "$D\review\$Role\review.json"
python -B -X utf8 "$S\blind.py" pack frame $Sheet "$Queue\$Role" --root $D --role $Role --builder $Builder
# 等本批獨立回件抵達
Import-CosShotDecision $Sheet "$P\receipts\$K\$Role"
python -B -X utf8 "$S\review.py" $Sheet --sheet-only
~~~

各角色單表通過後，依 `references/20-final-zoom.md` 讀回正式原圖。`zoom.before` 僅填同尺寸同位早期全幅。`zoom` 從成圖無損分割 A1–D4，與拍前 16 次獨立曝光分開保存。

~~~powershell
$Ready = python -B -X utf8 "$S\review_page.py" zoom $M
if ($LASTEXITCODE -ne 0) { throw '請核對來源、畫幅與分區記錄' }
$Zoom = ($Ready | Where-Object { $_ -like 'ZOOM_READY *' }) -replace '^ZOOM_READY ', ''
if (-not $Zoom) { throw '找不到本次精修複核表' }
~~~

在 `$Zoom` 指向的 `精修复核.json` 填 `limits`、每格 `action` 與 `issues`。逐一看最終像素、接縫、焦外、降噪抹紋、色帶、體積、反射、淨底新露出的區域。保留每份原件和來源座標，不改裁片。各角色逐格獨立判讀。

~~~powershell
python -B -X utf8 "$S\blind.py" pack zoom $Zoom "$Queue\zoom" --builder $Builder
# 等本批獨立回件抵達
Import-CosShotDecision $Zoom "$P\receipts\$K\zoom"
python -B -X utf8 "$S\review_page.py" build $M
if ($LASTEXITCODE -ne 0) { throw '先看原版頁面的具體待補項' }
python -B -X utf8 "$S\review_page.py" check $M
~~~

`build` 和唯讀 `check` 都返回 0 且顯示 `PAGE_OK` 才報原版相應範圍通過。2 表示階段、缺證、未過或過期，1 查輸入或執行錯誤。從最終目錄離線開啟 `<專案名>_审片.html`，桌面與窄屏查成片、淨底、前後對照、灰模、站位、視差、選區七個入口，試拖曳、燈距、16 格原寸與 2 倍、4 倍放大、原檔和附件。移交後再核驗。交付先給審片頁，列成圖、工程、適用方向、改動、兩次分區最低分、各張整幅結果與限制。另給本地跨鏡 `review.html` 和母版。

## 原版工具完整對照

下表列原版 `scripts/` 的 41 個 Python 檔。**直連** 表示本 Skill 的 `lab.py` 會實際呼叫。**內部** 表示由原版入口載入或執行，勿另起進程裸跑。**另行** 表示依任務直接使用原版工具，未由 `lab.py` 代跑。原版完整參數見 `references/08-tools.md`，本地工序見 [精建與量測](precision.md)、[渲染與分層](rendering.md)。

| 工作 | 原版腳本 | 誰執行、查什麼 |
|---|---|---|
| 安裝與匿名審查 | `blind.py`、`blind_rules.py` | 直連僅 `doctor`。另行用 `bank` 查實拍，`pack / apply / inspect` 送收件，獨立端處理分批與簽發。規則模組內部計算。 |
| 工程盤點 | `audit_scene.py` | 直連 `audit`。Blender 讀出鏡頭、網格、材質、圖片、燈與相依檔。 |
| 拍攝和設備 | `gpu_render.py`、`cycles_worker.py`、`blender_print.py`、`print_density.py` | 直連 `regions / render`。後三者供原版內部拍攝、寫密度及回讀。指定裝置、任務、餘邊或印刷 `check / export` 另行執行。 |
| 拍前分區 | `detail_capture.py`、`detail_gate.py`、`detail_ui.py` | 中間的 `check` 直連，其餘為內部曝光、台帳與 HTML。要比較舊分區另用 `detail_gate.py check … --before …`，須同機位、幀、尺寸與餘邊，保留舊頁連結所需資料。 |
| 整幅與交付 | `review.py`、`review_page.py`、`final_zoom.py` | 前兩者另行核分、建頁與核對。原寸模組由 `review_page.py zoom / build / check` 內部呼叫。 |
| 素材與取景 | `asset_index.py`、`shot_plan.py`、`shot_read.py`、`focus_scale.py` | 另行索引指定資料夾及 ZIP，規劃焦距與紋理尺寸，讀實際構圖、估算離焦。 |
| 相機與站位 | `camera_blender.py`、`pose_grid.py`、`footprint_check.py`、`cast_check.py`、`lamp_marks.py` | 另行讀相機與地標、量腳點與頭頂、篩站位，核遮光及棚燈換算。 |
| 光線與曝光 | `photo_rig.py`、`probe_series.py`、`light_delta.py`、`meter_report.py`、`lens_meter.py` | 另行從 `gpu_render.py render --task ball / light` 啟動前兩個輔助程式，再讀單燈三次曝光、灰球、灰卡和曝光差。 |
| 影像比對 | `mask_marks.py`、`local_match.py`、`repeat_read.py`、`rail_depth.py` | 另行量遮罩輪廓、等大局部特徵、同尺寸同位深的復拍差值、對稱平移視差。不得換算成使用者滿意度。 |
| 線性與顯影 | `radiance_check.py`、`display_verify.py` | 另行核發光階梯、線性 EXR 與 PNG 的 OCIO 顯影。 |
| 選區與分層 | `render_coverage.py`、`pass_masks.py`、`join_masks.py`、`plate_psd.py` | 另行以 `gpu_render.py render --task coverage` 啟動首項，再查 Cryptomatte、匯出選區、條件相符才合併通道及製作 PSD。 |
| 跨引擎 | `camera_ue.py`、`recast_mesh.py`、`render_mrq_job.py`、`verify_dual.py` | 另行讀 UE 相機、查兩側表面命中、在 UE 獨立進程拍 MRQ、核關卡與日誌、地標投影和兩張獨立成圖。 |

原版 `templates/` 共 13 份。`brief.json / one-photo.json` 用於焦距規劃，`mask-marks.json` 用於輪廓保留點，`layers.json` 用於分層。`paired-blender.json / paired-ue.json` 讀兩套相機，`surface-src.json / surface-target.json` 查實體對應，`paired-job.json / paired-check.json` 設隊列及核驗。`assets.csv / review.json / delivery.json` 分別供資產台帳、整幅表與總清單，拍前分區表及拍後原寸表由各命令另建。

原版 `assets/detail.html` 與 `assets/review.html` 是模板，開啟專案內生成的頁面。`assets/photo-bench/gallery.html` 可離線查 12 張單幅及 16 張實拍全景取景，`index.json` 保存來源、適用軸和指紋。`tests/` 是回歸樣本，`tools/bundle.py` 與 `tools/release-files.txt` 負責原版發佈封裝，均不代替專案驗收。需回報問題時參考 `.github/ISSUE_TEMPLATE/bug_report.md`，僅整理版本、最小重現、去識別錯誤與相關讀數，不附私人原圖、工程、完整日誌或憑據。

## Mario Director

- 已有導演專案時，在使用中的 `mario-director` 目錄執行 `python -B tools/studio.py project status <專案> --type scene` 和 `python -B tools/studio.py project where <專案> --type scene`。先沿用工作區映射，再考慮預設 `资产图/场景/`。獨立場景任務無需開整片工單。舊版對照 `capabilities/asset-preproduction/ASSET_PREPRODUCTION.md` 的「场景资产」。
- 新版銜接 `stages/assets.md` 的「场景图与反打」「登记、复用与交付」和 `stages/references.md` 的「场景图朝向」。穩定空景排除演員、臨時特效、劇情物件和相應影子倒影。若有走位，另測地面高差、頭頂空間和遮擋，標尺不留在成圖。
- 一機位一張，`场景_主體_狀態_方向_v版本.png`。以鏡號關聯母版指紋、相機矩陣、狀態、父鏡、用途、證據、補設計及未驗處。整圈驗證圖留在場景專案，導演單段只綁主朝向的一張。劇情未變沿用同一狀態，物件和地標按新視點重算，切反打後原地標可以出框。
- 同方向重拍另編鏡號，輸出同名時分鏡頭資料夾保存。拷入導演資產庫時升版，不覆蓋既有圖。母圖改版後重新核對相關方向。已渲染、單向目視可用、同狀態成對可用、原版簽發及使用者驗收各自記錄。`python -B tools/studio.py assets --strict --platform generic --json <檔案>` 查靜圖解碼。備齊後停在場景交付。
