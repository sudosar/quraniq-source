/* ============================================
   QURANIQ - AYAH SCRAMBLE GAME (ARABIC)
   ============================================
   Players arrange scrambled Arabic word segments
   of a Quranic verse into the correct order.

   Hint system:
     - FREE: Theme hint always visible at top
     - Hint 1 (1 moon): Reveal all English translations as tooltips
     - Hint 2 (1 moon): Lock one segment into correct position
     - Hint 3 (1 moon): Lock another segment into correct position

   Interaction (#300): one numbered space per part of the verse.
     - Tap a part to pick it up, tap a space to put it there
     - A filled space swaps with the part being moved
     - Or drag with a finger / mouse: at once by the grip, after a
       short press anywhere else on the part (a quick swipe scrolls)
     - Undo steps back through moves, including Start over
   ============================================ */

const scr = {
    puzzle: null,
    placed: [],          // one entry per space; null = empty
    available: [],
    moves: 0,           // wrong guesses only
    maxMoves: 15,
    hintsUsed: 0,
    maxHints: 3,
    translationsRevealed: false,  // hint 1: all translations shown
    lockedPositions: {},          // index -> word for locked segments
    gameOver: false,
    won: false,
    lastChecked: null,   // prevent duplicate deductions
    marks: {},           // space -> right/wrong at the last check, until that space changes
    held: null,          // part picked up: { zone: 'slot' | 'pool', i }
    note: '',            // one-off guide message, cleared by the next action
    history: [],         // arrangements to undo to (this visit only)
    bound: false
};

function initScramble() {
    loadDailyWithHolding(
        'daily_scramble.json',
        'scramble-game',
        'Tarteeb',
        (puzzle) => {
            scr.puzzle = puzzle;
            setupScrambleGame();
        }
    );
}

async function loadDailyScramble() {
    const today = new Date().toISOString().slice(0, 10);
    const resp = await fetch(`data/daily_scramble.json?t=${today}`);
    if (!resp.ok) throw new Error('No daily scramble');
    const data = await resp.json();
    if (!data.generated || !data.puzzle || data.date !== today) {
        throw new Error('Daily scramble not available or stale');
    }
    return data.puzzle;
}

function setupScrambleGame() {
    scr.maxMoves = Math.max(scr.puzzle.words.length, 3);
    scr.maxHints = 3;  // always 3: translations, lock, lock

    // Check saved state — discard state saved for a different puzzle date
    // (#276: a stale puzzle solved before the fresh one published was
    // restored against the new puzzle and scored all wrong).
    let saved = app.state[`scr_${app.dayNumber}`];
    if (saved && !savedStateMatchesPuzzle(saved)) {
        delete app.state[`scr_${app.dayNumber}`];
        saveState(app.state);
        saved = null;
    }
    if (saved) {
        scr.placed = saved.placed || [];
        scr.available = saved.available || [];
        scr.moves = saved.moves || 0;
        scr.hintsUsed = saved.hintsUsed || 0;
        scr.translationsRevealed = saved.translationsRevealed || false;
        scr.lockedPositions = saved.lockedPositions || {};
        scr.gameOver = saved.gameOver || false;
        scr.won = saved.won || false;
        scr.lastChecked = saved.lastChecked || null;
        scr.marks = saved.marks || {};
    } else {
        scr.available = shuffle([...scr.puzzle.words]);
        scr.placed = [];
        scr.translationsRevealed = false;
        scr.lockedPositions = {};
        scr.lastChecked = null;
        scr.marks = {};
    }
    // Progress saved before there were numbered spaces is a shorter list
    while (scr.placed.length < scr.puzzle.words.length) scr.placed.push(null);
    scr.held = null;
    scr.note = '';
    scr.history = [];

    bindScramble();
    renderScramble();

    // Restore View Results button for completed games
    if (scr.gameOver && scr.placed.some(Boolean)) {
        showScrResult(true);
    }
}

