/* ============================================
   QURANIQ - LETTER HELP (Harf by Harf)
   Opt-in help for players who are new to Arabic letters: a Latin label on
   every key, the letter's sound on tap, and its name on a long press.
   It never touches the game: no moons, no score, no leaderboard flag.
   While it is off the keyboard is exactly what harf.js draws.
   ============================================ */

const LETTER_HELP_KEY = 'quraniq_letter_help';          // '1' = on
const LETTER_HELP_TIP_KEY = 'quraniq_letter_help_tip';  // '1' = tip dismissed
const LETTER_AUDIO_DIR = 'data/audio/letters/';
const LETTER_HOLD_MS = 500;       // same as the Connections tiles
const LETTER_HOLD_SLOP = 10;      // px a finger may drift before the hold is off
const LETTER_CARD_MS = 4000;

/* key: [clip, Latin label, Arabic name, transliterated name, what it sounds like]
   The clip names are fixed: a better recording replaces the file of the same
   name (see data/audio/letters/manifest.json). */
const HARF_LETTERS = {
    'ا': ['alif', 'ā', 'ألف', 'alif', 'long aa, as in father'],
    'ب': ['ba', 'b', 'باء', 'bāʾ', 'b as in book'],
    'ت': ['ta', 't', 'تاء', 'tāʾ', 't as in ten'],
    'ث': ['tha', 'th', 'ثاء', 'thāʾ', 'th as in think'],
    'ج': ['jeem', 'j', 'جيم', 'jīm', 'j as in jam'],
    'ح': ['hha', 'ḥ', 'حاء', 'ḥāʾ', 'No English match. A strong, breathy h from the middle of the throat'],
    'خ': ['kha', 'kh', 'خاء', 'khāʾ', 'No English match. Like the ch in Scottish “loch”'],
    'د': ['dal', 'd', 'دال', 'dāl', 'd as in day'],
    'ذ': ['dhal', 'dh', 'ذال', 'dhāl', 'th as in this'],
    'ر': ['ra', 'r', 'راء', 'rāʾ', 'a tapped r, as in Spanish “pero”'],
    'ز': ['zay', 'z', 'زاي', 'zāy', 'z as in zoo'],
    'س': ['seen', 's', 'سين', 'sīn', 's as in see'],
    'ش': ['sheen', 'sh', 'شين', 'shīn', 'sh as in she'],
    'ص': ['saad', 'ṣ', 'صاد', 'ṣād', 'a heavy s, a little like the s in saw'],
    'ض': ['daad', 'ḍ', 'ضاد', 'ḍād', 'No exact English match. A heavy d, from the side of the tongue'],
    'ط': ['taa-heavy', 'ṭ', 'طاء', 'ṭāʾ', 'a heavy t, a little like the t in tall'],
    'ظ': ['zaa-heavy', 'ẓ', 'ظاء', 'ẓāʾ', 'No exact English match. A heavy version of the th in this'],
    'ع': ['ain', 'ʿ', 'عين', 'ʿayn', 'No English match. A squeezed sound from the middle of the throat'],
    'غ': ['ghain', 'gh', 'غين', 'ghayn', 'No English match. A soft gargle, close to a French r'],
    'ف': ['fa', 'f', 'فاء', 'fāʾ', 'f as in fish'],
    'ق': ['qaf', 'q', 'قاف', 'qāf', 'No English match. A k made far back in the throat'],
    'ك': ['kaf', 'k', 'كاف', 'kāf', 'k as in kite'],
    'ل': ['lam', 'l', 'لام', 'lām', 'l as in leaf'],
    'م': ['meem', 'm', 'ميم', 'mīm', 'm as in moon'],
    'ن': ['noon', 'n', 'نون', 'nūn', 'n as in noon'],
    'ه': ['ha', 'h', 'هاء', 'hāʾ', 'h as in hat'],
    'و': ['waw', 'w', 'واو', 'wāw', 'w as in we. Also the long oo in moon'],
    'ي': ['ya', 'y', 'ياء', 'yāʾ', 'y as in yes. Also the long ee in see'],
    'ء': ['hamza', 'ʾ', 'همزة', 'hamzah', 'the catch in the middle of uh-oh'],
    'أ': ['hamza-above-alif', 'ʾa', 'ألف بهمزة فوقها', 'alif with hamzah above', 'a short a after a small catch. Sometimes u'],
    'إ': ['hamza-below-alif', 'ʾi', 'ألف بهمزة تحتها', 'alif with hamzah below', 'i as in if'],
    'آ': ['alif-madda', 'ʾā', 'ألف مدّة', 'alif maddah', 'a small catch, then a long aa'],
    'ؤ': ['hamza-on-waw', 'ʾ', 'همزة على واو', 'hamzah on wāw', 'the catch in uh-oh, not a w'],
    'ئ': ['hamza-on-ya', 'ʾ', 'همزة على ياء', 'hamzah on yāʾ', 'the catch in uh-oh, not a y'],
    'ى': ['alif-maqsura', 'ā', 'ألف مقصورة', 'alif maqṣūrah', 'long aa at the end of a word. No dots, so not a y'],
    'ة': ['ta-marbuta', 'ah', 'تاء مربوطة', 'tāʾ marbūṭah', 'ah at the end of a word. Said as t when you read on']
};

