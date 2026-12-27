# 高寫實母版的建造、量測與返工

依工序查閱。括號內是 COS Backplate Lab v1.1 的 references 檔名。原版從單鏡合成空景出發，工具能讀工程、測投影、驗受光與視差。把這些檢查套到同一座三維佈景的各側，每次轉身都要能重新取景、接光與走戲。建模與材質仍由製作者在 Blender 完成。渲染設定、線性底片及分層另見 [Cycles 精修與復拍](rendering.md)。

## 先定母圖與轉身後的空間（07-art-direction、01-camera）

1. **確定唯一基準。** 已有使用者確認採用的母圖就保留原件。待設計的場景先用 ImageGen 做空景母圖，讓使用者確認後才開始重建。將採用圖、版本、原始像素、視向與不可改動的細節一同保存。改版另留檔。暫時的人、影子、倒影圈作遮擋，不把遮住的輪廓建成牆。
2. **畫出能閉合的平面。** 選柱腳或門檻角作原點，登記朝向、地坪、門窗開到哪裡、每面牆的左右鄰接、下層與頂棚。為近景遮擋、中景動作、遠景出口各標一組不動地標。把鏡頭退到門外、移到牆旁、轉向原機後，列出新露出的面以及會進入玻璃或水面的物件。
3. **補角度只補缺口。** 先用現有實拍、尺寸與圖紙。缺視角時用已確認母圖作 ImageGen 參考，每次指定相機站在哪裡、面朝哪裡、原物從哪側出框、與鄰圖共見哪些地標，先斜側再反打，必要時補仰視或背面特寫。逐圖核對門窗數、柱距、尺度、光向與左右關係。若多了一扇門或樹換邊，退回重做該補圖。生成補圖屬設計依據，不能當作多視圖實測或獨立驗證。每件物體只設一個世界位置。
4. **鎖原機位。** 在原畫幅、左上原點、右下為正的像素座標量兩組正交水平長邊，每組宜有三條以上，避開斜屋面、陰影與倒影。保留近、遠至少各一個未參與調鏡的實體點。先核裁切、主點與橫滾，再核俯仰、焦距、機高與進深。用一段已知實長定標，無實測則記試值。按 [單圖取點](tracing.md) 或 [地標校準](calibration.md) 解算。有移軸、魚眼或混合透視時先確認投影模型，畫面局部矛盾要記錄。

## 每件都按最近可拍距離精建（02-assets、03-shape、14-shot-details）

先選最容易露底的兩個方向，例如沿門邊貼近拍和廊下向上拍。依 [建模入口](studio.md) 寫專案建模腳本或整理可編輯工程。灰模只用於量尺與測遮擋。交付時去掉低模替身、正面空殼、紙片樹、相機投影遮洞與烘死視角的倒影。環拍時原本的遠景可能就在腳邊。

| 構件 | 在 Blender 裡完成 | 換角度怎樣驗 |
|---|---|---|
| 牆、檻、門窗、屋面 | 依實際截面放樣，分內外皮、窗井、框槽、開啟縫與過梁。鉸鏈樞軸對齊，螺釘入基材，簷下有椽頭和瓦背。以真半徑倒角，按最近鏡頭細分至曲線無折線 | 從洞口內外拍，掠視檢查見光縫、接合、開門掃掠範圍及上下層是否連通 |
| 鋪石、壓條、台階 | 共邊分石，深縫留基層。裝飾條沿三維曲線掃出側壁、嵌腳和端頭。急彎與跨縫加密橫截面 | 每截面左、中、右向基層求交。沿承托法線記底面減承托面的有向距離，正為離面、負為嵌入，漏射列未知。按工法檢查連續懸空與過深穿入 |
| 雕花、燈具、玻璃 | 先做支架和安裝口，再做有孔壁的透雕、背板、燈座、光源與罩壁。玻璃內外介面法線一致，液體有液面與邊界 | 關發光看體量，從背面查透空和支承。移動反射物，驗倒影、透射、折射與接縫 |
| 山林、水岸、織物 | 地形連到稜線背側和河床。根部入土，枝條分叉，近葉含折脊與透光。布料先定掛點、重力、壓褶、縫邊與厚度 | 逆光看枝葉負形，低機位看根腳、水線與布底。保留能投影、參與間接光或被反射的視錐外物件 |

