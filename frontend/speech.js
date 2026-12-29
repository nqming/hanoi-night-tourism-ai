/* Turns an answer into something a speech engine reads well: hours, prices and dates become words, and
   foreign names are handed to a voice of their own language. Pure functions, no page access. */

const VI_SYLLABLE = new RegExp(
  "^(?:ngh|ng|nh|gh|gi|kh|ph|qu|th|tr|ch|[bcdghklmnprstvx])?(?:" +
    "a|ac|ach|ai|am|an|ang|anh|ao|ap|at|au|ay|e|ec|ech|em|en|eng|enh|eo|ep|et|eu|" +
    "i|ia|ich|iec|iem|ien|ieng|iep|iet|ieu|im|in|inh|ip|it|iu|" +
    "o|oa|oac|oach|oai|oam|oan|oang|oanh|oat|oay|oc|oe|oen|oeo|oet|oi|om|on|ong|ooc|op|ot|" +
    "u|ua|uan|uang|uanh|uat|uay|uc|ue|uech|uenh|ui|um|un|ung|uo|uoc|uoi|uom|uon|uong|uop|uot|uou|up|ut|uu|" +
    "uy|uya|uych|uyen|uyet|uynh|uyt|uyu|y|yem|yen|yeng|yet|yeu)$"
);

/* English words that look like Vietnamese syllables; they follow the English words beside them */
const EITHER_LANGUAGE = new Set(
  "the of to in on at by a my me up no go so co hut gem top pan sun hot man men can cat pho".split(" ")
);

/* How Vietnamese speakers say common loanwords; used when the word stands alone in a Vietnamese sentence */
const LOANWORDS = {
  cafe: "cà phê", coffee: "cóp phi", bar: "ba", pub: "pắp", club: "cờ lắp", tour: "tua", show: "sô",
  pizza: "pít da", buffet: "búp phê", cocktail: "cốc tai", bistro: "bít trô", studio: "xờ tu đi ô",
  acoustic: "a cút tíc", jazz: "gia", lotte: "lốt tê", hanoi: "Hà Nội", vietnam: "Việt Nam", wifi: "oai phai",
};

const plainLetters = (word) =>
  word.toLowerCase().normalize("NFD").replace(/\p{M}/gu, "").replace(/đ/g, "d");

function wordLanguage(word) {
  const plain = plainLetters(word);
  if (!VI_SYLLABLE.test(plain)) return "en";
  if (plain !== word.toLowerCase()) return "vi"; // has Vietnamese accents
  return plain.length === 1 || EITHER_LANGUAGE.has(plain) ? "either" : "plain";
}

const viClock = (h, m) => `${Number(h) % 24} giờ${Number(m) ? ` ${Number(m)}` : ""}`;
const enClock = (h, m) =>
  `${Number(h) % 12 || 12}${Number(m) ? `:${m}` : ""} ${Number(h) % 24 < 12 ? "AM" : "PM"}`;

function viMoney(amount) {
  const millions = Math.floor(amount / 1e6);
  const thousands = Math.floor((amount % 1e6) / 1000);
  const rest = amount % 1000;
  return [millions && `${millions} triệu`, thousands && `${thousands} nghìn`, rest || (!amount && "0")]
    .filter(Boolean).join(" ") + " đồng";
}