const letterHelp = {
    on: localStorage.getItem(LETTER_HELP_KEY) === '1',
    press: null,       // the finger on a key: { key, x, y, timer, held }
    cardTimer: 0
};

// ==================== SOUND ====================
/* Web Audio, not <audio>: iOS only lets sound start inside a tap, and the hold
   timer is not one. A context resumed by any earlier tap may play at any time. */
const letterAudio = { ctx: null, clips: {}, source: null, turn: 0 };

/** Call inside a tap. Creates or wakes the audio context and fetches the clips. */
function unlockLetterAudio() {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!letterHelp.on || !Ctx) return;
    if (!letterAudio.ctx) {
        // Without this, iPhones mute Web Audio when the ring switch is on silent
        try { if (navigator.audioSession) navigator.audioSession.type = 'playback'; } catch { /* optional */ }
        letterAudio.ctx = new Ctx();
        Object.keys(HARF_LETTERS).forEach(key => loadLetterClip(key).catch(() => { })); // retried on tap
    }
    if (letterAudio.ctx.state !== 'running') letterAudio.ctx.resume().catch(() => { });
}

function loadLetterClip(key) {
    const file = HARF_LETTERS[key][0];
    const clips = letterAudio.clips;
    if (!clips[file]) {
        clips[file] = fetch(`${LETTER_AUDIO_DIR}${file}.mp3`)
            .then(r => { if (!r.ok) throw new Error(`Letter clip ${file}: ${r.status}`); return r.arrayBuffer(); })
            // Callback form: older Safari has no promise version
            .then(data => new Promise((ok, no) => letterAudio.ctx.decodeAudioData(data, ok, no)));
        clips[file].catch(() => { delete clips[file]; });
    }
    return clips[file];
}

/** Say the letter. Falls back to the phone's Arabic voice, then to the card. */
async function sayLetter(key) {
    const turn = ++letterAudio.turn;
    const asked = Date.now();
    try {
        unlockLetterAudio();
        if (!letterAudio.ctx) throw new Error('No Web Audio');
        const clip = await loadLetterClip(key);
        // First touch after opening the page: sound is allowed once the finger lifts
        if (letterAudio.ctx.state !== 'running') await letterAudio.ctx.resume();
        if (turn !== letterAudio.turn || Date.now() - asked > 3000) return; // a newer key, or too late
        if (letterAudio.source) letterAudio.source.stop();
        const source = letterAudio.ctx.createBufferSource();
        source.buffer = clip;
        source.connect(letterAudio.ctx.destination);
        source.start();
        letterAudio.source = source;
    } catch (e) {
        console.warn('Letter clip not played:', e);
        if (turn !== letterAudio.turn) return;
        const voices = window.speechSynthesis ? window.speechSynthesis.getVoices() : [];
        if (voices.some(v => v.lang.startsWith('ar'))) speakWithTTS(/[اآى]/.test(key) ? 'آ' : key === 'إ' ? 'إِ' : key === 'ة' ? 'أَهْ' : key + '\u064E');
        else showLetterCard(key);
    }
}

// ==================== CARD ====================
/** "ثاء · thāʾ · th as in think", floating just above the keyboard. */
function showLetterCard(key) {
    const kb = document.getElementById('harf-keyboard');
    if (!kb) return;
    hideLetterCard();
    const [, , name, translit, sound] = HARF_LETTERS[key];
    const card = document.createElement('div');
    card.id = 'letter-card';
    card.className = 'letter-card';
    card.dir = 'ltr';
    card.innerHTML = `<span class="letter-card-key" lang="ar">${key}</span>
        <span class="letter-card-text"><b><bdi lang="ar">${name}</bdi> · ${translit}</b><span>${sound}</span></span>`;
    kb.appendChild(card);
    announce(`${translit}. ${sound}`);
    letterHelp.cardTimer = setTimeout(hideLetterCard, LETTER_CARD_MS);
}

function hideLetterCard() {
    clearTimeout(letterHelp.cardTimer);
    document.getElementById('letter-card')?.remove();
}

// ==================== KEYS ====================
/** Add or remove the Latin labels. The keys stay, so their colours do too. */
function applyLetterHelp() {
    const kb = document.getElementById('harf-keyboard');
    if (!kb || (!letterHelp.on && !kb.classList.contains('letter-help'))) return;
    kb.classList.toggle('letter-help', letterHelp.on);
    if (!letterHelp.on) hideLetterCard();
    kb.querySelectorAll('.key').forEach(btn => {
        const key = btn.id.replace(/^hk-/, '');
        const letter = HARF_LETTERS[key];
        if (!letter) return; // Enter, Delete
        if (letterHelp.on) {
            btn.innerHTML = `<span class="key-letter">${key}</span><span class="key-latin${/^[ʾʿ]$/.test(letter[1]) ? ' is-mark' : ''}" aria-hidden="true">${letter[1]}</span>`;
            btn.setAttribute('aria-label', `${key}, ${letter[3]}: ${letter[4]}`);
        } else {
            btn.textContent = key;
            btn.setAttribute('aria-label', key);
        }
    });
    if (letterHelp.on && !kb.dataset.letterHelpBound) bindLetterHelp(kb);
}

