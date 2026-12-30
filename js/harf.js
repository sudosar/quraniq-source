/* ============================================
   QURANIQ - HARF BY HARF GAME
   ============================================ */

const harf = {
    puzzle: null,
    board: [],
    currentRow: 0,
    currentCol: 0,
    gameOver: false,
    word: '',
    maxRows: 6,
    wordLen: 5,
    evaluations: [],
    keydownHandler: null,
    validWords: null,  // Folded word index ({keys, skeletons}) from buildHarfWordIndex
    hintsUsed: 0,      // Number of hints used (each costs 1 turn + 1 extra crescent)
    hintRows: [],      // Which rows were hint reveals (for emoji grid)
    animating: false   // True while a guess/hint reveal animation runs (#296)
};

/* ---------- Quranic word list loader ---------- */
let _quranWordsCache = null;
let _quranWordsPromise = null;

function loadQuranWords() {
    if (_quranWordsCache) return Promise.resolve(_quranWordsCache);
    if (!_quranWordsPromise) {
        _quranWordsPromise = fetchQuranWords().finally(() => { _quranWordsPromise = null; });
    }
    return _quranWordsPromise;
}

async function fetchQuranWords() {
    try {
        const resp = await fetch('data/quran_words.json');
        if (!resp.ok) throw new Error('Failed to load word list');
        _quranWordsCache = await resp.json();
        return _quranWordsCache;
    } catch (e) {
        console.warn('Could not load Quranic word list:', e);
        return null;
    }
}

function isValidHarfWord(guess) {
    // If word list didn't load, accept any word (graceful fallback)
    if (!harf.validWords) return true;
    // Fold letter variants (ٱأإآ→ا, ى→ي, ة→ه, Uthmani spellings) on both sides
    return harfIndexHas(harf.validWords, guess);
}

function initHarf() {
    // Pre-load word list
    loadQuranWords();
    // Load daily puzzle with holding screen if not ready
    loadDailyWithHolding(
        'daily_harf.json',
        'harf-game',
        'Harf by Harf',
        (puzzle) => {
            harf.puzzle = puzzle;
            // Build the folded validation index from every list length:
            // folding can change a word's length (قرءان → قران), and the
            // typed guess length is already enforced separately.
            const buildIndex = (words) => {
                if (!words || harf.puzzle !== puzzle) return;
                harf.validWords = buildHarfWordIndex(words);
                harf.validWords.keys.add(harfWordKey(puzzle.word));
                harf.validWords.skeletons.add(harfWordSkeleton(puzzle.word));
            };
            if (_quranWordsCache) buildIndex(_quranWordsCache);
            else loadQuranWords().then(buildIndex);
            setupHarfGame();
        }
    );
}

async function loadDailyHarf() {
    const today = new Date().toISOString().slice(0, 10);
    const resp = await fetch(`data/daily_harf.json?t=${today}`);
    if (!resp.ok) throw new Error('No daily harf puzzle');
    const data = await resp.json();
    if (!data.generated || !data.puzzle || data.date !== today) {
        throw new Error('Daily harf puzzle not available or stale');
    }
    return data.puzzle;
}