/** Listeners sit on containers that are never replaced, so rendering can't lose them. */
function bindScramble() {
    if (scr.bound) return;
    scr.bound = true;
    document.getElementById('scramble-hint').addEventListener('click', useScrambleHint);
    document.getElementById('scramble-undo').addEventListener('click', undoScramble);
    document.getElementById('scramble-reset').addEventListener('click', resetScramble);
    const checkBtn = document.getElementById('scramble-check');
    checkBtn.addEventListener('click', checkScramble);
    onBlockedPress(checkBtn.parentElement, 'scramble-check', explainBlockedCheck);

    ['scramble-dropzone', 'scramble-words'].forEach(id => {
        const zone = document.getElementById(id);
        zone.addEventListener('click', (e) => {
            if (!scrSuppressClick) scrTap(scrPartAt(e.target));
        });
        zone.addEventListener('keydown', (e) => {
            if ((e.key === 'Enter' || e.key === ' ') && scrPartAt(e.target)) {
                e.preventDefault();
                scrTap(scrPartAt(e.target));
            } else if (e.key === 'Escape' && scr.held) {
                scr.held = null;
                renderScramble();
            }
        });
        zone.addEventListener('pointerdown', scrPointerDown);
        // A long press must not open the browser menu over the part
        zone.addEventListener('contextmenu', (e) => { if (scrDrag) e.preventDefault(); });
    });
    document.addEventListener('visibilitychange', () => scrDragEnd(false));
}

const scrPlacedCount = () => scr.placed.filter(Boolean).length;
const scrSameSpot = (a, b) => !!a && !!b && a.zone === b.zone && a.i === b.i;
const scrWordAt = (spot) => (spot.zone === 'slot' ? scr.placed : scr.available)[spot.i];

function renderScramble() {
    // Reference
    const ref = scr.puzzle.reference;
    const refLink = refToQuranLink(ref);
    document.getElementById('scramble-reference').innerHTML = `${ref} <a href="${refLink}" target="_blank" class="context-btn" title="View Context on Sabaq.net">📖</a>`;

    // Free theme hint — always visible
    let themeEl = document.getElementById('scramble-theme-hint');
    if (!themeEl) {
        themeEl = document.createElement('div');
        themeEl.id = 'scramble-theme-hint';
        themeEl.className = 'scramble-theme-hint';
        const refEl = document.getElementById('scramble-reference');
        refEl.parentNode.insertBefore(themeEl, refEl.nextSibling);
    }
    if (scr.puzzle.hint) {
        themeEl.innerHTML = `<span class="theme-icon">💡</span> ${scr.puzzle.hint}`;
        themeEl.style.display = '';
    } else {
        themeEl.style.display = 'none';
    }

    // Crescent meter
    const scrMeterEl = document.getElementById('scr-crescent-meter');
    if (scrMeterEl) {
        const currentMoons = scr.gameOver && !scr.won ? 0 : Math.max(1, 5 - scr.hintsUsed - scr.moves);
        const crescents = Array.from({ length: 5 }, (_, i) =>
            `<span class="ded-moon ${i < currentMoons ? 'active' : 'spent'}">${i < currentMoons ? '\u{1F319}' : '\u{1F311}'}</span>`
        ).join('');
        const caption = scr.gameOver ? '' : '<div class="ded-meter-hint">Each hint or wrong check costs a \u{1F319}</div>';
        scrMeterEl.innerHTML = `<div class="ded-meter-row">${crescents}</div>${caption}`;
    }

    // Tries & hints left
    document.getElementById('scramble-moves').innerHTML =
        `Tries left: <span>${scr.maxMoves - scr.moves}</span> &nbsp;|&nbsp; Hints left: <span>${scr.maxHints - scr.hintsUsed}</span>`;

    const dropzone = document.getElementById('scramble-dropzone');
    const wordsEl = document.getElementById('scramble-words');
    const focusKey = dropzone.contains(document.activeElement) || wordsEl.contains(document.activeElement)
        ? document.activeElement.dataset.key : null;

    // Numbered spaces
    dropzone.replaceChildren(...scr.placed.map((word, i) => createSlotElement(word, i)));
    dropzone.classList.toggle('correct', scr.won);

    // Parts still to place, then the spot that takes a placed part back
    const back = document.createElement('div');
    back.className = 'scramble-return';
    back.dataset.zone = 'return';
    back.dataset.key = 'return';
    back.setAttribute('role', 'button');
    back.tabIndex = 0;
    back.textContent = 'Put it back here';
    wordsEl.replaceChildren(...scr.available.map((word, i) => createPoolElement(word, i)), back);

    // Buttons
    const total = scr.placed.length;
    const full = scrPlacedCount() === total;
    const checkBtn = document.getElementById('scramble-check');
    checkBtn.textContent = full ? 'Check my order' : `Place all ${total} parts to check`;
    checkBtn.disabled = !full || scr.gameOver;
    document.getElementById('scramble-undo').disabled = scr.gameOver || scr.history.length === 0;
    document.getElementById('scramble-reset').disabled = scr.gameOver
        || scr.placed.every((w, i) => !w || isLockedAt(i));

    const hintBtn = document.getElementById('scramble-hint');
    hintBtn.disabled = scr.gameOver || scr.hintsUsed >= scr.maxHints;
    if (scr.hintsUsed >= scr.maxHints) {
        hintBtn.textContent = 'No hints left';
    } else if (scr.hintsUsed === 0) {
        hintBtn.textContent = '💡 Hint: show the English';
    } else {
        hintBtn.textContent = '💡 Hint: put one part in place';
    }

    paintScrTargets();
    if (focusKey) document.querySelector(`#scramble-game [data-key="${focusKey}"]`)?.focus({ preventScroll: true });
}

