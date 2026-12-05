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
  PREFILL_URL: 'https://docs.google.com/forms/d/e/1FAIpQLSfQ9QTMk024IeVmXs248L4ShDerfUbStlT9gcc96XaaSgaL_g/viewform?usp=pp_url&entry.1541371433=title&entry.1460922532=author&entry.1980854516=text&entry.112746766=url&entry.863325256=%E3%81%AF%E3%81%84&entry.1844287221=kind&entry.1815557543=id&entry.680036778=hash&entry.204619497=secret',
  CUT: 70   // 三行半の字数（scripts/build.py の CUT と同じにする）
};
