/* ============================================
   QURANIQ - CONNECTIONS GAME
   ============================================ */

/* Convert a Quranic reference like "7:26" or "18:95-96" to a sabaq.net URL */
function refToQuranLink(ref) {
    if (!ref) return '#';
    // Handle range refs like "18:95-96" → link to first verse "18:95"
    // Handle multi-verse refs like "112:1-4" → link to first verse "112:1"
    const match = ref.match(/(\d+):(\d+)/);
    if (match) {
        return `https://sabaq.net/?s=${match[1]}&v=${match[2]}`;
    }
    // Fallback: just the surah number
    const surahMatch = ref.match(/(\d+)/);
    if (surahMatch) {
        return `https://sabaq.net/?s=${surahMatch[1]}`;
    }
    return '#';
}

const conn = {
    puzzle: null,
    selected: [],
    solved: [],
    mistakes: 4,
    items: [],
    gameOver: false,
    exploredVerses: new Set(),  // Track verse refs explored this session (audio play or word tap)
    submittedGuesses: new Set(), // Track submitted wrong combinations (sorted keys joined by |)
    categoriesWithMistakes: new Set() // Track categories that were part of a wrong guess
};

function initConnections() {
    // Load daily puzzle with holding screen if not ready
    loadDailyWithHolding(
        'daily_puzzle.json',
        'connections-game',
        'Ayah Connections',
        (puzzle, stale) => {
            conn.puzzle = puzzle;
            conn.puzzleSource = stale ? 'stale' : 'daily';
            setupConnectionsGame();
        },
        (data) => ({ id: 'daily', categories: data.puzzle.categories })
    );
}

/**
 * Fetch today's daily puzzle with smart retry logic.
 * During the generation window (first 4 hours of the day UTC),
 * retries up to 3 times with increasing delays before falling back.
 * Outside the window, falls back immediately if stale.
 */
async function loadDailyPuzzleWithRetry() {
    const now = new Date();
    const utcHour = now.getUTCHours();
    // Generation window: 00:00–04:00 UTC (workflow runs at ~00:05, deploys by ~00:10)
    const inGenerationWindow = utcHour < 4;
    const maxRetries = inGenerationWindow ? 3 : 0;
    const retryDelays = [15000, 30000, 60000]; // 15s, 30s, 60s

    for (let attempt = 0; attempt <= maxRetries; attempt++) {
        try {
            const puzzle = await loadDailyPuzzle();
            return puzzle;
        } catch (e) {
            if (attempt < maxRetries) {
                // Wait before retrying
                await new Promise(r => setTimeout(r, retryDelays[attempt]));
            }
        }
    }
    throw new Error('Daily puzzle not available after retries');
}

async function loadDailyPuzzle() {
    const today = new Date().toISOString().slice(0, 10);
    const resp = await fetch(`data/daily_puzzle.json?t=${Date.now()}`);
    if (!resp.ok) throw new Error('No daily puzzle');
    const data = await resp.json();
    if (!data.generated || !data.puzzle || data.date !== today) {
        throw new Error('Daily puzzle not available or stale');
    }
    return { id: 'daily', categories: data.puzzle.categories };
}

function setupConnectionsGame() {
    // Discard state saved for a different puzzle date (#276) before the
    // category-name validation below.
    let saved = app.state[`conn_${app.dayNumber}`];
    if (saved && !savedStateMatchesPuzzle(saved)) {
        delete app.state[`conn_${app.dayNumber}`];
        saveState(app.state);
        saved = null;
    }

    // Check saved state — validate it matches the current puzzle
    let stateValid = false;
    if (saved && saved.solved && saved.solved.length > 0) {
        // Verify saved groups belong to the current puzzle by checking category names
        const puzzleCatNames = new Set(conn.puzzle.categories.map(c => c.nameEn || c.name));
        stateValid = saved.solved.every(s => puzzleCatNames.has(s.nameEn || s.name));
    } else if (saved) {
        // No solved groups yet — state is valid (fresh game with saved mistakes etc.)
        stateValid = true;
    }

    if (saved && stateValid) {
        conn.solved = saved.solved || [];
        conn.mistakes = saved.mistakes ?? 4;
        conn.gameOver = saved.gameOver || false;
        conn.correctCount = saved.correctCount ?? conn.solved.length;
        conn.exploredVerses = new Set(saved.exploredVerses || []);
        conn.submittedGuesses = new Set(saved.submittedGuesses || []);
        conn.categoriesWithMistakes = new Set(saved.categoriesWithMistakes || []);
    } else {
        // Clear stale state from a different puzzle
        if (saved && !stateValid) {
            delete app.state[`conn_${app.dayNumber}`];
            saveState(app.state);
        }
        conn.solved = [];
        conn.mistakes = 4;
        conn.gameOver = false;
        conn.correctCount = 0;
        conn.exploredVerses = new Set();
        conn.submittedGuesses = new Set();
        conn.categoriesWithMistakes = new Set();
    }

    // Flatten items, removing solved ones
    const solvedKeys = new Set(conn.solved.flatMap(s => s.items.map(i => getConnItemKey(i))));
    conn.items = shuffle(
        conn.puzzle.categories.flatMap(c => c.items).filter(i => !solvedKeys.has(getConnItemKey(i)))
    );

    renderConnections();
    renderSolvedRows();
    updateMistakes();

    document.getElementById('conn-shuffle').addEventListener('click', () => {
        conn.items = shuffle(conn.items);
        conn.selected = [];
        clearFeedback('conn-feedback');
        renderConnections();
        announce('Tiles shuffled');
    });

    document.getElementById('conn-deselect').addEventListener('click', () => {
        conn.selected = [];
        clearFeedback('conn-feedback');
        renderConnections();
        announce('All tiles deselected');
    });

    const submitBtn = document.getElementById('conn-submit');
    submitBtn.addEventListener('click', submitConnections);
    onBlockedPress(submitBtn.parentElement, 'conn-submit', explainBlockedConnSubmit);

    if (conn.gameOver) {
        revealAllConnections();
        // Restore the View Results button for completed games
        const won = conn.solved.length === 4 && (4 - conn.mistakes) < 4;
        showConnResult(won, true);
    }
}