優先查工程和授權本機庫。掃描或授權三維生成件僅作初形。保留原件，在副本調上軸、單位、中心和接口，拆去黏連、浮片、重面及封死的孔，重拓撲、展 UV、重烘焙並清掉捕獲時的光斑。實例可共用精雕網格，逐一改落地、朝向、端部和局部差異。填原版 templates/assets.csv 的來源與權限、尺度、外形、結構、表面、年代、承托、變體、證據。每件留無材質斜光和最終表面原寸圖。

## 表面要經得起換光（04-surfaces、18-wear）

- **先量再貼。** 取全路線最放大的 UV 島，分別算兩軸所需像素，取上整的「投影像素 × 取樣倍率 ÷ 覆蓋的紋理週期」。例如投影 960 px、使用 0.375 週期、倍率 1.25，該軸需 3200 px，可試 4096。用尺量木紋、磚縫和纖維。原件模糊就換來源或重製細節。
- **分清形體與光學。** 輪廓、孔、斷角、承托直接建模。大起伏用足夠細分的真位移，設定中性高度和米制幅度。微細紋用法線或凹凸，避免與位移重複。底色按編碼轉換，粗糙度、法線、金屬、遮罩、高度用 Non-Color。查通道打包、切線、鏡像 UV 與法線 Y 向。漆木分清漆和木底，氧化層、鍍層和裸金屬分開。
- **逐件做舊。** 以接觸、受力、風雨和維護決定遮罩。門把高點沿手勢拋亮，凹處保留暗色，門檻常踩帶磨淺，水沿坡流到低窪，簷下留乾面。新件留加工和擦拭差異。遮罩跟隨實體，天氣和新積水獨立可關。原版分區記錄的 zones、items、parts 都填 wear_detail 的 location、cause、intensity、protected，強度用 light、moderate 或 heavy，評分由獨立審片者給。
- **兩次移光。** 鎖鏡頭，先正光核色，再將窄亮帶由左掃到右。高光隨燈走，刮痕、受潮線、木端紋留在原處。還原正式光與景深，在原機、斜側、反打各查一次。

## 原機位對圖與環拍復驗（15-retake）

每輪分開保存確認母圖和同機位 Blender 實渲，上一版僅留作內部返修紀錄。直接以相同片門、尺寸、裁幅對照原圖，先看全圖再看同座標 1:1 局部。記下地標名、原圖座標、實渲座標、偏差、成因與重拍證據。保留點一旦用來修模型，改列擬合點，另取未參與修正的檢查點。不得先變形對齊或生成式修圖。

沿主路、轉角和原機後分站拍攝。每站水平轉滿一圈，相鄰取景保留共同地標，跨過起始方向再核接縫。另拍低位、高位、頂部、地坪、貼牆及穿門視角。平移與原地轉身分開做，前者檢查深度，後者檢查方向覆蓋。每個站點記相機、狀態、可見面、未驗範圍。單站環視無法證明走入另一房間仍然成立。

| 症狀 | 在副本中只改一項作判別 | 修正與回看 |
|---|---|---|
| 門框同向漂、邊角彎、近準遠錯 | 比對近中遠保留點的偏差方向，再看直線殘差 | 同向先查主點與裁切，邊彎查畸變，隨深度變查焦距和進深。只一扇窗錯就修該窗 |
| 斜視漏天、轉角像紙、遠山黏住前柱 | 同光灰材平移，核對中心深度與理論視差 | 補牆背、洞側、山體進深和反射所需外景，重拍原機、反打及中間位置 |
| 壓條下有黑線、桌腳懸浮 | 量底面間隙，再換主光方向 | 實際離面就修底面和支承。間隙正確且暗線隨光轉，查倒角投影、重面、法線與遮蔽疊加 |
| 木頭像塑膠、凹槽變凸、污漬重複 | 先固定粗糙度，再單獨斷開法線，側光掃過測試刻線 | 查光澤與粗糙度定義、切線 Y 向、UV 尺度、重複位移，分離清漆與接觸遮罩 |
| 鏡面黑洞、玻璃雙影、亮斑黏住 | 改用鏡面球，轉動相機和燈分次看。沿反射方向查有無實體 | 補相機後方幾何，查光線可見性、反彈次數、重疊玻璃與法線，移除底色裡的固定亮斑 |
| 地面亮而臉暗、陰影與窗不對 | 同一腳點分別在肩、眼、髮頂測單燈，臨時移開疑似遮擋組 | 查簷口、窗格、光源尺寸、燈光連結和反彈。恢復所有遮擋及正式光，重查影向與影邊 |
| 霧把遠近洗平、樹尖閃爍 | 谷霧與高雲分開停用。固定姿態另換一次取樣種子 | 分層校對體積尺度與密度。細點隨種子跳動先查取樣、透明反彈與降噪，固定缺口再查幾何、透明邊與細分 |