function createPartBody(word) {
    const body = document.createElement('span');
    body.className = 'scramble-part-body';
    const text = document.createElement('span');
    text.className = 'scramble-word-text';
    text.lang = 'ar';
    text.textContent = word;
    body.appendChild(text);

    // English under the Arabic once hint 1 is used
    const translation = scr.translationsRevealed && (scr.puzzle.translations || [])[scr.puzzle.words.indexOf(word)];
    if (translation) {
        const hint = document.createElement('span');
        hint.className = 'scramble-word-hint';
        hint.dir = 'ltr';
        hint.textContent = translation;
        body.appendChild(hint);
    }
    return body;
}

function createGrip() {
    const grip = document.createElement('span');
    grip.className = 'scramble-grip';
    grip.setAttribute('aria-hidden', 'true');
    return grip;
}

/* A touch that is dragging a part must not scroll the page. The listener has to be
   on the part before the touch starts, or the browser won't wait for it. */
function blockScrollWhileDragging(el) {
    el.addEventListener('touchmove', (e) => {
        if (scrDrag && scrDrag.lifted && e.cancelable) e.preventDefault();
    }, { passive: false });
}

function createPoolElement(word, i) {
    const el = document.createElement('div');
    el.className = 'scramble-word';
    el.dataset.zone = 'pool';
    el.dataset.i = i;
    el.dataset.key = `pool${i}`;
    el.setAttribute('role', 'button');
    el.setAttribute('aria-label', `Pick up: ${word}`);
    el.tabIndex = 0;
    el.append(createPartBody(word), createGrip());
    blockScrollWhileDragging(el);
    return el;
}

function createSlotElement(word, i) {
    const el = document.createElement('div');
    const locked = isLockedAt(i);
    const mark = scr.gameOver ? (word === scr.puzzle.words[i] || scr.won) : scr.marks[i];
    el.className = 'scramble-slot' + (word ? ' filled' : '') + (locked ? ' locked' : '');
    el.dataset.zone = 'slot';
    el.dataset.i = i;
    el.dataset.key = `slot${i}`;

    const num = document.createElement('span');
    num.className = 'scramble-slot-num';
    num.textContent = i + 1;
    el.appendChild(num);

    let status = word ? '' : ', empty';
    if (word) {
        el.appendChild(createPartBody(word));
        if (locked) status = ', locked in its right place';
        else if (mark === true) status = ', in the right place';
        else if (mark === false) status = ', not here';
        if (status) {
            const tag = document.createElement('span');
            tag.className = 'scramble-slot-tag';
            tag.textContent = locked ? '🔒' : mark ? '✓' : '✗';
            el.appendChild(tag);
            el.classList.add(locked || mark ? 'correct-pos' : 'wrong-pos');
        }
        if (!locked && !scr.gameOver) {
            el.appendChild(createGrip());
            blockScrollWhileDragging(el);
        }
    } else {
        const empty = document.createElement('span');
        empty.className = 'scramble-slot-empty';
        el.appendChild(empty);
    }
    el.setAttribute('role', 'button');
    el.setAttribute('aria-label', `Space ${i + 1}${word ? `: ${word}` : ''}${status}`);
    if (scr.gameOver || locked) el.setAttribute('aria-disabled', 'true');
    else el.tabIndex = 0;
    return el;
}