function getConnItemKey(item) {
    return typeof item === 'object' ? item.ar : item;
}

function getConnItemDisplay(item) {
    return typeof item === 'object' ? item.ar : item;
}

function getConnItemTooltip(item) {
    return typeof item === 'object' ? item.en : '';
}

function renderConnections() {
    const grid = document.getElementById('connections-grid');
    grid.innerHTML = '';
    conn.items.forEach((item, idx) => {
        const key = getConnItemKey(item);
        const tile = document.createElement('button');
        const isSelected = conn.selected.some(i => getConnItemKey(i) === key);
        tile.className = 'conn-tile conn-tile-ar' + (isSelected ? ' selected' : '');
        tile.textContent = getConnItemDisplay(item);
        const tip = getConnItemTooltip(item);
        if (tip) {
            tile.setAttribute('data-tooltip', tip);
            tile.setAttribute('aria-label', `${getConnItemDisplay(item)} (${tip})`);
        }
        tile.setAttribute('aria-pressed', isSelected ? 'true' : 'false');
        tile.disabled = conn.gameOver;
        tile.addEventListener('click', () => toggleConnTile(item));
        // Long-press: show tooltip + speak Arabic (mobile)
        let holdTimer;
        tile.addEventListener('touchstart', () => {
            holdTimer = setTimeout(() => {
                if (tip) showToast(tip, 1500);
                speakArabic(getConnItemDisplay(item), item.ref);
            }, 500);
        }, { passive: true });
        tile.addEventListener('touchend', () => clearTimeout(holdTimer));
        tile.addEventListener('touchmove', () => clearTimeout(holdTimer));
        // Right-click / long-press on desktop: speak Arabic
        tile.addEventListener('contextmenu', (e) => {
            e.preventDefault();
            speakArabic(getConnItemDisplay(item), item.ref);
            if (tip) showToast(tip, 1500);
        });
        grid.appendChild(tile);
    });
    updateConnSubmit();
}

/** Signature of the selected tiles, whatever order they were tapped in */
function getConnGuessKey() {
    return conn.selected.map(i => getConnItemKey(i)).sort().join('|');
}

function isRepeatConnGuess() {
    return conn.selected.length === 4 && conn.submittedGuesses.has(getConnGuessKey());
}

// Four tiles already tried together cannot be sent again: the button says so
function updateConnSubmit() {
    const btn = document.getElementById('conn-submit');
    const repeat = isRepeatConnGuess();
    btn.disabled = conn.selected.length !== 4 || repeat;
    btn.textContent = repeat ? 'Already guessed' : 'Submit';
    btn.classList.toggle('is-repeat', repeat);
}

const getSelectedConnTiles = () => document.querySelectorAll('.conn-tile.selected');

function showRepeatConnGuess() {
    showFeedback('conn-feedback', 'repeat', '<b>You already tried these 4.</b> Change at least one tile.', getSelectedConnTiles());
}

function explainBlockedConnSubmit() {
    if (conn.gameOver) return;
    if (isRepeatConnGuess()) {
        showRepeatConnGuess();
        return;
    }
    const n = conn.selected.length;
    showFeedback('conn-feedback', 'invalid',
        `<b>Choose 4 tiles first.</b> ${n ? `You have chosen ${n}.` : 'Tap a tile to choose it.'}`, getSelectedConnTiles());
}

function toggleConnTile(item) {
    if (conn.gameOver) return;
    const idx = conn.selected.findIndex(i => getConnItemKey(i) === getConnItemKey(item));
    if (idx >= 0) {
        conn.selected.splice(idx, 1);
    } else if (conn.selected.length < 4) {
        conn.selected.push(item);
    } else {
        const tile = document.querySelectorAll('.conn-tile')[conn.items.indexOf(item)];
        showFeedback('conn-feedback', 'invalid', '<b>4 tiles are already chosen.</b> Tap one of them to take it out.', [tile]);
        return;
    }
    clearFeedback('conn-feedback');
    renderConnections();
    if (isRepeatConnGuess()) showRepeatConnGuess();
    else announce(`${conn.selected.length} of 4 selected`);
}

function updateMistakes() {
    const dots = document.getElementById('mistakes-dots');
    dots.textContent = '●'.repeat(conn.mistakes) + '○'.repeat(4 - conn.mistakes);
    dots.setAttribute('aria-label', `${conn.mistakes} mistakes remaining`);
}

function submitConnections() {
    if (conn.selected.length !== 4 || conn.gameOver) return;

    if (isRepeatConnGuess()) {
        showRepeatConnGuess();
        return;
    }
    const guessKey = getConnGuessKey();
    clearFeedback('conn-feedback');

    // Check if selection matches any unsolved category
    const selectedKeysSet = new Set(conn.selected.map(i => getConnItemKey(i)));
    const match = conn.puzzle.categories.find(cat =>
        !conn.solved.some(s => s.name === cat.name) &&
        cat.items.every(i => selectedKeysSet.has(getConnItemKey(i))) &&
        cat.items.length === conn.selected.length
    );

    if (match) {
        // Correct!
        trackConnGuess(true, match.nameEn || match.name);
        conn.solved.push({ name: match.name, nameEn: match.nameEn, items: match.items, color: match.color, verse: match.verse || null });
        const matchKeys = new Set(match.items.map(i => getConnItemKey(i)));
        conn.items = conn.items.filter(i => !matchKeys.has(getConnItemKey(i)));
        conn.selected = [];
        renderSolvedRows();
        renderConnections();
        announce(`Correct! Found group: ${match.nameEn || match.name}. ${conn.solved.length} of 4 groups found.`);

        // Auto-expand the just-solved row and play the verse
        const solvedIdx = conn.solved.length - 1;
        const isLastRow = conn.solved.length === 4;
        setTimeout(() => {
            toggleCarousel(solvedIdx);
        }, 500);

        if (isLastRow) {
            conn.gameOver = true;
            conn.correctCount = 4;
            saveConnState();
            // Delay result modal so player can hear the last verse
            setTimeout(() => showConnResult(true), 6000);
        }
    } else {
        // Wrong guess - track it
        conn.submittedGuesses.add(guessKey);

        // Check for one-away and track mistakes for all categories involved
        let oneAway = false;
        const currentSelectedKeys = new Set(conn.selected.map(i => getConnItemKey(i)));

        conn.puzzle.categories.forEach(cat => {
            if (!conn.solved.some(s => s.name === cat.name)) {
                const catKeys = new Set(cat.items.map(i => getConnItemKey(i)));
                const overlap = conn.selected.filter(i => catKeys.has(getConnItemKey(i))).length;

                if (overlap > 0) {
                    // If even one item from this category was in a wrong guess, it's a "mistaken" category
                    conn.categoriesWithMistakes.add(cat.nameEn || cat.name);
                }

                if (overlap === 3) oneAway = true;
            }
        });

        trackConnGuess(false, null);
        conn.mistakes--;
        updateMistakes();
        updateConnSubmit();

        const left = conn.mistakes > 0
            ? `${conn.mistakes} mistake${conn.mistakes === 1 ? '' : 's'} left.`
            : 'No mistakes left.';
        if (oneAway) {
            showFeedback('conn-feedback', 'near', `<b>One away!</b> 3 of these 4 belong together. ${left}`, getSelectedConnTiles());
        } else {
            showFeedback('conn-feedback', 'wrong', `<b>Not a group.</b> ${left}${conn.mistakes > 0 ? ' Change a tile and try again.' : ''}`, getSelectedConnTiles());
        }

        if (conn.mistakes <= 0) {
            conn.gameOver = true;
            conn.selected = [];
            conn.correctCount = conn.solved.length; // Track how many were correctly guessed before reveal
            renderConnections();
            revealAllConnections();
            saveConnState();
            setTimeout(() => {
                clearFeedback('conn-feedback'); // the results sheet takes over
                showConnResult(false);
            }, 1000);
        }
    }
    saveConnState();
}

