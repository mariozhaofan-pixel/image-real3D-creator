# 建工程、換鏡頭、復拍

在 Skill 目錄執行。一般 Python 3.11+ 用 Pillow，消失線需 NumPy，地標解算另需 SciPy 和 OpenCV。Blender 使用自己的 Python，實測 5.3.1 與 Cycles。腳本找 `BLENDER_BIN`、PATH、常見 Windows 安裝位置，或在建模和渲染命令加 `--blender "完整路徑"`。背景進程關閉自動執行，不動目前打開的 Blender。選作 `--model` 的 Python 會真正執行，限自己撰寫或核過來源、內容的建模腳本。

## 新場景

```powershell
$P = 'D:\AIGC\專案\場景母版\茶院\v01'
python -B -X utf8 scripts/scene.py init $P --name 茶院 --version v01 --ref "D:\素材\門口.png" --ref "D:\素材\側面.jpg"
```

依 [確認母圖、補圖與同位配對](registration.md) 設定來源、記下實際使用者的採用指示，執行 `confirm` 後再建模。用新目錄。可重複 `--ref`，只給一張就傳一次。支援方向已歸正的 PNG、JPEG、WebP。原圖保留，工程內按順序存副本和指紋。已在對話內可見但無檔案路徑時，先查工具保存的原件。找不到時補取原件，未取得以前只能先分析，不生成虛構原圖。用原圖定畫幅，若成片裁幅不同，先對原版再設新機位。

模型編輯專案的 `plan.json`。`description` 寫可接戲的世界關係。`observed`、`inferred`、`unseen` 寫證據、依據和可拍邊界。附加欄位可保存朝向、動線、光源、材質出處、尺度和修改紀錄。`anchors` 以實體名對應 XYZ，單位為米。`bounds` 供雨雪霧繼承，按實際室外範圍填，詳見 [燈光](lighting.md)。

```json
{
  "size": [3840,2160],
  "description": "南門與北廳共用一條石路。廳外東側有石缽，西側為木長凳。",
  "observed": ["圖一可見北廳雙柱，柱距按現場圖紙 2.64 m"],
  "inferred": ["門檻後進深暫按第二張的磚縫估算"],
  "unseen": ["機後南門上半部按同院木作補建，未經實拍確認"],
  "anchors": {"左柱腳":[-1.32,2.74,0.51],"右柱腳":[1.32,2.74,0.51]},
  "materials": {"灰泥":{"rgb":[0.45,0.4,0.32],"roughness":0.78,"bevel_m":0.003}},
  "bounds": [[-4,-5,0],[4,1.6,7]],
  "cameras": {
    "A":{"location":[0,-4.9,1.55],"target":[0,2.9,1.5],"lens_mm":27},
    "B":{"location":[-0.55,2.4,1.55],"target":[0,-5.8,1.45],"lens_mm":27}
  }
}
```

### 選擇建模入口

下列命令按資料選一組。先 [校準與取點](tracing.md)，再做 [實體精建](modeling.md)。有 3D 地標則用 [相機反求](calibration.md)。

```powershell
python -B -X utf8 scripts/trace.py "$P\measure.json" --out "$P\trace.json"
python -B -X utf8 scripts/scene.py build $P --solve "$P\trace.json" --model "$P\build.py"
```

- `--solve` 將相機加入 `cameras.source`，保留解算報告和地標。可直接用 `fit_camera.py` 的結果。已有輪廓時先匯入封閉網格，材質名連到 `materials` 的線性 RGB、`roughness`、`metallic`、`wettable`、`bevel_m`。省略 `--model` 只能得到量測出的形體，適合灰模驗證。
- `--model "$P\build.py"` 會呼叫 `build(scene)`，用 Python 完成複雜幾何、UV、材質和燈具。直接建模時可省略 `--solve`。腳本以 `__file__` 定位資源，不自行存檔、清場或渲染。依 [精建與返工](precision.md) 為當前原圖設計，從 [本地資產和表面](surfaces.md) 接入素材。
- `--model "舊場景.blend"` 讀工作副本當前場景。先在副本整理好米制、可見集合、目前幀和相機，將連結庫本地化、烘焙需要的模擬。可在 `cameras` 用 `{"object":"Camera.001"}` 指定原透視相機，保留其移軸與景深。若只需對舊景反求相機，給純機位解算報告，避免重複加入同一套網格。

產物在 `base/`。打包後的 `master.blend` 是下次拍攝的幾何依據，`base/plan.json` 是定版配置。保存量測與腳本相依檔，核對外部快取。不要手改封存檔或覆寫指紋。改模型就依舊版工作副本重建到下一版目錄。要測一個新鏡頭只需新鏡號，不要重建。

## 拍攝