先縮圖看構圖，再做最終像素局部，接著以完整尺寸低採樣查邊緣和資源。每次修訂連同鄰區、影子、反射、遮擋和相關機位一起重查，從新進程重開正式工程。分區、整幅、原寸與簽發依 [交付流程](delivery.md) 執行。

## 原版工具速查（08-tools）

下表是原版 `scripts/` 下的檔名與參數順序。以 COS Backplate Lab v1.1 為準。先將環境變數 COS_LAB_HOME 設為核對過的安裝目錄，再從 `scripts/lab.py doctor` 首行取根目錄。複製所需 `templates/` 到專案，逐項換成真值。輸入、輸出都用專案內絕對路徑，每次用新檔名，檢查退出碼和實際報告。這些是原版獨立入口，並非 `scene.py` 子命令。

- **Python** 建議獨立 Python 3.12，不開 `-O`。規劃、索引、焦外估算、棚燈與中灰換算僅需標準庫。影像用 NumPy、OpenCV（含 SIFT），EXR 加 OpenEXR 3，匯出遮罩用 Pillow，版本見原版 `requirements.txt`。
- **Blender** 每次用新背景進程開對應的 `shot.blend`，檢查保存幀。以米為單位，+Z 向上。量測用 100% 全幅、方形像素、無合成扭曲的透視相機。下例假定 `$P` 是絕對專案路徑、`$bl` 是 Blender 執行檔、A01 已用 `stage` 準備。實際資料在 `shots` 時替換目錄。

```powershell
$lab = $env:COS_LAB_HOME
if (-not $env:COS_LAB_HOME) { throw "請先設定 COS_LAB_HOME 指向原版工具目錄" }
$shot = "$P\stages\A01\shot.blend"
$run = "$P\evidence\A01\measure-01"
New-Item -ItemType Directory -Path $run -ErrorAction Stop | Out-Null
python -B -X utf8 "$lab\scripts\shot_plan.py" "$P\one-photo.json" --out "$run\optics.json"
& $bl -b --factory-startup --disable-autoexec $shot --python-exit-code 7 -P "$lab\scripts\shot_read.py" -- "$run\view.json"
```

### 尺度、幾何與站位（01-camera、10-photography、12-ground-check）