function renderSolvedRows() {
    const container = document.getElementById('connections-solved');
    container.innerHTML = '';
    conn.solved.forEach((s, idx) => {
        const row = document.createElement('div');
        row.className = `conn-solved-row ${s.color}`;
        row.setAttribute('role', 'region');
        row.setAttribute('aria-label', s.nameEn || s.name);
        const catName = s.nameEn || s.name;

        // Look up full item data from puzzle definition (with per-word verses)
        let items = s.items;
        if (!items[0]?.verse) {
            // First try to recover from the current daily puzzle (self-healing)
            if (conn.puzzle && conn.puzzle.categories) {
                const dailyCat = conn.puzzle.categories.find(c => (c.nameEn || c.name) === (s.nameEn || s.name));
                if (dailyCat && dailyCat.items && dailyCat.items[0]?.verse) {
                    items = dailyCat.items;
                    // Auto-heal the stored state for next time
                    s.items = items;
                    if (dailyCat.verse) s.verse = dailyCat.verse;
                    saveConnState();
                }
            }

            // Fallback to static puzzles if still missing
            if (!items[0]?.verse) {
                for (const p of PUZZLES.connections) {
                    const cat = p.categories.find(c => (c.nameEn || c.name) === (s.nameEn || s.name));
                    if (cat) { items = cat.items; break; }
                }
            }
        }

        const itemsText = items.map(i => typeof i === 'object' ? i.ar : i).join('\u060C ');

        // Build word pill indicators
        const pillsHTML = items.map((item, i) => {
            const ar = typeof item === 'object' ? item.ar : item;
            return `<button class="verse-pill${i === 0 ? ' active' : ''}" data-row="${idx}" data-word="${i}" aria-label="${ar}">${ar}</button>`;
        }).join('');

        // The same words as a compact row that docks under the stuck title (see updateDocks).
        // The full-size chips above stay the ones for keyboards and screen readers.
        const dockHTML = items.map((item, i) => {
            const ar = typeof item === 'object' ? item.ar : item;
            return `<button class="dock-chip${i === 0 ? ' active' : ''}" tabindex="-1" data-word="${i}"><span class="dock-chip-text">${ar}</span></button>`;
        }).join('');

        // Build carousel slides
        const slidesHTML = items.map((item, i) => {
            const ar = typeof item === 'object' ? item.ar : item;
            const enRaw = typeof item === 'object' ? item.en : '';
            const verse = typeof item === 'object' ? item.verse : '';
            const verseEn = typeof item === 'object' ? (item.verseEn || '') : '';
            const ref = typeof item === 'object' ? item.ref : '';
            // Strip any embedded ref like "(7:26)" from en text since we add it separately
            const en = enRaw.replace(/\s*\(\d+:\d+(?:-\d+)?\)\s*$/, '').trim();
            const refLink = refToQuranLink(ref);
            const refHTML = ref ? `<a href="${refLink}" class="verse-ref-link" target="_blank" rel="noopener noreferrer">(${ref})</a>` : '';
            return `<div class="verse-slide${i === 0 ? ' active' : ''}" data-index="${i}" data-ref="${ref}">
                <div class="verse-slide-word">${ar}</div>
                <div class="verse-slide-meaning">${en} ${refHTML}</div>
                ${verse ? `<div class="verse-card" data-row="${idx}" data-word="${i}">
                    <div class="wbw-container" data-ref="${ref}">
                        <div class="verse-slide-ayah wbw-fallback">${verse}</div>
                        <div class="wbw-words" style="display:none;"></div>
                        <div class="wbw-loading" style="display:none;">Loading word-by-word...</div>
                    </div>
                    ${verseEn ? `<div class="verse-slide-en">${verseEn}</div>` : ''}
                    <div class="wbw-tooltip" style="display:none;"></div>
                    <div class="verse-slide-ref-row">
                        <button class="verse-play-btn" data-ref="${ref}" title="Play recitation">▶</button>
                        <a href="${refLink}" target="_blank" class="context-btn" title="View Context on Sabaq.net">📖</a>
                    </div>
                    <div class="verse-reveal-hint">TAP ANY WORD TO SEE ITS MEANING</div>
                </div>` : ''}
            </div>`;
        }).join('');

        row.innerHTML = `<div class="conn-sticky-head">
            <div class="conn-solved-header" tabindex="0" role="button" aria-expanded="false" data-row="${idx}">
                <div class="conn-solved-category">${catName}</div>
                <span class="conn-expand-icon" aria-hidden="true">▼</span>
            </div>
            <div class="verse-dock" aria-hidden="true">${dockHTML}</div>
        </div>
        <div class="conn-solved-items conn-solved-items-ar">${itemsText}</div>
        <div class="verse-carousel" id="carousel-${idx}" aria-hidden="true">
            <div class="verse-pills">${pillsHTML}</div>
            <div class="verse-reader">
                <div class="verse-slides-container">
                    <div class="verse-slides">${slidesHTML}</div>
                </div>
                <div class="verse-nav-bar" role="group" aria-label="Move between the words in this group">
                    <button class="verse-nav verse-nav-prev" data-row="${idx}">${NAV_ARROWS}</button>
                    <div class="verse-nav-status" dir="ltr">
                        <span class="verse-nav-word" dir="rtl" lang="ar">${getConnItemDisplay(items[0])}</span>
                        <span class="verse-nav-count">1 of ${items.length}</span>
                    </div>
                    <button class="verse-nav verse-nav-next" data-row="${idx}">${NAV_ARROWS}</button>
                </div>
            </div>
        </div>
        <div class="conn-sticky-sentinel" aria-hidden="true"></div>`;
        carouselState[idx] = 0; // fresh markup always starts on the first word

        container.appendChild(row);
        updateNavEnds(row, 0);

        // Attach event listeners
        const header = row.querySelector('.conn-solved-header');
        header.addEventListener('click', (e) => {
            e.stopPropagation();
            toggleCarousel(idx);
        });
        header.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                toggleCarousel(idx);
            }
        });

        // Nav buttons
        row.querySelector('.verse-nav-prev').addEventListener('click', (e) => {
            e.stopPropagation();
            navigateCarousel(idx, -1);
        });
        row.querySelector('.verse-nav-next').addEventListener('click', (e) => {
            e.stopPropagation();
            navigateCarousel(idx, 1);
        });

        // Word chips: the full-size row and its docked copy
        row.querySelectorAll('.verse-pill, .dock-chip').forEach(pill => {
            pill.addEventListener('click', (e) => {
                e.stopPropagation();
                const wordIdx = parseInt(pill.dataset.word);
                goToSlide(idx, wordIdx);
            });
        });

        // Play button clicks
        row.querySelectorAll('.verse-play-btn').forEach(btn => {
            btn.addEventListener('click', (e) => {
                e.stopPropagation();
                const ref = btn.dataset.ref;
                if (quranAudio.playing && btn.classList.contains('playing')) {
                    stopQuranAudio();
                } else {
                    playQuranAudio(ref, btn);
                    // Track this verse as explored in this session
                    if (ref) {
                        conn.exploredVerses.add(ref);
                        saveConnState();
                    }
                }
            });
        });

        // Word-by-word: load data when carousel is first expanded
        row.querySelectorAll('.wbw-container').forEach(container => {
            // Store the tile word on the container for highlighting
            const slideEl = container.closest('.verse-slide');
            if (slideEl) {
                const tileWord = slideEl.querySelector('.verse-slide-word')?.textContent || '';
                container.dataset.tileWord = tileWord;
            }
            loadWBW(container);
        });

        // Touch swipe support
        setupSwipe(row.querySelector('.verse-slides'), idx, items.length);
    });
    observeStickyHeaders(container);

    // Update theme verses section if game is over or all solved
    const themeVersesContainer = document.getElementById('connections-theme-verses');
    if (themeVersesContainer) {
        if (conn.solved && conn.solved.length > 0) {
            themeVersesContainer.style.display = 'block';
            themeVersesContainer.innerHTML = '<h3>Theme Verses</h3>' + conn.solved.map(s => {
                if (!s.verse) return '';
                const refLink = refToQuranLink(s.verse.ref);
                return `<div class="theme-verse-item ${s.color}">
                    <div class="theme-verse-cat">${s.nameEn || s.name}</div>
                    <div class="theme-verse-ar">${s.verse.ayah}</div>
                    <div class="theme-verse-en">${s.verse.en} <a href="${refLink}" target="_blank" class="context-btn" title="View Context on Sabaq.net">📖</a></div>
                </div>`;
            }).join('');
        } else {
            themeVersesContainer.style.display = 'none';
        }
    }
}

