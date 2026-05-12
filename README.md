# ABUK Per Diem

UK出張日当 HMRC EIM05250 自動算出ツール（ABeam UK 内部利用）

## Quick start (利用者)

1. `dist/abuk-perdiem-v1.0.html` をダウンロード
2. ダブルクリックでブラウザで開く
3. Depart/Return 日時 + 訪問都市を入力 → Calculate
4. Print/Save PDF ボタンで PDF 化

## Build (開発者)

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -e ".[dev]"
python src/extract_hmrc.py         # 最新 HMRC データ取得
pytest                              # Python テスト
node --test tests/test_calc.mjs    # JS テスト
python src/inline_build.py         # スタンドアロン HTML 生成
```

## Source

- HMRC EIM05250: https://www.gov.uk/hmrc-internal-manuals/employment-income-manual/eim05250
- GOV.UK rate tables: https://www.gov.uk/guidance/expenses-rates-for-employees-travelling-outside-the-uk

## License

ABeam UK Internal Use Only