/** Highlights the part being moved and where it can go, and says the next step. */
function paintScrTargets() {
    const dragging = !!(scrDrag && scrDrag.lifted);
    const moving = dragging ? scrDrag.from : scr.held;
    const over = dragging ? scrDrag.target : null;
    const game = document.getElementById('scramble-game');
    game.classList.toggle('is-moving', !!moving);
    game.classList.toggle('is-dragging', dragging);
    game.classList.toggle('is-returnable', !!moving && moving.zone === 'slot');

    game.querySelectorAll('[data-zone]').forEach(el => {
        const spot = { zone: el.dataset.zone, i: Number(el.dataset.i) };
        const mine = scrSameSpot(spot, moving);
        el.classList.toggle('held', mine && !dragging);
        el.classList.toggle('lifted', mine && dragging);
        if (spot.zone === 'return') {
            el.classList.toggle('drag-over', !!over && over.zone === 'return');
            return;
        }
        if (spot.zone === 'pool') {
            el.setAttribute('aria-pressed', String(mine));
            return;
        }
        el.classList.toggle('target', !!moving && !mine && !isLockedAt(spot.i));
        el.classList.toggle('drag-over', scrSameSpot(spot, over));
        const empty = el.querySelector('.scramble-slot-empty');
        if (empty) empty.textContent = moving ? (dragging ? 'Drop it here' : 'Tap to put it here') : `Part ${spot.i + 1} goes here`;
    });

    const guide = scrGuideText(moving, over, dragging);
    const guideEl = document.getElementById('scramble-guide-text');
    if (guideEl.innerHTML !== guide) guideEl.innerHTML = guide;
    document.getElementById('scramble-progress').textContent = `${scrPlacedCount()}\u00a0of\u00a0${scr.placed.length} placed`;
    document.getElementById('scramble-check').classList.toggle('ready',
        scrPlacedCount() === scr.placed.length && !moving && scr.lastChecked !== scr.placed.join('|'));
}

function scrGuideText(moving, over, dragging) {
    if (scr.gameOver) return scr.won ? '✨ <b>The verse is complete!</b>' : 'No tries left. See the full verse in the results.';
    if (over) return over.zone === 'return' ? 'Let go to <b>put it back</b>' : `Let go to put it in <b>space\u00a0${over.i + 1}</b>`;
    if (dragging) return 'Drag it to a <b>numbered space</b>';
    if (scr.note) return scr.note;
    if (moving) {
        return moving.zone === 'pool'
            ? 'Now tap the <b>numbered space</b> where it goes'
            : 'Tap another <b>numbered space</b> to move it there';
    }
    const wrong = Object.values(scr.marks).filter(m => m === false).length;
    if (scrPlacedCount() === scr.placed.length) {
        return wrong ? 'Tap a part marked <b>✗</b> to move it' : 'All placed! Tap <b>Check my order</b>';
    }
    return scrPlacedCount() === 0 ? '<b>Tap a part</b> of the verse below\u00a0↓' : 'Good. Now <b>tap the next part</b> below\u00a0↓';
}

/* ---- Moving parts ---- */
function scrPartAt(node) {
    const el = node.closest && node.closest('#scramble-game [data-zone]');
    return el ? { zone: el.dataset.zone, i: Number(el.dataset.i), el } : null;
}

function scrTap(spot) {
    if (!spot || scr.gameOver) return;
    const held = scr.held;
    scr.note = '';
    if (spot.zone === 'return') {
        if (held) scrReturn(held.i);
        return;
    }
    if (scrSameSpot(held, spot)) {
        scr.held = null;                       // tapped again: put it down
    } else if (spot.zone === 'pool') {
        scr.held = { zone: 'pool', i: spot.i };
    } else if (isLockedAt(spot.i)) {
        scr.note = `🔒 Space ${spot.i + 1} is already right. Choose another.`;
        renderScramble();
        nudge([getScrSlot(spot.i)]);
        return;
    } else if (held) {
        scrPlace(held, spot.i);
        return;
    } else if (scr.placed[spot.i]) {
        scr.held = { zone: 'slot', i: spot.i };
    } else {
        scr.note = 'First <b>tap a part</b> of the verse below\u00a0↓';
        renderScramble();
        nudge([getScrSlot(spot.i)]);
        scrShowNext();
        return;
    }
    renderScramble();
    if (scr.held) scrShowSpaces();
}

/** Puts a part in a space. Whatever was there trades places with it. */
function scrPlace(from, to) {
    scrRemember();
    const word = scrWordAt(from);
    const other = scr.placed[to];
    scr.placed[to] = word;
    if (from.zone === 'slot') {
        scr.placed[from.i] = other;
        delete scr.marks[from.i];
    } else {
        scr.available.splice(from.i, 1, ...(other ? [other] : []));
    }
    delete scr.marks[to];
    scrMoved();
    const landed = document.querySelectorAll('#scramble-dropzone .scramble-slot');
    landed[to].classList.add('just-placed');
    if (from.zone === 'slot' && other) landed[from.i].classList.add('just-placed');
    scrShowNext();
}