// Both drawings point left; CSS flips them for the previous button. The U-turn
// replaces the arrow where pressing it goes round to the other end.
const NAV_ARROWS = `<svg class="verse-nav-arrow" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 12H4M11 5l-7 7 7 7"/></svg>
    <svg class="verse-nav-wrap" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5L4 10l5 5M4 10h10.5a4.5 4.5 0 0 1 0 9H10"/></svg>`;

// Track current slide per row
const carouselState = {};

/**
 * Sticking itself is pure CSS (position: sticky). This only toggles `is-stuck`
 * so the header can compact: a 1px sentinel at the top of each row stops
 * intersecting once it passes under the app header (and stuck game tabs). The huge bottom margin
 * makes "below the screen" count as intersecting, so a fast fling straight
 * past a row's top is still reported.
 */
let stickyHeaderObserver = null;
function observeStickyHeaders(container) {
    if (stickyHeaderObserver) stickyHeaderObserver.disconnect();
    if (!('IntersectionObserver' in window)) return; // still sticks, just doesn't compact
    stickyHeaderObserver = new IntersectionObserver(entries => {
        entries.forEach(entry => {
            entry.target.parentElement.classList.toggle('is-stuck', !entry.isIntersecting);
        });
    }, { rootMargin: `-${getStickyTop()}px 0px 1000000px 0px` });
    container.querySelectorAll('.conn-sticky-sentinel').forEach(el => stickyHeaderObserver.observe(el));
    updateDocks(); // text size, screen width or game tabs may have changed
}

// Bottom edge of the docked stack: app header, game tabs, compact title, word chips
function getDockBottom(row) {
    const head = row.querySelector('.conn-sticky-head');
    const compact = parseFloat(getComputedStyle(head).getPropertyValue('--head-compact'));
    return getStickyTop() + head.offsetHeight - compact + row.querySelector('.verse-dock').offsetHeight;
}

/**
 * Show the docked word chips once the verse reaches the bottom edge of where
 * they sit. At that moment they cover only the full-size chips, so nothing in
 * the verse is hidden and the layout does not change.
 */
