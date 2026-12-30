/* ============================================
   QURANIQ - APP INITIALIZATION
   ============================================ */

// ==================== APP STATE ====================
const MODE_KEY = 'quraniq_current_mode';
const app = {
    currentMode: localStorage.getItem(MODE_KEY) || 'connections',
    dayNumber: getDayNumber(),
    state: loadState(),
    stats: loadStats(),
    statsViewMode: 'connections',
    lastResults: {} // Cache result data per mode so it can be re-shown
};

// Migration: Wordle saved state -> Harf saved state
(function migrateWordleState() {
    let changed = false;
    Object.keys(app.state).forEach(key => {
        if (key.startsWith('wordle_')) {
            const newKey = key.replace('wordle_', 'harf_');
            if (!app.state[newKey]) {
                app.state[newKey] = app.state[key];
                changed = true;
            }
            // We can optionally delete the old key, or keep it for safety. 
            // Let's keep it for now but the app will use 'harf_'
        }
    });
    if (changed) saveState(app.state);
})();

// Start the days-played record from past stats before today's games add to them
loadProgress();

// Cleanup old state entries (older than 7 days)
cleanupOldState(app.state);

document.addEventListener('DOMContentLoaded', () => {
    initTTS();
    initTheme();
    hideJuzOutOfSeason();
    initModeSelector();
    initNavStatus();
    initSidebar();
    initModals();
    initResetButton();
    // Font Size Control
    initFontSizeControl();
    initConnections();
    initHarf();
    initDeduction();
    initScramble();
    initJuzJourney();
    initRootHive();
    restoreViewResultsButtons();
    startCountdown();
    initNotifications();
    initBugReport();
    initLeaderboard();
    showOnboarding();

    // Hash-based deep linking (e.g., #connections, #harf, #deduction, #scramble, #juz, #shukr, #help, #stats, #join=CODE)
    const hash = window.location.hash.replace('#', '');
    const GAME_MODES = ['connections', 'harf', 'deduction', 'scramble', 'roothive', 'juz'];
    if (GAME_MODES.includes(hash)) {
        switchMode(hash);
    } else if (hash === 'wordle') switchMode('harf'); // Redirect old #wordle links
    else if (hash === 'shukr') openModal('shukr-modal');
    else if (hash === 'help') openModal('help-modal');
    else if (hash === 'stats') showStatsModal();
    else if (hash === 'leaderboard') openModal('leaderboard-modal');
    else captureInviteLink(hash); // Opened by initLeaderboard once Firebase is ready

    // Keep mode and URL hash in sync on back/forward navigation (#276).
    window.addEventListener('hashchange', () => {
        const h = window.location.hash.replace('#', '');
        // Invite link tapped while the app is already open: no page load happens
        if (captureInviteLink(h)) processPendingInvite();
        else if (GAME_MODES.includes(h) && h !== app.currentMode) switchMode(h);
        else if (h === 'wordle' && app.currentMode !== 'harf') switchMode('harf');
    });

    // PWA install prompt
    initPWAInstall();

    // Restore saved mode if it's not the default
    if (app.currentMode !== 'connections') {
        switchMode(app.currentMode);
    }
    document.body.dataset.mode = app.currentMode;

    // First visit to the starting game: open its How to Play
    maybeShowFirstTimeHelp(app.currentMode);

    // Track if app is running as installed PWA
    if (window.matchMedia('(display-mode: standalone)').matches) {
        trackEvent('pwa_launch', {
            mode: 'standalone'
        });
    }
});

// ==================== INVITE LINKS ====================
/**
 * Store the group code from an invite hash (join=UMBFUF) for
 * processPendingInvite(). Tolerates chat apps encoding the "=" or
 * attaching trailing punctuation. Returns true if a code was found.
 */
function captureInviteLink(hash) {
    const match = /^join(?:=|%3D)([A-Z0-9]{6})(?![A-Z0-9])/i.exec(hash);
    if (!match) return false;
    window._pendingJoinCode = match[1].toUpperCase();
    // Clear the hash so it doesn't re-trigger on refresh
    history.replaceState(null, '', window.location.pathname);
    return true;
}

// ==================== FONT SIZE CONTROL ====================
function initFontSizeControl() {
    const btn = document.getElementById('font-size-btn');
    if (!btn) {
        console.warn('Font size button not found');
        return;
    }

    console.log('Initializing font size control');

    // Load saved preference
    let currentSize = parseInt(localStorage.getItem('quraniq-font-size') || '0');
    if (isNaN(currentSize) || currentSize < 0 || currentSize > 2) currentSize = 0;

    // Apply initial size
    applyFontSize(currentSize);

    const setSize = (size) => {
        currentSize = size;
        applyFontSize(currentSize);
        localStorage.setItem('quraniq-font-size', currentSize);

        // Show brief toast/feedback
        if (typeof showToast === 'function') {
            showToast(`Text Size: ${FONT_SIZE_NAMES[currentSize]}`);
        }
    };

    btn.addEventListener('click', () => setSize((currentSize + 1) % 3));

    // Explicit A / A+ / A++ choice in the menu
    document.querySelectorAll('.text-size-option').forEach(opt => {
        opt.addEventListener('click', () => setSize(parseInt(opt.dataset.size, 10) || 0));
    });
}

const FONT_SIZE_NAMES = ['Normal', 'Large', 'Extra Large'];

function applyFontSize(sizeIndex) {
    document.documentElement.setAttribute('data-font-size', sizeIndex);
    // Header button shows the current size (A, A+, A++)
    const btn = document.getElementById('font-size-btn');
    if (btn) {
        const plus = btn.querySelector('.font-size-btn-plus');
        if (plus) plus.textContent = '+'.repeat(sizeIndex);
        btn.setAttribute('aria-label', `Text size: ${FONT_SIZE_NAMES[sizeIndex]}. Tap to change`);
    }
    document.querySelectorAll('.text-size-option').forEach(opt => {
        const active = parseInt(opt.dataset.size, 10) === sizeIndex;
        opt.classList.toggle('active', active);
        opt.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
    // Harf boxes and keys scale with text size; re-fit them to the screen
    if (typeof scheduleHarfFit === 'function') scheduleHarfFit();
    // Connections' docked word chips are fitted to the text size too
    if (typeof refitDocks === 'function') refitDocks();
}

// ==================== THEME ====================
function initTheme() {
    const saved = localStorage.getItem('quraniq_theme') || localStorage.getItem('quranpuzzle_theme');
    if (saved === 'dark' || (!saved && window.matchMedia('(prefers-color-scheme: dark)').matches)) {
        document.documentElement.setAttribute('data-theme', 'dark');
    }
    document.getElementById('theme-btn').addEventListener('click', () => {
        const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
        document.documentElement.setAttribute('data-theme', isDark ? 'light' : 'dark');
        localStorage.setItem('quraniq_theme', isDark ? 'light' : 'dark');
        const newTheme = isDark ? 'light' : 'dark';
        announce(isDark ? 'Switched to light mode' : 'Switched to dark mode');
        trackThemeToggle(newTheme);
    });
}

// ==================== MODE SELECTOR (with keyboard nav) ====================
function initModeSelector() {
    const tabs = [...document.querySelectorAll('.mode-tab')];
    tabs.forEach((tab, idx) => {
        tab.addEventListener('click', () => {
            const changed = tab.dataset.mode !== app.currentMode;
            switchMode(tab.dataset.mode);
            // Stuck tabs can be tapped from deep in a long page: open the next game at its top
            if (changed && window.scrollY > 0) window.scrollTo(0, 0);
        });
        // Arrow key navigation between tabs
        tab.addEventListener('keydown', (e) => {
            let newIdx = -1;
            if (e.key === 'ArrowRight' || e.key === 'ArrowDown') {
                newIdx = (idx + 1) % tabs.length;
            } else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') {
                newIdx = (idx - 1 + tabs.length) % tabs.length;
            } else if (e.key === 'Home') {
                newIdx = 0;
            } else if (e.key === 'End') {
                newIdx = tabs.length - 1;
            }
            if (newIdx >= 0) {
                e.preventDefault();
                tabs[newIdx].focus();
                tabs[newIdx].click();
            }
        });
    });
}

function switchMode(mode) {
    app.currentMode = mode;
    localStorage.setItem(MODE_KEY, mode);
    // Keep the URL hash in sync so back/forward and shared links land on
    // the right game (#276: URL and mode could desync). replaceState adds
    // no history entry and fires no hashchange event, so no loop.
    if (['connections', 'harf', 'deduction', 'scramble', 'roothive', 'juz'].includes(mode)) {
        history.replaceState(null, '', '#' + mode);
    }
    document.querySelectorAll('.mode-tab').forEach(t => {
        const isActive = t.dataset.mode === mode;
        t.classList.toggle('active', isActive);
        t.setAttribute('aria-selected', isActive ? 'true' : 'false');
        t.setAttribute('tabindex', isActive ? '0' : '-1');
    });
    document.querySelectorAll('.game-mode').forEach(g => g.classList.toggle('active', g.id === `${mode}-game`));
    document.querySelectorAll('.sidebar-link').forEach(l => l.classList.toggle('active', l.dataset.mode === mode));
    // Lets CSS adapt per game (e.g. move the bug button off the Harf keyboard)
    document.body.dataset.mode = mode;
    if (mode === 'harf' && typeof scheduleHarfFit === 'function') scheduleHarfFit();
    announce(`Switched to ${mode} challenge`);
    trackModeSwitch(mode);
    maybeShowFirstTimeHelp(mode);
}

// ==================== GAME TABS: TODAY'S PROGRESS ====================
const DAILY_GAMES = {
    connections: { name: 'Connections', key: 'conn_', done: s => s.gameOver },
    harf: { name: 'Harf by Harf', key: 'harf_', done: s => s.gameOver },
    deduction: { name: 'Who Am I?', key: 'ded_', done: s => s.gameOver },
    scramble: { name: 'Tarteeb', key: 'scr_', done: s => s.gameOver },
    // Root Hive has no game over: done once it has a result card
    // (Root Master, every word found, or words revealed)
    roothive: { name: 'Root Hive', key: 'roothive_', done: s => s.revealed || s.shown?.master || s.shown?.complete }
};

/** Finished (won or not) on that day, according to the saved progress. */
function isGameDone(mode, day) {
    const game = DAILY_GAMES[mode];
    const saved = app.state[game.key + day];
    return savedStateMatchesPuzzle(saved) && !!game.done(saved);
}

/**
 * Marks each game tab as done or still to play, and makes the tabs stick
 * under the app header once any of the day's games is finished.
 */
function updateNavStatus() {
    const today = getDayNumber();
    Object.keys(DAILY_GAMES).forEach(mode => {
        const tab = document.getElementById(`tab-${mode}`);
        const done = isGameDone(mode, today);
        tab.dataset.status = done ? 'done' : 'pending';
        tab.setAttribute('aria-label', `${DAILY_GAMES[mode].name}, ${done ? 'completed today' : 'not completed yet'}`);
    });

    // app.dayNumber, not today: results left open past midnight keep their tabs
    const sticky = Object.keys(DAILY_GAMES).some(mode => isGameDone(mode, app.dayNumber));
    const nav = document.getElementById('mode-selector');
    if (sticky === nav.classList.contains('is-sticky')) return;
    // Finished a game while the tabs were scrolled away: slide them in
    nav.classList.toggle('slide-in', sticky && window.scrollY > 0);
    nav.classList.toggle('is-sticky', sticky);
    updateStickyTop();
}

/** Tells the Connections category titles where the stuck header and tabs end. */
function updateStickyTop() {
    const nav = document.getElementById('mode-selector');
    const root = document.documentElement;
    if (nav.classList.contains('is-sticky')) {
        root.style.setProperty('--nav-height', `${nav.getBoundingClientRect().height}px`);
    } else {
        root.style.removeProperty('--nav-height');
    }
    observeStickyHeaders(document.getElementById('connections-solved'));
}

function initNavStatus() {
    const nav = document.getElementById('mode-selector');
    updateNavStatus();
    document.addEventListener('quraniq:state-saved', updateNavStatus);

    // Tab height follows the text size and the phone/desktop layout
    if ('ResizeObserver' in window) new ResizeObserver(updateStickyTop).observe(nav, { box: 'border-box' });

    const onScroll = () => nav.classList.toggle('is-scrolled', window.scrollY > 0);
    window.addEventListener('scroll', onScroll, { passive: true });

    // New day (UTC): everything is to play again
    document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible') updateNavStatus();
    });
    setTimeout(updateNavStatus, DAY_MS - Date.now() % DAY_MS + 1000);
}