function setupHarfGame() {
    harf.word = normalizeArabic(harf.puzzle.word);
    harf.wordLen = harf.word.length;

    // Check saved state — discard state saved for a different puzzle date
    // (#276: a stale puzzle solved before the fresh one published was
    // restored against the new puzzle and scored all wrong).
    let saved = app.state[`harf_${app.dayNumber}`];
    if (saved && !savedStateMatchesPuzzle(saved)) {
        delete app.state[`harf_${app.dayNumber}`];
        saveState(app.state);
        saved = null;
    }
    if (saved) {
        harf.board = saved.board || [];
        harf.currentRow = saved.currentRow || 0;
        harf.gameOver = saved.gameOver || false;
        harf.evaluations = saved.evaluations || [];
        harf.hintsUsed = saved.hintsUsed || 0;
        harf.hintRows = saved.hintRows || [];
    }

    renderHarfBoard();
    renderHarfKeyboard();
    renderHarfHintButton();
    const hintEl = document.getElementById('harf-hint');
    if (hintEl) {
        // Show hint with verse reference to avoid confusion
        const verseRef = harf.puzzle.verseRef || '';
        const hintText = verseRef ? `${harf.puzzle.hint} (Quran ${verseRef})` : harf.puzzle.hint;
        hintEl.innerHTML = `<strong>Hint:</strong> ${hintText}`;
    }

    // Replay saved state
    if (saved && harf.evaluations.length > 0) {
        replayHarfState();
    }

    // Update hint button state after replay
    updateHarfHintButton();

    // Keyboard input — use a named handler so it can be properly managed
    if (harf.keydownHandler) {
        document.removeEventListener('keydown', harf.keydownHandler);
    }
    harf.keydownHandler = handleHarfKey;
    document.addEventListener('keydown', harf.keydownHandler);

    // Restore View Results button for completed games
    if (harf.gameOver && harf.evaluations.length > 0) {
        const won = foldArabicLetters(normalizeArabic(harf.board[harf.evaluations.length - 1]?.join('') || '')) === foldArabicLetters(harf.word);
        showHarfResult(won, true);
    }

    if (typeof renderLetterHelpTip === 'function') renderLetterHelpTip();

    // Size the board so it and the full keyboard fit on one screen
    scheduleHarfFit();
}

function renderHarfBoard() {
    const board = document.getElementById('harf-board');
    if (!board) return;
    board.innerHTML = '';
    board.setAttribute('dir', 'rtl');
    for (let r = 0; r < harf.maxRows; r++) {
        const row = document.createElement('div');
        row.className = 'harf-row';
        row.setAttribute('role', 'row');
        for (let c = 0; c < harf.wordLen; c++) {
            const cell = document.createElement('div');
            cell.className = 'harf-cell arabic-cell';
            cell.id = `hc-${r}-${c}`;
            cell.setAttribute('role', 'gridcell');
            cell.setAttribute('aria-label', `Row ${r + 1}, Column ${c + 1}: empty`);
            row.appendChild(cell);
        }
        board.appendChild(row);
    }
}

function renderHarfKeyboard() {
    const kb = document.getElementById('harf-keyboard');
    if (!kb) return;
    kb.innerHTML = '';
    kb.setAttribute('dir', 'rtl');
    // At most 10 keys per row so every key stays >= 36px wide on a phone.
    // Rows 1-3 follow the standard Arabic layout order; the letters that
    // don't fit (ج د ط) share the bottom row with the hamza forms and the
    // word-labelled Enter / Delete keys.
    const rows = [
        ['ض', 'ص', 'ث', 'ق', 'ف', 'غ', 'ع', 'ه', 'خ', 'ح'],
        ['ش', 'س', 'ي', 'ب', 'ل', 'ا', 'ت', 'ن', 'م', 'ك'],
        ['ئ', 'ء', 'ؤ', 'ر', 'ى', 'ة', 'و', 'ز', 'ظ', 'ذ'],
        ['⏎', 'ج', 'د', 'ط', 'أ', 'إ', 'آ', '⌫']
    ];
    const actionLabels = {
        '⏎': { ar: 'إدخال', en: 'Enter', aria: 'Enter: check my word' },
        '⌫': { ar: 'حذف', en: 'Delete', aria: 'Delete last letter' }
    };
    rows.forEach(row => {
        const rowEl = document.createElement('div');
        rowEl.className = 'keyboard-row';
        row.forEach(key => {
            const btn = document.createElement('button');
            const action = actionLabels[key];
            btn.className = 'key' + (action ? ' wide key-action' : '');
            if (action) {
                btn.innerHTML = `<span class="key-label-ar">${action.ar}</span><span class="key-label-en">${action.en}</span>`;
                btn.setAttribute('aria-label', action.aria);
            } else {
                btn.textContent = key;
                btn.setAttribute('aria-label', key);
            }
            btn.id = `hk-${key}`;
            btn.addEventListener('click', () => {
                if (key === '⏎') submitHarfGuess();
                else if (key === '⌫') deleteHarfLetter();
                else addHarfLetter(key);
            });
            rowEl.appendChild(btn);
        });
        kb.appendChild(rowEl);
    });
    // letter-help.js is missing from an older cached page
    if (typeof applyLetterHelp === 'function') applyLetterHelp();
}