function updateDocks() {
    document.querySelectorAll('#connections-solved .conn-solved-row.is-expanded').forEach(row => {
        const verseTop = row.querySelector('.verse-reader').getBoundingClientRect().top;
        const docked = verseTop < getDockBottom(row);
        if (docked && !row.classList.contains('is-docked')) fitDock(row);
        row.classList.toggle('is-docked', docked);
    });
}
window.addEventListener('scroll', updateDocks, { passive: true });

// The fit is measured when the chips dock. Anything that changes their width
// later (a resize, the Arabic font arriving, a new text size) needs a new fit,
// or the last chip ends up past the dock's edge (#280).
function refitDocks() {
    document.querySelectorAll('.conn-solved-row.is-docked').forEach(fitDock);
    updateDocks();
}
window.addEventListener('resize', refitDocks);
if (document.fonts && document.fonts.addEventListener) {
    document.fonts.addEventListener('loadingdone', refitDocks);
}

// Long words: shrink the docked text just enough for all four to fit on one line
function fitDock(row) {
    const dock = row.querySelector('.verse-dock');
    dock.style.removeProperty('--dock-fit');
    dock.classList.remove('is-tight');
    dock.classList.add('is-measuring'); // chips at full width, so overflow shows
    for (let fit = 0.95; dock.scrollWidth > dock.clientWidth && fit > 0.6; fit -= 0.05) {
        dock.style.setProperty('--dock-fit', fit.toFixed(2));
    }
    dock.classList.toggle('is-tight', dock.scrollWidth > dock.clientWidth);
    dock.classList.remove('is-measuring');
}

// Height of everything stuck above the category title: app header, plus the game tabs once they stick
function getStickyTop() {
    const tabs = document.querySelector('#mode-selector.is-sticky');
    return (document.getElementById('header')?.offsetHeight || 0) + (tabs?.offsetHeight || 0);
}

// If the top of `el` is hidden above `offset` px from the top of the screen, bring it back down to it
function revealTop(el, offset) {
    const hidden = el.getBoundingClientRect().top - offset;
    if (hidden < 0) window.scrollBy(0, hidden);
}

function setRowExpanded(carousel, expanded) {
    const row = carousel.parentElement;
    const header = row.querySelector('.conn-solved-header');
    header.setAttribute('aria-expanded', String(expanded));
    carousel.setAttribute('aria-hidden', String(!expanded));
    carousel.classList.toggle('expanded', expanded);
    row.classList.toggle('is-expanded', expanded);
    if (!expanded) row.classList.remove('is-docked');
    header.querySelector('.conn-expand-icon').textContent = expanded ? '▲' : '▼';
    updateDocks();
}

// The words go round: past the last comes the first. Mark the arrow that does so, and say it.
function updateNavEnds(row, slideIdx) {
    const last = row.querySelectorAll('.verse-slide').length - 1;
    const prev = row.querySelector('.verse-nav-prev');
    const next = row.querySelector('.verse-nav-next');
    prev.classList.toggle('is-end', slideIdx === 0);
    next.classList.toggle('is-end', slideIdx === last);
    prev.setAttribute('aria-label', slideIdx === 0 ? 'Previous word: goes round to the last word' : 'Previous word');
    next.setAttribute('aria-label', slideIdx === last ? 'Next word: goes back to the first word' : 'Next word');
}

/**
 * Load word-by-word data for a verse container.
 * Fetches from api.quran.com (Quran.com API), replaces the static verse text
 * with individually tappable Arabic words.
 */