// ==================== JUZ JOURNEY SEASON ====================
/** Juz Journey only runs in Ramadan (plus a two-week countdown before it). */
function isJuzSeason() {
    if (typeof RAMADAN_START === 'undefined' || typeof RAMADAN_END === 'undefined') return false;
    const now = Date.now();
    return now >= RAMADAN_START.getTime() - 14 * DAY_MS && now < RAMADAN_END.getTime();
}

/**
 * Outside the season the Juz tab only led to a "Ramadan complete" dead end,
 * so remove the tab and menu link. Explicit #juz links (e.g. shared /juz/
 * pages) still open it; only a saved Juz mode is reset.
 */
function hideJuzOutOfSeason() {
    if (isJuzSeason()) return;
    document.getElementById('tab-juz')?.remove();
    document.querySelectorAll('.juz-sidebar-link').forEach(l => l.remove());
    if (app.currentMode === 'juz' && window.location.hash !== '#juz') {
        app.currentMode = 'connections';
        localStorage.setItem(MODE_KEY, 'connections');
    }
}

// ==================== FIRST-TIME HELP ====================
const HELP_SEEN_KEY = 'quraniq_help_seen';
const MODE_STATE_PREFIX = { connections: 'conn_', harf: 'harf_', deduction: 'ded_', scramble: 'scr_' };

/**
 * Open a game's How to Play the first time the player opens that game.
 * Skipped while the welcome card or another dialog is showing, and for
 * players who have already played that game.
 */
function maybeShowFirstTimeHelp(mode) {
    if (typeof shouldShowOnboarding === 'function' && shouldShowOnboarding()) return;
    if (document.getElementById('onboarding-overlay')) return;
    if (document.querySelector('.modal:not(.hidden)')) return;
    let seen = {};
    try { seen = JSON.parse(localStorage.getItem(HELP_SEEN_KEY)) || {}; } catch { seen = {}; }
    if (seen[mode]) return;
    seen[mode] = true;
    localStorage.setItem(HELP_SEEN_KEY, JSON.stringify(seen));

    const prefix = MODE_STATE_PREFIX[mode];
    const playedBefore = (app.stats[mode] && app.stats[mode].played > 0) ||
        (prefix && Object.keys(app.state).some(k => k.startsWith(prefix)));
    if (playedBefore) return;
    showHelpModal();
}

// ==================== SIDEBAR ====================
function initSidebar() {
    const sidebar = document.getElementById('sidebar');
    const overlay = document.getElementById('sidebar-overlay');
    const menuBtn = document.getElementById('menu-btn');

    menuBtn.addEventListener('click', () => {
        sidebar.classList.remove('hidden');
        sidebar.classList.add('visible');
        overlay.classList.remove('hidden');
        menuBtn.setAttribute('aria-expanded', 'true');
        document.getElementById('sidebar-close').focus();
        trackSidebarOpen();
    });

    const closeSidebar = () => {
        sidebar.classList.remove('visible');
        sidebar.classList.add('hidden');
        overlay.classList.add('hidden');
        menuBtn.setAttribute('aria-expanded', 'false');
        menuBtn.focus();
    };

    document.getElementById('sidebar-close').addEventListener('click', closeSidebar);

    // Bug report from the menu (the floating button is hidden in Harf,
    // where it used to cover keyboard keys)
    const bugBtn = document.getElementById('sidebar-bug-btn');
    if (bugBtn) {
        bugBtn.addEventListener('click', () => {
            closeSidebar();
            if (typeof trackBugReportOpen === 'function') trackBugReportOpen();
            if (typeof openBugReportModal === 'function') openBugReportModal();
        });
    }
    overlay.addEventListener('click', closeSidebar);

    // Close sidebar on Escape
    sidebar.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') closeSidebar();
    });

    document.querySelectorAll('.sidebar-link').forEach(link => {
        link.addEventListener('click', e => {
            e.preventDefault();
            trackSidebarLink(link.dataset.mode);
            switchMode(link.dataset.mode);
            closeSidebar();
        });
    });

    // Save progress button
    document.getElementById('save-progress-btn').addEventListener('click', async () => {
        closeSidebar();
        trackSaveProgress();
        const saveCode = exportProgress();
        if (navigator.share) {
            try {
                await navigator.share({
                    title: 'QuranIQ Save Code',
                    text: `My QuranIQ save code (keep this safe!):\n\n${saveCode}`
                });
            } catch {
                // User cancelled share, copy to clipboard instead
                await navigator.clipboard.writeText(saveCode);
                showToast('Save code copied to clipboard! Keep it safe.');
            }
        } else {
            await navigator.clipboard.writeText(saveCode);
            showToast('Save code copied to clipboard! Keep it safe.');
        }
    });

    // Restore progress button
    document.getElementById('restore-progress-btn').addEventListener('click', () => {
        closeSidebar();
        openModal('restore-modal');
    });

    // Shukr button
    document.getElementById('shukr-btn').addEventListener('click', () => {
        closeSidebar();
        trackShukrOpen();
        openModal('shukr-modal');
    });
    document.getElementById('shukr-close').addEventListener('click', () => closeModal('shukr-modal'));

    // Sidebar leaderboard button
    document.getElementById('sidebar-leaderboard-btn')?.addEventListener('click', () => {
        closeSidebar();
        if (typeof openLeaderboard === 'function') openLeaderboard();
    });

    // Dhikr counter
    initDhikrCounter();

    // Restore modal handlers
    document.getElementById('restore-close').addEventListener('click', () => closeModal('restore-modal'));
    document.getElementById('restore-cancel-btn').addEventListener('click', () => closeModal('restore-modal'));
    document.getElementById('restore-confirm-btn').addEventListener('click', () => {
        const input = document.getElementById('restore-input').value.trim();
        if (!input) {
            showToast('Please paste your save code first.');
            return;
        }
        const result = importProgress(input);
        if (result.success) {
            trackRestoreProgress(true);
            closeModal('restore-modal');
            showToast(result.message);
            setTimeout(() => location.reload(), 1500);
        } else {
            trackRestoreProgress(false);
            showToast(result.message);
        }
    });
}