function scrReturn(i) {
    scrRemember();
    scr.available.push(scr.placed[i]);
    scr.placed[i] = null;
    delete scr.marks[i];
    scrMoved();
}

function scrMoved() {
    scr.held = null;
    scr.note = '';
    clearFeedback('scramble-feedback');
    saveScrState();
    renderScramble();
}

function scrRemember() {
    scr.history.push({ placed: [...scr.placed], available: [...scr.available], marks: { ...scr.marks } });
}

function undoScramble() {
    if (scr.gameOver || scr.history.length === 0) return;
    Object.assign(scr, scr.history.pop());
    scrMoved();
}

/* ---- Keep the next step on screen ---- */
function scrReveal(el, block) {
    if (!el) return;
    const top = document.getElementById('scramble-guide').getBoundingClientRect().bottom;
    const r = el.getBoundingClientRect();
    if (r.top >= top && r.bottom <= window.innerHeight) return;
    const room = window.innerHeight - top;
    const y = block === 'start' ? top + 10 : top + Math.max(10, (room - r.height) / 2);
    const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    window.scrollBy({ top: r.top - y, behavior: calm ? 'auto' : 'smooth' });
}

/** After picking a part up: make sure a space it can go to is in view. */
function scrShowSpaces() {
    const spaces = [...document.querySelectorAll('#scramble-dropzone .target')];
    scrReveal(spaces.find(el => !el.classList.contains('filled')) || spaces[0], 'start');
}

/** After placing: the next part to place, or the Check button. */
function scrShowNext() {
    if (scr.available.length === 0) {
        scrReveal(document.getElementById('scramble-check'));
        return;
    }
    const parts = [...document.querySelectorAll('#scramble-words .scramble-word')];
    if (!parts.some(el => el.getBoundingClientRect().bottom <= window.innerHeight)) scrReveal(parts[0]);
}

/* ---- Drag: finger, pen or mouse ---- */
const SCR_PRESS_MS = 180;   // press on the text before it lifts; a quicker swipe scrolls
const SCR_SLOP = 8;         // movement that still counts as a tap
let scrDrag = null;
let scrSuppressClick = false;

function scrPointerDown(e) {
    const spot = scrPartAt(e.target);
    if (scrDrag || scr.gameOver || !e.isPrimary || e.button !== 0) return;
    if (!spot || spot.zone === 'return' || !scrWordAt(spot) || (spot.zone === 'slot' && isLockedAt(spot.i))) return;
    const atOnce = e.pointerType === 'mouse' || !!e.target.closest('.scramble-grip');
    scrDrag = {
        id: e.pointerId, from: { zone: spot.zone, i: spot.i }, el: spot.el, atOnce,
        x0: e.clientX, y0: e.clientY, x: e.clientX, y: e.clientY,
        far: 0, lifted: false, clone: null, target: null, raf: 0,
        timer: atOnce ? 0 : setTimeout(scrLift, SCR_PRESS_MS)
    };
    document.addEventListener('pointermove', scrPointerMove);
    document.addEventListener('pointerup', scrPointerUp);
    document.addEventListener('pointercancel', scrPointerCancel);
}

function scrLift() {
    const d = scrDrag;
    const r = d.el.getBoundingClientRect();
    d.lifted = true;
    d.gy = d.y0 - r.top;
    d.clone = d.el.cloneNode(true);
    d.clone.removeAttribute('data-zone');
    d.clone.removeAttribute('data-key');
    d.clone.setAttribute('aria-hidden', 'true');
    d.clone.classList.add('scramble-clone');
    d.clone.classList.remove('held');
    // Stays in its column, leaving the numbers on the right uncovered
    d.clone.style.left = `${r.left}px`;
    d.clone.style.width = `${r.width - 44}px`;
    document.body.appendChild(d.clone);
    if (!d.atOnce && navigator.vibrate) navigator.vibrate(15);
    scr.note = '';
    scrDragFrame();
}

/** Runs each frame while dragging: follow the finger, scroll near the edges, aim. */
function scrDragFrame() {
    const d = scrDrag;
    if (!d || !d.lifted) return;
    d.clone.style.top = `${d.y - d.gy}px`;

    if (d.far > SCR_SLOP) {
        const top = document.getElementById('scramble-guide').getBoundingClientRect().bottom + 40;
        const bottom = window.innerHeight - 70;
        const push = d.y < top ? d.y - top : d.y > bottom ? d.y - bottom : 0;
        if (push) window.scrollBy(0, Math.max(-12, Math.min(12, push / 4)));
    }
    const target = d.far > SCR_SLOP ? scrDropTarget(d) : null;
    if (!d.painted || JSON.stringify(target) !== JSON.stringify(d.target)) {
        d.painted = true;
        d.target = target;
        paintScrTargets();
    }
    d.raf = requestAnimationFrame(scrDragFrame);
}

