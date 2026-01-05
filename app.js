/**
 * Whale Watcher - Polymarket Insider Tracker
 * Real-time monitoring of large trades on niche markets
 *
 * Fixed version with proper WebSocket handling, XSS protection, and UX improvements
 */

// ============================================
// CONFIGURATION
// ============================================
const isLocalhost = window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1';

const CONFIG = {
    // API Endpoints
    GAMMA_API: isLocalhost ? '/api/gamma' : 'https://gamma-api.polymarket.com',
    CLOB_API: isLocalhost ? '/api/clob' : 'https://clob.polymarket.com',
    CLOB_WS: 'wss://ws-subscriptions-clob.polymarket.com/ws/market',

    // Thresholds
    DISPLAY_THRESHOLD: 1000,
    WHALE_THRESHOLD: 5000,

    // Category filters
    INCLUDE_TAGS: ['politic', 'crypto', 'science', 'tech', 'technology', 'global', 'world', 'international', 'geopolitic'],
    EXCLUDE_TAGS: ['sport', 'nba', 'nfl', 'mlb', 'nhl', 'soccer', 'football', 'basketball', 'baseball', 'hockey'],

    // Display limits
    MAX_TRADES_DISPLAY: 100,
    EVENTS_LIMIT: 100,
    QUESTION_TRUNCATE_SIDEBAR: 60,
    QUESTION_TRUNCATE_TABLE: 40,

    // WebSocket
    WS_RECONNECT_BASE_DELAY: 1000,
    WS_MAX_RETRIES: 8,
    WS_SUBSCRIPTION_BATCH_SIZE: 50,
    WS_SUBSCRIPTION_DELAY: 100,
    WS_PING_INTERVAL: 10000, // Send PING every 10 seconds

    // Audio
    AUDIO_DEBOUNCE_MS: 2500,

    // Market refresh
    MARKET_REFRESH_INTERVAL: 300000, // 5 minutes

    // Demo mode
    DEMO_INTERVAL_MIN: 3000,
    DEMO_INTERVAL_MAX: 8000,

    // Maker address fetching
    TRADES_CACHE_TTL: 30000, // Cache trades for 30 seconds
    TRADES_FETCH_DEBOUNCE: 500 // Debounce multiple trades from same market
};

// ============================================
// LOGGING (Production-ready)
// ============================================
const LOG_LEVEL = isLocalhost ? 'debug' : 'warn';
const LOG_LEVELS = { debug: 0, info: 1, warn: 2, error: 3 };

const log = {
    debug: (...args) => LOG_LEVELS[LOG_LEVEL] <= 0 && console.log('[DEBUG]', ...args),
    info: (...args) => LOG_LEVELS[LOG_LEVEL] <= 1 && console.log('[INFO]', ...args),
    warn: (...args) => LOG_LEVELS[LOG_LEVEL] <= 2 && console.warn('[WARN]', ...args),
    error: (...args) => console.error('[ERROR]', ...args)
};

// ============================================
// STATE MANAGEMENT
// ============================================
const state = {
    markets: [],
    tokenMap: new Map(),
    conditionToTokens: new Map(), // condition_id -> token_ids
    recentTradesCache: new Map(), // conditionId -> { trades, fetchedAt }
    ws: null,
    wsRetries: 0,
    wsPingIntervalId: null,
    audioEnabled: false,
    audioContext: null,
    lastAudioTime: 0,
    demoIntervalId: null,
    marketRefreshIntervalId: null,
    stats: {
        totalTrades: 0,
        whaleTrades: 0,
        totalVolume: 0,
        largestTrade: 0
    },
    filters: {
        politics: true,
        crypto: true,
        science: true,
        global: true
    },
    isLoading: false,
    pendingAddressFetches: new Set() // Track in-flight fetches
};

// ============================================
// DOM ELEMENTS
// ============================================
const DOM = {};

function initDOM() {
    DOM.connectionStatus = document.getElementById('connectionStatus');
    DOM.enableAudio = document.getElementById('enableAudio');
    DOM.marketCount = document.getElementById('marketCount');
    DOM.marketsList = document.getElementById('marketsList');
    DOM.tradesBody = document.getElementById('tradesBody');
    DOM.totalTrades = document.getElementById('totalTrades');
    DOM.whaleTrades = document.getElementById('whaleTrades');
    DOM.totalVolume = document.getElementById('totalVolume');
    DOM.filterPolitics = document.getElementById('filterPolitics');
    DOM.filterCrypto = document.getElementById('filterCrypto');
    DOM.filterScience = document.getElementById('filterScience');
    DOM.filterGlobal = document.getElementById('filterGlobal');
    DOM.refreshMarkets = document.getElementById('refreshMarkets');
}