// ==================== MODALS ====================
function initModals() {
    document.getElementById('stats-btn').addEventListener('click', () => { trackModalOpen('stats'); showStatsModal(); });
    document.getElementById('stats-close').addEventListener('click', () => closeModal('stats-modal'));
    document.getElementById('help-btn').addEventListener('click', () => { trackModalOpen('help'); showHelpModal(); });
    document.getElementById('help-close').addEventListener('click', () => closeModal('help-modal'));
    document.getElementById('leaderboard-btn')?.addEventListener('click', () => { if (typeof openLeaderboard === 'function') openLeaderboard(); });
    document.getElementById('lb-close')?.addEventListener('click', () => closeModal('leaderboard-modal'));
    initResultSheet();

    // Close modals on overlay click
    document.querySelectorAll('.modal').forEach(m => {
        m.addEventListener('click', e => {
            if (e.target !== m) return;
            if (m.id === 'result-modal') dismissResultSheet();
            else closeModal(m.id);
        });
    });

    // Close modals on Escape
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
            document.querySelectorAll('.modal:not(.hidden)').forEach(m => {
                if (m.id === 'result-modal') dismissResultSheet();
                else closeModal(m.id);
            });
        }
    });

    // Stats mode tabs
    document.querySelectorAll('.stats-tab').forEach(tab => {
        tab.addEventListener('click', () => {
            app.statsViewMode = tab.dataset.statsMode;
            trackStatsTabSwitch(tab.dataset.statsMode);
            if (tab.dataset.statsMode === 'insights') trackInsightsView();
            document.querySelectorAll('.stats-tab').forEach(t => {
                const isActive = t.dataset.statsMode === app.statsViewMode;
                t.classList.toggle('active', isActive);
                t.setAttribute('aria-selected', isActive ? 'true' : 'false');
            });
            renderStatsContent();
        });
    });
}

// ==================== HIDDEN DEV RESET (tap logo 5x) ====================
function initResetButton() {
    let tapCount = 0;
    let tapTimer = null;
    const logo = document.querySelector('.logo');
    if (!logo) return;
    logo.addEventListener('click', () => {
        tapCount++;
        clearTimeout(tapTimer);
        tapTimer = setTimeout(() => { tapCount = 0; }, 1500);
        if (tapCount >= 5) {
            tapCount = 0;
            const stateStr = localStorage.getItem('quraniq_state');
            const juzStr = localStorage.getItem('quraniq_juz');
            let output = "=== QURANIQ DEBUG DATA ===\n";
            if (stateStr) {
                const s = JSON.parse(stateStr);
                const day = getDayNumber();
                output += "Day: " + day + "\n";
                output += "Connections: " + JSON.stringify(s['conn_' + day]) + "\n";
                output += "Deduction: " + JSON.stringify(s['ded_' + day]) + "\n";
                output += "Scramble: " + JSON.stringify(s['scr_' + day]) + "\n";
                output += "Harf: " + JSON.stringify(s['harf_' + day] || s['wordle_' + day]) + "\n";
            }
            output += "Juz: " + juzStr + "\n";

            navigator.clipboard.writeText(output).then(() => {
                showToast('Debug data copied to clipboard!');
            }).catch(e => {
                showToast('Failed to copy debug data.');
                console.error(e);
            });
        }
    });
}

// ==================== PER-MODE STATS ====================
function showStatsModal() {
    // Default to current game mode
    app.statsViewMode = app.currentMode;
    document.querySelectorAll('.stats-tab').forEach(t => {
        const isActive = t.dataset.statsMode === app.statsViewMode;
        t.classList.toggle('active', isActive);
        t.setAttribute('aria-selected', isActive ? 'true' : 'false');
    });
    renderStatsContent();
    openModal('stats-modal');
}

function renderStatsContent() {
    const insightsEl = document.getElementById('performance-insights');
    const statsGrid = document.querySelector('.stats-grid');
    const distHeading = document.getElementById('dist-heading');
    const distEl = document.getElementById('guess-distribution');

    if (app.statsViewMode === 'insights') {
        // Show insights, hide regular stats
        statsGrid.style.display = 'none';
        distHeading.style.display = 'none';
        distEl.style.display = 'none';
        insightsEl.style.display = 'block';
        renderPerformanceInsights();
        return;
    }

    // Show regular stats, hide insights
    statsGrid.style.display = '';
    distHeading.style.display = '';
    distEl.style.display = '';
    insightsEl.style.display = 'none';

    const s = app.stats[app.statsViewMode] || createDefaultModeStats();
    document.getElementById('stat-played').textContent = s.played;
    // Root Hive never records a loss, so a win rate would always read 100%
    const isHive = app.statsViewMode === 'roothive';
    const winPctEl = document.getElementById('stat-win-pct');
    winPctEl.textContent = isHive ? averageHiveCrescents(s)
        : (s.played ? Math.round((s.won / s.played) * 100) : 0);
    winPctEl.nextElementSibling.textContent = isHive ? 'Average 🌙' : 'Win %';
    document.getElementById('stat-streak').textContent = liveStreak(s);
    document.getElementById('stat-max-streak').textContent = s.maxStreak;

    const chart = DIST_CHARTS[app.statsViewMode] || DIST_CHARTS.harf;
    const maxDist = Math.max(1, ...Object.values(s.distribution));
    distHeading.textContent = chart.heading;
    distEl.innerHTML = `<p class="dist-hint">${chart.hint}</p>`;
    for (let i = 1; i <= 6; i++) {
        const count = s.distribution[i] || 0;
        const label = chart.labels[i - 1];
        if (label === undefined) continue; // this game can never score here
        const pct = Math.max(8, (count / maxDist) * 100);
        distEl.innerHTML += `<div class="dist-row"><div class="dist-label">${label}</div><div class="dist-bar" style="width:${pct}%" role="progressbar" aria-valuenow="${count}" aria-valuemin="0" aria-valuemax="${maxDist}">${count}</div></div>`;
    }
}

// What each game stores in its 1-6 distribution. labels[i] is the row for stored value i + 1.
const DIST_CHARTS = {
    connections: { heading: 'Wins by Mistakes Left', hint: 'Higher is better: 4 means no mistakes', labels: ['1', '2', '3', '4'] },
    harf: { heading: 'Wins by Guesses Used', hint: 'Lower is better', labels: ['1', '2', '3', '4', '5', '6'] },
    deduction: { heading: 'Wins by Clues Used', hint: 'Lower is better', labels: ['0', '1', '2', '3', '4', '5+'] },
    scramble: { heading: 'Wins by Hints Used', hint: 'Lower is better', labels: ['0', '1', '2', '3'] },
    roothive: { heading: 'Crescents Earned', hint: 'Higher is better', labels: ['1', '2', '3', '4', '5'] }
};

/** Average crescents (out of 5) per Root Hive day, to 1 decimal. */
function averageHiveCrescents(s) {
    let days = 0, total = 0;
    for (let i = 1; i <= 5; i++) {
        days += s.distribution[i] || 0;
        total += i * (s.distribution[i] || 0);
    }
    return days ? Math.round((total / days) * 10) / 10 : 0;
}

function updateModeStats(mode, won, guessNum) {
    const s = app.stats[mode];
    if (!s) return;
    const today = app.dayNumber;

    // Don't record stats when serving yesterday's stale puzzle
    if (typeof isServingStale === 'function' && isServingStale()) return;

    // Prevent double-counting same day for same mode
    if (s.lastDay === today) return;

    recordDayPlayed(today);
    s.played++;
    if (won) {
        s.won++;
        s.streak = (s.lastDay === today - 1 || s.lastDay === -1) ? s.streak + 1 : 1;
        s.maxStreak = Math.max(s.maxStreak, s.streak);
        if (guessNum >= 1 && guessNum <= 6) {
            s.distribution[guessNum] = (s.distribution[guessNum] || 0) + 1;
        }
    } else {
        s.streak = 0;
    }
    s.lastDay = today;
    saveStats(app.stats);
    getPlayerLevel(); // bank any level this game just earned
    // Submit score to leaderboard (async, non-blocking)
    submitScore().catch(() => { });
}

