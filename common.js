// 登録ページと編集ページで共通に使う道具
(function () {
  'use strict';
  const CFG = window.BOUTOU_CONFIG || {};
  const SALT = 'boutou.jp:';
  const ALPHA = 'abcdefghjkmnpqrstuvwxyz23456789';   // 見間違えやすい文字（0 o 1 l i）を除く

  const B = {};

  B.esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  // 本文を整える（scripts/build.py の clean と同じ規則）
  B.clean = (t) => String(t || '')
    .replace(/\r/g, '').replace(/　/g, '')
    .replace(/[ \t\n]+/g, ' ')
    .replace(/(?<=[^\x00-\x7F]) | (?=[^\x00-\x7F])/g, '')
    .trim();
  B.cut = (t) => B.clean(t).slice(0, CFG.CUT || 70);

  const SITES = [['kakuyomu.jp', 'カクヨム'], ['syosetu.com', '小説家になろう'], ['pixiv.net', 'pixiv'], ['note.com', 'note'], ['booth.pm', 'BOOTH'], ['alphapolis.co.jp', 'アルファポリス'], ['estar.jp', 'エブリスタ']];
  B.siteOf = (u) => { const h = SITES.find(([d]) => (u || '').includes(d)); return h ? h[1] : '作者のサイト'; };
  B.isUrl = (u) => /^https?:\/\/\S+\.\S+/i.test(u || '');

  // 推測できない合言葉を作る（例: k7pm-3xqa-r9tw-bn2e）
  B.makeSecret = () => {
    const a = new Uint32Array(16);
    crypto.getRandomValues(a);
    let s = '';
    a.forEach((v, i) => { s += ALPHA[v % ALPHA.length]; if (i % 4 === 3 && i < 15) s += '-'; });
    return s;
  };
  B.normSecret = (s) => String(s || '').toLowerCase().replace(/[^a-z0-9]/g, '');
  B.makeId = () => {
    const a = new Uint32Array(10);
    crypto.getRandomValues(a);
    return Array.from(a, (v) => ALPHA[v % ALPHA.length]).join('');
  };

  // 合言葉を元に戻せない値（SHA-256）にする。Apps Script 側と同じ計算。
  B.hashSecret = async (secret) => {
    if (!(window.crypto && crypto.subtle)) throw new Error('https:// で始まるアドレスで開き直してください');
    const data = new TextEncoder().encode(SALT + B.normSecret(secret));
    const buf = await crypto.subtle.digest('SHA-256', data);
    return Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, '0')).join('');
  };

  // 事前入力 URL から、フォームの送り先と各質問の番号を読み取る
  B.form = () => {
    let u;
    try { u = new URL(CFG.PREFILL_URL); } catch (e) { return null; }
    const action = u.origin + u.pathname.replace(/\/viewform$/, '/formResponse');
    const map = {};
    const names = { title: 'title', author: 'author', text: 'text', url: 'url', kind: 'kind', id: 'id', hash: 'hash', secret: 'secret', 'はい': 'agree' };
    u.searchParams.forEach((v, k) => { if (k.startsWith('entry.') && names[v]) map[names[v]] = k; });
    if (!map.title || !map.text || !map.url) return null;
    return { action, map };
  };

  // フォームに送る。Google の返事は読めないので、送れたことだけを確かめる。
  B.send = async (values) => {
    const f = B.form();
    if (!f) throw new Error('config.js の PREFILL_URL が正しく設定されていません');
    const body = new URLSearchParams();
    Object.entries(values).forEach(([k, v]) => {
      if (k === 'agree' && f.map.agree) body.append(f.map.agree, 'はい');
      else if (f.map[k] && v !== undefined && v !== null && v !== '') body.append(f.map[k], v);
    });
    await fetch(f.action, { method: 'POST', mode: 'no-cors', body });
  };

  window.Boutou = B;
})();