async function loadWBW(container) {
    const ref = container.dataset.ref;
    if (!ref || container.dataset.wbwLoaded) return;

    const fallback = container.querySelector('.wbw-fallback');
    const wordsDiv = container.querySelector('.wbw-words');
    const loadingDiv = container.querySelector('.wbw-loading');
    const tooltip = container.parentElement.querySelector('.wbw-tooltip');

    // Show loading state
    loadingDiv.style.display = 'block';
    container.dataset.wbwLoaded = 'pending';

    const words = await fetchWordByWord(ref);

    loadingDiv.style.display = 'none';

    if (words && words.length > 0) {
        // Get the tile word to highlight it in the verse
        const tileWord = container.dataset.tileWord || '';
        const tileNorm = normalizeForMatch(tileWord);
        const tileWords = tileWord.split(/\s+/).map(w => normalizeForMatch(w));
        const tileRoots = tileWords.map(w => stripSuffixes(stripPrefixes(w)));

        // Build tappable word spans, marking the tile word
        wordsDiv.innerHTML = words.map((w, i) => {
            const wordNorm = normalizeForMatch(w.arabic);
            const wordRoot = stripSuffixes(stripPrefixes(wordNorm));

            // Check if this WBW word matches any part of the tile word
            let isMatch = false;
            if (tileNorm) {
                // Short particle check: if either word is a short particle, require exact match only
                if (SHORT_ARABIC_PARTICLES.has(wordNorm) || SHORT_ARABIC_PARTICLES.has(tileNorm)) {
                    isMatch = wordNorm === tileNorm;
                } else {
                    // Original fuzzy matching logic for non‑short particles
                    // Direct normalized match
                    if (wordNorm === tileNorm) isMatch = true;
                    // Root-to-root match (stripped of prefixes and suffixes)
                    if (!isMatch && wordRoot.length >= 2) {
                        const tileFullRoot = stripSuffixes(stripPrefixes(tileNorm));
                        if (tileFullRoot.length >= 2 && wordRoot === tileFullRoot) isMatch = true;
                    }
                    // Check each tile word individually (for multi-word tiles like "ناقة صالح")
                    if (!isMatch && wordRoot.length >= 2) {
                        for (const tr of tileRoots) {
                            if (tr.length >= 2 && wordRoot === tr) {
                                isMatch = true;
                                break;
                            }
                        }
                    }
                    // Substring/startsWith match — only if both roots are 3+ chars
                    if (!isMatch && wordRoot.length >= 3) {
                        for (const tr of tileRoots) {
                            if (tr.length >= 3 && (wordRoot.startsWith(tr) || tr.startsWith(wordRoot))) {
                                isMatch = true;
                                break;
                            }
                        }
                    }
                    // Deep normalize fallback: remove all hamza carriers and compare
                    if (!isMatch) {
                        const wordDeep = deepNormalize(wordRoot);
                        for (const tr of tileRoots) {
                            const tileDeep = deepNormalize(tr);
                            if (tileDeep.length >= 2 && wordDeep.length >= 2 &&
                                (wordDeep === tileDeep || wordDeep.startsWith(tileDeep) || tileDeep.startsWith(wordDeep))) {
                                isMatch = true;
                                break;
                            }
                        }
                        // Also try full normalized forms
                        if (!isMatch) {
                            const tileDeepFull = deepNormalize(stripPrefixes(tileNorm));
                            const wordDeepFull = deepNormalize(stripPrefixes(wordNorm));
                            if (tileDeepFull.length >= 2 && wordDeepFull.length >= 2 &&
                                (wordDeepFull === tileDeepFull || wordDeepFull.startsWith(tileDeepFull) || tileDeepFull.startsWith(wordDeepFull))) {
                                isMatch = true;
                            }
                        }
                    }
                }
            }
            // Handle verse separator marker
            if (w.isSeparator) {
                return `<span class="wbw-separator" data-idx="${i}" data-translation="${w.translation.replace(/"/g, '&quot;')}"><span class="wbw-ar">${w.arabic}</span></span>`;
            }
            return `<span class="wbw-word${isMatch ? ' wbw-highlight' : ''}" data-idx="${i}" data-translation="${w.translation.replace(/"/g, '&quot;')}"><span class="wbw-en"></span><span class="wbw-ar">${w.arabic}</span></span>`;
        }).join(' ');
        wordsDiv.style.display = 'flex';
        fallback.style.display = 'none';
        container.dataset.wbwLoaded = 'true';

        // Attach tap handlers to each word — toggle English above the tapped word
        wordsDiv.querySelectorAll('.wbw-word').forEach(wordEl => {
            wordEl.addEventListener('click', (e) => {
                e.stopPropagation();
                const translation = wordEl.dataset.translation;
                const enEl = wordEl.querySelector('.wbw-en');
                const wasActive = wordEl.classList.contains('wbw-active');
                if (wasActive) {
                    // Toggle off this word
                    wordEl.classList.remove('wbw-active');
                    if (enEl) { enEl.textContent = ''; enEl.style.display = 'none'; }
                } else {
                    // Toggle on — English stays visible until row is collapsed
                    wordEl.classList.add('wbw-active');
                    if (enEl) {
                        enEl.textContent = translation;
                        enEl.style.display = 'block';
                    }
                    // Track this verse as explored (user engaged with word meaning)
                    const wbwContainer = wordEl.closest('.wbw-container');
                    if (wbwContainer && wbwContainer.dataset.ref) {
                        trackVerses([wbwContainer.dataset.ref]);
                        conn.exploredVerses.add(wbwContainer.dataset.ref);
                        saveConnState();
                    }
                }
            });
        });
    } else {
        // API failed — keep the static verse text as fallback
        container.dataset.wbwLoaded = 'fallback';
    }
}

function toggleCarousel(idx) {
    const carousel = document.getElementById(`carousel-${idx}`);
    if (!carousel) return;
    const header = carousel.parentElement.querySelector('.conn-solved-header');
    const isExpanded = header.getAttribute('aria-expanded') === 'true';
    setRowExpanded(carousel, !isExpanded);

    if (isExpanded) {
        // Collapsing — stop any playing audio but KEEP English translations visible
        stopQuranAudio();
        // Collapsed from the stuck header: keep the row on screen
        revealTop(carousel.parentElement, getStickyTop() + 8);
        // user-requested change: do NOT clear active words when collapsing
        /*
        carousel.querySelectorAll('.wbw-word.wbw-active').forEach(w => {
            w.classList.remove('wbw-active');
            const en = w.querySelector('.wbw-en');
            if (en) { en.textContent = ''; en.style.display = 'none'; }
        });
        */
    } else {
        // Expanding — autoplay the recitation for the active slide.
        // Called synchronously (no setTimeout) so play() stays inside the
        // click gesture; a delayed call is rejected by the autoplay policy (#279).
        const activeSlide = carousel.querySelector('.verse-slide.active');
        if (activeSlide) {
            const playBtn = activeSlide.querySelector('.verse-play-btn');
            if (playBtn) {
                const ref = playBtn.dataset.ref;
                playQuranAudio(ref, playBtn);
                // Track this verse as explored in this session
                if (ref) {
                    conn.exploredVerses.add(ref);
                    saveConnState();
                }
            }
        }
    }
}

function goToSlide(rowIdx, slideIdx) {
    const carousel = document.getElementById(`carousel-${rowIdx}`);
    if (!carousel) return;

    carouselState[rowIdx] = slideIdx;

    // Update slides
    carousel.querySelectorAll('.verse-slide').forEach((slide, i) => {
        slide.classList.toggle('active', i === slideIdx);
    });

    // Update pills, full-size and docked
    const row = carousel.parentElement;
    row.querySelectorAll('.verse-pill, .dock-chip').forEach(pill => {
        pill.classList.toggle('active', Number(pill.dataset.word) === slideIdx);
    });
    updateNavEnds(row, slideIdx);

    // Update the word and count in the navigation bar
    carousel.querySelector('.verse-nav-word').textContent =
        carousel.querySelectorAll('.verse-pill')[slideIdx].textContent;
    carousel.querySelector('.verse-nav-count').textContent =
        `${slideIdx + 1} of ${carousel.querySelectorAll('.verse-slide').length}`;

    // Changed word from deep inside a long verse: start the new one at its top
    // (1px under the docked chips, so they stay)
    revealTop(carousel.querySelector('.verse-reader'), getDockBottom(row) - 1);
    updateDocks();

    // Stop any playing audio when switching slides
    stopQuranAudio();

    // Load WBW data for the new slide if not already loaded
    const activeSlide = carousel.querySelectorAll('.verse-slide')[slideIdx];
    if (activeSlide) {
        const wbwContainer = activeSlide.querySelector('.wbw-container');
        if (wbwContainer && !wbwContainer.dataset.wbwLoaded) {
            loadWBW(wbwContainer);
        }

        // Autoplay the new slide's verse recitation, synchronously so play()
        // stays inside the click gesture (#279 — a delayed call is rejected
        // by the autoplay policy).
        const playBtn = activeSlide.querySelector('.verse-play-btn');
        if (playBtn) {
            const ref = playBtn.dataset.ref;
            playQuranAudio(ref, playBtn);
            // Track this verse as explored in this session
            if (ref) {
                conn.exploredVerses.add(ref);
                saveConnState();
            }
        }
    }

    // Hide any visible WBW tooltip from previous slide
    // user-requested change: do NOT clear active words when switching slides
    /*
    carousel.querySelectorAll('.wbw-word.wbw-active').forEach(w => {
        w.classList.remove('wbw-active');
        const en = w.querySelector('.wbw-en');
        if (en) { en.textContent = ''; en.style.display = 'none'; }
    });
    */
}