/**
 * Colour the keyboard key(s) for a letter. Scoring folds letter variants
 * (ٱأإآ→ا, ى→ي, ة→ه), so every key in the same variant group gets the
 * same colour: if the answer has أ and the player typed ا, both turn green.
 * Never downgrades a key (correct > present > absent).
 */
function colorHarfKey(letter, status) {
    const priority = { correct: 3, present: 2, absent: 1 };
    if (!priority[status] || !letter) return;
    const folded = foldArabicLetter(letter);
    document.querySelectorAll('#harf-keyboard .key').forEach(keyBtn => {
        const key = keyBtn.id.replace(/^hk-/, '');
        if (key !== letter && foldArabicLetter(key) !== folded) return;
        const current = keyBtn.classList.contains('correct') ? 3 :
            keyBtn.classList.contains('present') ? 2 :
                keyBtn.classList.contains('absent') ? 1 : 0;
        if (priority[status] > current) {
            keyBtn.classList.remove('correct', 'present', 'absent');
            keyBtn.classList.add(status);
        }
    });
}

/* ---------- Inline message under the board ----------
   Errors used to flash as a 1.8s toast at the top of the screen, far from
   the keyboard the player is looking at. They now stay under the board
   until the next key press. */
function showHarfMessage(msg, kind = 'invalid', row = null) {
    const rowEl = row === null ? null : document.getElementById(`hc-${row}-0`)?.parentElement;
    showFeedback('harf-message', kind, msg, [rowEl]);
}

function clearHarfMessage() {
    clearFeedback('harf-message');
}

/** A word already tried still costs a turn, so say so before Enter is pressed. */
function isRepeatHarfGuess() {
    const fold = (row) => foldArabicLetters(normalizeArabic(row.join('')));
    const guess = fold(harf.board[harf.currentRow]);
    return harf.evaluations.some((_, r) => !harf.hintRows.includes(r) && fold(harf.board[r]) === guess);
}

/** This guess's colours put into words. */
function harfWrongMessage(evaluation) {
    const counts = [['correct', 'right place'], ['present', 'wrong place']]
        .map(([status, label]) => [status, label, evaluation.filter(e => e === status).length])
        .filter(([, , n]) => n > 0)
        .map(([status, label, n]) => `<span class="harf-legend-item"><span class="harf-legend-swatch ${status}" aria-hidden="true"></span>${n} ${label}</span>`);
    const left = harf.maxRows - harf.currentRow;
    return `<b>Not this word.</b> ${left} ${left === 1 ? 'try' : 'tries'} left.<br>${counts.join(', ') || 'None of these letters are in it.'}`;
}

/* ---------- Hint Button ---------- */

function renderHarfHintButton() {
    // Insert hint button between the hint text and the keyboard
    const hintTextEl = document.getElementById('harf-hint');
    if (!hintTextEl) return;

    let hintBtn = document.getElementById('harf-hint-btn');
    if (!hintBtn) {
        hintBtn = document.createElement('button');
        hintBtn.id = 'harf-hint-btn';
        hintBtn.className = 'harf-hint-btn';
        hintBtn.setAttribute('aria-label', 'Use hint: reveals a letter, costs 1 turn and 1 crescent');
        hintBtn.addEventListener('click', useHarfHint);
        // Insert after the hint text div
        hintTextEl.parentNode.insertBefore(hintBtn, hintTextEl.nextSibling);
    }
    updateHarfHintButton();
}