// ==================== HELP MODAL ====================
function showHelpModal() {
    const content = document.getElementById('help-content');
    const helps = {
        connections: `
            <h3>Ayah Connections</h3>
            <p>Find four groups of four related Quranic items. Select four items you think belong together, then tap Submit.</p>
            <p>Difficulty increases with each group:</p>
            <p>🟨 Easiest &rarr; 🟩 &rarr; 🟦 &rarr; 🟪 Hardest</p>
            <p>You have 4 mistakes before the session ends. Each incorrect guess costs one attempt.</p>
            <p><strong>Scoring (max 8 points):</strong></p>
            <p>🌒 1 point for solving a row &nbsp; | &nbsp; 🌙 2 points for solving + reviewing all verses in that row</p>
        `,
        harf: `
            <h3>Harf by Harf</h3>
            <p>Guess the Arabic Quranic word in 6 tries. Use the on-screen Arabic keyboard to type letters.</p>
            <div class="example-row" style="direction:rtl">
                <div class="example-cell" style="background:var(--correct)">ر</div>
                <div class="example-cell" style="background:var(--absent)">ح</div>
                <div class="example-cell" style="background:var(--present)">م</div>
                <div class="example-cell" style="background:var(--absent)">ة</div>
            </div>
            <p><strong style="color:var(--correct)">Green</strong> = correct letter & position. <strong style="color:var(--present)">Yellow</strong> = correct letter, wrong position. <strong style="color:var(--absent)">Gray</strong> = not in the word.</p>
            <p>The same colour key is shown under the board while you play.</p>
            <p>An English hint is shown to help you guess the Arabic word. The answer is a dictionary form without ال.</p>
            <p>Hamza and letter forms don't matter: ا = أ = إ = آ, ي = ى, ه = ة. Type the word as you normally would.</p>
            <p><strong>💡 Reveal a Letter</strong> shows one correct letter in its own row. It uses one of your 6 tries and one 🌙.</p>
            <p>Press <strong>إدخال / Enter</strong> to check a word and <strong>حذف / Delete</strong> to remove a letter.</p>
            <p><strong>New to Arabic letters?</strong> Turn on <strong>Letter help</strong> in the ☰ menu. Each key shows its sound in English letters and says it when you tap. Hold a key to hear it without typing. It’s free and doesn’t change your score.</p>
        `,
        deduction: `
            <h3>Who Am I?</h3>
            <p>A Quranic figure speaks in first person through progressive clues. Tap to reveal clues one at a time and figure out who is speaking!</p>
            <p>Select your answers for each category, then submit. The fewer clues you need, the better your score!</p>
        `,
        scramble: `
            <h3>Tarteeb</h3>
            <p>A verse has been split into parts. Put them back in order in the numbered spaces. <strong>Space 1</strong> is the start of the verse.</p>
            <ol style="text-align:left;margin:8px auto;max-width:320px">
                <li><strong>Tap a part</strong> to pick it up.</li>
                <li><strong>Tap a numbered space</strong> to put it there.</li>
                <li>When all are placed, tap <strong>Check my order</strong>.</li>
            </ol>
            <p><strong>To change the order:</strong> tap a placed part, then tap another space. If that space is full, the two trade places. <strong>Undo</strong> takes back your last move.</p>
            <p>You can also <strong>drag</strong>: slide a part by its dots, or press on it for a moment and then move it.</p>
            <p>After a check, <strong>✓</strong> is in the right place and <strong>✗</strong> needs to move. You have as many tries as there are parts (at least 3). Each wrong check costs 1🌙.</p>
            <p><strong>Hints</strong> also cost 1🌙 each:</p>
            <ul style="text-align:left;margin:8px auto;max-width:320px">
                <li>Hint 1 shows the English under every part</li>
                <li>Hints 2 and 3 put one part in its right place and lock it 🔒</li>
            </ul>
        `,
        roothive: `
            <h3>Root Hive</h3>
            <p>Make as many Quranic words as you can from the seven letters in the hive. Every word must use the <strong>centre letter</strong>, and letters can be reused.</p>
            <p>Most Arabic words grow from a three-letter <strong>root</strong>. Today’s root is shown above the hive, and its letters are marked in gold. Words built from it are the <strong>root family</strong>.</p>
            <ul style="text-align:left;margin:8px auto;max-width:320px">
                <li>Words are Quranic dictionary forms of 3+ letters: كتاب, not الكتاب or كتابهم</li>
                <li>Tashkeel and hamzas don’t matter: أ = ا, ة = ه, ى = ي</li>
                <li>Points: 1 for a 3-letter word, +1 for each extra letter, +2 for root-family words</li>
            </ul>
            <p><strong>Crescents:</strong> climb the ranks to earn up to <strong>5🌙</strong> — Seeker, Learner, Reader, Scholar and Root Master each add one. Your crescents count towards the leaderboard, and you can keep playing for the full hive.</p>
            <p><strong>Play at your level.</strong> Experts can chase every word unaided. If you’re learning, tap 💡 (or press ?) for a clue — each press clues a new word — or open the <strong>Hints</strong> tab to pick one:</p>
            <ul style="text-align:left;margin:8px auto;max-width:320px">
                <li><strong>Free:</strong> a map of how many words are left, by first letter and length</li>
                <li><strong>Meaning</strong> (free): its English meaning and word type</li>
                <li><strong>First letter</strong> (−1 point on that word). Too many can cost you a 🌙</li>
                <li><strong>Show word</strong>: adds it to your list for 0 points, so you can still learn it</li>
            </ul>
            <p>Tap any word you find to learn its meaning, pattern, and a verse where it appears.</p>
            <p><strong>Keyboard:</strong> type Arabic letters or 1–7, Enter to submit, Backspace to delete, Space to shuffle, ? for a hint.</p>
        `,
        juz: `
            <h3>Juz Journey</h3>
            <p>Explore one Juz of the Quran each day of Ramadan through 4 rounds:</p>
            <ul style="text-align:left;margin:8px auto;max-width:300px">
                <li><strong>📖 Verse Discovery</strong> — Listen to a verse and tap words for English meanings (each costs 1🌙)</li>
                <li><strong>🎯 Theme</strong> — Identify the verse's theme (2 attempts)</li>
                <li><strong>📜 Surah</strong> — Name which Surah the verse belongs to (2 attempts)</li>
                <li><strong>📊 Order</strong> — Arrange the Surahs of the Juz in correct order</li>
            </ul>
            <p>Earn up to <strong>5🌙</strong> per Juz. Hints reduce your score, so use them wisely!</p>
        `
    };
    content.innerHTML = helps[app.currentMode] || helps.connections;
    openModal('help-modal');
}