// ============================================
// UTILITY FUNCTIONS
// ============================================
function formatTimestamp(timestamp) {
    const date = new Date(typeof timestamp === 'string' ? parseInt(timestamp) : timestamp);
    return date.toLocaleTimeString('en-US', {
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        hour12: false
    });
}

function formatValue(value) {
    if (value >= 1000000) return `$${(value / 1000000).toFixed(2)}M`;
    if (value >= 1000) return `$${(value / 1000).toFixed(2)}K`;
    return `$${value.toFixed(2)}`;
}

function truncateAddress(address) {
    if (!address) return 'Unknown';
    return `${address.slice(0, 6)}...${address.slice(-4)}`;
}

function truncateQuestion(question, maxLength) {
    if (!question) return 'Unknown Market';
    if (question.length <= maxLength) return question;
    return question.slice(0, maxLength) + '...';
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function matchesTag(tagLabel, patterns) {
    const lowerTag = (tagLabel || '').toLowerCase();
    return patterns.some(pattern => lowerTag.includes(pattern));
}

function debounce(fn, delay) {
    let timeoutId;
    return (...args) => {
        clearTimeout(timeoutId);
        timeoutId = setTimeout(() => fn(...args), delay);
    };
}

// ============================================
// AUDIO ALERTS (with debouncing)
// ============================================
function initAudio() {
    try {
        state.audioContext = new (window.AudioContext || window.webkitAudioContext)();
        state.audioEnabled = true;
        DOM.enableAudio.textContent = 'Audio On';
        DOM.enableAudio.classList.add('enabled');
        log.info('Audio context initialized');
    } catch (err) {
        log.error('Failed to initialize audio:', err);
    }
}

function playWhaleAlert() {
    if (!state.audioEnabled || !state.audioContext) return;

    // Debounce: prevent audio spam
    const now = Date.now();
    if (now - state.lastAudioTime < CONFIG.AUDIO_DEBOUNCE_MS) {
        log.debug('Audio debounced');
        return;
    }
    state.lastAudioTime = now;

    try {
        const ctx = state.audioContext;
        if (ctx.state === 'suspended') ctx.resume();

        const oscillator = ctx.createOscillator();
        const gainNode = ctx.createGain();

        oscillator.connect(gainNode);
        gainNode.connect(ctx.destination);

        // Two-tone sonar ping
        oscillator.frequency.setValueAtTime(880, ctx.currentTime);
        oscillator.frequency.setValueAtTime(1320, ctx.currentTime + 0.1);
        oscillator.type = 'sine';

        gainNode.gain.setValueAtTime(0.25, ctx.currentTime);
        gainNode.gain.exponentialRampToValueAtTime(0.01, ctx.currentTime + 0.4);

        oscillator.start(ctx.currentTime);
        oscillator.stop(ctx.currentTime + 0.4);

        log.debug('Whale alert played');
    } catch (err) {
        log.error('Failed to play alert:', err);
    }
}

// ============================================
// MAKER ADDRESS FETCHING
// ============================================
async function fetchMarketTrades(conditionId) {
    // Check cache first
    const cached = state.recentTradesCache.get(conditionId);
    if (cached && Date.now() - cached.fetchedAt < CONFIG.TRADES_CACHE_TTL) {
        log.debug('Using cached trades for', conditionId);
        return cached.trades;
    }

    // Prevent duplicate fetches for same market
    if (state.pendingAddressFetches.has(conditionId)) {
        log.debug('Fetch already in progress for', conditionId);
        // Wait for existing fetch to complete
        await new Promise(resolve => setTimeout(resolve, CONFIG.TRADES_FETCH_DEBOUNCE));
        const nowCached = state.recentTradesCache.get(conditionId);
        return nowCached?.trades || [];
    }

    state.pendingAddressFetches.add(conditionId);

    try {
        // Fetch from CLOB API - getMarketTradesEvents endpoint
        const url = `${CONFIG.CLOB_API}/trades-events?market=${conditionId}`;
        log.debug('Fetching trades from:', url);

        const response = await fetch(url);

        if (!response.ok) {
            throw new Error(`HTTP ${response.status}`);
        }

        const trades = await response.json();
        log.debug(`Fetched ${trades.length} trades for market`, conditionId);

        // Cache the result
        state.recentTradesCache.set(conditionId, {
            trades,
            fetchedAt: Date.now()
        });

        return trades;

    } catch (err) {
        log.warn('Failed to fetch trades for', conditionId, err.message);
        return [];
    } finally {
        state.pendingAddressFetches.delete(conditionId);
    }
}

function findMatchingTrade(trades, tradeInfo) {
    // Match by timestamp, size, price, and side
    // Trades from API have: timestamp, size, price, side, user.address
    const targetTime = parseInt(tradeInfo.timestamp);
    const targetSize = tradeInfo.size;
    const targetPrice = tradeInfo.price;
    const targetSide = tradeInfo.side.toUpperCase();

    // Allow small tolerance for timestamp matching (within 5 seconds)
    const TIME_TOLERANCE = 5000;
    const SIZE_TOLERANCE = 0.01;
    const PRICE_TOLERANCE = 0.001;

    for (const trade of trades) {
        const tradeTime = parseInt(trade.timestamp);
        const tradeSize = parseFloat(trade.size);
        const tradePrice = parseFloat(trade.price);
        const tradeSide = (trade.side || '').toUpperCase();

        const timeMatch = Math.abs(tradeTime - targetTime) <= TIME_TOLERANCE;
        const sizeMatch = Math.abs(tradeSize - targetSize) / targetSize <= SIZE_TOLERANCE;
        const priceMatch = Math.abs(tradePrice - targetPrice) <= PRICE_TOLERANCE;
        const sideMatch = tradeSide === targetSide;

        if (timeMatch && sizeMatch && priceMatch && sideMatch) {
            return trade;
        }
    }

    // Fallback: find closest match by timestamp
    return trades.reduce((closest, trade) => {
        const tradeTime = parseInt(trade.timestamp);
        const timeDiff = Math.abs(tradeTime - targetTime);
        if (!closest || timeDiff < closest.timeDiff) {
            return { ...trade, timeDiff };
        }
        return closest;
    }, null);
}

async function fetchAndUpdateMakerAddress(rowElement, conditionId, tradeInfo) {
    const addressCell = rowElement?.querySelector('.address');
    if (!addressCell) return;

    try {
        const trades = await fetchMarketTrades(conditionId);

        if (trades.length === 0) {
            log.debug('No trades found for address lookup');
            addressCell.textContent = '—';
            return;
        }

        const matchedTrade = findMatchingTrade(trades, tradeInfo);

        if (matchedTrade && matchedTrade.user?.address) {
            const address = matchedTrade.user.address;

            // Clear existing content
            addressCell.innerHTML = '';

            // Create link
            const link = document.createElement('a');
            link.href = `https://polygonscan.com/address/${address}`;
            link.target = '_blank';
            link.rel = 'noopener noreferrer';
            link.title = 'View on PolygonScan';
            link.textContent = truncateAddress(address);

            addressCell.appendChild(link);
            log.debug('Updated address for trade:', truncateAddress(address));
        } else {
            addressCell.textContent = '—';
        }
    } catch (err) {
        log.warn('Failed to fetch maker address:', err.message);
        addressCell.textContent = '—';
    }
}

// ============================================
// MARKET DISCOVERY
// ============================================
async function fetchNicheMarkets() {
    log.info('Fetching niche markets...');
    setLoadingState(true);

    try {
        const response = await fetch(
            `${CONFIG.GAMMA_API}/events?active=true&closed=false&limit=${CONFIG.EVENTS_LIMIT}`
        );

        if (!response.ok) {
            throw new Error(`HTTP ${response.status}: ${response.statusText}`);
        }

        const events = await response.json();
        log.info(`Fetched ${events.length} events`);

        // Filter for niche categories
        const nicheEvents = events.filter(event => {
            if (!event.tags || event.tags.length === 0) return false;

            const hasIncludedTag = event.tags.some(tag =>
                matchesTag(tag.label || tag.slug || '', CONFIG.INCLUDE_TAGS)
            );
            const hasExcludedTag = event.tags.some(tag =>
                matchesTag(tag.label || tag.slug || '', CONFIG.EXCLUDE_TAGS)
            );

            return hasIncludedTag && !hasExcludedTag;
        });

        log.info(`Filtered to ${nicheEvents.length} niche events`);

        // Build maps
        state.markets = [];
        state.tokenMap.clear();
        state.conditionToTokens.clear();

        nicheEvents.forEach(event => {
            if (!event.markets) return;

            event.markets.forEach(market => {
                if (!market.clobTokenIds) return;

                let tokenIds;
                try {
                    tokenIds = typeof market.clobTokenIds === 'string'
                        ? JSON.parse(market.clobTokenIds)
                        : market.clobTokenIds;
                } catch (e) {
                    log.warn('Failed to parse clobTokenIds:', market.clobTokenIds);
                    return;
                }

                if (!Array.isArray(tokenIds) || tokenIds.length === 0) return;

                let outcomes, outcomePrices;
                try {
                    outcomes = JSON.parse(market.outcomes || '["Yes", "No"]');
                    outcomePrices = JSON.parse(market.outcomePrices || '["0.5", "0.5"]');
                } catch (e) {
                    outcomes = ['Yes', 'No'];
                    outcomePrices = ['0.5', '0.5'];
                }

                const marketInfo = {
                    eventId: event.id,
                    eventTitle: event.title,
                    eventSlug: event.slug,
                    marketId: market.id,
                    conditionId: market.conditionId,
                    question: market.question || event.title,
                    outcomes,
                    outcomePrices,
                    clobTokenIds: tokenIds,
                    tags: event.tags?.map(t => t.label || t.slug) || []
                };

                state.markets.push(marketInfo);

                // Map condition ID to tokens
                if (market.conditionId) {
                    state.conditionToTokens.set(market.conditionId, tokenIds);
                }

                // Map each token ID to market info
                tokenIds.forEach((tokenId, index) => {
                    state.tokenMap.set(tokenId, {
                        ...marketInfo,
                        outcomeIndex: index,
                        outcome: outcomes[index] || (index === 0 ? 'Yes' : 'No')
                    });
                });
            });
        });

        log.info(`Built token map with ${state.tokenMap.size} tokens`);
        renderMarketsSidebar();
        return state.markets;

    } catch (err) {
        log.error('Market fetch failed:', err);
        renderError(`Failed to load markets: ${err.message}`);
        return [];
    } finally {
        setLoadingState(false);
    }
}

function renderMarketsSidebar() {
    const filteredMarkets = state.markets.filter(market => {
        const tagStr = market.tags.join(' ').toLowerCase();

        if (state.filters.politics && tagStr.includes('politic')) return true;
        if (state.filters.crypto && tagStr.includes('crypto')) return true;
        if (state.filters.science && (tagStr.includes('science') || tagStr.includes('tech'))) return true;
        if (state.filters.global && (tagStr.includes('global') || tagStr.includes('world') || tagStr.includes('international') || tagStr.includes('geopolitic'))) return true;

        return false;
    });

    DOM.marketCount.textContent = filteredMarkets.length;

    if (filteredMarkets.length === 0) {
        DOM.marketsList.innerHTML = '<div class="empty-state">No markets match filters</div>';
        return;
    }

    // Use textContent to prevent XSS
    DOM.marketsList.innerHTML = '';
    filteredMarkets.forEach(market => {
        const item = document.createElement('div');
        item.className = 'market-item';
        item.dataset.marketId = market.marketId;

        const questionDiv = document.createElement('div');
        questionDiv.className = 'question';
        questionDiv.textContent = truncateQuestion(market.question, CONFIG.QUESTION_TRUNCATE_SIDEBAR);

        const metaDiv = document.createElement('div');
        metaDiv.className = 'meta';

        const tagSpan = document.createElement('span');
        tagSpan.className = 'tag';
        tagSpan.textContent = market.tags[0] || 'General';

        const tokenSpan = document.createElement('span');
        tokenSpan.textContent = `${market.clobTokenIds.length} tokens`;

        metaDiv.appendChild(tagSpan);
        metaDiv.appendChild(tokenSpan);
        item.appendChild(questionDiv);
        item.appendChild(metaDiv);

        DOM.marketsList.appendChild(item);
    });
}

function renderError(message) {
    const errorDiv = document.createElement('div');
    errorDiv.className = 'error-state';
    errorDiv.textContent = message;
    DOM.marketsList.innerHTML = '';
    DOM.marketsList.appendChild(errorDiv);
}

function setLoadingState(isLoading) {
    state.isLoading = isLoading;
    if (isLoading) {
        DOM.marketsList.innerHTML = '<div class="loading-state"><div class="spinner"></div><span>Loading markets...</span></div>';
    }
}

// ============================================
// WEBSOCKET MANAGEMENT
// ============================================
function initWebSocket() {
    if (state.ws && state.ws.readyState === WebSocket.OPEN) {
        log.debug('WebSocket already connected');
        return;
    }

    log.info('Connecting to WebSocket:', CONFIG.CLOB_WS);
    updateConnectionStatus('connecting', 'Connecting...');

    try {
        state.ws = new WebSocket(CONFIG.CLOB_WS);

        state.ws.onopen = () => {
            log.info('WebSocket connected');
            state.wsRetries = 0;
            updateConnectionStatus('connected', 'Connected');
            subscribeToMarkets();

            // Start ping keepalive
            if (state.wsPingIntervalId) clearInterval(state.wsPingIntervalId);
            state.wsPingIntervalId = setInterval(() => {
                if (state.ws && state.ws.readyState === WebSocket.OPEN) {
                    state.ws.send('PING');
                    log.debug('PING sent');
                }
            }, CONFIG.WS_PING_INTERVAL);
        };

        state.ws.onmessage = (event) => {
            handleWebSocketMessage(event.data);
        };

        state.ws.onerror = (error) => {
            log.error('WebSocket error:', error);
            updateConnectionStatus('error', 'Error');
        };

        state.ws.onclose = (event) => {
            log.warn('WebSocket closed:', event.code, event.reason);
            updateConnectionStatus('disconnected', 'Disconnected');

            // Clear ping interval
            if (state.wsPingIntervalId) {
                clearInterval(state.wsPingIntervalId);
                state.wsPingIntervalId = null;
            }

            attemptReconnection();
        };

    } catch (err) {
        log.error('WebSocket connection failed:', err);
        updateConnectionStatus('error', 'Failed');
        attemptReconnection();
    }
}

function attemptReconnection() {
    if (state.wsRetries >= CONFIG.WS_MAX_RETRIES) {
        log.error('Max WebSocket retries reached, entering demo mode');
        updateConnectionStatus('demo', 'Demo Mode');
        startDemoMode();
        return;
    }

    // Exponential backoff
    const delay = CONFIG.WS_RECONNECT_BASE_DELAY * Math.pow(2, state.wsRetries);
    state.wsRetries++;

    log.info(`Reconnecting in ${delay}ms (attempt ${state.wsRetries}/${CONFIG.WS_MAX_RETRIES})`);
    updateConnectionStatus('reconnecting', `Retry ${state.wsRetries}...`);

    setTimeout(initWebSocket, delay);
}

async function subscribeToMarkets() {
    if (!state.ws || state.ws.readyState !== WebSocket.OPEN) {
        log.warn('Cannot subscribe - WebSocket not connected');
        return;
    }

    const tokenIds = Array.from(state.tokenMap.keys());
    log.info(`Subscribing to ${tokenIds.length} tokens`);

    // Initial subscription message per Polymarket docs
    const subscribeMsg = {
        type: 'MARKET',
        assets_ids: tokenIds.slice(0, CONFIG.WS_SUBSCRIPTION_BATCH_SIZE)
    };

    state.ws.send(JSON.stringify(subscribeMsg));

    // Subscribe to remaining tokens in batches with delay
    for (let i = CONFIG.WS_SUBSCRIPTION_BATCH_SIZE; i < tokenIds.length; i += CONFIG.WS_SUBSCRIPTION_BATCH_SIZE) {
        await new Promise(resolve => setTimeout(resolve, CONFIG.WS_SUBSCRIPTION_DELAY));

        const batch = tokenIds.slice(i, i + CONFIG.WS_SUBSCRIPTION_BATCH_SIZE);
        const batchMsg = {
            assets_ids: batch,
            operation: 'subscribe'
        };

        if (state.ws && state.ws.readyState === WebSocket.OPEN) {
            state.ws.send(JSON.stringify(batchMsg));
        }
    }

    log.info('Subscription complete');
}

function handleWebSocketMessage(data) {
    // Handle PONG response
    if (data === 'PONG') {
        log.debug('PONG received');
        return;
    }

    try {
        const message = JSON.parse(data);

        switch (message.event_type) {
            case 'last_trade_price':
                processTradeEvent(message);
                break;
            case 'book':
                log.debug('Order book update:', message.asset_id);
                break;
            case 'price_change':
                log.debug('Price change:', message.market);
                break;
            default:
                log.debug('Unhandled event:', message.event_type);
        }

    } catch (err) {
        log.debug('Non-JSON message received:', data);
    }
}

function processTradeEvent(trade) {
    // Extract data per Polymarket WS docs
    const tokenId = trade.asset_id;
    const size = parseFloat(trade.size || 0);
    const price = parseFloat(trade.price || 0);
    const side = trade.side || 'UNKNOWN';
    const timestamp = trade.timestamp || Date.now();

    // Calculate value (size * price for prediction markets)
    const tradeValue = size * price;

    // Filter below threshold
    if (tradeValue < CONFIG.DISPLAY_THRESHOLD) return;

    // Get market info
    const marketInfo = state.tokenMap.get(tokenId);
    const question = marketInfo?.question || 'Unknown Market';
    const outcome = marketInfo?.outcome || (price > 0.5 ? 'Yes' : 'No');
    const conditionId = marketInfo?.conditionId;
    const eventSlug = marketInfo?.eventSlug;

    const isWhale = tradeValue >= CONFIG.WHALE_THRESHOLD;

    // Update stats
    state.stats.totalTrades++;
    state.stats.totalVolume += tradeValue;
    if (tradeValue > state.stats.largestTrade) {
        state.stats.largestTrade = tradeValue;
    }

    if (isWhale) {
        state.stats.whaleTrades++;
        playWhaleAlert();
    }

    const tradeInfo = {
        timestamp,
        question,
        eventSlug,
        outcome,
        side: side.toLowerCase(),
        size,
        price,
        value: tradeValue,
        makerAddress: null, // Will be fetched asynchronously
        isWhale
    };

    // Add trade row (initially without maker address)
    const rowElement = addTradeRow(tradeInfo);

    updateStats();

    // Fetch maker address asynchronously and update the row
    if (conditionId && rowElement) {
        fetchAndUpdateMakerAddress(rowElement, conditionId, {
            timestamp,
            size,
            price,
            side: side.toLowerCase()
        });
    }
}

// ============================================
// UI UPDATES
// ============================================
function updateConnectionStatus(status, text) {
    DOM.connectionStatus.className = `connection-status ${status}`;
    DOM.connectionStatus.querySelector('.status-text').textContent = text;
}

function updateStats() {
    DOM.totalTrades.textContent = state.stats.totalTrades.toLocaleString();
    DOM.whaleTrades.textContent = state.stats.whaleTrades.toLocaleString();
    DOM.totalVolume.textContent = formatValue(state.stats.totalVolume);
}

function addTradeRow(trade) {
    // Remove placeholder
    const noTradesRow = DOM.tradesBody.querySelector('.no-trades');
    if (noTradesRow) noTradesRow.remove();

    // Create row with safe DOM manipulation (no innerHTML with user data)
    const row = document.createElement('tr');
    row.className = `trade-row ${trade.isWhale ? 'whale-alert' : ''}`;

    // Time
    const timeCell = document.createElement('td');
    timeCell.className = 'time';
    timeCell.textContent = formatTimestamp(trade.timestamp);

    // Question (linked to Polymarket)
    const questionCell = document.createElement('td');
    questionCell.className = 'question';

    if (trade.eventSlug) {
        const questionLink = document.createElement('a');
        questionLink.href = `https://polymarket.com/event/${trade.eventSlug}`;
        questionLink.target = '_blank';
        questionLink.rel = 'noopener noreferrer';
        questionLink.textContent = truncateQuestion(trade.question, CONFIG.QUESTION_TRUNCATE_TABLE);
        questionLink.title = trade.question;
        questionCell.appendChild(questionLink);
    } else {
        questionCell.textContent = truncateQuestion(trade.question, CONFIG.QUESTION_TRUNCATE_TABLE);
        questionCell.title = trade.question;
    }

    // Outcome
    const outcomeCell = document.createElement('td');
    outcomeCell.className = `outcome ${trade.outcome.toLowerCase()}`;
    outcomeCell.textContent = trade.outcome;

    // Side
    const sideCell = document.createElement('td');
    const sideSpan = document.createElement('span');
    sideSpan.className = `side ${trade.side}`;
    sideSpan.textContent = trade.side.toUpperCase();
    sideCell.appendChild(sideSpan);

    // Size
    const sizeCell = document.createElement('td');
    sizeCell.className = 'size';
    sizeCell.textContent = trade.size.toLocaleString(undefined, { maximumFractionDigits: 2 });

    // Price
    const priceCell = document.createElement('td');
    priceCell.className = 'price';
    priceCell.textContent = `${(trade.price * 100).toFixed(1)}%`;

    // Value
    const valueCell = document.createElement('td');
    valueCell.className = 'value';
    valueCell.textContent = formatValue(trade.value);

    // Address
    const addressCell = document.createElement('td');
    addressCell.className = 'address';

    if (trade.makerAddress) {
        const link = document.createElement('a');
        link.href = `https://polygonscan.com/address/${trade.makerAddress}`;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        link.title = 'View on PolygonScan';
        link.textContent = truncateAddress(trade.makerAddress);
        addressCell.appendChild(link);
    } else {
        // Show loading indicator while fetching
        const loadingSpan = document.createElement('span');
        loadingSpan.className = 'address-loading';
        loadingSpan.textContent = '...';
        addressCell.appendChild(loadingSpan);
    }

    row.appendChild(timeCell);
    row.appendChild(questionCell);
    row.appendChild(outcomeCell);
    row.appendChild(sideCell);
    row.appendChild(sizeCell);
    row.appendChild(priceCell);
    row.appendChild(valueCell);
    row.appendChild(addressCell);

    DOM.tradesBody.insertBefore(row, DOM.tradesBody.firstChild);

    // Trim excess rows
    while (DOM.tradesBody.children.length > CONFIG.MAX_TRADES_DISPLAY) {
        DOM.tradesBody.removeChild(DOM.tradesBody.lastChild);
    }

    return row;
}

function renderEmptyState() {
    DOM.tradesBody.innerHTML = `
        <tr class="no-trades">
            <td colspan="8">
                <div class="empty-trades">
                    <div class="whale-icon">🐋</div>
                    <div class="empty-text">Monitoring ${state.tokenMap.size} tokens for whale activity</div>
                    <div class="empty-subtext">Trades over $${CONFIG.DISPLAY_THRESHOLD.toLocaleString()} will appear here</div>
                </div>
            </td>
        </tr>
    `;
}

// ============================================
// EVENT LISTENERS
// ============================================
function setupEventListeners() {
    DOM.enableAudio?.addEventListener('click', () => {
        if (!state.audioEnabled) {
            initAudio();
            setTimeout(playWhaleAlert, 100);
        } else {
            state.audioEnabled = false;
            DOM.enableAudio.textContent = 'Enable Audio';
            DOM.enableAudio.classList.remove('enabled');
        }
    });

    DOM.filterPolitics?.addEventListener('change', (e) => {
        state.filters.politics = e.target.checked;
        renderMarketsSidebar();
    });

    DOM.filterCrypto?.addEventListener('change', (e) => {
        state.filters.crypto = e.target.checked;
        renderMarketsSidebar();
    });

    DOM.filterScience?.addEventListener('change', (e) => {
        state.filters.science = e.target.checked;
        renderMarketsSidebar();
    });

    DOM.filterGlobal?.addEventListener('change', (e) => {
        state.filters.global = e.target.checked;
        renderMarketsSidebar();
    });

    DOM.refreshMarkets?.addEventListener('click', async () => {
        if (!state.isLoading) {
            await fetchNicheMarkets();
            if (state.ws && state.ws.readyState === WebSocket.OPEN) {
                subscribeToMarkets();
            }
        }
    });
}

// ============================================
// DEMO MODE
// ============================================
function startDemoMode() {
    if (state.demoIntervalId) return;

    log.info('Starting demo mode');

    const demoMarkets = [
        { question: 'Will Bitcoin reach $100K in 2025?', slug: 'will-bitcoin-reach-100k-in-2025' },
        { question: 'Will the Fed cut rates in Q1 2025?', slug: 'will-the-fed-cut-rates-in-q1-2025' },
        { question: 'Will AI pass the Turing test by 2026?', slug: 'will-ai-pass-the-turing-test-by-2026' },
        { question: 'Will SpaceX land humans on Mars by 2030?', slug: 'will-spacex-land-humans-on-mars-by-2030' },
        { question: 'Will Trump win the 2028 election?', slug: 'will-trump-win-the-2028-election' },
        { question: 'Will Ethereum flip Bitcoin market cap?', slug: 'will-ethereum-flip-bitcoin-market-cap' },
        { question: 'Will China invade Taiwan by 2027?', slug: 'will-china-invade-taiwan-by-2027' },
        { question: 'Will a major tech company adopt Bitcoin as reserve?', slug: 'will-a-major-tech-company-adopt-bitcoin-as-reserve' }
    ];

    const demoAddresses = [
        '0x742d35Cc6634C0532925a3b844Bc9e7595f3a321',
        '0x8Ba1f109551bD432803012645Ac136ddd64DBA72',
        '0x95222290DD7278Aa3Ddd389Cc1E1d165CC4BAfe5',
        '0xdAC17F958D2ee523a2206206994597C13D831ec7',
        '0x1f9840a85d5aF5bf1D1762F925BDADdC4201F984'
    ];

    const generateTrade = () => {
        const value = Math.random() * 15000 + 500;
        if (value < CONFIG.DISPLAY_THRESHOLD) return;

        const market = demoMarkets[Math.floor(Math.random() * demoMarkets.length)];
        const trade = {
            timestamp: Date.now(),
            question: market.question,
            eventSlug: market.slug,
            outcome: Math.random() > 0.5 ? 'Yes' : 'No',
            side: Math.random() > 0.5 ? 'buy' : 'sell',
            size: Math.random() * 5000 + 100,
            price: Math.random() * 0.8 + 0.1,
            value: value,
            makerAddress: demoAddresses[Math.floor(Math.random() * demoAddresses.length)],
            isWhale: value >= CONFIG.WHALE_THRESHOLD
        };

        state.stats.totalTrades++;
        state.stats.totalVolume += trade.value;

        if (trade.isWhale) {
            state.stats.whaleTrades++;
            playWhaleAlert();
        }

        addTradeRow(trade);
        updateStats();
    };

    // Random interval between trades
    const scheduleNext = () => {
        const delay = CONFIG.DEMO_INTERVAL_MIN + Math.random() * (CONFIG.DEMO_INTERVAL_MAX - CONFIG.DEMO_INTERVAL_MIN);
        state.demoIntervalId = setTimeout(() => {
            generateTrade();
            scheduleNext();
        }, delay);
    };

    scheduleNext();
}

function stopDemoMode() {
    if (state.demoIntervalId) {
        clearTimeout(state.demoIntervalId);
        state.demoIntervalId = null;
        log.info('Demo mode stopped');
    }
}

// ============================================
// INITIALIZATION
// ============================================
async function init() {
    log.info('Whale Watcher starting...');
    log.info(`API Mode: ${isLocalhost ? 'PROXY' : 'DIRECT'}`);

    initDOM();
    setupEventListeners();
    renderEmptyState();

    const markets = await fetchNicheMarkets();

    if (markets.length > 0) {
        initWebSocket();

        // Set up market refresh
        state.marketRefreshIntervalId = setInterval(async () => {
            log.info('Refreshing markets...');
            await fetchNicheMarkets();
        }, CONFIG.MARKET_REFRESH_INTERVAL);

    } else {
        log.warn('No markets found, entering demo mode');
        updateConnectionStatus('demo', 'Demo Mode');
        startDemoMode();
    }
}

// Cleanup on page unload
window.addEventListener('beforeunload', () => {
    stopDemoMode();
    if (state.marketRefreshIntervalId) {
        clearInterval(state.marketRefreshIntervalId);
    }
    if (state.wsPingIntervalId) {
        clearInterval(state.wsPingIntervalId);
    }
    if (state.ws) {
        state.ws.close();
    }
});

// Start when DOM is ready
document.addEventListener('DOMContentLoaded', init);