| 執行環境與入口 | 讀什麼、怎樣用、在哪裡停止推論 |
|---|---|
| Python `shot_plan.py one-photo.json --out optics.json` | 模板 `one-photo.json` 給 `resolution`、`sensor_width_mm`、`principal_px`、`orthogonal_lines`。查 `vanishing_px` 與 `rms_px`。兩線零殘差缺乏冗餘。改用 `brief.json` 的 `focal_mm`、`framing` 比較機距。兩者可填 `surfaces` 算貼圖。輸出沒有完整世界機位，不能直接給 `build --solve` |
| Python `asset_index.py --db library.sqlite --roots 目錄一 目錄二 --settle 120` | 每次整批替換清單，缺盤保留舊庫，局部掃描用另一庫。查詢改傳 `--db library.sqlite --find "wood frame" --limit 16`。ZIP 僅列目錄，RAR/7z 僅看檔名。尺寸、權限和實際品質需另查 |
| Blender `audit_scene.py inventory.json`、`shot_read.py view.json` | 前者查原網格、燈、材質節點、庫、貼圖與缺件，後者查焦平面、光軸距、物件投影包圍盒及燈向。不能從節點數、面數和包圍盒推定最終著色、實例或實際可見性 |
| Blender `camera_blender.py paired-blender.json cameras.json` | 模板 `paired-blender.json` 指定 `frames` 和至少三個畫內物件原點 `objects`，或改給 `landmarks_m`。逐幀回讀片門、主點、投影。使用對焦物件時另看 `shot_read.py`，不要直接採用 `focus_setting_bu` |
| Blender `recast_mesh.py surface-src.json hits.json` | 模板 `surface-src.json` 指定幀、2–2048 組 `px` 與網格 `object`。只適用零移軸橫幅、水平片門。射線單獨打指定物件，前景遮擋、透明和著色位移需看實渲。只有另做 UE5 時才接 `surface-target.json` 與 Geometry Script |
| Blender `pose_grid.py line.json --surface Stone --at 0 0 0 --radius-cm 26 --height-cm 152 179 --step-cm 2` | 當前幀單一地面網格。可用 `--anchor 物件名` 取代 `--at`。沿相機右軸水平投影查腳底、坡度與頭頂，查 `missing` 及高差。多層地面收窄 `--reach-m`。每個進深另測一排，包括中心零偏移。雙腳、寬裙和伸手另驗 |
| Python `footprint_check.py frame.json axis.exr ground.png points.csv --channel ViewLayer.Depth.Z --radius 0.215 --rise 0.026 --height 1.70 --require-head` | 從 `cameras.json` 取唯一對應幀的物件或其 `camera`。同尺寸單通道灰階地面遮罩和米制軸向深度，通道依實檔填。中心加兩圈共 25 地面點、中軸六個高度，只篩候選。回到實體查遮擋及碰撞 |
| Python `focus_scale.py focus.json --width-px 3840 --gate-mm 36 --focal-mm 50 --f-number 8 --focus-m 5 --depths-m 2 5 7` | 代入有效水平片門和軸向距離。讀薄透鏡幾何光斑直徑，焦面應近零。另查繞射、動態模糊和實渲邊緣 |

**交接座標。** `camera_blender.py`、`recast_mesh.py` 的空間量採共用軸 **(Blender Y, X, Z)**。沿用該相機的 `footprint_check.py` 也輸出這個順序。回填 Blender 時將前兩軸換回。`pose_grid.py`、`cast_check.py`、測光 `--foot` 用原生 **(X, Y, Z)**。原版 `lamp_marks.py` 與審片頁接原始報告，自行換軸。射線距離轉軸向深度，先換米再乘「單位射線與相機前向的內積」，用平行片門的平面驗算。

### 同位輪廓、視差與重拍（14-shot-details、15-retake）

| Python 入口 | 讀數與限制 |
|---|---|
| `pass_masks.py plate.exr --list ids.json --check weights.json` | 先查 32 位浮點 Cryptomatte 清單與權重，再用 `pass_masks.py plate.exr --recipe pick.json --dest masks`。配方如 `{"beam":{"group":"ViewLayer.CryptoObject","pattern":"^Beam$"}}`，名稱以實檔為準。輸出 16 位覆蓋遮罩 |
| `mask_marks.py mask-marks.json marks.json` | 用 `mask-marks.json` 模板，`size` 填母圖尺寸，`mask` 相對配方，線性 8/16 位單通道 PNG 彼此同尺寸、與母圖同幅比。像素中心從 (0.5,0.5) 起，`roi` 不含右下。以 `centroid` 或四向極值比 `fit` 和 `check`。查 `review`、`sensitivity`、`shift_px`、`error_px` 與可選寬差。觸邊、閾值敏感先復看原圖 |
| `local_match.py source.png render.png --out pairs.json` | 同位等大 8/16 位彩色裁片，最多 3000 萬像素。查雙向特徵、`details.reliable` 和位移分布。低紋理、重複窗格或光差大時回到實體角點，不拿匹配率評寫實度 |
| `rail_depth.py left.png right.png center.exr --channel ViewLayer.Depth.Z --distance axial --focal-mm 35 --gate-mm 36 --baseline-m 0.24 --tracks pairs.csv --out rail.json` | 左右沿相機右軸各平移 0.12 m，朝向與片門鎖定，禁用匯聚轉向。中點用居中全幅 32 位深度，射線距離改用 `range`。預期水平差約為像素焦距 × 總基線 ÷ 軸深。查 `stable` 與 `all_with_depth`，穩定對少於 12 留待補驗。不能用反打或轉頭圖套公式 |
| `repeat_read.py first.png second.png --box 48 48 256 192 --out noise.json` | 同尺寸、同位深、無 Alpha 的 RGB PNG，同曝光與顯影，只換取樣種子，查 0–255 標度的平均絕對差及高百分位。本機 `shoot` 若固定種子，另在診斷副本明設不同種子並記錄 |