// ==================== RESULT MODAL ====================
function showResultModal({ icon, title, learn, verse, arabic, translation, emojiGrid, statsText, shareText, moons, verseRef, crescentRow, connScore, exploredCount, totalVerses, dynamicShareFn }) {
    // Cache the result so it can be re-opened later
    app.lastResults[app.currentMode] = { icon, title, learn, verse, arabic, translation, emojiGrid, statsText, shareText, moons, verseRef, crescentRow, connScore, exploredCount, totalVerses, dynamicShareFn };
    // Show the "View Results" button in the game area
    showViewResultsButton(app.currentMode);

    // Submit score to Firebase group leaderboard (non-blocking)
    if (typeof submitFirebaseScore === 'function') {
        let fbMoons = 0;
        if (moons !== undefined && moons !== null) {
            fbMoons = moons;
        } else if (connScore !== undefined && connScore !== null) {
            // Connections: use totalScore (🌒=1pt, 🌙=2pts, max 8)
            fbMoons = connScore;
        }
        submitFirebaseScore(app.currentMode, fbMoons).catch(() => { });
    }

    document.getElementById('result-icon').textContent = icon;
    document.getElementById('result-title').textContent = title;

    renderResultLearn(learn);

    const verseEl = document.getElementById('result-verse');
    // Try to extract a surah:ayah ref for linking
    const linkRef = verseRef || extractVerseRef(translation) || extractVerseRef(verse);
    const linkParsed = linkRef ? parseQuranRef(linkRef) : null;

    if (arabic || translation) {
        verseEl.style.display = 'block';
        let translationHtml = translation || '';
        // Strip the numeric ref from the translation text (we'll show it in the title instead)
        if (linkParsed && translationHtml) {
            const refPattern = new RegExp(`\\s*${linkParsed.surah}:${linkParsed.ayah}(?:-\\d+)?\\s*[—–-]?\\s*`);
            translationHtml = translationHtml.replace(refPattern, '').trim();
            // Also strip leading "— " if the ref was at the start
            translationHtml = translationHtml.replace(/^[—–-]\s*/, '').trim();
        }
        // Build Surah name title
        const surahName = linkParsed ? getSurahName(linkParsed.surah) : null;
        const surahTitle = surahName
            ? `Surah ${surahName} (${linkParsed.surah}:${linkParsed.ayah})`
            : (linkRef || '');
        const quranUrl = linkParsed
            ? `https://sabaq.net/?s=${linkParsed.surah}&v=${linkParsed.ayah}`
            : null;
        // Build the verse card as a clickable link
        const titleHtml = surahTitle
            ? `<div class="result-verse-title">${quranUrl ? '<span aria-hidden="true">📖</span> ' : ''}${surahTitle}</div>`
            : '';
        const arabicHtml = arabic ? `<span class="result-verse-arabic">${arabic}</span>` : '';
        const transHtml = translationHtml ? `<span class="translation">— ${translationHtml}</span>` : '';
        if (quranUrl) {
            verseEl.innerHTML = `<a href="${quranUrl}" target="_blank" rel="noopener noreferrer" class="result-verse-link" title="Read on Sabaq.net">${titleHtml}${arabicHtml}${transHtml}</a>`;
        } else {
            verseEl.innerHTML = `${titleHtml}${arabicHtml}${transHtml}`;
        }
    } else if (app.currentMode === 'connections' && crescentRow) {
        // For connections: show review stats and encourage more review
        verseEl.style.display = 'block';
        const freshData = typeof getConnCrescentData === 'function' ? getConnCrescentData() : { totalExplored: exploredCount || 0, totalVerses: totalVerses || 16, totalScore: connScore || 0 };
        const allExplored = freshData.totalExplored >= freshData.totalVerses;
        verseEl.innerHTML = `<div class="conn-explore-stats" style="cursor:pointer;">
            <div class="explore-count">Verses reviewed: <strong>${freshData.totalExplored}/${freshData.totalVerses}</strong> | Score: <strong>${freshData.totalScore}/8</strong></div>
            ${!allExplored ? '<div class="explore-hint">\uD83C\uDF19 Tap rows below to review more verses and earn 2pts per row</div>' : '<div class="explore-hint explore-complete">\u2728 All verses reviewed! Ma sha Allah! \u2728</div>'}
        </div>`;
        if (!allExplored) {
            verseEl.querySelector('.conn-explore-stats').addEventListener('click', () => {
                trackExplorePromptTap();
                closeModal('result-modal');
                setTimeout(() => expandAllConnRows(), 300);
            });
        }
    } else if (app.currentMode === 'connections') {
        // Tappable prompt that closes modal and expands rows
        verseEl.style.display = 'block';
        verseEl.innerHTML = '<span class="translation conn-explore-tap" style="font-style:italic; cursor:pointer;">Tap to review the ayahs from today\'s puzzle \u25BC</span>';
        verseEl.querySelector('.conn-explore-tap').addEventListener('click', () => {
            trackExplorePromptTap();
            closeModal('result-modal');
            setTimeout(() => expandAllConnRows(), 300);
        });
    } else if (app.currentMode === 'juz') {
        // For Juz Journey: show educational focus
        verseEl.style.display = 'block';
        verseEl.innerHTML = '<div class="juz-results-explorer-hint">🌙 Explore your Juz Journey summary below or share your results!</div>';
    } else {
        verseEl.style.display = 'none';
    }

    document.getElementById('result-grid').textContent = emojiGrid || '';

    // Crescent / Moon display
    const moonsEl = document.getElementById('result-stars');
    if (crescentRow) {
        // Connections mode: show dynamic crescent row with score
        const freshData = typeof getConnCrescentData === 'function' ? getConnCrescentData() : null;
        const displayRow = freshData ? freshData.crescentRow : crescentRow;
        const displayScore = freshData ? freshData.totalScore : (connScore || 0);
        moonsEl.textContent = `${displayRow} ${displayScore}/8`;
        moonsEl.style.display = 'block';
    } else if (moons !== undefined && moons !== null) {
        moonsEl.textContent = '\uD83C\uDF19'.repeat(moons) + '\uD83C\uDF11'.repeat(5 - moons);
        moonsEl.style.display = 'block';
    } else {
        moonsEl.style.display = 'none';
    }
    // For connections, refresh statsText with current score
    if (app.currentMode === 'connections' && typeof getConnCrescentData === 'function') {
        const freshScore = getConnCrescentData();
        const correctCount = conn.solved.length === 4 && conn.mistakes > 0 ? 4 : (conn.correctCount ?? 0);
        const mistakesUsed = 4 - conn.mistakes;
        document.getElementById('result-stats').textContent = `Score: ${freshScore.totalScore}/8 | Groups: ${correctCount}/4 | Mistakes: ${mistakesUsed}/4`;
    } else {
        document.getElementById('result-stats').textContent = statsText || '';
    }

    // Ensure share actions are visible (may have been hidden by encouragement modal)
    const actionsEl = document.querySelector('#result-modal .result-actions');
    if (actionsEl) actionsEl.style.display = '';

    // Share buttons — use dynamicShareFn if available (for connections)
    const shareBtn = document.getElementById('share-btn');
    const copyBtn = document.getElementById('copy-btn');
    const toast = document.getElementById('share-toast');

    const newShareBtn = shareBtn.cloneNode(true);
    shareBtn.parentNode.replaceChild(newShareBtn, shareBtn);
    newShareBtn.id = 'share-btn';

    const newCopyBtn = copyBtn.cloneNode(true);
    copyBtn.parentNode.replaceChild(newCopyBtn, copyBtn);
    newCopyBtn.id = 'copy-btn';

    const getShareText = () => {
        // If there's a dynamic share function, call it for fresh data
        if (typeof dynamicShareFn === 'function') return dynamicShareFn();
        return shareText;
    };

    const doShare = async () => {
        const text = getShareText();
        if (navigator.share) {
            try {
                await navigator.share({ text });
                trackShare(app.currentMode, 'native_share');
            } catch { }
        } else {
            await navigator.clipboard.writeText(text);
            toast.classList.remove('hidden');
            setTimeout(() => toast.classList.add('hidden'), 2000);
            trackShare(app.currentMode, 'clipboard');
        }
    };

    newShareBtn.addEventListener('click', doShare);
    newCopyBtn.addEventListener('click', async () => {
        const text = getShareText();
        await navigator.clipboard.writeText(text);
        toast.classList.remove('hidden');
        announce('Copied to clipboard');
        setTimeout(() => toast.classList.add('hidden'), 2000);
        trackShare(app.currentMode, 'clipboard');
    });

    // ===== Verse Audio Autoplay =====
    const audioContainer = document.getElementById('result-audio');
    const autoplayBtn = document.getElementById('result-autoplay-btn');
    const isMuted = localStorage.getItem('quraniq_audio_mute') === '1';
    const audioRef = linkRef;

    if (audioRef && linkParsed) {
        audioContainer.style.display = 'flex';

        // Autoplay toggle button
        const newAutoplayBtn = autoplayBtn.cloneNode(true);
        autoplayBtn.parentNode.replaceChild(newAutoplayBtn, autoplayBtn);
        newAutoplayBtn.id = 'result-autoplay-btn';

        const updateAutoplayState = (muted) => {
            if (muted) {
                newAutoplayBtn.textContent = '\uD83D\uDD07 Auto-play off';
                newAutoplayBtn.classList.remove('active');
            } else {
                newAutoplayBtn.textContent = '\uD83D\uDD0A Auto-play on';
                newAutoplayBtn.classList.add('active');
            }
        };
        updateAutoplayState(isMuted);

        newAutoplayBtn.addEventListener('click', () => {
            const nowMuted = localStorage.getItem('quraniq_audio_mute') === '1';
            if (nowMuted) {
                localStorage.removeItem('quraniq_audio_mute');
                updateAutoplayState(false);
                playQuranAudio(audioRef);
                showToast('Verse recitation auto-play enabled');
            } else {
                localStorage.setItem('quraniq_audio_mute', '1');
                updateAutoplayState(true);
                if (typeof stopQuranAudio === 'function') stopQuranAudio();
                showToast('Verse recitation auto-play disabled');
            }
        });

        // Autoplay if not muted
        if (!isMuted) {
            setTimeout(() => {
                // Closed already: don't start reciting over the next game
                if (isResultSheetOpen()) playQuranAudio(audioRef);
            }, 600);
        }
    } else {
        audioContainer.style.display = 'none';
    }

    openResultSheet(app.currentMode);
}

/**
 * The word just played, above the verse: vowelled word, transliteration,
 * meaning, root and its recitation. Only `word` is certain to exist (puzzles
 * made before Dec 2026 have nothing else), so every other part is optional.
 */
function renderResultLearn(learn) {
    const el = document.getElementById('result-learn');
    if (!el) return; // an older cached page
    el.replaceChildren();
    el.hidden = !learn?.word;
    if (el.hidden) return;

    const add = (parent, tag, cls, text, lang) => {
        const value = typeof text === 'string' ? text.trim() : '';
        if (!value) return;
        const node = document.createElement(tag);
        node.className = cls;
        node.textContent = value;
        if (lang) { node.lang = lang; node.dir = 'rtl'; }
        parent.appendChild(node);
        return node;
    };

    if (learn.ref) {
        const play = add(el, 'button', 'result-learn-play', '▶');
        play.type = 'button';
        play.setAttribute('aria-label', 'Hear the word recited');
        play.addEventListener('click', () => {
            stopQuranAudio(); // the verse may be playing itself
            speakArabic(learn.word, learn.ref, learn.position);
        });
        fetchWordByWord(learn.ref); // ready before the tap: iOS blocks sound that starts late
    }
    const head = el.appendChild(document.createElement('div'));
    head.className = 'result-learn-head';
    add(head, 'span', 'result-learn-word', learn.word, 'ar');
    add(head, 'span', 'result-learn-translit', learn.translit);
    const info = el.appendChild(document.createElement('div'));
    info.className = 'result-learn-info';
    add(info, 'span', 'result-learn-meaning', learn.meaning);
    if (typeof learn.root === 'string' && learn.root.trim()) {
        const root = add(info, 'span', 'result-learn-root', 'Root ');
        root.append(' ');
        add(root, 'bdi', '', [...learn.root.replace(/\s/g, '')].join(' '), 'ar');
    }
    if (!info.childNodes.length) info.remove();
}

// ==================== RESULT SHEET ====================
// Shared by every game: opening, the "Next game" button and the ways to close it.
const resultSheet = { mode: null, closeTimer: 0 };
const RESULT_CLOSE_MS = 220; // matches the .closing transition in style.css

function isResultSheetOpen() {
    const modal = document.getElementById('result-modal');
    return !modal.classList.contains('hidden') && !modal.classList.contains('closing');
}

/** The first of today's games still to play, counting on from this one. */
function nextUnplayedGame(mode) {
    const games = Object.keys(DAILY_GAMES);
    const from = games.indexOf(mode) + 1; // Juz is not a daily game: start at the first
    return [...games.slice(from), ...games.slice(0, from)]
        .find(g => g !== mode && !isGameDone(g, app.dayNumber)) || null;
}

function openResultSheet(mode) {
    clearTimeout(resultSheet.closeTimer);
    resultSheet.mode = mode;
    const modal = document.getElementById('result-modal');
    modal.classList.remove('closing', 'dragging');
    resetResultDrag();

    const next = nextUnplayedGame(mode);
    const nextBtn = document.getElementById('result-next-btn');
    nextBtn.dataset.next = next || '';
    nextBtn.textContent = next ? `Next game: ${DAILY_GAMES[next].name} →` : 'Done ✓';

    openModal('result-modal');
    document.getElementById('result-scroll').scrollTop = 0;
    updateResultMore();
}

/** Close the sheet and stay on the game. The result stays behind "View Results & Share". */
function dismissResultSheet() {
    if (!isResultSheetOpen()) return;
    const modal = document.getElementById('result-modal');
    const mode = resultSheet.mode;
    modal.classList.remove('dragging');
    modal.classList.add('closing');
    if (typeof stopQuranAudio === 'function') stopQuranAudio();

    resultSheet.closeTimer = setTimeout(() => {
        modal.classList.remove('closing');
        resetResultDrag();
        // Another dialog may have replaced the sheet meanwhile
        if (modal.classList.contains('hidden')) return;
        closeModal('result-modal');
        // Closing a Connections result opens its verses for review
        if (mode === 'connections' && app.currentMode === 'connections') expandAllConnRows();
        showToast('Result saved. Tap “View Results” to see it again', 2600);
    }, RESULT_CLOSE_MS);
}

