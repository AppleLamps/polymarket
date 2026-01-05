/**
 * Whale Watcher - Proxy Server
 * Handles CORS for Gamma API requests
 */

const express = require('express');
const cors = require('cors');
const { createProxyMiddleware } = require('http-proxy-middleware');
const path = require('path');

const app = express();
const PORT = process.env.PORT || 3000;

// Enable CORS for all routes
app.use(cors());

// Serve static files (HTML, CSS, JS)
app.use(express.static(path.join(__dirname)));

// Proxy for Gamma API
app.use('/api/gamma', createProxyMiddleware({
    target: 'https://gamma-api.polymarket.com',
    changeOrigin: true,
    pathRewrite: {
        '^/api/gamma': ''
    },
    onProxyRes: (proxyRes) => {
        // Add CORS headers to proxied response
        proxyRes.headers['Access-Control-Allow-Origin'] = '*';
    },
    logLevel: 'warn'
}));

// Proxy for CLOB API (if needed for other endpoints)
app.use('/api/clob', createProxyMiddleware({
    target: 'https://clob.polymarket.com',
    changeOrigin: true,
    pathRewrite: {
        '^/api/clob': ''
    },
    onProxyRes: (proxyRes) => {
        proxyRes.headers['Access-Control-Allow-Origin'] = '*';
    },
    logLevel: 'warn'
}));

// Health check endpoint
app.get('/health', (req, res) => {
    res.json({ status: 'ok', timestamp: new Date().toISOString() });
});

// Start server
app.listen(PORT, () => {
    console.log(`
╔═══════════════════════════════════════════════════════╗
║         WHALE WATCHER PROXY SERVER                    ║
╠═══════════════════════════════════════════════════════╣
║  Server running at: http://localhost:${PORT}             ║
║  Open in browser to start tracking whales!            ║
╠═══════════════════════════════════════════════════════╣
║  API Proxies:                                         ║
║  • /api/gamma/* → gamma-api.polymarket.com            ║
║  • /api/clob/*  → clob.polymarket.com                 ║
╚═══════════════════════════════════════════════════════╝
    `);
});