function updateHarfHintButton() {
    const btn = document.getElementById('harf-hint-btn');
    if (!btn) return;

    const canHint = !harf.gameOver &&
        !harf.animating &&
        harf.currentRow < harf.maxRows - 1 && // Must have at least 1 row left to play after hint
        getUnrevealedHarfPositions().length > 0;

    if (!canHint) {
        if (harf.currentRow >= harf.maxRows - 1) {
            btn.innerHTML = `<span class="hint-icon">💡</span> Reveal a Letter <span class="hint-cost">Requires at least 1 turn left</span>`;
        } else {
            btn.innerHTML = `<span class="hint-icon">💡</span> Reveal a Letter <span class="hint-cost">−1 turn, −1 🌙</span>`;
        }
    } else {
        btn.innerHTML = `<span class="hint-icon">💡</span> Reveal a Letter <span class="hint-cost">−1 turn, −1 🌙</span>`;
    }
    btn.disabled = !canHint;

    if (harf.gameOver) {
        btn.style.display = 'none';
    } else {
        btn.style.display = '';
    }
}

/**
 * Get positions in the word that haven't been revealed as 'correct' yet
 * (either by a guess or a previous hint).
 */
function getUnrevealedHarfPositions() {
    const revealed = new Set();

    // Check all evaluated rows for correct positions
    for (let r = 0; r < harf.evaluations.length; r++) {
        for (let c = 0; c < harf.wordLen; c++) {
            if (harf.evaluations[r][c] === 'correct') {
                revealed.add(c);
            }
        }
    }

    // Return positions not yet revealed
    const unrevealed = [];
    for (let c = 0; c < harf.wordLen; c++) {
        if (!revealed.has(c)) unrevealed.push(c);
    }
    return unrevealed;
}

/**
 * Pick the positions a hint should choose from (#296). Prefer unrevealed
 * positions whose letter is not already green anywhere, so a repeated
 * letter (e.g. the second د in شديد) is not "revealed" when the player
 * already has it. Falls back to any unrevealed position when every
 * remaining letter is already green.
 */
function getHarfHintCandidates() {
    const unrevealed = getUnrevealedHarfPositions();
    const greenLetters = new Set();
    for (let r = 0; r < harf.evaluations.length; r++) {
        for (let c = 0; c < harf.wordLen; c++) {
            if (harf.evaluations[r][c] === 'correct') {
                greenLetters.add(harf.word[c]);
            }
        }
    }
    const fresh = unrevealed.filter(c => !greenLetters.has(harf.word[c]));
    return fresh.length > 0 ? fresh : unrevealed;
}

function useHarfHint() {
    if (harf.gameOver || harf.animating) return;
    clearHarfMessage();

    // Need at least 1 row after the hint row to still play
    if (harf.currentRow >= harf.maxRows - 1) {
        showHarfMessage('No turns left for a hint');
        return;
    }

    const unrevealed = getUnrevealedHarfPositions();
    if (unrevealed.length === 0) {
        showHarfMessage('All letters already revealed');
        return;
    }

    // Clear any partially typed letters in the current row
    for (let c = 0; c < harf.wordLen; c++) {
        const cell = document.getElementById(`hc-${harf.currentRow}-${c}`);
        if (cell) {
            cell.textContent = '';
            cell.classList.remove('filled');
        }
    }
    harf.board[harf.currentRow] = [];
    harf.currentCol = 0;

    // Pick a random unrevealed position, preferring letters not already green
    const candidates = getHarfHintCandidates();
    const pos = candidates[Math.floor(Math.random() * candidates.length)];
    const letter = harf.word[pos];

    // Fill the entire row with the correct word but mark it as a hint row
    // The hint row shows only the revealed letter; others are blank/absent
    const hintBoard = [];
    const hintEval = [];
    for (let c = 0; c < harf.wordLen; c++) {
        if (c === pos) {
            hintBoard.push(letter);
            hintEval.push('correct');
        } else {
            // Fill with the correct letter at that position (for board storage)
            // but mark as 'hint-blank' — we'll use a special marker
            hintBoard.push(harf.word[c]);
            hintEval.push('hint-blank');
        }
    }

    harf.board[harf.currentRow] = hintBoard;
    harf.evaluations.push(hintEval);
    harf.hintRows.push(harf.currentRow);
    harf.hintsUsed++;

    // Lock input until the reveal finishes (#296)
    harf.animating = true;
    updateHarfHintButton();
    markHarfHintRow(harf.currentRow);

    // Animate the hint reveal
    for (let c = 0; c < harf.wordLen; c++) {
        setTimeout(() => {
            const cell = document.getElementById(`hc-${harf.currentRow}-${c}`);
            if (cell) {
                if (c === pos) {
                    cell.textContent = letter;
                    cell.classList.add('filled', 'correct', 'hint-reveal');
                    cell.setAttribute('aria-label',
                        `Row ${harf.currentRow + 1}, Column ${c + 1}: ${letter}, hint revealed`);

                    // Update keyboard for the revealed letter
                    colorHarfKey(letter, 'correct');
                } else {
                    // Empty cell for non-revealed positions
                    cell.textContent = '';
                    cell.classList.add('hint-empty');
                    cell.setAttribute('aria-label',
                        `Row ${harf.currentRow + 1}, Column ${c + 1}: hint row`);
                }
            }
        }, c * 150);
    }

    setTimeout(() => {
        try {
            announce(`Hint used: letter ${letter} revealed at position ${pos + 1}. Turn consumed.`);

            harf.currentRow++;
            harf.currentCol = 0;

            // Check if this was the last available row (shouldn't happen due to guard, but just in case)
            if (harf.currentRow >= harf.maxRows) {
                harf.gameOver = true;
                const displayWord = harf.puzzle.display || harf.word;
                showHarfMessage(`The word was: ${displayWord}`, 'info');
                setTimeout(() => showHarfResult(false), 300);
            }

            saveHarfState();
        } finally {
            harf.animating = false;
            updateHarfHintButton();
        }
    }, harf.wordLen * 150 + 100);
}