function goToNextGame() {
    const next = document.getElementById('result-next-btn').dataset.next;
    if (!next) {
        dismissResultSheet();
        return;
    }
    if (!isResultSheetOpen()) return;
    closeModal('result-modal');
    document.getElementById(`tab-${next}`).focus({ preventScroll: true });
    switchMode(next);
    window.scrollTo(0, 0);
}

/** Fade and "More" button while part of the result is below the fold. */
function updateResultMore() {
    const scroller = document.getElementById('result-scroll');
    const left = scroller.scrollHeight - scroller.clientHeight - scroller.scrollTop;
    scroller.parentNode.classList.toggle('has-more', left > 12);
}

function resetResultDrag() {
    document.getElementById('result-modal').style.removeProperty('--drag');
}

function initResultSheet() {
    const modal = document.getElementById('result-modal');
    const sheet = document.getElementById('result-sheet');
    const scroller = document.getElementById('result-scroll');

    document.getElementById('result-close').addEventListener('click', dismissResultSheet);
    document.getElementById('result-grabber').addEventListener('click', dismissResultSheet);
    document.getElementById('result-next-btn').addEventListener('click', goToNextGame);

    document.getElementById('result-more').addEventListener('click', () => {
        scroller.scrollBy({ top: scroller.clientHeight * 0.8, behavior: 'smooth' });
    });
    scroller.addEventListener('scroll', updateResultMore, { passive: true });
    if ('ResizeObserver' in window) {
        const watcher = new ResizeObserver(updateResultMore);
        [scroller, ...scroller.children].forEach(el => watcher.observe(el));
    }

    // Swipe down to close. Inside the scrolling part this only starts from its
    // top, so scrolling back up through a long result never closes it.
    let start = null;
    let last = null;
    let velocity = 0; // px per ms, downwards

    sheet.addEventListener('touchstart', e => {
        start = null;
        if (e.touches.length !== 1 || !isResultSheetOpen()) return;
        const t = e.touches[0];
        const inScroller = scroller.contains(e.target);
        start = { x: t.clientX, y: t.clientY, inScroller, atTop: scroller.scrollTop <= 0, dragging: false };
        last = { y: t.clientY, time: e.timeStamp };
        velocity = 0;
    }, { passive: true });

    sheet.addEventListener('touchmove', e => {
        if (!start) return;
        const t = e.touches[0];
        const dy = t.clientY - start.y;
        const dx = t.clientX - start.x;
        if (!start.dragging) {
            if (dy === 0 && dx === 0) return;
            const swipingDown = dy > 0 && dy > Math.abs(dx);
            if (e.touches.length !== 1 || !swipingDown || !e.cancelable || (start.inScroller && !start.atTop)) {
                start = null; // a scroll, pinch or sideways move
                return;
            }
            start.dragging = true;
            modal.classList.add('dragging');
        }
        e.preventDefault();
        const dt = e.timeStamp - last.time;
        if (dt > 0) velocity = (t.clientY - last.y) / dt;
        last = { y: t.clientY, time: e.timeStamp };
        modal.style.setProperty('--drag', `${Math.max(0, dy)}px`);
    }, { passive: false });

    const endDrag = e => {
        if (!start) return;
        const { dragging, y } = start;
        start = null;
        if (!dragging) return;
        modal.classList.remove('dragging');
        const dy = last.y - y;
        const flick = velocity > 0.5 && dy > 40 && e.timeStamp - last.time < 100;
        if (e.type === 'touchend' && (dy > 110 || flick)) dismissResultSheet();
        else resetResultDrag(); // not far enough: spring back
    };
    sheet.addEventListener('touchend', endDrag);
    sheet.addEventListener('touchcancel', endDrag);
}

// ==================== VIEW RESULTS BUTTON ====================
function showViewResultsButton(mode) {
    const containerId = `${mode}-game`;
    const container = document.getElementById(containerId);
    if (!container) return;

    // Remove any existing button first
    const existing = container.querySelector('.view-results-btn');
    if (existing) existing.remove();

    updateNavStatus(); // a finished game was restored or just completed

    const btn = document.createElement('button');
    btn.className = 'btn btn-primary view-results-btn';
    btn.innerHTML = '📊 View Results & Share';
    btn.setAttribute('aria-label', 'View results and share');
    btn.addEventListener('click', () => {
        const cached = app.lastResults[mode];
        if (cached) {
            // Temporarily set currentMode so the result modal uses the right mode
            const prevMode = app.currentMode;
            app.currentMode = mode;
            showResultModal(cached);
            app.currentMode = prevMode;
        }
    });
    container.appendChild(btn);

    // Hide controls to declutter UI
    if (mode === 'connections') {
        const controls = container.querySelector('.connections-controls');
        if (controls) controls.style.display = 'none';
    } else if (mode === 'scramble') {
        const controls = container.querySelector('.scramble-controls');
        if (controls) controls.style.display = 'none';
    } else if (mode === 'juz') {
        // Juz results are rendered inside juz-puzzle-container, so we append the button there
        const juzScrollContainer = document.getElementById('juz-puzzle-container');
        if (juzScrollContainer) {
            juzScrollContainer.appendChild(btn);
            // Scroll to it
            btn.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }
    }
}

// Restore "View Results" buttons on page load for completed games
function restoreViewResultsButtons() {
    // Each game mode's setup function now handles restoring the View Results button
    // after the async puzzle load completes. This function is kept for backward
    // compatibility but the actual restore happens in:
    //   - setupConnectionsGame()
    //   - setupHarfGame()
    //   - setupDeductionGame()
    //   - setupScrambleGame()
}

