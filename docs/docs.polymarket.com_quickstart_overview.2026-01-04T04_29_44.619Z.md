[Skip to main content](https://docs.polymarket.com/quickstart/overview#content-area)

[Polymarket Documentation home page![light logo](https://mintcdn.com/polymarket-292d1b1b/YUHnSq4JdekVofRY/logo/logo-light.svg?fit=max&auto=format&n=YUHnSq4JdekVofRY&q=85&s=a5d3469d0a3a79a41f8d2c92c526ac1a)![dark logo](https://mintcdn.com/polymarket-292d1b1b/YUHnSq4JdekVofRY/logo/logo-dark.svg?fit=max&auto=format&n=YUHnSq4JdekVofRY&q=85&s=4ef5b023ddd4145812e02d98c48e33b6)](https://docs.polymarket.com/)

Search...

Ctrl K

Search...

Navigation

Developer Quickstart

Developer Quickstart

[User Guide](https://docs.polymarket.com/polymarket-learn/get-started/what-is-polymarket) [For Developers](https://docs.polymarket.com/quickstart/overview) [Changelog](https://docs.polymarket.com/changelog/changelog)

On this page

- [What Can You Build?](https://docs.polymarket.com/quickstart/overview#what-can-you-build)
- [APIs at a Glance](https://docs.polymarket.com/quickstart/overview#apis-at-a-glance)
- [Markets & Data](https://docs.polymarket.com/quickstart/overview#markets-%26-data)
- [Additional Data Sources](https://docs.polymarket.com/quickstart/overview#additional-data-sources)
- [Trading Infrastructure](https://docs.polymarket.com/quickstart/overview#trading-infrastructure)
- [SDKs & Libraries](https://docs.polymarket.com/quickstart/overview#sdks-%26-libraries)

Polymarket provides a suite of APIs and SDKs for building prediction market applications. This guide will help you understand what’s available and where to find it.

* * *

## [​](https://docs.polymarket.com/quickstart/overview\#what-can-you-build)  What Can You Build?

| If you want to… | Start here |
| --- | --- |
| Fetch markets & prices | [Fetching Market Data](https://docs.polymarket.com/quickstart/fetching-data) |
| Place orders for yourself | [Placing Your First Order](https://docs.polymarket.com/quickstart/first-order) |
| Build a trading app for users | [Builders Program Introduction](https://docs.polymarket.com/developers/builders/builder-intro) |
| Provide liquidity | [Market Makers](https://docs.polymarket.com/developers/market-makers/introduction) |

* * *

## [​](https://docs.polymarket.com/quickstart/overview\#apis-at-a-glance)  APIs at a Glance

### [​](https://docs.polymarket.com/quickstart/overview\#markets-&-data)  Markets & Data

[**Gamma API** \\
\\
**Market discovery & metadata**Fetch events, markets, categories, and resolution data. This is where you discover what’s tradeable.`https://gamma-api.polymarket.com`](https://docs.polymarket.com/developers/gamma-markets-api/overview) [**CLOB API** \\
\\
**Prices, orderbooks & trading**Get real-time prices, orderbook depth, and place orders. The core trading API.`https://clob.polymarket.com`](https://docs.polymarket.com/developers/CLOB/introduction) [**Data API** \\
\\
**Positions, activity & history**Query user positions, trade history, and portfolio data.`https://data-api.polymarket.com`](https://docs.polymarket.com/developers/misc-endpoints/data-api-get-positions) [**WebSocket** \\
\\
**Real-time updates**Subscribe to orderbook changes, price updates, and order status.`wss://ws-subscriptions-clob.polymarket.com`](https://docs.polymarket.com/developers/CLOB/websocket/wss-overview)

### [​](https://docs.polymarket.com/quickstart/overview\#additional-data-sources)  Additional Data Sources

[**RTDS** \\
\\
**Low-latency data stream**Real-time crypto prices and comments. Optimized for market makers.](https://docs.polymarket.com/developers/RTDS/RTDS-overview) [**Subgraph** \\
\\
**Onchain queries**Query blockchain state directly via GraphQL.](https://docs.polymarket.com/developers/subgraph/overview)

### [​](https://docs.polymarket.com/quickstart/overview\#trading-infrastructure)  Trading Infrastructure

[**CTF Operations** \\
\\
**Token split/merge/redeem**Convert between USDC and outcome tokens. Essential for inventory management.](https://docs.polymarket.com/developers/CTF/overview) [**Relayer Client** \\
\\
**Gasless transactions**Builders can offer gasfree transactions via Polymarket’s relayer.](https://docs.polymarket.com/developers/builders/relayer-client)

* * *

## [​](https://docs.polymarket.com/quickstart/overview\#sdks-&-libraries)  SDKs & Libraries

[**CLOB Client (TypeScript)** \\
\\
`npm install @polymarket/clob-client`](https://github.com/Polymarket/clob-client) [**CLOB Client (Python)** \\
\\
`pip install py-clob-client`](https://github.com/Polymarket/py-clob-client)

For builders routing orders for users:

[**Relayer Client** \\
\\
Gasless wallet operations](https://github.com/Polymarket/builder-relayer-client) [**Signing SDK** \\
\\
Builder authentication headers](https://github.com/Polymarket/builder-signing-sdk)

[Fetching Market Data](https://docs.polymarket.com/quickstart/fetching-data)

Ctrl+I

Assistant

Responses are generated using AI and may contain mistakes.