### 光向、單燈和接景（09-light-response、10-photography）

先看原圖的影向、影緣、眼高反射與可見光源，在世界座標固定窗、遮擋與光面。原有精確布光選 `look.lighting=native`。用下列原版 Cycles 入口，`--` 後才放輔助任務參數。範例座標、燈物件名、幀、採樣按該鏡改。

```powershell
python -B -X utf8 "$lab\scripts\gpu_render.py" render "$run\key" --blender $bl --scene $shot --task light -- --lamp "West paper screen" --foot 0.4 2.3 0 --height 1.2 --radius 0.14 --width 1536 --samples 128 --frame 1 --seed 37
if ($LASTEXITCODE -ne 0) { throw '核對測光日誌' }
$rec = Get-Content -LiteralPath "$run\key\gpu.json" -Raw -Encoding UTF8 | ConvertFrom-Json
if ($rec.status -ne 'ok' -or -not $rec.selected.ok) { throw '採集未完成' }
$series = Split-Path -LiteralPath (Join-Path "$run\key" $rec.selected.output)
python -B -X utf8 "$lab\scripts\light_delta.py" $series "$run\response.json"
```

| 入口 | 用途與限制 |
|---|---|
| Blender `cast_check.py cast.json --floor Stone --at 0 0 0 --span-cm 70 25 --grid 20 10 --collection Screen --sun Sun --frames 1` | 向指定太陽中心測幾何遮光，`--collection` 可重複。先看漏點與忽略項，再看 `blocked_points / points`。單件命中不可相加，半影、透光、霧和反彈另驗 |
| Python `lamp_marks.py cameras.json cast.json lamp.json --frame 1 --height-m 1.5 --reach-m 3.6 --disk-deg 2` | 直接接整份同幀相機陣列和遮光報告。腳點為原點，攝影師面向腳點的右、遠、上為正。核 20 cm 短桿影尖，投影差超過 0.5 px 或無水平基線會停止。棚燈只近似方向與角尺寸，亮度、色溫和台階影子需實測 |
| `--task ball -- --foot 0 0 0 --target diffuse --frame 1` → `photo_rig.py` | 另用新目錄拍 `metal` 看反射環境。單次輸出 PNG 和位置 JSON。`pair` 可能互遮，不作定量 |
| `--task light` → `probe_series.py`、Python `light_delta.py` | 單一啟用視圖層、正能量燈物件、腳點與球卡在框內，卡片投影短邊至少 14 px。保持同機同幀同設備，依序開燈、關燈、換種子再開燈。讀 `station.json`、`series.json` 和三張線性 EXR。先查 `repeat_spread_ev`，再查 `change_ev`。預設波動上限 0.12 EV，判別餘量 0.05 EV。`inconclusive` 要補測。世界光與自發光另做開關對照 |
| Python `meter_report.py station.json base.exr --out a.json`、`lens_meter.py a.json b.json --reference-ev 0 --width 1280 --gate-mm 36 --f-number 8 --out match.json` | 同一灰球與四張中性卡，線性 Rec.709，另對 `repeat.exr` 產生 `b.json`。核中灰、各卡殘差與理想繞射直徑。結果含反彈，不能換算絕對照度。一般母圖沒有量測卡，不能餵進讀數器 |
| `--task coverage -- --samples 256 --bounces 32 --frame 1` → `render_coverage.py` | 只適用自包含副本、單視圖層、關動態模糊、開物件和材質 Cryptomatte 的支援網格。連結庫、集合實例、幾何節點、著色位移與複雜透明等受限。優先讀正式多層 EXR 的有效遮罩，否則保留精模另做同位可見性檢查，不得為跑通工具刪掉細節 |

原版 `templates/delivery.json` 的 `station.camera` 接完整相機陣列，`station.rows[].source` 接各排 `pose_grid.py` 報告，`lights.items[].probe` 接該燈在中心腳點、同高度的 `light_delta.py` 報告。改站位、鏡頭或光路便重測。將量尺、球卡和替身留在診斷副本，最後用無輔助物的正式相機重拍。