// ==================== COUNTDOWN TIMER (UTC-based) ====================
function startCountdown() {
    const el = document.getElementById('countdown-timer');
    const update = () => {
        const now = Date.now();
        const todayStart = Math.floor(now / DAY_MS) * DAY_MS;
        const tomorrowStart = todayStart + DAY_MS;
        const diff = tomorrowStart - now;
        const h = Math.floor(diff / 3600000);
        const m = Math.floor((diff % 3600000) / 60000);
        const s = Math.floor((diff % 60000) / 1000);
        el.textContent = `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
    };
    update();
    setInterval(update, 1000);
}

// ==================== PERFORMANCE INSIGHTS ====================

function getGameInsight(mode, stats) {
    if (stats.played === 0) return null;

    const modeNames = {
        connections: 'Ayah Connections',
        harf: 'Harf by Harf',
        deduction: 'Who Am I?',
        scramble: 'Tarteeb',
        roothive: 'Root Hive'
    };

    const modeEmojis = {
        connections: '🔗',
        harf: '🔤',
        deduction: '🔎',
        scramble: '🧩',
        roothive: '🐝'
    };

    // Root Hive never records a loss, so it is rated on crescents instead
    const isHive = mode === 'roothive';
    const avgCrescents = isHive ? averageHiveCrescents(stats) : null;
    const score = isHive ? Math.round(avgCrescents * 20) : getPlayScore({ [mode]: stats });

    // Same bars as the level gates: 85 Scholar, 60 Distinguished, 30 Advanced
    let strength = '';
    if (score >= 85) strength = 'Excellent';
    else if (score >= 60) strength = 'Strong';
    else if (score >= 30) strength = 'Developing';
    else strength = 'Needs Practice';

    return {
        mode,
        name: modeNames[mode],
        emoji: modeEmojis[mode],
        score,
        scoreText: isHive ? `${avgCrescents}/5 🌙` : `${score}/100`,
        winRate: isHive ? null : Math.round((stats.won / stats.played) * 100),
        strength,
        played: stats.played,
        maxStreak: stats.maxStreak
    };
}

/** "today", "yesterday", "12 days ago", "10 months ago"; null if the date is unusable. */
function describeAge(iso) {
    const then = Date.parse(iso);
    if (!Number.isFinite(then)) return null;
    const days = Math.max(0, Math.floor((Date.now() - then) / DAY_MS));
    if (days === 0) return 'today';
    if (days === 1) return 'yesterday';
    if (days < 60) return `${days} days ago`;
    return `${Math.floor(days / 30.44)} months ago`;
}

/** "41 players", plus the activity window when the leaderboard reports one. */
function describePlayers({ totalPlayers, activeDays }) {
    const players = `${totalPlayers.toLocaleString('en-US')} player${totalPlayers === 1 ? '' : 's'}`;
    return Number.isFinite(activeDays)
        ? `${players} active in the last ${activeDays} days`
        : `${players} on record`;
}

/**
 * The "how you compare" block. Figures only ever come from a real leaderboard
 * reply; a saved reply is always labelled with its age.
 * @param {'pending'|'live'|'failed'} status
 * @param {object|null} ranking - live reply when 'live', otherwise the saved one
 */
function renderRanking(status, ranking) {
    const compare = r => r.totalPlayers > 1 ? `Better than ${r.percentile}% of players` : 'First player on the board';

    if (status === 'live') {
        return `
            <div class="percentile-label">${compare(ranking)}</div>
            <div class="percentile-bar"><div class="percentile-fill" style="width:${ranking.percentile}%"></div></div>
            <div class="players-count">${describePlayers(ranking)}</div>`;
    }
    const headline = status === 'pending' ? 'Checking the leaderboard…' : 'Leaderboard unavailable right now';
    const age = ranking && describeAge(ranking.updated);
    const detail = ranking
        ? `Last result, ${age || 'date unknown'}: ${compare(ranking).toLowerCase()} (${describePlayers(ranking)})`
        : (status === 'failed' ? 'Your ranking will appear here once it can be reached.' : '');
    return `
        <div class="percentile-label">${headline}</div>
        ${detail ? `<div class="players-count">${detail}</div>` : ''}`;
}

/** One bar for each requirement still standing between the player and the next level. */
function renderNextLevel(player) {
    if (!player.next) return '<div class="level-next-text">You have reached the highest level. Ma sha Allah!</div>';
    const names = { days: 'Days played', verses: 'Verses explored', surahs: 'Surahs touched', play: 'Play score' };
    const bars = player.unmet.map(({ gate, have, need }) => `
        <div class="level-gate" data-gate="${gate}">
            <div class="level-gate-label"><span>${names[gate]}</span><span>${have.toLocaleString('en-US')} / ${need.toLocaleString('en-US')}</span></div>
            <div class="quran-progress-bar"><div class="quran-progress-fill" style="width:${(have / need) * 100}%"></div></div>
        </div>`).join('');
    const playHint = player.unmet.some(u => u.gate === 'play')
        ? '<div class="level-hint">Play score: up to 70 for your win rate, plus up to 30 for your best streak (30 wins in a row).</div>'
        : '';
    return `
        <div class="level-next">
            <div class="level-next-text">${player.next.icon} ${nextLevelText(player)}</div>
            ${bars}
            ${playHint}
        </div>`;
}

// Set once the "levels have changed" note is shown, so it stays up for this visit only
let _levelNoteThisVisit = false;

function consumeLevelNote() {
    const progress = loadProgress();
    if (progress.showNote) {
        _levelNoteThisVisit = true;
        progress.showNote = false;
        saveProgress(progress);
    }
    return _levelNoteThisVisit;
}

function renderPerformanceInsights() {
    const el = document.getElementById('performance-insights');
    const modes = ['connections', 'harf', 'deduction', 'scramble', 'roothive'];

    // Calculate overall stats
    let totalPlayed = 0, bestStreak = 0;
    const gameInsights = [];

    modes.forEach(mode => {
        const s = app.stats[mode] || createDefaultModeStats();
        totalPlayed += s.played;
        bestStreak = Math.max(bestStreak, s.maxStreak);
        const insight = getGameInsight(mode, s);
        if (insight) gameInsights.push(insight);
    });

    const player = getPlayerLevel();

    // No finished games yet
    if (!player.level) {
        el.innerHTML = `
            <div class="insight-card scholar-card">
                <div class="scholar-emoji">📖</div>
                <div class="scholar-title">Welcome!</div>
                <div class="scholar-desc">Finish your first game to become a ${PLAYER_LEVELS[0].icon} ${PLAYER_LEVELS[0].title} and start climbing the levels.</div>
            </div>
        `;
        return;
    }

    const verseStats = getVerseStats();
    gameInsights.sort((a, b) => b.score - a.score);
    // Root Hive is rated on a different scale, so it isn't compared
    const comparable = gameInsights.filter(g => g.mode !== 'roothive');
    const strongest = comparable[0], weakest = comparable[comparable.length - 1];

    // Ask the leaderboard for a live ranking. Until it answers, show only what is
    // really known: nothing, or the last reply labelled with its age.
    let liveRanking = null;
    if (SCORE_ENDPOINT && totalPlayed > 0) {
        const showRanking = result => {
            liveRanking = result;
            const box = el.querySelector('.percentile-bar-container');
            if (box) box.innerHTML = result ? renderRanking('live', result) : renderRanking('failed', getCachedPercentile());
        };
        submitScore().then(showRanking, () => showRanking(null));
    }

    // Level card
    let html = `
        <div class="insight-card scholar-card">
            ${consumeLevelNote() ? '<div class="level-note">Levels now reflect how much of the Quran you\'ve explored.</div>' : ''}
            <div class="scholar-emoji">${player.info.icon}</div>
            <div class="scholar-title">${player.info.title}</div>
            <div class="scholar-desc">Level ${player.level} of ${PLAYER_LEVELS.length} · ${player.info.desc}</div>
            ${renderNextLevel(player)}
            ${SCORE_ENDPOINT && totalPlayed > 0 ? `<div class="percentile-bar-container" aria-live="polite">${renderRanking('pending', getCachedPercentile())}</div>` : ''}
        </div>
    `;

    // Quran Journey card
    html += `
        <div class="insight-section-title">Quran Journey</div>
        <div class="insight-card quran-journey-card">
            <div class="quran-journey-stats">
                <div class="quran-stat">
                    <div class="quran-stat-number">${verseStats.totalVerses}</div>
                    <div class="quran-stat-label">Verses Explored</div>
                </div>
                <div class="quran-stat">
                    <div class="quran-stat-number">${verseStats.uniqueSurahs}</div>
                    <div class="quran-stat-label">Surahs Touched</div>
                </div>
                <div class="quran-stat">
                    <div class="quran-stat-number">${player.metrics.days}</div>
                    <div class="quran-stat-label">Days Played</div>
                </div>
            </div>
            <div class="quran-progress-container">
                <div class="quran-progress-label">Quran Progress</div>
                <div class="quran-progress-bar">
                    <div class="quran-progress-fill" style="width:${Math.min(verseStats.quranPercent, 100)}%"></div>
                </div>
                <div class="quran-progress-text">${verseStats.totalVerses} of 6,236 verses (${verseStats.quranPercent}%)</div>
            </div>
        </div>
    `;

    // Per-game breakdown
    if (gameInsights.length > 0) {
        html += '<div class="insight-section-title">Challenge Performance</div>';
        html += '<div class="game-insights-grid">';
        gameInsights.forEach(g => {
            const barColor = g.score >= 60 ? 'var(--correct)' :
                g.score >= 30 ? 'var(--present)' : 'var(--absent)';
            html += `
                <div class="game-insight-card" data-mode="${g.mode}">
                    <div class="game-insight-header">
                        <span class="game-insight-emoji">${g.emoji}</span>
                        <span class="game-insight-name">${g.name}</span>
                    </div>
                    <div class="game-insight-percentile">
                        <div class="mini-bar">
                            <div class="mini-bar-fill" style="width:${g.score}%;background:${barColor}"></div>
                        </div>
                        <span class="mini-pct" title="${g.winRate === null ? 'Average crescents' : 'Play score'}">${g.scoreText}</span>
                    </div>
                    <div class="game-insight-stats">
                        ${g.winRate === null ? '' : `<span>${g.winRate}% wins</span>`}
                        <span>${g.played} played</span>
                        <span>${g.maxStreak} best streak</span>
                    </div>
                    <div class="game-insight-strength ${g.strength.toLowerCase().replace(' ', '-')}">${g.strength}</div>
                </div>
            `;
        });
        html += '</div>';
    }

    // Strengths & tips
    if (comparable.length >= 2) {
        html += `
            <div class="insight-section-title">Your Profile</div>
            <div class="insight-tips">
                <div class="insight-tip strength">
                    <span class="tip-icon">${strongest.emoji}</span>
                    <span>Your strongest game is <strong>${strongest.name}</strong> — keep it up!</span>
                </div>
                <div class="insight-tip growth">
                    <span class="tip-icon">${weakest.emoji}</span>
                    <span>Try focusing on <strong>${weakest.name}</strong> to raise your play score.</span>
                </div>
            </div>
        `;
    }

    // Share button
    html += `
        <div class="insight-share-actions">
            <button id="share-insights-btn" class="btn btn-primary btn-share">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M4 12v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8"/><polyline points="16 6 12 2 8 6"/><line x1="12" y1="2" x2="12" y2="15"/></svg>
                Share My Journey
            </button>
            <button id="copy-insights-btn" class="btn btn-secondary">Copy to Clipboard</button>
        </div>
    `;

    el.innerHTML = html;

    // Built on tap, so it includes the ranking only if a live one has arrived
    const shareText = () => generateInsightsShareText(player, liveRanking, gameInsights, totalPlayed, bestStreak);
    const copyShareText = async () => {
        await navigator.clipboard.writeText(shareText());
        showToast('Copied to clipboard!');
    };
    el.querySelector('#share-insights-btn').addEventListener('click', async () => {
        if (navigator.share) {
            try { await navigator.share({ text: shareText() }); } catch { }
        } else {
            await copyShareText();
        }
    });
    el.querySelector('#copy-insights-btn').addEventListener('click', copyShareText);
}

/**
 * Generate a WhatsApp/social media friendly emoji share text for Insights.
 * @param {object|null} ranking - a live leaderboard reply; never a saved one
 */
function generateInsightsShareText(player, ranking, gameInsights, totalPlayed, bestStreak) {
    const progressBar = (pct) => {
        const filled = Math.round(pct / 10);
        return '█'.repeat(filled) + '░'.repeat(10 - filled);
    };

    let text = `📖 QuranIQ - My Journey\n\n`;
    text += `${player.info.icon} ${player.info.title}\n`;
    if (ranking && ranking.totalPlayers > 1) {
        text += `👥 Better than ${ranking.percentile}% of players (${describePlayers(ranking)})\n`;
    }
    text += `\n`;

    if (gameInsights.length > 0) {
        gameInsights.forEach(g => {
            text += g.winRate === null
                ? `${g.emoji} ${g.name}: ${g.scoreText} average\n`
                : `${g.emoji} ${g.name}: ${g.winRate}% success ${progressBar(g.winRate)}\n`;
        });
        text += `\n`;
    }

    const verseStats = getVerseStats();
    if (verseStats.totalVerses > 0) {
        text += `📖 ${verseStats.totalVerses} Verses Explored | ${verseStats.uniqueSurahs} Surahs | ${verseStats.quranPercent}% of Quran\n`;
    }
    text += `🏆 Best Streak: ${bestStreak}\n`;
    text += `📅 Days Played: ${player.metrics.days}\n`;
    text += `📊 Challenges Completed: ${totalPlayed}\n\n`;
    text += `https://sudosar.github.io/quraniq/#connections`;

    return text;
}


// ═══════════════════════════════════════════════════════════════════
// DHIKR COUNTER — Community-synced
// ═══════════════════════════════════════════════════════════════════
// Uses the same Apps Script endpoint as bug reports
const DHIKR_ENDPOINT = 'https://script.google.com/macros/s/AKfycbzU3zTnouQtg354xUSUXVaNXwRn2H1i3kt99jVofled3cwPXjZ6vhqUezXhmaY7Fm8i/exec';
const DHIKR_RAW_URL = 'https://raw.githubusercontent.com/sudosar/quraniq/claude/quranic-puzzle-game-RWunP/data/dhikr.json';

function initDhikrCounter() {
    const DHIKR_KEY = 'quraniq_dhikr';
    const tapBtn = document.getElementById('dhikr-tap');
    const countEl = document.getElementById('dhikr-count');
    const communityEl = document.getElementById('dhikr-community-count');
    const resetBtn = document.getElementById('dhikr-reset');
    const picker = document.getElementById('dhikr-picker');

    if (!tapBtn) return;

    // Load saved state
    let saved = {};
    try { saved = JSON.parse(localStorage.getItem(DHIKR_KEY)) || {}; } catch (e) { }
    if (!saved.counts) saved.counts = {};
    if (!saved.pending) saved.pending = {};
    if (!saved.phrase) saved.phrase = 'subhanallah';

    let currentPhrase = saved.phrase;
    let currentCount = saved.counts[currentPhrase] || 0;
    let syncTimer = null;
    let communityTotal = saved.communityTotal || 0;

    function save() {
        saved.counts[currentPhrase] = currentCount;
        saved.phrase = currentPhrase;
        saved.communityTotal = communityTotal;
        localStorage.setItem(DHIKR_KEY, JSON.stringify(saved));
    }

    function render() {
        countEl.textContent = currentCount;
        communityEl.textContent = communityTotal > 0 ? communityTotal.toLocaleString() : '—';
    }

    // Sync pending taps to the server (batched, debounced)
    function scheduleSyncToServer() {
        clearTimeout(syncTimer);
        syncTimer = setTimeout(() => flushPending(), 3000); // 3s debounce
    }

    async function flushPending() {
        const pending = { ...saved.pending };
        const toSend = Object.entries(pending).filter(([, v]) => v > 0);
        if (toSend.length === 0) return;

        for (const [phrase, count] of toSend) {
            try {
                const resp = await fetch(DHIKR_ENDPOINT, {
                    method: 'POST',
                    headers: { 'Content-Type': 'text/plain' },
                    body: JSON.stringify({ action: 'dhikr', phrase, count })
                });
                if (resp.ok) {
                    const result = await resp.json();
                    saved.pending[phrase] = (saved.pending[phrase] || 0) - count;
                    if (saved.pending[phrase] <= 0) delete saved.pending[phrase];
                    if (result.total) communityTotal = result.total;
                }
            } catch (e) {
                console.warn('Dhikr sync failed:', e);
            }
        }
        save();
        render();
    }

    // Fetch all-time community total from GitHub raw (fast CDN)
    async function fetchCommunityTotal() {
        try {
            const resp = await fetch(DHIKR_RAW_URL + '?t=' + Date.now()); // cache-bust
            if (resp.ok) {
                const data = await resp.json();
                communityTotal = data.total || 0;
                save();
                render();
            }
        } catch (e) {
            console.warn('Dhikr fetch failed:', e);
        }
    }

    // Phrase picker
    picker.addEventListener('click', (e) => {
        const btn = e.target.closest('.dhikr-phrase');
        if (!btn) return;
        saved.counts[currentPhrase] = currentCount;
        currentPhrase = btn.dataset.phrase;
        currentCount = saved.counts[currentPhrase] || 0;
        picker.querySelectorAll('.dhikr-phrase').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        save();
        render();
    });

    // Tap counter
    tapBtn.addEventListener('click', () => {
        currentCount++;
        communityTotal++;
        saved.pending[currentPhrase] = (saved.pending[currentPhrase] || 0) + 1;
        save();
        render();
        if (navigator.vibrate) navigator.vibrate(15);
        tapBtn.classList.remove('dhikr-tap-ripple');
        void tapBtn.offsetWidth;
        tapBtn.classList.add('dhikr-tap-ripple');
        trackDhikrTap(currentPhrase, currentCount);
        if (currentCount === 33 || currentCount === 99 || currentCount === 100) {
            showToast(`${currentCount}× MashaAllah! 🤲`);
            trackDhikrMilestone(currentPhrase, currentCount);
        }
        scheduleSyncToServer();
    });

    // Reset (local only)
    resetBtn.addEventListener('click', () => {
        currentCount = 0;
        save();
        render();
    });

    // Flush pending when user leaves
    window.addEventListener('beforeunload', () => flushPending());
    document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'hidden') flushPending();
    });

    // Set initial active phrase
    picker.querySelectorAll('.dhikr-phrase').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.phrase === currentPhrase);
    });

    render();
    fetchCommunityTotal();
    flushPending();
}