function addHarfLetter(letter) {
    if (harf.gameOver || harf.animating) return;
    if (harf.currentCol >= harf.wordLen) {
        if (!document.querySelector('#harf-message:not(:empty)')) {
            showHarfMessage('<b>The row is full.</b> Press Enter (إدخال) or Delete (حذف).', 'invalid', harf.currentRow);
        }
        return;
    }
    clearHarfMessage();
    const cell = document.getElementById(`hc-${harf.currentRow}-${harf.currentCol}`);
    if (!cell) return;
    cell.textContent = letter;
    cell.classList.add('filled');
    cell.setAttribute('aria-label', `Row ${harf.currentRow + 1}, Column ${harf.currentCol + 1}: ${letter}`);
    if (!harf.board[harf.currentRow]) harf.board[harf.currentRow] = [];
    harf.board[harf.currentRow][harf.currentCol] = letter;
    harf.currentCol++;
    if (harf.currentCol === harf.wordLen && isRepeatHarfGuess()) {
        showHarfMessage('<b>You already tried this word.</b> Entering it again uses a turn.', 'repeat', harf.currentRow);
    }
}

function deleteHarfLetter() {
    if (harf.gameOver || harf.animating) return;
    clearHarfMessage();
    if (harf.currentCol <= 0) return;
    harf.currentCol--;
    const cell = document.getElementById(`hc-${harf.currentRow}-${harf.currentCol}`);
    if (!cell) return;
    cell.textContent = '';
    cell.classList.remove('filled');
    cell.setAttribute('aria-label', `Row ${harf.currentRow + 1}, Column ${harf.currentCol + 1}: empty`);
    if (harf.board[harf.currentRow]) harf.board[harf.currentRow][harf.currentCol] = '';
}

function handleHarfKey(e) {
    if (app.currentMode !== 'harf') return;
    if (e.ctrlKey || e.altKey || e.metaKey) return;
    if (e.key === 'Enter') submitHarfGuess();
    else if (e.key === 'Backspace') deleteHarfLetter();
    else if (/^[\u0600-\u06FF]$/.test(e.key)) addHarfLetter(e.key);
}