/** The space level with the finger; being a little outside the board still counts. */
function scrDropTarget({ x, y, from }) {
    const board = document.getElementById('scramble-dropzone').getBoundingClientRect();
    if (x < board.left - 40 || x > board.right + 40 || y < board.top - 40) return null;
    if (y > board.bottom + 12) return from.zone === 'slot' ? { zone: 'return', i: 0 } : null;
    let best = null, near = Infinity;
    document.querySelectorAll('#scramble-dropzone .scramble-slot').forEach((el, i) => {
        const r = el.getBoundingClientRect();
        const gap = Math.max(r.top - y, y - r.bottom, 0);
        if (gap < near) { near = gap; best = i; }
    });
    const spot = { zone: 'slot', i: best };
    return isLockedAt(best) || scrSameSpot(spot, from) ? null : spot;
}

function scrPointerMove(e) {
    const d = scrDrag;
    if (!d || e.pointerId !== d.id) return;
    d.x = e.clientX;
    d.y = e.clientY;
    d.far = Math.max(d.far, Math.hypot(d.x - d.x0, d.y - d.y0));
    if (d.lifted || d.far <= SCR_SLOP) return;
    if (d.atOnce) scrLift();
    else clearTimeout(d.timer);             // moved before the press: the page scrolls
}

function scrPointerUp(e) {
    if (!scrDrag || e.pointerId !== scrDrag.id) return;
    scrDrag.x = e.clientX;
    scrDrag.y = e.clientY;
    scrDragEnd(true);
}

function scrPointerCancel(e) {
    if (scrDrag && e.pointerId === scrDrag.id) scrDragEnd(false);
}

function scrDragEnd(drop) {
    const d = scrDrag;
    if (!d) return;
    clearTimeout(d.timer);
    cancelAnimationFrame(d.raf);
    document.removeEventListener('pointermove', scrPointerMove);
    document.removeEventListener('pointerup', scrPointerUp);
    document.removeEventListener('pointercancel', scrPointerCancel);
    const target = drop && d.lifted && d.far > SCR_SLOP ? scrDropTarget(d) : null;
    scrDrag = null;
    if (!d.lifted) return;                  // an ordinary tap: the click handles it

    d.clone.remove();
    scrSuppressClick = true;
    setTimeout(() => { scrSuppressClick = false; }, 50);
    if (!drop) {
        renderScramble();
    } else if (d.far <= SCR_SLOP) {
        scrTap({ ...d.from });              // a slow tap is still a tap
    } else if (target && target.zone === 'slot') {
        scrPlace(d.from, target.i);
    } else if (target) {
        scrReturn(d.from.i);
    } else {
        // Let go somewhere else: keep it picked up, so one tap finishes the move
        scr.held = d.from;
        renderScramble();
    }
}

/* ---- Helper: check if position is locked ---- */
function isLockedAt(index) {
    return scr.lockedPositions.hasOwnProperty(index.toString());
}

/* ---- NEW HINT SYSTEM ---- */
function useScrambleHint() {
    if (scr.gameOver || scr.hintsUsed >= scr.maxHints) return;
    clearFeedback('scramble-feedback');

    if (scr.hintsUsed === 0) {
        // Hint 1: Reveal ALL English translations at once
        useHintTranslations();
    } else {
        // Hint 2 & 3: Lock a segment into correct position
        useHintLockPosition();
    }
}

function useHintTranslations() {
    const translations = scr.puzzle.translations || [];
    if (translations.length === 0) {
        // No translations available — fall back to lock
        useHintLockPosition();
        return;
    }

    scr.hintsUsed++;
    scr.translationsRevealed = true;

    scr.held = null;
    scr.note = 'The <b>English</b> is now under each part';
    saveScrState();
    renderScramble();
}