// ═══════════════════════════════════════════════════════════════════
// PWA INSTALL PROMPT — Subtle re-prompt for dismissed users
// ═══════════════════════════════════════════════════════════════════
const PWA_DISMISS_KEY = 'quraniq_pwa_dismiss';
const PWA_DISMISS_COOLDOWN = 7 * 24 * 60 * 60 * 1000; // 7 days
const PWA_BANNER_DELAY = 45000; // 45 seconds before showing banner

let deferredInstallPrompt = null;

function initPWAInstall() {
    // Already running as installed PWA — no need for install prompts
    if (window.matchMedia('(display-mode: standalone)').matches ||
        window.navigator.standalone === true) {
        return;
    }

    // Capture the beforeinstallprompt event
    window.addEventListener('beforeinstallprompt', (e) => {
        // Prevent the default mini-infobar on mobile
        e.preventDefault();
        deferredInstallPrompt = e;

        trackInstallPrompt('shown');

        // Always show the sidebar install button when installable
        showSidebarInstallButton();

        // Show the subtle banner after a delay (if not recently dismissed)
        scheduleBanner();
    });

    // Listen for successful install
    window.addEventListener('appinstalled', () => {
        deferredInstallPrompt = null;
        trackInstallPrompt('accepted');
        hidePWABanner();
        hideSidebarInstallButton();
        showToast('QuranIQ installed! ✨ Jazak Allahu Khairan');
    });
}

function showSidebarInstallButton() {
    const btn = document.getElementById('sidebar-install-btn');
    if (btn) {
        btn.classList.remove('hidden');
        btn.addEventListener('click', () => {
            triggerInstallPrompt('sidebar');
        });
    }
}

function hideSidebarInstallButton() {
    const btn = document.getElementById('sidebar-install-btn');
    if (btn) btn.classList.add('hidden');
}

function scheduleBanner() {
    // Check if user recently dismissed the banner
    const dismissedAt = localStorage.getItem(PWA_DISMISS_KEY);
    if (dismissedAt) {
        const elapsed = Date.now() - parseInt(dismissedAt, 10);
        if (elapsed < PWA_DISMISS_COOLDOWN) return; // Still in cooldown
    }

    // Show banner after delay
    setTimeout(() => {
        if (!deferredInstallPrompt) return; // No longer installable
        showPWABanner();
    }, PWA_BANNER_DELAY);
}

function showPWABanner() {
    const banner = document.getElementById('pwa-install-banner');
    if (!banner) return;

    banner.classList.remove('hidden');
    // Trigger animation after a frame
    requestAnimationFrame(() => {
        requestAnimationFrame(() => {
            banner.classList.add('visible');
        });
    });

    // Install button
    const installBtn = document.getElementById('pwa-install-btn');
    installBtn.addEventListener('click', () => {
        triggerInstallPrompt('banner');
    }, { once: true });

    // Dismiss button
    const dismissBtn = document.getElementById('pwa-dismiss-btn');
    dismissBtn.addEventListener('click', () => {
        dismissPWABanner();
    }, { once: true });

    // Auto-hide after 15 seconds if not interacted with
    setTimeout(() => {
        if (banner.classList.contains('visible')) {
            hidePWABanner();
        }
    }, 15000);

    trackEvent('pwa_banner', { action: 'shown' });
}

function hidePWABanner() {
    const banner = document.getElementById('pwa-install-banner');
    if (!banner) return;
    banner.classList.remove('visible');
    setTimeout(() => banner.classList.add('hidden'), 400);
}

function dismissPWABanner() {
    localStorage.setItem(PWA_DISMISS_KEY, Date.now().toString());
    hidePWABanner();
    trackEvent('pwa_banner', { action: 'dismissed' });
}

async function triggerInstallPrompt(source) {
    if (!deferredInstallPrompt) return;

    try {
        deferredInstallPrompt.prompt();
        const { outcome } = await deferredInstallPrompt.userChoice;
        trackInstallPrompt(outcome === 'accepted' ? 'accepted' : 'dismissed');
        trackEvent('pwa_install_trigger', { source, outcome });

        if (outcome === 'accepted') {
            hidePWABanner();
            hideSidebarInstallButton();
        } else {
            // User dismissed the native prompt — set cooldown
            localStorage.setItem(PWA_DISMISS_KEY, Date.now().toString());
            hidePWABanner();
        }
    } catch (err) {
        // Fallback: prompt may have already been used
        console.warn('Install prompt error:', err);
    }

    deferredInstallPrompt = null;
}