單鏡 JSON 或按先後依賴排序的陣列。詳見 [精渲、色彩與分層](rendering.md)。名稱和 ID 避免標點與路徑符號。`camera` 可用已登記名稱或內嵌設定。`size`、`samples`、`exposure` 為選填。預設沿用計畫畫幅、512 採樣上限、0.005 自適應閾值和場景曝光。試拍用 `"quality":"proof"`。低於 256 採樣而未指定品質的舊鏡頭自動歸入試拍。母圖對照必須保持原尺寸。超高清正式工作按用途定尺寸和噪點標準，原圖像素不足時先補模型細節。先看取景與紋理密度，再決定 4K、8K 或其他尺寸。

```json
{"id":"A01","state":"晴日","view":"正向","camera":"A","look":{"lighting":"day","weather":"clear"},"purpose":"門口平視，通路留給兩人並行"}
```

```powershell
python -B -X utf8 scripts/scene.py shoot $P "$P\A01.json"
python -B -X utf8 scripts/scene.py verify $P
```

`shoot` 每鏡重開同一母檔，輸出 `shots/鏡號/` 的 16-bit RGB PNG、可編輯 `shot.blend`、完整規格 `index.json` 和 `result.json`。只做臨時預覽、不保存鏡頭工程可給 `"save_blend":false`。相機可另給 `shift_x`、`shift_y`、`sensor_width_mm`（預設 36 水平片門）、`clip_start`、`clip_end` 或用解算矩陣代替位置和目標。試拍用 Cycles，預設自選 GPU，特定 GPU 錯誤回退 CPU。`--device cpu` 或 `--device gpu` 可鎖定。成圖不使用舊工程的序列編輯、合成和戳記。原裝燈光需明確給 `"lighting":"native"`。

## 下次只改指定項

沿用最近採用的真實鏡號。`derive` 基於已拍或已準備的鏡頭複製參數，保留父鏡，不依賴先前對話。檢查新規格後直接渲染。每個鏡號一次，重跑另取 ID。下列是兩種變更檔，分別從 A01 出發。

```json
{"id":"A02","state":"雨夜","look":{"lighting":"night","weather":"rain","practical_scale":0.75},"exposure":0}
```

```json
{"id":"B01","view":"反打","camera":{"location":[-0.55,2.4,1.55],"target":[0,-5.8,1.45],"lens_mm":27}}
```

```powershell
python -B -X utf8 scripts/scene.py derive $P A01 "$P\雨夜改動.json" --out "$P\A02.json"
python -B -X utf8 scripts/scene.py shoot $P "$P\A02.json"
```

`camera` 整組替換。`look` 按欄位更新，改燈光預設會清掉舊 sun / sky / practical 覆寫，換天氣會重置濕度、霧、密度和風，仍需的值請在改動中明列。要去掉單項舊值可給 null。沿用舊曝光、畫幅、機位時省略它們。狀態或方向變了也改 `state`、`view`。同機位復拍保持精確比例。原圖高寬可能是奇數，不可直接四捨五入成常用規格。要改構圖另起方向名。局部燈光、物件或材質可用 [指定物件返修](edits.md) 的 `edits`。該陣列在派生時整組替換，清除用空陣列。要永久修改可用以下命令擇一建立新版本。新幾何要同步修訂量測點及動線，`--plan` 使用完整新版設定。母版已含解算相機和幾何時不要重複匯入。

~~~powershell
python -B scripts/scene.py revise $P $Next --version v02 --changes "$P\changes.json"
python -B scripts/scene.py revise $P $Next --version v02 --model "$Work\修改後.blend" --plan "$Work\新版計畫.json"
~~~

## 驗證

同一機位變更光影或天氣，重開工程執行 `python -B scripts/scene.py compare $P A01 A02 --lock-camera --out "$P\A01-A02.json"`。跨視角省略 `--lock-camera`，可列多個鏡號。逐一查母版各網格在當前幀的求值頂點、面連接、世界矩陣、材質槽名和渲染隱藏開關。鎖相機時比對位姿、焦距、片門、偏移、裁面和畫幅比例，允許等比調整分辨率。母版網格變動或鎖定機位漂移回傳非零。另列新增網格及非網格物件，不自動判定合理性。比較不涵蓋著色節點參數、UV、渲染專用細分、實例內部、焦外或色彩處理，仍需核對實渲。

- `scene.py tiles $P "$P\A01.json" --cells B2,C3` 做帶餘邊的獨立局部試渲。省略 `--cells` 為完整 16 格。設定和主鏡須相同。`checks/` 只供查錯，正式流程用 [原版驗收](delivery.md)。
- `scene.py stage $P "$P\A01.json"` 只準備可重拍的 `stages/A01/shot.blend`，可直接進正式分區實渲，無需先拍試片。
- `verify` 重讀原圖、母檔、鏡頭與輸出，核對檔案指紋，更新 `review.html`。`page` 僅重建頁面。已拍鏡頭、實渲分區與原圖可離線查看。`result.json` 內的 `possible_occluder` 是射線初判，玻璃、葉片、燈罩和位在實體內的中心點需目視確認。未完成的工作目錄留有診斷日誌，不當成有效鏡頭。
