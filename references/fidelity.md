# 母圖與同機位實渲的原寸對照

先看兩張整圖，確認同一機位、畫幅、裁切和預期光線。從 Skill 根目錄執行，替換實際檔名。用 Python 3.11+、Pillow、NumPy。彩色 16 位 PNG 建議安裝 OpenCV。

```powershell
python -B -X utf8 scripts/fidelity.py "母圖.png" "實渲.png" --out "核對/A01-v01.json"
```

輸入為相同像素尺寸、方向已歸正、無透明像素的單幅 PNG、JPEG 或 WebP。只建立新 JSON，原檔不動，不做配準、裁切或縮放。程式內可將 `scripts` 放入模組路徑後呼叫 `from fidelity import compare`、`report = compare(reference_path, render_path)`，只回傳字典。

讀 `warnings` 和兩圖的 `source_bits / read_bits`。缺 OpenCV 時 Pillow 可能將彩色 16 位降至 8 位再量，低位差異會遺失。核對 ICC 指紋、Gamma、顯影和白平衡。這裡按原編碼值換算到 0–255，保留小數，不作色彩管理或線性化。不同色域、光照、景深和壓縮都會改變結果。

## 怎樣找返工位置

先讀 `whole`，按 `focus` 的區號回到 `regions` 及兩張原圖。A–D 由上到下，1–4 由左到右。`rect` 為左上含、右下不含的像素界。`delta` 是實渲減母圖，`flags` 只提示應回看的位置。

| 讀數 | 原寸要查的地方 |
|---|---|
| `luma / contrast` 是加權亮度 Y′ 的平均與標準差。`dark_pct / bright_pct` 是 Y′ ≤ 2 或 ≥ 253 的像素百分比 | 大面光暗、接觸陰影、亮窗和暗部層次。近黑或近白不一定截斷 |
| `red / green / blue` 是各通道均值，`chroma` 是逐像素最大與最小通道差的平均 | `color_shift` 表示三個通道均值的變化相差至少 8。先對中性面，再查光源和材質 |
| `fine_rms / mid_rms / coarse_rms` 是亮度在相鄰平滑尺度間的差值均方根 | 看邊緣、木紋、磨耗、接縫和陰影過渡。`flat` 提示細或中頻降至少 35% 且至少 1。`sharp` 提示細頻增至少 50% 且至少 1，亦可能是顆粒、噪聲或高反差 |
| `mean_abs_luma_error` 是同位置逐像素 Y′ 絕對差均值 | `check_alignment` 時先比門框、透視線、遮擋和主體位置，移位或內容變化會影響其他讀數 |

細節量測逐級以間距 1、2、4、8、16 像素的可分離三點濾波器 [1,2,1]/4 平滑，取原始、第 1、3、5 級相鄰差。跨格取鄰域，只在整圖邊界鏡射。這些相對差異無法證明幾何正確或畫面寫實。仍須按[交付流程](delivery.md)查看獨立分區實渲、整幅和原寸，問題回工程修改後復拍。
