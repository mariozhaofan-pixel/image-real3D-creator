# image-real3D-creator

**把一張確認過的場景圖，建成能反覆拍攝的 Blender 場景。** 這套 Codex Skill 讓同一張桌子、同一扇窗和同一盞燈留在固定世界座標。拍反打時移動攝影機，改陰天時重算光照，跨集復拍時打開原來的 `master.blend`。

[下載安裝包](https://github.com/mariozhaofan-pixel/image-real3D-creator/releases/latest) · [Skill 入口](SKILL.md) · [工程命令](references/studio.md) · [MIT 授權](LICENSE)

## 安裝

1. 從 Releases 下載 `image-real3D-creator-v2.1.0.zip`，解壓到使用者主目錄下的 `.codex/skills/`。確認檔案層級是 `~/.codex/skills/image-real3d-creator/SKILL.md`。
2. 安裝 Blender 和 Python 3.11 以上版本。進入解壓後的 Skill 目錄，使用執行場景腳本的 Python 安裝依賴。Blender 使用自己的 Python。

```sh
python -m pip install -r requirements.txt
python -B -X utf8 scripts/scene.py --help
```

3. 確認可從命令列啟動 Blender，或將 `BLENDER_BIN` 設為 Blender 執行檔的完整路徑。重新開啟 Codex 工作階段後，用 `$image-real3d-creator` 呼叫。

也可以直接用 Git 安裝。若本機已有此目錄，先保存自行修改的版本。

```sh
git clone https://github.com/mariozhaofan-pixel/image-real3D-creator.git "$HOME/.codex/skills/image-real3d-creator"
```

## 第一次建景

附上要復用的原圖，告訴 Codex 已知尺寸、最常用的機位和需要補建的範圍。例子如下。

> $image-real3d-creator 這張茶室圖已確認為母圖。茶桌高 40 公分，完整建出室內四面與天花。先拍母圖機位，再拍窗邊斜側、向門口反打和茶具近景。保留同機位的陰天版。交付可編輯工程、原生 5K 主圖和母圖對照頁。

只有文字構想時，可以先用 ImageGen 產生候選母圖。使用者選定後才投入建模。補角度圖片只供設計參考，成圖由 Blender Cycles 直接渲染。單張圖無法唯一確定焦距、絕對尺寸和遮擋後的空間，應明記假設與補建範圍。

## 拍第二個鏡頭

> $image-real3d-creator 沿用上次的茶室工程。相機移到東側，鏡頭朝西窗，茶桌與茶具位置不動。再用相同機位拍傍晚暖光版，另存兩個新鏡號。

每鏡重開同一份母版。可用 `compare` 比較網格，僅換光時加 `--lock-camera` 檢查相機。永久修改用 `revise` 新建版本。工程請放在 Skill 目錄以外，保留自己的原圖與素材。傳給 `--model` 的 Python 會在 Blender 中執行，請先確認來源和內容。

## 看交付結果

| 檔案 | 用途 |
|---|---|
| `delivery.html` | 首屏左側顯示確認母圖，右側顯示同機位高解析實渲。支援拖曳、並排和原寸檢查。 |
| `base/master.blend` | 內含可編輯場景，供下次復拍。 |
| `shots/<鏡號>/` | 16 位 PNG、鏡頭設定與鏡頭工程，可另選多層 EXR。 |
| `checks/<鏡號>/` | 4 × 4 獨立分區實渲，用於查看局部材質、接觸面與光影。 |
| `orbit.html` | 兩個以上站位的離線環視，用於查視差、背面及遮擋。 |

主圖未指定尺寸時，預設維持原比例，長邊至少 5000 像素。原圖若為 1672 × 941，原寸鏡保留該尺寸，主圖另拍 5016 × 2823。交付檢查會拒絕試拍、退件以及缺少必要曝光的鏡頭。還原程度仍須用母圖逐處檢查。

## 工作流程與依賴

- [母圖配對](references/registration.md) · [單圖反求](references/tracing.md) · [相機校準](references/calibration.md)
- [Sculta 分件與 Blender 接管](references/sculta.md) · [建模](references/modeling.md) · [材質](references/surfaces.md)
- [光照與天氣](references/lighting.md) · [局部返修](references/edits.md) · [全向檢查](references/orbit.md)
- [高解析渲染與分層](references/rendering.md) · [驗收及導演交接](references/delivery.md) · [更新紀錄](CHANGELOG.md)

本地實測環境為 Windows、Blender 5.3.1、Cycles 與 NVIDIA OptiX。沒有 Sculta 時可以在 Blender 建件。使用現成母圖時可直接建景。ImageGen、Sculta 和 Mario Director 按工作需要接入。

## 致謝與授權

場景驗收流程參考 [COS Backplate Lab](https://github.com/1350480356-ops/cosplay-BLender-UE5-Skill)。如需其獨立審查工具，另行安裝並設定 `COS_LAB_HOME`。本倉庫提供對接腳本，未隨包分發該工具或其樣本庫。

本專案以 [MIT License](LICENSE) 發布。外部軟體、模型和使用者自行提供的影像及素材各自遵循其授權。