function submitHarfGuess() {
    if (harf.gameOver || harf.animating) return;
    if (harf.currentCol < harf.wordLen) {
        showHarfMessage(`<b>Type all ${harf.wordLen} letters</b>, then press Enter (إدخال)`, 'invalid', harf.currentRow);
        return;
    }

    const guess = normalizeArabic(harf.board[harf.currentRow].join(''));

    if (guess.length !== harf.wordLen) {
        showHarfMessage('Word must be ' + harf.wordLen + ' letters', 'invalid', harf.currentRow);
        return;
    }

    // Validate against Quranic word list
    if (!isValidHarfWord(guess)) {
        showHarfMessage('<b>Not in our word list.</b> Try another, or tap 💡 Reveal a Letter.', 'invalid', harf.currentRow);
        return;
    }
    clearHarfMessage();

    // Evaluate
    const evaluation = evaluateHarfGuess(guess);
    harf.evaluations.push(evaluation);
    const isCorrect = evaluation.every(e => e === 'correct');
    trackHarfGuess(harf.evaluations.length, isCorrect);

    // Lock input until the colouring animation finishes (#296)
    harf.animating = true;
    updateHarfHintButton();

    // Animate reveal
    const statusLabels = { correct: 'correct position', present: 'wrong position', absent: 'not in word' };
    for (let c = 0; c < harf.wordLen; c++) {
        setTimeout(() => {
            const cell = document.getElementById(`hc-${harf.currentRow}-${c}`);
            if (cell) {
                cell.classList.add(evaluation[c]);
                cell.setAttribute('aria-label',
                    `Row ${harf.currentRow + 1}, Column ${c + 1}: ${harf.board[harf.currentRow][c]}, ${statusLabels[evaluation[c]]}`);
            }
            // Update keyboard
            colorHarfKey(harf.board[harf.currentRow][c], evaluation[c]);
        }, c * 250);
    }

    setTimeout(() => {
        try {
            // Check win
            if (isCorrect) {
                harf.gameOver = true;
                saveHarfState();

                // Submit score immediately
                if (typeof submitFirebaseScore === 'function') {
                    const totalRows = harf.evaluations.length; // includes hint rows
                    const baseMoons = Math.max(1, 6 - totalRows);
                    const moons = Math.max(0, baseMoons - harf.hintsUsed);
                    submitFirebaseScore('harf', moons).catch(console.error);
                }

                announce('Congratulations! You guessed the word!');
                setTimeout(() => showHarfResult(true), 300);
                return;
            }

            harf.currentRow++;
            harf.currentCol = 0;

            if (harf.currentRow >= harf.maxRows) {
                harf.gameOver = true;
                saveHarfState();
                const displayWord = harf.puzzle.display || harf.word;

                // Submit score immediately (0 for loss)
                if (typeof submitFirebaseScore === 'function') {
                    submitFirebaseScore('harf', 0).catch(console.error);
                }

                showHarfMessage(`The word was: ${displayWord}`, 'info');
                nudge([document.getElementById(`hc-${harf.maxRows - 1}-0`)?.parentElement]);
                buzz([40, 60, 40]);
                setTimeout(() => showHarfResult(false), 300);
                return;
            }

            showHarfMessage(harfWrongMessage(evaluation), 'wrong', harf.currentRow - 1);
            saveHarfState();
        } finally {
            harf.animating = false;
            updateHarfHintButton();
        }
    }, harf.wordLen * 250 + 100);
}

function evaluateHarfGuess(guess) {
    const result = Array(harf.wordLen).fill('absent');
    // Compare folded letters so a plain ا scores against أ/إ/آ in the
    // answer (and ى/ي, ة/ه). The letters shown on the board are unchanged.
    const targetLetters = [...harf.word].map(foldArabicLetter);
    const guessLetters = [...guess].map(foldArabicLetter);

    // First pass: correct positions
    for (let i = 0; i < harf.wordLen; i++) {
        if (guessLetters[i] === targetLetters[i]) {
            result[i] = 'correct';
            targetLetters[i] = null;
            guessLetters[i] = null;
        }
    }

    // Second pass: present but wrong position
    for (let i = 0; i < harf.wordLen; i++) {
        if (guessLetters[i] === null) continue;
        const idx = targetLetters.indexOf(guessLetters[i]);
        if (idx !== -1) {
            result[i] = 'present';
            targetLetters[idx] = null;
        }
    }

    return result;
}