function useHintLockPosition() {
    scr.hintsUsed++;
    scr.held = null;

    // First space that isn't locked yet gets its right part
    const words = scr.puzzle.words;
    const i = words.findIndex((_, n) => !isLockedAt(n));
    if (i >= 0) {
        if (scr.placed[i] !== words[i]) {
            const displaced = scr.placed[i];
            const inPool = scr.available.indexOf(words[i]);
            if (inPool >= 0) {
                scr.available.splice(inPool, 1, ...(displaced ? [displaced] : []));
            } else {
                const at = scr.placed.findIndex((w, n) => w === words[i] && !isLockedAt(n));
                scr.placed[at] = displaced;
                delete scr.marks[at];
            }
            scr.placed[i] = words[i];
        }
        delete scr.marks[i];
        scr.lockedPositions[i.toString()] = words[i];
        scr.note = `🔒 Part ${i + 1} is now in its <b>right place</b>`;
    }
    scr.history = [];   // undoing past a locked part would lose it

    saveScrState();
    renderScramble();
    if (i >= 0) scrReveal(document.querySelectorAll('#scramble-dropzone .scramble-slot')[i], 'start');
}

/** Start over: everything but locked parts goes back below. Undo brings it back. */
function resetScramble() {
    if (scr.gameOver) return;
    scrRemember();
    const loose = scr.placed.filter((w, i) => w && !isLockedAt(i));
    scr.available = shuffle([...loose, ...scr.available]);
    scr.placed = scr.placed.map((w, i) => isLockedAt(i) ? w : null);
    scr.marks = {};
    scrMoved();
    scr.note = 'Cleared. <b>Tap a part</b> to start again';
    paintScrTargets();
    scrReveal(document.querySelector('#scramble-dropzone .scramble-slot'), 'start');
}

function normalizeArabicForCompare(text) {
    return text.replace(/\s+/g, ' ').trim();
}

const getScrSlot = (i) => document.querySelector(`.scramble-slot[data-i="${i}"]`);
const getWrongScrSlots = () => document.querySelectorAll('#scramble-dropzone .wrong-pos');

/** Check pressed before every space is filled. */
function explainBlockedCheck() {
    if (scr.gameOver) return;
    const left = scr.placed.length - scrPlacedCount();
    showFeedback('scramble-feedback', 'invalid',
        `<b>Place all ${scr.placed.length} parts first.</b> ${left} still to place.`,
        document.querySelectorAll('.scramble-slot:not(.filled)'));
}

/** After a check: the result sits by the button. The guide at the top changes
 *  too, but stays quiet so screen readers hear the outcome once. */
function showCheckOutcome(kind, html) {
    const guide = document.getElementById('scramble-guide-text');
    guide.setAttribute('aria-live', 'off');
    renderScramble();
    setTimeout(() => guide.setAttribute('aria-live', 'polite'), 200);
    showFeedback('scramble-feedback', kind, html, getWrongScrSlots());
}

function checkScramble() {
    if (scrPlacedCount() < scr.placed.length || scr.gameOver) return;
    scr.held = null;

    const correct = scr.puzzle.words;
    let isCorrect = scr.placed.length === correct.length &&
        scr.placed.every((w, i) => w === correct[i]);

    if (!isCorrect && scr.puzzle.arabic) {
        const placedJoined = normalizeArabicForCompare(scr.placed.join(' '));
        const verseNorm = normalizeArabicForCompare(scr.puzzle.arabic);
        isCorrect = placedJoined === verseNorm;
    }

    if (isCorrect) {
        scr.won = true;
        scr.gameOver = true;
        scr.lastChecked = null;
        clearFeedback('scramble-feedback');
        saveScrState();
        renderScramble();

        // Submit score immediately
        if (typeof submitFirebaseScore === 'function') {
            const moons = Math.max(1, 5 - scr.hintsUsed - scr.moves);
            submitFirebaseScore('scramble', moons).catch(console.error);
        }

        setTimeout(() => showScrResult(), 800);
    } else {
        // Prevent duplicate deductions for same arrangement
        const currentArrangement = scr.placed.join('|');
        if (scr.lastChecked === currentArrangement) {
            scr.note = 'Same order as before. <b>Move a part</b> first';
            showCheckOutcome('repeat', '<b>You already checked this order.</b> Move a part marked\u00a0✗ first.');
            return;
        }
        scr.lastChecked = currentArrangement;

        scr.moves++;

        // Right and wrong stay marked until that part is moved
        scr.marks = {};
        scr.placed.forEach((w, i) => { scr.marks[i] = w === correct[i]; });
        const right = Object.values(scr.marks).filter(Boolean).length;
        scr.note = right
            ? `Good try! <b>${right} of ${correct.length} are right.</b> Move those marked\u00a0✗`
            : 'Good try! None are in place yet. <b>Tap one to move it</b>';

        if (scr.moves >= scr.maxMoves) {
            scr.gameOver = true;
            saveScrState();

            // Submit score immediately (0 for loss)
            if (typeof submitFirebaseScore === 'function') {
                submitFirebaseScore('scramble', 0).catch(console.error);
            }

            setTimeout(() => showScrResult(), 800);
        } else {
            saveScrState();
        }

        const left = scr.maxMoves - scr.moves;
        showCheckOutcome('wrong', `<b>Not right yet.</b> ${right} of ${correct.length} in place. ${left || 'No'} ${left === 1 ? 'try' : 'tries'} left.`);

        // Keep the message and button in view if a wrong part already is
        const wrong = [...getWrongScrSlots()];
        const top = document.getElementById('scramble-guide').getBoundingClientRect().bottom;
        const seen = wrong.some(el => el.getBoundingClientRect().top >= top && el.getBoundingClientRect().bottom <= window.innerHeight);
        if (!seen) scrReveal(wrong[wrong.length - 1]);
    }
}

