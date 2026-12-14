# 資料助秘長期照顧服務員技術士考試動漫CAI https://achir1015.github.io/zms-skillcai/
<img width="640" height="360" alt="image" src="https://github.com/user-attachments/assets/2ce37f9d-743c-41c3-af17-266adc1d3684" />
說明


https://github.com/user-attachments/assets/f49210ce-bd57-4cb3-8455-a05cc9bfba09


https://github.com/user-attachments/assets/41b5f052-c79e-4f79-90a0-182a49f5e3d8



準備「照顧服務員單一級技術士技能檢定」用的電腦輔助教學系統。術科七項技術加上共通的洗手，共 8 個單元，每個單元的評審項目都改寫成發生在醫院病房裡的小故事，配上寫實故事影片、實務示範、真人語音與測驗；學科整合 [照顧服務員學科測驗](https://github.com/achir1015/zms-care-quiz) 的題庫，可以做模擬考與單元練習。

## 單元

| 單元 | 術科項目 | 題號 |
|---|---|---|
| 00 | 共通技術：洗手 | 各術科共用 |
| 01 | 生命徵象測量 | 17800-111401 |
| 02 | 成人異物哽塞急救法 | 17800-111402 |
| 03 | 成人心肺甦醒術 | 17800-111403 |
| 04 | 備餐、餵食及協助用藥 | 17800-111404 |
| 05 | 床上洗頭及衣物更換 | 17800-111405 |
| 06 | 會陰沖洗及尿管清潔（女性／男性） | 17800-111406 |
| 07 | 協助上下床及坐輪椅 | 17800-111407 |

## 每個單元怎麼學

1. 單元簡報：講師真人配音說明重點與考試情境
2. 故事學習本：一章一章讀，每章附評審重點與題號
3. 故事影片：寫實畫面演出每個評審步驟，全程真人語音（IndexTTS）
4. 實務示範：官方術科示範影片剪輯版（已去除片頭）。影片有著作權，不放在本 repo，存放在設為「限制」的 Google 雲端硬碟；輸入密碼並經老師以 Google 帳號授權才能觀看
5. 測驗：單選＋複選，題目與選項每次換順序，答對 80% 通過

另有「評審表對照」，每個評審題號都能跳回故事章節或故事影片。

## 學科測驗

- 模擬考：依各單元比例抽 80 題，限時 100 分鐘，60 分及格
- 單元練習：選單元與題數，每題即時解說

## 線上版

https://achir1015.github.io/zms-skillcai/

## 下載

到 [Releases](https://github.com/achir1015/zms-skillcai/releases) 下載 Windows 安裝檔。

## 開發

- 電腦版：pywebview＋純 JavaScript＋MariaDB（埠 3878），使用者權限與操作紀錄
- 線上版與手機版：同一份網頁，資料存在瀏覽器（localStorage／IndexedDB）
- 單元內容：assets/units/NN.json，用 tools/build_units.py 檢查格式與評審項目涵蓋
- 學科題庫：tools/import_written.py 從 zms-care-quiz 匯入

## 來源與著作權

評審項目依技術士術科測試內容整理。撰稿時參考坊間應考書，但全部用本系統自己的話改寫，不含原書文字與圖片。官方示範影片不放在本 repo，只有加密的播放清單，要密碼和授權的雲端帳號才看得到。人物都是 AI 製作的虛構角色。

開發：吳玉柱 先生 與 Claude AI Opus 5.5

> 本系統為教學用途，不以商業營利為主。