function wordsForSpeech(markdown, lang) {
  const vi = lang === "vi";
  const clock = vi ? viClock : enClock;
  const toNumber = (digits) => Number(digits.replace(/[.,]/g, ""));
  return String(markdown || "")
    .normalize("NFC")
    .replace(/\*\*(.+?)\*\*/g, "$1")
    .replace(/\*(.+?)\*/g, "$1")
    .replace(/`(.+?)`/g, "$1")
    .replace(/\p{Extended_Pictographic}|[\uFE0F\u200D•]/gu, " ")
    .replace(/^\s*(\d+)\.\s+/gm, vi ? "Số $1, " : "Number $1, ")
    .replace(/(?<!\d)24\/7(?!\d)/g, vi ? "cả ngày đêm" : "all day and night")
    .replace(
      /(?:(mở|từ|khoảng|open|from|for)\s+)?(?<!\d)(\d{1,2}):(\d{2})\s*[–-]\s*(\d{1,2}):(\d{2})(?!\d)/giu,
      (_all, before, h1, m1, h2, m2) => {
        const from = /^(từ|khoảng|from|for)$/i.test(before || "") ? "" : vi ? "từ " : "from ";
        return `${before ? `${before} ` : ""}${from}${clock(h1, m1)} ${vi ? "đến" : "to"} ${clock(h2, m2)}`;
      }
    )
    .replace(/(?<!\d)(\d{1,2}):(\d{2})(?!\d| [AP]M)/g, (_all, h, m) => clock(h, m))
    .replace(/(?<!\d)(\d{1,2})[hg](\d{2})?(?![\p{L}\d])/gu, (_all, h, m) => (vi ? (m ? viClock(h, m) : `${h} giờ`) : m ? enClock(h, m) : `${h} hours`))
    .replace(/(\d{1,3}(?:[.,]\d{3})+|\d+)\s*(?:đồng|đ|₫|VND)(?!\p{L})/giu, (_all, digits) =>
      vi ? viMoney(toNumber(digits)) : `${toNumber(digits) ? `${toNumber(digits) / 1000} thousand` : 0} dong`
    )
    .replace(/(\d+)\s*k(?!\p{L})/giu, vi ? "$1 nghìn" : "$1 thousand")
    .replace(/(?<![\d/])(\d{1,2})\/(\d{1,2})(?![\d/])/g, vi ? "$1 tháng $2" : "$1/$2")
    .replace(/(\d)\s*km(?!\p{L})/giu, vi ? "$1 ki lô mét" : "$1 kilometers")
    .replace(/~\s*/g, vi ? "khoảng " : "about ")
    .replace(/\s+[-–—/]\s+|\s*[()]\s*/g, ", ")
    .replace(/[“”"]/g, " ")
    .replace(/,\s*(?=[,.:;!?])/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

/* Pieces of the answer, each with the language of the voice that should read it */
function speechSegments(markdown, lang, hasOtherVoice = true) {
  const text = wordsForSpeech(markdown, lang);
  const vi = lang === "vi";
  const words = [...text.matchAll(/[\p{L}\p{M}]+(?:['’&]\p{L}+)*/gu)].map((m) => ({
    start: m.index,
    end: m.index + m[0].length,
    word: m[0],
    kind: wordLanguage(m[0]),
  }));
  const isForeign = (w) => (vi ? w.kind === "en" : w.kind === "vi");
  const linked = (a, b) => a && b && /^[\s&]*$/.test(text.slice(a.end, b.start));

  const runs = [];
  words.forEach((w, i) => {
    if (!isForeign(w)) return;
    const last = runs[runs.length - 1];
    if (last && last.to >= i - 1 && linked(words[last.to], w)) last.to = i;
    else runs.push({ from: i, to: i });
    const run = runs[runs.length - 1];
    if (!vi) return;
    const reached = runs.length > 1 ? runs[runs.length - 2].to : -1;
    while (run.from - 1 > reached && words[run.from - 1].kind === "either" && linked(words[run.from - 1], words[run.from])) run.from--;
    while (words[run.to + 1]?.kind === "either" && linked(words[run.to], words[run.to + 1])) run.to++;
  });

  const segments = [];
  const add = (piece, pieceLang) => {
    const last = segments[segments.length - 1];
    if (last && last.lang === pieceLang) last.text += piece;
    else segments.push({ text: piece, lang: pieceLang });
  };
  let position = 0;
  for (const { from, to } of runs) {
    const [start, end] = [words[from].start, words[to].end];
    const said = text.slice(start, end);
    add(text.slice(position, start), lang);
    const loanword = vi && from === to && LOANWORDS[plainLetters(said)];
    if (loanword) add(loanword, lang);
    else if (hasOtherVoice) add(said, vi ? "en" : "vi");
    else add(said.replace(/\p{L}+/gu, (w) => (vi && LOANWORDS[plainLetters(w)]) || w), lang);
    position = end;
  }
  add(text.slice(position), lang);
  return segments
    .map((s) => ({ lang: s.lang, text: s.text.replace(/(?<=\s)&(?=\s)/g, s.lang === "vi" ? "và" : "and").replace(/^[\s,.;:]+/, "").trim() }))
    .filter((s) => /[\p{L}\d]/u.test(s.text));
}

/* The clearest installed voice: neural ones (Edge, newer Windows, phones) before the older built-in ones */
function bestVoice(voices, lang) {
  const score = (v) =>
    (/natural|neural|premium|enhanced|siri/i.test(v.name) ? 4 : 0) +
    (/google/i.test(v.name) ? 2 : 0) +
    (/^en[-_]us/i.test(v.lang) ? 1 : 0);
  return voices
    .filter((v) => v.lang.toLowerCase().split(/[-_]/)[0] === lang)
    .sort((a, b) => score(b) - score(a))[0];
}