function navigateCarousel(rowIdx, direction) {
    const carousel = document.getElementById(`carousel-${rowIdx}`);
    if (!carousel) return;
    const slides = carousel.querySelectorAll('.verse-slide');
    const current = carouselState[rowIdx] || 0;
    const next = (current + direction + slides.length) % slides.length;
    goToSlide(rowIdx, next);
}

function setupSwipe(container, rowIdx, totalSlides) {
    let startX = 0;
    let startY = 0;
    let isDragging = false;

    container.addEventListener('touchstart', (e) => {
        startX = e.touches[0].clientX;
        startY = e.touches[0].clientY;
        isDragging = true;
    }, { passive: true });

    container.addEventListener('touchend', (e) => {
        if (!isDragging) return;
        isDragging = false;
        const endX = e.changedTouches[0].clientX;
        const endY = e.changedTouches[0].clientY;
        const diffX = startX - endX;
        const diffY = Math.abs(startY - endY);

        // Only register horizontal swipes (not vertical scrolling)
        if (Math.abs(diffX) > 40 && diffY < 80) {
            // The finger goes the way the arrow points: left for the next word,
            // right for the previous one.
            navigateCarousel(rowIdx, diffX > 0 ? 1 : -1);
        }
    }, { passive: true });
}

function revealAllConnections() {
    conn.puzzle.categories.forEach(cat => {
        if (!conn.solved.some(s => s.name === cat.name)) {
            conn.solved.push({ name: cat.name, nameEn: cat.nameEn, items: cat.items, color: cat.color, verse: cat.verse || null });
        }
    });
    conn.items = [];
    renderSolvedRows();
    renderConnections();
}

function saveConnState() {
    app.state[`conn_${app.dayNumber}`] = stampPuzzleDate({
        solved: conn.solved,
        mistakes: conn.mistakes,
        gameOver: conn.gameOver,
        correctCount: conn.correctCount ?? conn.solved.length,
        exploredVerses: Array.from(conn.exploredVerses),
        submittedGuesses: Array.from(conn.submittedGuesses),
        categoriesWithMistakes: Array.from(conn.categoriesWithMistakes),
        puzzleSource: conn.puzzleSource || 'unknown'
    });
    saveState(app.state);

    // Update cached result data and sync to Firebase if game is over
    // Update cached result data and sync to Firebase if game is over
    if (conn.gameOver) {
        const { crescentRow, totalExplored, totalVerses, totalScore } = getConnCrescentData();

        // Update UI cache if it exists (so "View Results" modal is current)
        if (app.lastResults['connections']) {
            const res = app.lastResults['connections'];
            res.crescentRow = crescentRow;
            res.connScore = totalScore;
            res.exploredCount = totalExplored;
            res.totalVerses = totalVerses;
            res.shareText = getConnShareText(); // Update share text template
        }

        // Re-calculate score for Firebase: 🌒=1pt, 🌙=2pts (max 8)
        if (typeof submitFirebaseScore === 'function') {
            submitFirebaseScore('connections', totalScore).catch(() => { });
        }
    }
}

/**
 * Compute crescent data for each row based on current exploration state.
 * Returns { crescentRow, totalExplored, totalVerses, totalScore, perRow[] }
 *
 * Per-row scoring:
 *   🌙 2 points = row solved correctly AND all Quranic verses in that row reviewed
 *   🌒 1 point  = row solved correctly (not all verses reviewed yet)
 *   🌑 0 points = row was auto-revealed (failed)
 *
 * Max score: 8 points (4 rows × 2 points each)
 */
function getConnCrescentData() {
    const correctCount = conn.solved.length === 4 && conn.mistakes > 0 ? 4 : (conn.correctCount ?? 0);
    const explored = conn.exploredVerses;
    let totalExplored = 0;
    let totalVerses = 0;
    let totalScore = 0;
    const perRow = [];

    conn.solved.forEach((s, i) => {
        const wasSolved = i < correctCount;
        // Use unique refs per row (some rows share the same verse for all items)
        const items = s.items || [];
        const uniqueRefs = new Set();
        items.forEach(item => {
            const ref = typeof item === 'object' ? item.ref : '';
            if (ref) uniqueRefs.add(ref);
        });
        const rowTotal = uniqueRefs.size || items.length;
        let rowExplored = 0;
        uniqueRefs.forEach(ref => {
            if (explored.has(ref)) rowExplored++;
        });
        totalVerses += rowTotal;
        totalExplored += rowExplored;

        let crescent;
        let rowScore = 0;
        if (!wasSolved) {
            crescent = '🌑'; // Failed / auto-revealed — 0 points
            rowScore = 0;
        } else if (rowExplored >= rowTotal) {
            crescent = '🌙'; // Solved + all verses reviewed — 2 points
            rowScore = 2;
        } else {
            crescent = '🌒'; // Solved but not all reviewed — 1 point
            rowScore = 1;
        }
        totalScore += rowScore;
        perRow.push({ crescent, explored: rowExplored, total: rowTotal, wasSolved, rowScore });
    });

    const crescentRow = perRow.map(r => r.crescent).join('');
    return { crescentRow, totalExplored, totalVerses, totalScore, perRow };
}

/**
 * Generate share text dynamically based on current exploration state.
 * Called at the moment the user taps Share/Copy, not at result time.
 */