function saveScrState() {
    app.state[`scr_${app.dayNumber}`] = stampPuzzleDate({
        placed: scr.placed,
        available: scr.available,
        moves: scr.moves,
        hintsUsed: scr.hintsUsed,
        translationsRevealed: scr.translationsRevealed,
        lockedPositions: scr.lockedPositions,
        gameOver: scr.gameOver,
        won: scr.won,
        lastChecked: scr.lastChecked,
        marks: scr.marks
    });
    saveState(app.state);
}

function resetScrambleProgress() {
    if (!confirm('Reset your Scramble progress for today? This cannot be undone.')) return;
    delete app.state[`scr_${app.dayNumber}`];
    saveState(app.state);
    // Reset all state
    scr.placed = scr.puzzle.words.map(() => null);
    scr.available = shuffle([...scr.puzzle.words]);
    scr.moves = 0;
    scr.hintsUsed = 0;
    scr.translationsRevealed = false;
    scr.lockedPositions = {};
    scr.gameOver = false;
    scr.won = false;
    scr.lastChecked = null;
    scr.marks = {};
    scr.held = null;
    scr.note = '';
    scr.history = [];
    // Remove any View Results button
    delete app.lastResults['scramble'];
    const vrBtn = document.querySelector('#scramble-game .view-results-btn');
    if (vrBtn) vrBtn.remove();
    renderScramble();
    showToast('Scramble progress reset');
}

function showScrResult(cacheOnly) {
    const total = scr.puzzle.words.length;
    const correctCount = scr.placed.filter((w, i) => w === scr.puzzle.words[i]).length;

    let emojiGrid = '';
    scr.placed.forEach((w, i) => {
        emojiGrid += w === scr.puzzle.words[i] ? '🟩' : '🟥';
    });

    const puzzleNum = getPuzzleNumber();
    const moons = scr.won ? Math.max(1, 5 - scr.hintsUsed - scr.moves) : 0;
    const moonStr = '🌙'.repeat(moons) + '🌑'.repeat(5 - moons);

    const shareText = `QuranIQ - Tarteeb #${puzzleNum}\n${scr.puzzle.reference}\n${emojiGrid}\n${moonStr}\nAttempts: ${scr.moves}/${scr.maxMoves} | Hints: ${scr.hintsUsed}/${scr.maxHints}\n\nhttps://sudosar.github.io/quraniq/scramble/`;

    const translationText = scr.puzzle.verseEn
        || (scr.puzzle.translations ? scr.puzzle.translations.join(' ') : '')
        || scr.puzzle.english
        || scr.puzzle.words.join(' ');

    const resultData = {
        icon: scr.won ? '✨' : '📖',
        title: scr.won ? 'Verse Complete!' : 'Nice Try!',
        arabic: scr.puzzle.arabic || scr.puzzle.words.join(' '),
        translation: translationText,
        emojiGrid: emojiGrid,
        moons: scr.won ? moons : null,
        statsText: `Attempts: ${scr.moves}/${scr.maxMoves} | Hints: ${scr.hintsUsed}/${scr.maxHints}`,
        shareText,
        verseRef: extractVerseRef(scr.puzzle.reference)
    };

    if (cacheOnly) {
        app.lastResults['scramble'] = resultData;
        showViewResultsButton('scramble');
        return;
    }

    showResultModal(resultData);
    trackGameComplete('scramble', scr.won, scr.hintsUsed);
    const score = scr.won ? Math.min(6, Math.max(1, scr.hintsUsed + 1)) : 0;
    updateModeStats('scramble', scr.won, score);

    if (scr.puzzle && scr.puzzle.reference) {
        trackVerses([scr.puzzle.reference]);
    }
}
