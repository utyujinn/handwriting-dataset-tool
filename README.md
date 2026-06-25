# 手書き数字データセット作成ツール

NumPy で手書き文字認識(教師なし/教師あり/ニューラルネットワーク)を学ぶための、9×16 二値・手書き数字データセットを **スマホブラウザから 3 人で共同収集** するための簡易ツールです。

- バックエンド: Python 標準ライブラリのみ(`http.server`)、追加依存なし
- フロントエンド: 単一 HTML/JS、フレームワーク不要
- データ形式: 1 サンプル = 1 行の CSV(NumPy で `np.loadtxt` 一発)

---

## 仕様

| 項目 | 値 |
|------|----|
| 解像度 | 幅 9 px × 高さ 16 px |
| 色 | 2 値(0 = 背景 / 1 = インク) |
| ラベル | 0〜9 |
| 1 サンプルあたりの特徴量数 | 144 |
| 保存先 | `dataset.csv`(行ごとに追記) |

### CSV 形式

```
<label>,<p0>,<p1>,...,<p143>
```

- 1 行目から `label` + 144 ピクセル(row-major: `y*9 + x`)
- ピクセル値は `0` または `1`
- ヘッダ行なし

---

## 起動

```bash
python3 server.py
```

`http://0.0.0.0:8086` で待ち受けます。**追加パッケージは不要**(Python 3.10 以上)。

### モバイル端末から使う(cloudflared 例)

```bash
cloudflared tunnel --url http://localhost:8086
# あるいは固定サブドメインで:
cloudflared tunnel run <tunnel-name>
```

`talk.utyujin.com` などのサブドメインを 8086 に向ければ、スマホから直接書き込めます。

---

## ページ

### `/` — 入力ページ

- 左に `0〜9` のラベルボタン(各ラベルの現在件数を表示)
- 中央に 9×16 のピクセル化キャンバス(タッチ/マウスで直接ドット塗り)
- ペン/消しゴム切替・クリア・保存ボタン
- 保存ごとに件数が即時更新

### `/edit` — 編集ページ

- 全サンプルをサムネイル一覧表示
- ラベルフィルタ(全 / 0〜9)
- タップで選択 → 「削除 (N)」で複数件まとめて削除
- 「表示中を全選択」「選択解除」あり
- 削除は `os.replace` でアトミックに CSV を書き換え

### `/predict` — 予測結果ビュー

- pandas で出力した予測結果 CSV を貼り付け → 解析
- 集計表示(件数 / 正解数 / 誤り数 / 精度)
- 10×10 の混同行列(対角=正解、非対角=誤分類)
- サンプル単位の表示(誤りのみ / 全件 / 正解のみ、正解ラベル別フィルタ)
- 各セルは 9×16 画像 + `Actual → Predicted` + 元 CSV 行番号

期待する CSV 列(順不同・ヘッダ自動判定):
```
Test_Sample_ID, Original_CSV_Row, Actual Label, Predicted Label, Correct
```

`Original_CSV_Row` を使って `dataset.csv` から画像を直接引くため、学習/テスト分割ロジックに依存しません。

---

## NumPy で読み込む

```python
import numpy as np

data = np.loadtxt('dataset.csv', delimiter=',', dtype=np.int8)
y = data[:, 0]                          # (N,) ラベル
X = data[:, 1:].reshape(-1, 16, 9)      # (N, 16, 9) 画像
```

### 学習・テスト分割例(ラベルごとの出現順で)

```python
import pandas as pd, numpy as np

df = pd.read_csv('dataset.csv', header=None)
data = df.values
T_all = data[:, 0].astype(int)
X_all = data[:, 1:]

X_train_list, T_train_list = [], []
X_test_list,  T_test_list,  test_orig_indices = [], [], []

for label in range(10):
    idx = np.where(T_all == label)[0]
    X_train_list.append(X_all[idx[:100]])
    T_train_list.append(T_all[idx[:100]])
    X_test_list.append(X_all[idx[100:120]])
    T_test_list.append(T_all[idx[100:120]])
    test_orig_indices.extend(idx[100:120].tolist())

X_train = np.concatenate(X_train_list); T_train = np.concatenate(T_train_list)
X_test  = np.concatenate(X_test_list);  T_test  = np.concatenate(T_test_list)
```

### `/predict` に貼り付ける CSV を作る

```python
results_df = pd.DataFrame({
    'Test_Sample_ID':    range(len(T_test)),
    'Original_CSV_Row':  test_orig_indices,
    'Actual Label':      T_test,
    'Predicted Label':   predictions,
    'Correct':           T_test == predictions,
})
print(results_df.to_csv(index=False))
```

出力をそのまま `/predict` のテキストエリアに貼り付ければ、誤分類が画像付きで一覧できます。

---

## API

| メソッド | パス | 説明 |
|----|----|----|
| `GET`  | `/`         | 入力ページ |
| `GET`  | `/edit`     | 編集ページ |
| `GET`  | `/predict`  | 予測結果ビュー |
| `GET`  | `/counts`   | ラベル別件数 `{"counts": [n0..n9]}` |
| `GET`  | `/data`     | 全サンプル `{"items": [{i, label, pixels[144]}]}` |
| `POST` | `/save`     | `{"label": int, "pixels": [0|1]*144}` を追記 |
| `POST` | `/delete`   | `{"indices": [int, ...]}` を削除 |

CSV への書き込み・削除は `threading.Lock` で直列化しています(3 人同時アクセス想定)。

---

## ファイル構成

```
.
├── server.py        # HTTP サーバ (port 8086)
├── index.html       # 入力ページ
├── edit.html        # 編集ページ
├── predict.html     # 予測結果ビュー
├── dataset.csv      # 蓄積データ
└── README.md
```