/** One set of listeners on the keyboard, added the first time help is turned on. */
function bindLetterHelp(kb) {
    kb.dataset.letterHelpBound = '1';
    const keyOf = (e) => {
        const key = letterHelp.on && e.target.closest('.key')?.id.replace(/^hk-/, '');
        return key && HARF_LETTERS[key] ? key : null;
    };
    const endPress = () => clearTimeout(letterHelp.press?.timer);

    kb.addEventListener('pointerdown', (e) => {
        endPress();
        letterHelp.press = null;
        const key = keyOf(e);
        if (!key || !e.isPrimary || e.button !== 0) return;
        const press = { key, x: e.clientX, y: e.clientY, held: false };
        press.timer = setTimeout(() => {
            press.held = true;
            showLetterCard(key);
            sayLetter(key);
        }, LETTER_HOLD_MS);
        letterHelp.press = press;
    });
    kb.addEventListener('pointermove', (e) => {
        const p = letterHelp.press;
        if (p && Math.hypot(e.clientX - p.x, e.clientY - p.y) > LETTER_HOLD_SLOP) endPress();
    });
    ['pointerup', 'pointercancel', 'pointerleave'].forEach(type => kb.addEventListener(type, endPress));
    kb.addEventListener('contextmenu', (e) => { if (letterHelp.on) e.preventDefault(); });

    // Capture: runs before the key's own click, which types the letter
    kb.addEventListener('click', (e) => {
        if (!letterHelp.on) return;
        // The click that ends a hold. A keyboard press (detail 0) is never one.
        if (letterHelp.press?.held && e.detail !== 0) {
            letterHelp.press = null;
            e.stopPropagation();
            return;
        }
        hideLetterCard();
        const key = keyOf(e);
        if (key) sayLetter(key);
    }, true);
}

// ==================== SWITCH AND TIP ====================
/** Turn help on or off. Called from a tap, which is what lets iOS play sound later. */
function setLetterHelp(on) {
    letterHelp.on = on;
    localStorage.setItem(LETTER_HELP_KEY, on ? '1' : '0');
    if (on) unlockLetterAudio();
    applyLetterHelp();
    renderLetterHelpSwitch();
    renderLetterHelpTip();
    if (typeof scheduleHarfFit === 'function') scheduleHarfFit();
    showToast(on ? 'Letter help is on. Hold a key to hear it without typing' : 'Letter help is off', 2600);
}

function renderLetterHelpSwitch() {
    document.getElementById('letter-help-switch')?.setAttribute('aria-checked', letterHelp.on ? 'true' : 'false');
}

/** True until a Harf game has been finished, won or lost. */
function isNewToHarf() {
    return !app.stats.harf?.played && !harf.gameOver &&
        !Object.keys(app.state).some(k => k.startsWith('harf_') && app.state[k]?.gameOver);
}

/** One line above the board, only for players who have never finished a game. */
function renderLetterHelpTip() {
    const board = document.getElementById('harf-board');
    let tip = document.getElementById('letter-help-tip');
    const show = board && !letterHelp.on && localStorage.getItem(LETTER_HELP_TIP_KEY) !== '1' && isNewToHarf();
    if (!show) {
        tip?.remove();
        return;
    }
    if (tip) return;
    tip = document.createElement('div');
    tip.id = 'letter-help-tip';
    tip.className = 'letter-help-tip';
    tip.innerHTML = `<span>New to Arabic letters? <button type="button" class="letter-help-tip-on">Turn on Letter help</button></span>
        <button type="button" class="letter-help-tip-close" aria-label="Dismiss">&times;</button>`;
    tip.querySelector('.letter-help-tip-on').addEventListener('click', () => setLetterHelp(true));
    tip.querySelector('.letter-help-tip-close').addEventListener('click', () => {
        localStorage.setItem(LETTER_HELP_TIP_KEY, '1');
        renderLetterHelpTip();
        scheduleHarfFit();
    });
    board.before(tip); // not above the keyboard, which covers it on a small phone
}

document.addEventListener('DOMContentLoaded', () => {
    renderLetterHelpSwitch();
    document.getElementById('letter-help-switch')?.addEventListener('click', () => setLetterHelp(!letterHelp.on));
    // Help left on from last time: the first tap anywhere wakes the sound, and
    // later ones revive it after a call or a trip to another app
    ['touchend', 'click', 'keydown'].forEach(type => document.addEventListener(type, () => {
        if (letterHelp.on && letterAudio.ctx?.state !== 'running') unlockLetterAudio();
    }, { capture: true, passive: true }));
});
