[Skip to main content](https://docs.polymarket.com/quickstart/reference/glossary#content-area)

[Polymarket Documentation home page![light logo](https://mintcdn.com/polymarket-292d1b1b/YUHnSq4JdekVofRY/logo/logo-light.svg?fit=max&auto=format&n=YUHnSq4JdekVofRY&q=85&s=a5d3469d0a3a79a41f8d2c92c526ac1a)![dark logo](https://mintcdn.com/polymarket-292d1b1b/YUHnSq4JdekVofRY/logo/logo-dark.svg?fit=max&auto=format&n=YUHnSq4JdekVofRY&q=85&s=4ef5b023ddd4145812e02d98c48e33b6)](https://docs.polymarket.com/)

Search...

Ctrl K

Search...

Navigation

Developer Quickstart

Glossary

[User Guide](https://docs.polymarket.com/polymarket-learn/get-started/what-is-polymarket) [For Developers](https://docs.polymarket.com/quickstart/overview) [Changelog](https://docs.polymarket.com/changelog/changelog)

On this page

- [Markets & Events](https://docs.polymarket.com/quickstart/reference/glossary#markets-%26-events)
- [Trading](https://docs.polymarket.com/quickstart/reference/glossary#trading)
- [Order Types](https://docs.polymarket.com/quickstart/reference/glossary#order-types)
- [Market Types](https://docs.polymarket.com/quickstart/reference/glossary#market-types)
- [Wallets](https://docs.polymarket.com/quickstart/reference/glossary#wallets)
- [Token Operations (CTF)](https://docs.polymarket.com/quickstart/reference/glossary#token-operations-ctf)
- [Infrastructure](https://docs.polymarket.com/quickstart/reference/glossary#infrastructure)

## [​](https://docs.polymarket.com/quickstart/reference/glossary\#markets-&-events)  Markets & Events

| Term | Definition |
| --- | --- |
| **Event** | A collection of related markets grouped under a common topic. Example: “2024 US Presidential Election” contains markets for each candidate. |
| **Market** | A single tradeable outcome within an event. Each market has a Yes and No side. Corresponds to a condition ID, question ID, and pair of token IDs. |
| **Token** | Represents a position in a specific outcome (Yes or No). Prices range from 0.00 to 1.00. Winning tokens redeem for $1 USDCe. Also called _outcome token_ or referenced by _token ID_. |
| **Token ID** | The unique identifier for a specific outcome token. Required when placing orders or querying prices. |
| **Condition ID** | Onchain identifier for a market’s resolution condition. Used in CTF operations. |
| **Question ID** | Identifier linking a market to its resolution oracle (UMA). |
| **Slug** | Human-readable URL identifier for a market or event. Found in Polymarket URLs: `polymarket.com/event/[slug]` |

* * *

## [​](https://docs.polymarket.com/quickstart/reference/glossary\#trading)  Trading

| Term | Definition |
| --- | --- |
| **CLOB** | Central Limit Order Book. Polymarket’s off-chain order matching system. Orders are matched here before onchain settlement. |
| **Tick Size** | The minimum price increment for a market. Usually `0.01` (1 cent) or `0.001` (0.1 cent). |
| **Fill** | When an order is matched and executed. Orders can be partially or fully filled. |

* * *

## [​](https://docs.polymarket.com/quickstart/reference/glossary\#order-types)  Order Types

| Term | Definition |
| --- | --- |
| **GTC** | Good-Til-Cancelled. An order that remains open until filled or manually cancelled. |
| **GTD** | Good-Til-Date. An order that expires at a specified time if not filled. |
| **FOK** | Fill-Or-Kill. An order that must be filled entirely and immediately, or it’s cancelled. No partial fills. |
| **FAK** | Fill-And-Kill. An order that fills as much as possible immediately, then cancels any remaining unfilled portion. |

* * *

## [​](https://docs.polymarket.com/quickstart/reference/glossary\#market-types)  Market Types

| Term | Definition |
| --- | --- |
| **Binary Market** | A market with exactly two outcomes: Yes and No. The prices always sum to approximately $1. |
| **Negative Risk (NegRisk)** | A multi-outcome event where only one outcome can resolve Yes. Requires `negRisk: true` in order parameters. [Details](https://docs.polymarket.com/developers/neg-risk/overview) |

* * *

## [​](https://docs.polymarket.com/quickstart/reference/glossary\#wallets)  Wallets

| Term | Definition |
| --- | --- |
| **EOA** | Externally Owned Account. A standard Ethereum wallet controlled by a private key. |
| **Funder Address** | The wallet address that holds funds and tokens for trading. |
| **Signature Type** | Identifies wallet type when trading. `0` = EOA, `1` = Magic Link proxy, `2` = Gnosis Safe proxy. |

* * *

## [​](https://docs.polymarket.com/quickstart/reference/glossary\#token-operations-ctf)  Token Operations (CTF)

| Term | Definition |
| --- | --- |
| **CTF** | Conditional Token Framework. The onchain smart contracts that manage outcome tokens. |
| **Split** | Convert USDCe into a complete set of outcome tokens (one Yes + one No). |
| **Merge** | Convert a complete set of outcome tokens back into USDCe. |
| **Redeem** | After resolution, exchange winning tokens for $1 USDCe each. |

* * *

## [​](https://docs.polymarket.com/quickstart/reference/glossary\#infrastructure)  Infrastructure

| Term | Definition |
| --- | --- |
| **Polygon** | The blockchain network where Polymarket operates. Chain ID: `137`. |
| **USDCe** | The stablecoin used as collateral on Polymarket. Bridged USDC on Polygon. |

[Placing Your First Order](https://docs.polymarket.com/quickstart/first-order) [API Rate Limits](https://docs.polymarket.com/quickstart/introduction/rate-limits)

Ctrl+I

Assistant

Responses are generated using AI and may contain mistakes.