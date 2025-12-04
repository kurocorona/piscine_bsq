# Peatix Event Automation

Peatixイベント複製を自動化するPython + Playwrightスクリプト。

## 概要

週3回のセミナー開催を効率化するため、既存イベント（マスター）を複製し、日付・画像を更新する処理を自動化します。

## 機能

- Peatixへの自動ログイン（Cookie再利用）
- イベントの自動複製
- 日付の自動更新
- カバー画像の自動アップロード
- DRYRUNモード（確認のみ）

## ディレクトリ構成

```
peatix_automation/
├── auth.py              # 認証情報保存スクリプト
├── duplicate.py         # イベント複製スクリプト
├── requirements.txt     # Python依存ライブラリ
├── state.json          # 認証情報（自動生成）
├── log/                # 実行ログ
│   └── old/            # 古いログの退避先
└── thumbnail/          # アップロード画像
    └── [イベント名]/
        └── compressed_image.jpg
```

## セットアップ

### 1. Python環境の準備

```bash
# 仮想環境の作成（推奨）
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 依存ライブラリのインストール
pip install -r requirements.txt

# Playwrightブラウザのインストール
playwright install chromium
```

### 2. 認証情報の保存

初回のみ、手動でPeatixにログインして認証情報を保存します。

```bash
python auth.py
```

1. ブラウザが開きます
2. Peatixにログインしてください
3. ダッシュボードが表示されたら、ターミナルでEnterを押す
4. `state.json`が生成されます

### 3. 画像の準備

複製時に使用する画像を配置します。

```bash
mkdir -p thumbnail/"イベント名"
cp your_image.jpg thumbnail/"イベント名"/compressed_image.jpg
```

## 使い方

### 基本的な実行

```bash
python duplicate.py
```

### オプション

```bash
# DRYRUNモード（確認のみ、実際に複製しない）
python duplicate.py --dry-run

# 別のイベントを複製
python duplicate.py --event "別のイベント名"

# ヘッドレスモード（画面非表示で高速実行）
python duplicate.py --headless

# グループIDを指定
python duplicate.py --group "12345678"
```

### 認証情報の確認

```bash
python auth.py --verify
```

## 設定のカスタマイズ

`duplicate.py`の`Config`クラスで設定を変更できます：

```python
@dataclass
class Config:
    headless: bool = False        # True: 画面非表示
    group_id: str = "11860952"    # 対象グループID
    search_keyword: str = "..."   # 複製元イベント名
```

## トラブルシューティング

### 「state.json が見つかりません」

`auth.py`を実行して認証情報を保存してください。

### 「ログイン有効期限切れ」

`auth.py`を再実行して認証情報を更新してください。

### 「イベントが見つかりません」

- `search_keyword`（イベント名）が正しいか確認
- `group_id`が正しいか確認
- イベントが「編集中」タブに存在するか確認

### UI要素が見つからない

PeatixのUI変更により、セレクタが機能しなくなることがあります。
`log/`ディレクトリのスクリーンショット・HTMLを確認し、セレクタを修正してください。

## 注意事項

- **利用規約の遵守**: 過度な自動化はアカウント停止のリスクがあります
- **待機時間**: スクリプトにはランダムな待機時間が含まれています
- **1日の上限**: 1日3〜5件程度に留めることを推奨

## ライセンス

Private Use Only