/** Mark a row as a hint row so it looks different from an empty row. */
function markHarfHintRow(r) {
    const row = document.getElementById(`hc-${r}-0`)?.parentElement;
    if (!row) return;
    row.classList.add('hint-row');
    row.setAttribute('title', 'Hint row: one letter revealed');
}

function replayHarfState() {
    for (let r = 0; r < harf.evaluations.length; r++) {
        const isHintRow = harf.hintRows.includes(r);
        if (isHintRow) markHarfHintRow(r);

        for (let c = 0; c < harf.wordLen; c++) {
            const cell = document.getElementById(`hc-${r}-${c}`);
            if (!cell) continue;
            const evalResult = harf.evaluations[r][c];

            if (isHintRow) {
                if (evalResult === 'correct') {
                    // Show the revealed letter
                    cell.textContent = harf.board[r][c];
                    cell.classList.add('filled', 'correct', 'hint-reveal');

                    // Update keyboard
                    colorHarfKey(harf.board[r][c], 'correct');
                } else {
                    // hint-blank: empty cell
                    cell.textContent = '';
                    cell.classList.add('hint-empty');
                }
            } else {
                // Normal guess row
                const letter = harf.board[r][c];
                cell.textContent = letter;
                cell.classList.add('filled', evalResult);

                // Update keyboard
                colorHarfKey(letter, evalResult);
            }
        }
    }
}

function saveHarfState() {
    app.state[`harf_${app.dayNumber}`] = stampPuzzleDate({
        board: harf.board,
        currentRow: harf.currentRow,
        gameOver: harf.gameOver,
        evaluations: harf.evaluations,
        hintsUsed: harf.hintsUsed,
        hintRows: harf.hintRows
    });
    saveState(app.state);
}

function showHarfResult(won, cacheOnly) {
    const emojiMap = { correct: '🟩', present: '🟨', absent: '⬛' };
    let emojiGrid = '';
    // The board renders dir="rtl" (first letter rightmost), so each row is
    // reversed here to match the board order (#278). The modal grid and the
    // share text both come from this one string.
    harf.evaluations.forEach((row, r) => {
        if (harf.hintRows.includes(r)) {
            // Hint row: show 💡 for the revealed letter, ⬜ for blanks
            emojiGrid += [...row].reverse().map(e => e === 'correct' ? '💡' : '⬜').join('') + '\n';
        } else {
            emojiGrid += [...row].reverse().map(e => emojiMap[e] || '⬜').join('') + '\n';
        }
    });

    const puzzleNum = getPuzzleNumber();
    const guessRows = harf.evaluations.filter((_, r) => !harf.hintRows.includes(r)).length;
    const tries = won ? guessRows : 'X';
    const displayWord = harf.puzzle.display || harf.word;

    // Moon rating: fewer tries = more moons
    // Base: 1 try = 5 moons, 2 = 4, 3 = 3, 4 = 2, 5-6 = 1, loss = 0
    // Penalty: each hint costs 1 extra moon
    let moons = 0;
    if (won) {
        const totalRows = harf.evaluations.length; // includes hint rows
        const baseMoons = Math.max(1, 6 - totalRows);
        moons = Math.max(0, baseMoons - harf.hintsUsed);
    }
    const moonStr = '🌙'.repeat(moons) + '🌑'.repeat(5 - moons);

    const hintNote = harf.hintsUsed > 0 ? ` (${harf.hintsUsed} hint${harf.hintsUsed > 1 ? 's' : ''})` : '';
    const shareText = `QuranIQ - Harf by Harf #${puzzleNum}\n${tries}/${harf.maxRows}${hintNote}\n\n${emojiGrid}${moonStr}\n\nhttps://sudosar.github.io/quraniq/harf/`;

    const resultData = {
        icon: won ? '🌟' : '📖',
        title: won ? `Solved in ${guessRows}!${hintNote}` : `The word was: ${displayWord}`,
        arabic: harf.puzzle.arabicVerse || displayWord,
        translation: harf.puzzle.verse,
        learn: {
            word: displayWord,
            translit: harf.puzzle.translit,
            meaning: harf.puzzle.meaning,
            root: harf.puzzle.root,
            ref: harf.puzzle.verseRef || extractVerseRef(harf.puzzle.verse),
            position: harf.puzzle.wordPosition
        },
        emojiGrid: emojiGrid.trim(),
        moons: won ? moons : null,
        statsText: `${tries}/${harf.maxRows}${hintNote}`,
        shareText,
        verseRef: extractVerseRef(harf.puzzle.verse)
    };

    if (cacheOnly) {
        app.lastResults['harf'] = resultData;
        showViewResultsButton('harf');
        return;
    }

    showResultModal(resultData);
    if (typeof renderLetterHelpTip === 'function') renderLetterHelpTip(); // not a newcomer any more
    trackGameComplete('harf', won, won ? guessRows : 0);
    updateModeStats('harf', won, won ? guessRows : 0);

    // Track the verse — completing Harf by Harf means engaging with the verse directly
    if (harf.puzzle && harf.puzzle.verse) {
        trackVerses([harf.puzzle.verse]);
    }
}

