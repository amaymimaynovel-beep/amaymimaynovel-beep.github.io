// boutou.jp の設定
//
// PREFILL_URL には、Google フォームの「事前入力した URL」を貼ります。
// 作り方：フォームの編集画面 → 右上の︙ → 「事前入力した URL を取得」で、
// 各質問に次の言葉を入力してから「リンクを取得」→「リンクをコピー」します。
//
//   タイトル         → title
//   作者名           → author
//   本文             → text
//   作品の場所       → url
//   掲載への同意     → 「はい」を選ぶ
//   種別             → kind
//   カードID         → id
//   合言葉ハッシュ   → hash
//   合言葉           → secret
//
window.BOUTOU_CONFIG = {
  PREFILL_URL: 'ここに事前入力した URL を貼ります',
  CUT: 70   // 三行半の字数（scripts/build.py の CUT と同じにする）
};