function getConnShareText() {
    const colorMap = { yellow: '🟨', green: '🟩', blue: '🟦', purple: '🟪' };
    const correctCount = conn.solved.length === 4 && conn.mistakes > 0 ? 4 : (conn.correctCount ?? 0);
    const mistakesUsed = 4 - conn.mistakes;
    const puzzleNum = getPuzzleNumber();

    let emojiGrid = '';
    conn.solved.forEach((s, i) => {
        if (i < correctCount) {
            emojiGrid += colorMap[s.color].repeat(4) + '\n';
        } else {
            emojiGrid += '⬛⬛⬛⬛\n';
        }
    });

    const { crescentRow, totalExplored, totalVerses, totalScore } = getConnCrescentData();

    return `QuranIQ - Connections #${puzzleNum}\n${emojiGrid.trim()}\n${crescentRow} ${totalScore}/8\nVerses reviewed: ${totalExplored}/${totalVerses}\nGroups: ${correctCount}/4 | Mistakes: ${mistakesUsed}/4\n\nhttps://sudosar.github.io/quraniq/connections/`;
}

function showConnResult(won, cacheOnly) {
    const colorMap = { yellow: '🟨', green: '🟩', blue: '🟦', purple: '🟪' };

    // Only show groups the player actually guessed correctly (not auto-revealed ones)
    const correctCount = won ? 4 : (conn.correctCount ?? 0);
    let emojiGrid = '';
    conn.solved.forEach((s, i) => {
        if (i < correctCount) {
            emojiGrid += colorMap[s.color].repeat(4) + '\n';
        } else {
            emojiGrid += '⬛⬛⬛⬛\n';
        }
    });

    const mistakesUsed = 4 - conn.mistakes;

    // Compute current crescent state
    const { crescentRow, totalExplored, totalVerses, totalScore } = getConnCrescentData();

    const resultData = {
        icon: won ? '🎉' : '📖',
        title: won ? 'Excellent!' : 'Keep Learning!',
        verse: null,
        arabic: null,
        translation: null,
        emojiGrid: emojiGrid.trim(),
        moons: null, // We use crescentRow instead of old moon system for connections
        crescentRow,
        connScore: totalScore,
        exploredCount: totalExplored,
        totalVerses,
        statsText: `Score: ${totalScore}/8 | Groups: ${correctCount}/4 | Mistakes: ${mistakesUsed}/4`,
        shareText: getConnShareText(), // Initial share text (will be regenerated at share time)
        dynamicShareFn: getConnShareText // Function to get fresh share text at share time
    };

    if (cacheOnly) {
        // Just cache the result and show the button, don't open the modal
        app.lastResults['connections'] = resultData;
        showViewResultsButton('connections');

        // Force Firebase score sync on page load for completed games
        // This ensures the new scoring system (max 8) is applied even for
        // games completed before the scoring update was deployed.
        if (typeof submitFirebaseScore === 'function') {
            submitFirebaseScore('connections', totalScore).catch(() => { });
        }
        return;
    }

    // First time: show encouragement modal (no share buttons)
    showConnEncouragementModal(resultData, won, correctCount, mistakesUsed);
    trackGameComplete('connections', won, correctCount);
    updateModeStats('connections', won, won ? (4 - mistakesUsed) : 0);
}

/**
 * Show the encouragement modal after game ends.
 * This modal has no share/copy buttons — it encourages the user to explore verses.
 * After closing, all rows expand for exploration.
 * The "View Results & Share" button will show the full result with dynamic crescents.
 */
function showConnEncouragementModal(resultData, won, correctCount, mistakesUsed) {
    // Cache the result for later "View Results & Share"
    app.lastResults['connections'] = resultData;
    showViewResultsButton('connections');

    document.getElementById('result-icon').textContent = resultData.icon;
    document.getElementById('result-title').textContent = resultData.title;

    // Show explore prompt
    const verseEl = document.getElementById('result-verse');
    verseEl.style.display = 'block';
    verseEl.innerHTML = `<span class="translation conn-explore-tap" style="cursor:pointer;">
        <span style="font-size:1.1rem;font-style:normal;">📖 Review the ayahs to earn more points!</span><br>
        <span style="font-size:0.85rem;color:var(--text);">🌒 1pt = solved &nbsp; 🌙 2pts = solved + all verses reviewed &nbsp; 🌑 = missed</span><br>
        <span class="conn-explore-cta">Tap to start reviewing ▼</span>
    </span>`;
    verseEl.querySelector('.conn-explore-tap').addEventListener('click', () => {
        trackExplorePromptTap();
        closeModal('result-modal');
        setTimeout(() => expandAllConnRows(), 300);
    });

    document.getElementById('result-grid').textContent = resultData.emojiGrid;

    // Show current crescents (will be mostly 🌒/🌑 at this point — not yet reviewed)
    const moonsEl = document.getElementById('result-stars');
    moonsEl.innerHTML = resultData.crescentRow;
    moonsEl.style.display = 'block';

    const { totalScore } = getConnCrescentData();
    document.getElementById('result-stats').textContent = `Score: ${totalScore}/8 | Groups: ${correctCount}/4 | Mistakes: ${mistakesUsed}/4`;

    // Hide share buttons in encouragement modal
    const actionsEl = document.querySelector('#result-modal .result-actions');
    if (actionsEl) actionsEl.style.display = 'none';

    // Hide audio row
    document.getElementById('result-audio').style.display = 'none';

    openResultSheet('connections');
}

// Expand all solved rows (called when closing result modal to start review)
function expandAllConnRows() {
    conn.solved.forEach((_, idx) => {
        const carousel = document.getElementById(`carousel-${idx}`);
        if (carousel && !carousel.classList.contains('expanded')) {
            // Expand all rows without autoplay
            setRowExpanded(carousel, true);
        }
    });
}

// Get the first verse ref from the puzzle for playback on result modal
function getFirstConnVerseRef() {
    if (!conn.puzzle || !conn.puzzle.categories) return null;
    for (const cat of conn.puzzle.categories) {
        if (cat.items) {
            for (const item of cat.items) {
                if (item.ref) return item.ref;
            }
        }
    }
    return null;
}