/* ---------- Fit the board and keyboard on one screen ----------
   Cells used to be a fixed 56px, so on a phone the keyboard's bottom rows
   were pushed off screen. The cell size is now the largest that lets the
   whole game (board, legend, hint, keyboard) fit in the visible viewport,
   capped at 56px × the text-size scale (so Large / Extra Large give
   bigger boxes where there is room) and by the available width. */
const HARF_BASE_CELL = 56;
const HARF_MIN_CELL = 32;

function fitHarfLayout() {
    const game = document.getElementById('harf-game');
    const board = document.getElementById('harf-board');
    if (!game || !board || !game.classList.contains('active') || !harf.wordLen) return;

    const rootStyle = getComputedStyle(document.documentElement);
    const scale = parseFloat(rootStyle.getPropertyValue('--arabic-font-scale')) || 1;
    const gap = parseFloat(getComputedStyle(board).rowGap) || 6;
    const maxCell = Math.round(HARF_BASE_CELL * scale);

    // Width: the board must fit inside the game column
    const widthLimit = Math.floor((game.clientWidth - gap * (harf.wordLen - 1)) / harf.wordLen);

    // Height: everything from the board's top down to the bottom of the
    // keyboard must fit in the visible viewport. Measure the board's top
    // in page coordinates and the heights of everything after the board
    // (sticky keyboard included, at its natural size).
    const viewportH = window.visualViewport ? window.visualViewport.height : window.innerHeight;
    const boardTop = board.getBoundingClientRect().top + window.scrollY;
    let below = parseFloat(getComputedStyle(board).marginBottom) || 0;
    for (let el = board.nextElementSibling; el; el = el.nextElementSibling) {
        const cs = getComputedStyle(el);
        if (cs.display === 'none' || cs.position === 'absolute' || cs.position === 'fixed') continue;
        below += el.offsetHeight + (parseFloat(cs.marginTop) || 0) + (parseFloat(cs.marginBottom) || 0);
    }
    const sectionPad = parseFloat(getComputedStyle(game).paddingBottom) || 0;
    const avail = viewportH - boardTop - below - sectionPad - 4;
    const heightLimit = Math.floor((avail - gap * (harf.maxRows - 1)) / harf.maxRows);

    const cell = Math.max(HARF_MIN_CELL, Math.min(maxCell, widthLimit, heightLimit));
    game.style.setProperty('--harf-cell', `${cell}px`);
}

let _harfFitRaf = 0;
function scheduleHarfFit() {
    cancelAnimationFrame(_harfFitRaf);
    _harfFitRaf = requestAnimationFrame(fitHarfLayout);
}

window.addEventListener('resize', scheduleHarfFit);
if (window.visualViewport) window.visualViewport.addEventListener('resize', scheduleHarfFit);
if (document.fonts && document.fonts.ready) document.fonts.ready.then(scheduleHarfFit);
